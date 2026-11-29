"""Map Jev's direction probability to an empirical P(target hit before stop).

Jev's `direction_p` answers "is the direction right?", not "does this trade
reach +target before -stop after costs?". Kelly needs the latter. So:

* Before `min_samples` resolved trades: shrink hard toward 0.5.
* After: bucketed empirical hit rate with a Beta(2,2)-style prior.

The nightly review refits this from the journal; the live loop only reads it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

BUCKETS: Tuple[float, ...] = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0001)


@dataclass
class Calibrator:
    min_samples: int = 200
    shrink: float = 0.25
    # bucket lower edge -> (wins, n)
    table: Dict[float, Tuple[int, int]] = field(default_factory=dict)

    @property
    def n(self) -> int:
        return sum(n for _, n in self.table.values())

    def p_win(self, direction_p: float) -> float:
        p = min(max(direction_p, 0.0), 1.0)
        if self.n < self.min_samples:
            return 0.5 + self.shrink * (p - 0.5)
        lo = _bucket(p)
        w, n = self.table.get(lo, (0, 0))
        return (w + 2) / (n + 4)   # prior centred at 0.5, weight 4 trades

    def fit(self, pairs: List[Tuple[float, bool]]) -> None:
        t: Dict[float, List[int]] = {}
        for p, won in pairs:
            b = t.setdefault(_bucket(p), [0, 0])
            b[0] += int(won)
            b[1] += 1
        self.table = {k: (v[0], v[1]) for k, v in t.items()}

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps({
            "min_samples": self.min_samples, "shrink": self.shrink,
            "table": {str(k): v for k, v in self.table.items()}}, indent=2))

    @staticmethod
    def load(path: str | Path) -> "Calibrator":
        p = Path(path)
        if not p.exists():
            return Calibrator()
        raw = json.loads(p.read_text())
        return Calibrator(raw["min_samples"], raw["shrink"],
                          {float(k): tuple(v) for k, v in raw["table"].items()})


def _bucket(p: float) -> float:
    lo = BUCKETS[0] if p >= BUCKETS[0] else 0.0
    for edge in BUCKETS:
        if p >= edge:
            lo = edge
    return lo
