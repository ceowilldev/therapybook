"""Deterministic state engine.

Turns the live order book plus account state into ONE compact numeric snapshot.
That snapshot is the only thing Jev ever sees. All math happens here, in code.

Causality: every input carries a timestamp. Anything stamped after `as_of` is
rejected (raises LookaheadError) rather than silently used. This is what keeps
the backtest honest and the live loop from acting on a misordered feed.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, Optional, Sequence, Tuple


class LookaheadError(ValueError):
    """An input was timestamped after the snapshot it would feed."""


@dataclass(frozen=True)
class BookLevel:
    price: float
    size: float


@dataclass(frozen=True)
class OrderBook:
    ts_ms: int
    bids: Tuple[BookLevel, ...]   # best first
    asks: Tuple[BookLevel, ...]   # best first


@dataclass(frozen=True)
class MacroTick:
    """Exogenous drivers of gold. Optional; each is stamped and causally checked."""
    ts_ms: int
    dxy_ret_1h: Optional[float] = None          # DXY log-return over last hour
    real_yield_10y_chg_bp: Optional[float] = None  # 10y TIPS change today, bp


@dataclass(frozen=True)
class AccountState:
    ts_ms: int
    position_oz: float      # signed
    equity: float
    peak_equity: float
    day_open_equity: float


@dataclass(frozen=True)
class Snapshot:
    as_of_ms: int
    mid: float
    spread: float
    imbalance: float            # (bid_sz - ask_sz)/(bid_sz + ask_sz), top N levels, in [-1, 1]
    rv_1m_bps: float            # realized vol, annualisation-free, bps per sqrt(sample)
    rv_15m_bps: float
    ret_15m_bps: float
    inventory_oz: float
    drawdown_pct: float         # from peak, >= 0
    daily_pnl_pct: float
    session: str                # asia | london | ny | overlap | closed
    min_to_event: Optional[int]
    dxy_ret_1h: Optional[float]
    ry10_chg_bp: Optional[float]

    def to_compact(self) -> str:
        """Single-line key=value encoding. Budget: well under 400 tokens."""
        def f(x, nd=4):
            return "na" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
        fields = [
            ("t", self.as_of_ms), ("sym", "XAUUSD"), ("mid", f(self.mid, 2)),
            ("spr", f(self.spread, 2)), ("imb", f(self.imbalance, 3)),
            ("rv1m", f(self.rv_1m_bps, 2)), ("rv15m", f(self.rv_15m_bps, 2)),
            ("r15m", f(self.ret_15m_bps, 2)), ("inv", f(self.inventory_oz, 2)),
            ("dd", f(self.drawdown_pct, 4)), ("dpnl", f(self.daily_pnl_pct, 4)),
            ("sess", self.session), ("evt_min", f(self.min_to_event)),
            ("dxy1h", f(self.dxy_ret_1h, 5)), ("ry10bp", f(self.ry10_chg_bp, 1)),
        ]
        return " ".join(f"{k}={v}" for k, v in fields)


def session_for(ts_ms: int) -> str:
    """Gold spot session from UTC hour/weekday. Coarse but deterministic.

    Spot gold trades ~Sun 22:00 UTC -> Fri 21:00 UTC with a daily 21:00-22:00 break.
    (Broker-specific; confirm against your venue's calendar and DST rules.)
    """
    t = ts_ms / 1000.0
    wd = int((t // 86400 + 3) % 7)       # 0=Mon ... 6=Sun (1970-01-01 was Thursday)
    hour = int((t % 86400) // 3600)
    if wd == 5 or (wd == 4 and hour >= 21) or (wd == 6 and hour < 22) or hour == 21:
        return "closed"
    if 12 <= hour < 16:
        return "overlap"
    if 7 <= hour < 12:
        return "london"
    if 16 <= hour < 21:
        return "ny"
    return "asia"


class StateEngine:
    def __init__(self, depth: int = 5, rv_short: int = 60, rv_long: int = 900):
        self.depth = depth
        self._mids: Deque[Tuple[int, float]] = deque(maxlen=rv_long + 1)
        self.rv_short = rv_short
        self._last_ts = -1

    def update(
        self,
        as_of_ms: int,
        book: OrderBook,
        account: AccountState,
        macro: Optional[MacroTick] = None,
        event_times_ms: Sequence[int] = (),
    ) -> Snapshot:
        for name, ts in (("book", book.ts_ms), ("account", account.ts_ms),
                         ("macro", macro.ts_ms if macro else None)):
            if ts is not None and ts > as_of_ms:
                raise LookaheadError(f"{name} ts {ts} > as_of {as_of_ms}")
        if as_of_ms <= self._last_ts:
            raise LookaheadError(f"non-monotonic as_of {as_of_ms} <= {self._last_ts}")
        if not book.bids or not book.asks:
            raise ValueError("empty book side")
        bb, ba = book.bids[0].price, book.asks[0].price
        if ba <= bb:
            raise ValueError(f"crossed/locked book bid={bb} ask={ba}")
        self._last_ts = as_of_ms

        mid = (bb + ba) / 2.0
        self._mids.append((as_of_ms, mid))
        bsz = sum(l.size for l in book.bids[: self.depth])
        asz = sum(l.size for l in book.asks[: self.depth])
        imb = 0.0 if bsz + asz == 0 else (bsz - asz) / (bsz + asz)

        mids = [m for _, m in self._mids]
        rets = [math.log(b / a) * 1e4 for a, b in zip(mids, mids[1:])]
        rv_s = _std(rets[-self.rv_short:])
        rv_l = _std(rets)
        ret_15 = math.log(mids[-1] / mids[0]) * 1e4 if len(mids) > 1 else 0.0

        dd = 0.0 if account.peak_equity <= 0 else max(0.0, 1 - account.equity / account.peak_equity)
        dpnl = 0.0 if account.day_open_equity <= 0 else account.equity / account.day_open_equity - 1

        future = [e for e in event_times_ms if e >= as_of_ms]
        past = [e for e in event_times_ms if e < as_of_ms]
        nearest = None
        cands = []
        if future:
            cands.append(min(future) - as_of_ms)
        if past:
            cands.append(as_of_ms - max(past))   # recency of a just-released print matters too
        if cands:
            nearest = int(min(cands) // 60_000)

        return Snapshot(
            as_of_ms=as_of_ms, mid=mid, spread=ba - bb, imbalance=imb,
            rv_1m_bps=rv_s, rv_15m_bps=rv_l, ret_15m_bps=ret_15,
            inventory_oz=account.position_oz, drawdown_pct=dd, daily_pnl_pct=dpnl,
            session=session_for(as_of_ms), min_to_event=nearest,
            dxy_ret_1h=macro.dxy_ret_1h if macro else None,
            ry10_chg_bp=macro.real_yield_10y_chg_bp if macro else None,
        )


def _std(xs):
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
