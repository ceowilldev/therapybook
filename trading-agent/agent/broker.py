"""Execution. PaperBroker is the only implementation shipped.

A live adapter (OANDA v20, MT5 bridge, CME GC futures via IBKR, ...) must
implement the same `Broker` protocol and is gated behind operator gate G6 and
`AgentConfig.live_trading_enabled`. It is intentionally NOT included here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Protocol

from .config import CostModel
from .risk import Order
from .state_engine import AccountState, Snapshot


@dataclass(frozen=True)
class Fill:
    ts_ms: int
    side: str
    qty_oz: float
    price: float
    fee: float
    setup_id: Optional[str]
    reason: str


class Broker(Protocol):
    def account(self, ts_ms: int) -> AccountState: ...
    def submit(self, order: Order, snap: Snapshot, reason: str) -> Fill: ...
    def mark(self, snap: Snapshot) -> List[Fill]: ...


@dataclass
class PaperBroker:
    equity0: float
    costs: CostModel = field(default_factory=CostModel)
    position: float = 0.0
    avg_px: float = 0.0
    realized: float = 0.0
    fees: float = 0.0
    last_mid: float = 0.0
    peak: float = 0.0
    day_open: float = 0.0
    _day: int = -1
    stop_px: Optional[float] = None
    target_px: Optional[float] = None
    setup_id: Optional[str] = None
    fills: List[Fill] = field(default_factory=list)

    def _equity(self) -> float:
        unreal = self.position * (self.last_mid - self.avg_px) if self.position else 0.0
        return self.equity0 + self.realized - self.fees + unreal

    def account(self, ts_ms: int) -> AccountState:
        eq = self._equity()
        day = ts_ms // 86_400_000
        if day != self._day:
            self._day, self.day_open = day, eq
        self.peak = max(self.peak, eq)
        return AccountState(ts_ms, self.position, eq, self.peak, self.day_open)

    def submit(self, order: Order, snap: Snapshot, reason: str) -> Fill:
        half = snap.spread / 2
        if order.side == "BUY":
            px = snap.mid + half + self.costs.slippage_usd
            signed = order.qty_oz
        else:
            px = snap.mid - half - self.costs.slippage_usd
            signed = -order.qty_oz
        fee = self.costs.commission_usd_per_oz * order.qty_oz
        self._apply(signed, px)
        self.fees += fee
        if not order.reduce_only:
            self.stop_px, self.target_px, self.setup_id = order.stop_px, order.target_px, order.setup_id
        if self.position == 0:
            self.stop_px = self.target_px = None
        f = Fill(snap.as_of_ms, order.side, order.qty_oz, px, fee,
                 order.setup_id or self.setup_id, reason)
        self.fills.append(f)
        return f

    def _apply(self, signed: float, px: float) -> None:
        new = self.position + signed
        if self.position == 0 or (self.position > 0) == (signed > 0):
            tot = abs(self.position) + abs(signed)
            self.avg_px = (self.avg_px * abs(self.position) + px * abs(signed)) / tot
        else:
            closed = min(abs(signed), abs(self.position))
            direction = 1 if self.position > 0 else -1
            self.realized += closed * (px - self.avg_px) * direction
            if abs(signed) > abs(self.position):
                self.avg_px = px
        self.position = round(new, 8)
        if self.position == 0:
            self.avg_px = 0.0

    def mark(self, snap: Snapshot) -> List[Fill]:
        """Update marks and trigger bracket exits (stop first: conservative)."""
        self.last_mid = snap.mid
        if not self.position or self.stop_px is None:
            return []
        long = self.position > 0
        bid, ask = snap.mid - snap.spread / 2, snap.mid + snap.spread / 2
        hit_stop = (bid <= self.stop_px) if long else (ask >= self.stop_px)
        hit_tgt = self.target_px is not None and ((bid >= self.target_px) if long else (ask <= self.target_px))
        if not (hit_stop or hit_tgt):
            return []
        o = Order("SELL" if long else "BUY", abs(self.position), True)
        return [self.submit(o, snap, "stop" if hit_stop else "target")]
