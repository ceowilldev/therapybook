"""Hard deterministic risk layer. Checked before EVERY order. No model input
can loosen it. Model outputs can only make it stricter.

Kill switch: armed at start. Trips on max drawdown, max daily loss, or the
presence of a KILL file. Once tripped it latches: only reduce-only orders pass
until an operator calls `reset_kill(operator_ack=...)` and deletes the file.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

from .config import RiskLimits
from .state_engine import Snapshot


@dataclass(frozen=True)
class Order:
    side: str           # BUY | SELL
    qty_oz: float       # > 0
    reduce_only: bool
    stop_px: Optional[float] = None
    target_px: Optional[float] = None
    setup_id: Optional[str] = None


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    order: Optional[Order]
    reason: str


class RiskManager:
    def __init__(self, limits: RiskLimits, kill_file: str | Path = "KILL"):
        self.L = limits
        self.kill_file = Path(kill_file)
        self.tripped = False
        self.trip_reason = ""

    # -- kill switch ---------------------------------------------------------
    def _update_kill(self, snap: Snapshot) -> None:
        if self.tripped:
            return
        if self.kill_file.exists():
            self._trip("kill_file_present")
        elif snap.drawdown_pct >= self.L.max_drawdown_pct:
            self._trip(f"max_drawdown {snap.drawdown_pct:.4f}")
        elif -snap.daily_pnl_pct >= self.L.max_daily_loss_pct:
            self._trip(f"max_daily_loss {snap.daily_pnl_pct:.4f}")

    def _trip(self, why: str) -> None:
        self.tripped, self.trip_reason = True, why

    def reset_kill(self, operator_ack: str) -> None:
        if not operator_ack or self.kill_file.exists():
            raise PermissionError("operator ack required and KILL file must be removed")
        self.tripped, self.trip_reason = False, ""

    def must_flatten(self, snap: Snapshot) -> Optional[str]:
        """Forced de-risk regardless of signals."""
        self._update_kill(snap)
        if self.tripped and snap.inventory_oz != 0:
            return f"kill:{self.trip_reason}"
        if snap.inventory_oz != 0 and _near_weekend_close(snap.as_of_ms, self.L.flatten_before_weekend_min):
            return "weekend_gap_flatten"
        return None

    # -- per-order check ------------------------------------------------------
    def check(self, order: Order, snap: Snapshot, now_ms: int, equity: float) -> RiskDecision:
        self._update_kill(snap)
        if order.qty_oz <= 0:
            return RiskDecision(False, None, "non_positive_qty")

        signed = order.qty_oz if order.side == "BUY" else -order.qty_oz
        reduces = snap.inventory_oz != 0 and (signed * snap.inventory_oz) < 0 \
            and abs(signed) <= abs(snap.inventory_oz) + 1e-9

        if order.reduce_only and not reduces:
            return RiskDecision(False, None, "reduce_only_would_add")
        if reduces:
            # De-risking is always allowed, even with kill tripped or stale data.
            return RiskDecision(True, order, "reduce_ok")

        # Below: orders that add risk.
        if self.tripped:
            return RiskDecision(False, None, f"kill_switch:{self.trip_reason}")
        if now_ms - snap.as_of_ms > self.L.max_snapshot_age_ms:
            return RiskDecision(False, None, "stale_snapshot")
        if snap.session == "closed":
            return RiskDecision(False, None, "market_closed")
        if snap.spread > self.L.max_spread_usd:
            return RiskDecision(False, None, f"spread {snap.spread:.2f}")
        if snap.min_to_event is not None and snap.min_to_event <= self.L.event_blackout_min:
            return RiskDecision(False, None, "event_blackout")
        if _near_weekend_close(snap.as_of_ms, self.L.flatten_before_weekend_min * 2):
            return RiskDecision(False, None, "pre_weekend_no_new_risk")
        if order.stop_px is None:
            return RiskDecision(False, None, "no_stop")

        room = self.L.max_position_oz - abs(snap.inventory_oz + signed)
        qty = order.qty_oz if room >= 0 else order.qty_oz + room
        stop_dist = abs(snap.mid - order.stop_px)
        if stop_dist <= 0:
            return RiskDecision(False, None, "zero_stop_distance")
        max_qty_by_risk = (equity * self.L.max_risk_per_trade_pct) / stop_dist
        qty = min(qty, max_qty_by_risk)
        qty = float(int(qty * 100) / 100)          # round DOWN to 0.01 oz
        if qty <= 0:
            return RiskDecision(False, None, "size_zero_after_caps")
        clipped = Order(order.side, qty, False, order.stop_px, order.target_px, order.setup_id)
        return RiskDecision(True, clipped, "ok" if qty == order.qty_oz else "clipped")


def _near_weekend_close(ts_ms: int, minutes: int) -> bool:
    t = dt.datetime.fromtimestamp(ts_ms / 1000, tz=dt.timezone.utc)
    if t.weekday() != 4:   # Friday
        return False
    close = t.replace(hour=21, minute=0, second=0, microsecond=0)
    return dt.timedelta(0) <= close - t <= dt.timedelta(minutes=minutes)
