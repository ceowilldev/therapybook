"""The live loop. One `step` per book update / candle.

Order of operations is fixed and every branch is journaled:
  snapshot -> mark brackets -> forced de-risk -> Jev -> policy -> (escalate) -> risk -> broker
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Sequence

from .broker import Broker
from .calibration import Calibrator
from .config import AgentConfig
from .escalation import EscalationResult
from .jev_client import DecisionModel, Schema
from .journal import Journal
from .policy import Intent, decide
from .risk import Order, RiskManager
from .state_engine import MacroTick, OrderBook, StateEngine


@dataclass
class Agent:
    cfg: AgentConfig
    schema: Schema
    jev: DecisionModel
    broker: Broker
    risk: RiskManager
    journal: Journal
    calibrator: Calibrator
    escalator: Optional[object] = None      # OpusEscalator or test double
    engine: StateEngine = None               # type: ignore[assignment]

    def __post_init__(self):
        self.engine = self.engine or StateEngine()
        self._open_setup: Optional[str] = None
        self._open_meta: dict = {}
        self._last_exit_ms: int = -10**15

    def step(self, now_ms: int, book: OrderBook, macro: Optional[MacroTick] = None,
             events_ms: Sequence[int] = ()) -> str:
        acct = self.broker.account(now_ms)
        snap = self.engine.update(now_ms, book, acct, macro, events_ms)
        text = snap.to_compact()

        for f in self.broker.mark(snap):
            self._log_close(now_ms, f, snap)
        acct = self.broker.account(now_ms)
        if acct.position_oz != snap.inventory_oz:      # a bracket fired: refresh account fields only
            snap = replace(snap, inventory_oz=acct.position_oz,
                           drawdown_pct=max(0.0, 1 - acct.equity / acct.peak_equity),
                           daily_pnl_pct=acct.equity / acct.day_open_equity - 1)
            text = snap.to_compact()

        forced = self.risk.must_flatten(snap)
        if forced:
            return self._flatten(snap, now_ms, forced, acct.equity)

        verdicts = self.jev.score(text, self.schema)
        intent = decide(verdicts, self.schema, snap, self.cfg, self.calibrator, self._open_setup)
        self.journal.write("decision", now_ms, snapshot=text, mid=snap.mid,
                           verdicts=list(verdicts), intent=intent)

        if intent.action == "ESCALATE":
            return self._escalate(snap, now_ms, intent, acct.equity)
        if intent.action in ("BUY", "SELL"):
            if now_ms - self._last_exit_ms < self.cfg.gate.reentry_cooldown_ms:
                self.journal.write("risk", now_ms, decision={"approved": False, "order": None,
                                                             "reason": "reentry_cooldown"})
                return "BLOCKED:reentry_cooldown"
            return self._enter(snap, now_ms, intent, acct.equity)
        return "HOLD"

    # ------------------------------------------------------------------ helpers
    def _enter(self, snap, now_ms, intent: Intent, equity: float) -> str:
        risk_usd = intent.kelly_fraction * equity
        qty = risk_usd / intent.stop_usd
        sgn = 1 if intent.action == "BUY" else -1
        order = Order(intent.action, qty, False,
                      stop_px=snap.mid - sgn * intent.stop_usd,
                      target_px=snap.mid + sgn * intent.target_usd,
                      setup_id=intent.setup_id)
        rd = self.risk.check(order, snap, now_ms, equity)
        self.journal.write("risk", now_ms, decision=rd)
        if not rd.approved:
            return f"BLOCKED:{rd.reason}"
        if self.cfg.live_trading_enabled and type(self.broker).__name__ == "PaperBroker":
            raise RuntimeError("live flag set but paper broker wired; refusing")
        fill = self.broker.submit(rd.order, snap, "entry")
        self._open_setup = intent.setup_id
        self._open_meta = {"setup_id": intent.setup_id, "direction_p": intent.direction_p,
                           "p_win": intent.p_win, "entry_px": fill.price, "side": fill.side,
                           "qty": fill.qty_oz}
        self.journal.write("fill", now_ms, fill=fill)
        return f"{intent.action}:{fill.qty_oz}"

    def _escalate(self, snap, now_ms, intent: Intent, equity: float) -> str:
        if self.escalator is None:
            res = EscalationResult("reduce", "no escalator configured", False)
        else:
            ctx = next((s.context for s in self.schema.setups if s.id == self._open_setup), "")
            res = self.escalator.review(snap.to_compact(), snap.inventory_oz,
                                        ",".join(intent.reasons), ctx)
        self.journal.write("escalation", now_ms, trigger=intent.reasons, result=res)
        if res.action == "hold":
            return "ESCALATE:hold"
        qty = abs(snap.inventory_oz) if res.action == "flatten" else round(abs(snap.inventory_oz) / 2, 2)
        if qty <= 0:
            return "ESCALATE:noop"
        side = "SELL" if snap.inventory_oz > 0 else "BUY"
        rd = self.risk.check(Order(side, qty, True), snap, now_ms, equity)
        if rd.approved:
            f = self.broker.submit(rd.order, snap, f"escalation_{res.action}")
            self._log_close(now_ms, f, snap)
        return f"ESCALATE:{res.action}"

    def _flatten(self, snap, now_ms, why: str, equity: float) -> str:
        side = "SELL" if snap.inventory_oz > 0 else "BUY"
        rd = self.risk.check(Order(side, abs(snap.inventory_oz), True), snap, now_ms, equity)
        if rd.approved:
            f = self.broker.submit(rd.order, snap, why)
            self._log_close(now_ms, f, snap)
        self.journal.write("forced", now_ms, reason=why, approved=rd.approved)
        return f"FLATTEN:{why}"

    def _log_close(self, now_ms, fill, snap) -> None:
        self.journal.write("fill", now_ms, fill=fill)
        if getattr(self.broker, "position", 1) == 0 and self._open_meta:
            m = self._open_meta
            sgn = 1 if m["side"] == "BUY" else -1
            pnl = (fill.price - m["entry_px"]) * sgn * m["qty"]
            self.journal.write("trade_closed", now_ms, **m, exit_px=fill.price,
                               exit_reason=fill.reason, pnl=pnl,
                               won=fill.reason == "target" or (fill.reason != "stop" and pnl > 0))
            self._open_setup, self._open_meta = None, {}
            self._last_exit_ms = now_ms
