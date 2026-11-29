"""Policy: turn Jev verdicts into an order intent. Pure function, no I/O.

Jev judges; this file decides. Gate (all must hold):
  setup_quality >= 2, direction_p > 0.80, Jev risk_state == safe,
  toxic_flow is False, regime != crisis, direction allowed for the setup.
Size: fractional Kelly from the CALIBRATED win probability, capped at quarter
Kelly, then capped again by risk.py. Escalation triggers are decided here too.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from .calibration import Calibrator
from .config import AgentConfig
from .jev_client import Schema, Setup, Verdict
from .state_engine import Snapshot


@dataclass(frozen=True)
class Intent:
    action: str                 # BUY | SELL | HOLD | ESCALATE
    setup_id: Optional[str] = None
    kelly_fraction: float = 0.0     # fraction of equity to risk (pre risk-layer)
    stop_usd: float = 0.0
    target_usd: float = 0.0
    p_win: float = 0.0
    direction_p: float = 0.0
    reasons: tuple = field(default_factory=tuple)


def kelly_fraction(p_win: float, target: float, stop: float, cost: float, cap: float) -> float:
    """Kelly for a stop/target bet, costs charged on both legs, capped.

    b = net win / net loss. f* = p - (1-p)/b. Returns cap * f* clipped to [0, cap]
    i.e. `cap` is the Kelly multiplier (0.25 = quarter Kelly).
    """
    win, loss = target - cost, stop + cost
    if win <= 0 or loss <= 0:
        return 0.0
    b = win / loss
    f = p_win - (1 - p_win) / b
    return max(0.0, min(cap * f, cap))


def decide(verdicts: Sequence[Optional[Verdict]], schema: Schema, snap: Snapshot,
           cfg: AgentConfig, cal: Calibrator, open_setup_id: Optional[str] = None) -> Intent:
    g = cfg.gate
    setups = {s.id: s for s in schema.setups}
    live = [v for v in verdicts if v is not None]

    # --- escalation triggers (only meaningful with risk on) -----------------
    if snap.inventory_oz != 0:
        if any(v.regime == "crisis" and v.regime_p >= 0.5 for v in live):
            return Intent("ESCALATE", open_setup_id, reasons=("crisis_regime",))
        held = next((v for v in live if v.setup_id == open_setup_id), None)
        if held is None or held.direction_p < g.escalate_below_conf:
            return Intent("ESCALATE", open_setup_id, reasons=("low_conf_on_open_position",))
        return Intent("HOLD", reasons=("position_open_no_pyramiding",))

    cost = cfg.costs.slippage_usd * 2 + cfg.costs.commission_usd_per_oz * 2 + snap.spread
    best: Optional[Intent] = None
    rejects: List[str] = []
    for v in live:
        s: Setup = setups[v.setup_id]
        why = _gate_failures(v, s, g)
        if why:
            rejects.append(f"{v.setup_id}:{'|'.join(why)}")
            continue
        p = cal.p_win(v.direction_p)
        f = kelly_fraction(p, s.target_usd, s.stop_usd, cost, g.kelly_cap)
        if f <= 0:
            rejects.append(f"{v.setup_id}:negative_edge_after_costs")
            continue
        cand = Intent("BUY" if v.direction == "long" else "SELL", s.id, f,
                      s.stop_usd, s.target_usd, p, v.direction_p, ("gate_pass",))
        if best is None or cand.kelly_fraction > best.kelly_fraction:
            best = cand
    return best or Intent("HOLD", reasons=tuple(rejects) or ("no_verdicts",))


def _gate_failures(v: Verdict, s: Setup, g) -> List[str]:
    out = []
    if v.setup_quality < g.min_setup_quality:
        out.append("quality")
    if not v.direction_p > g.min_direction_conf:
        out.append("conf")
    if v.risk_state != "safe":
        out.append("jev_risk_state")
    if v.toxic_flow:
        out.append("toxic")
    if v.regime == "crisis":
        out.append("crisis")
    if v.direction == "neutral" or v.direction not in s.allowed_directions:
        out.append("direction")
    return out
