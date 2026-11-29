"""Append-only JSONL journal. The nightly review reads only this."""
from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Dict, Iterator


class Journal:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, ts_ms: int, **data: Any) -> None:
        rec = {"kind": kind, "ts_ms": ts_ms, **{k: _plain(v) for k, v in data.items()}}
        with self.path.open("a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")

    def read(self) -> Iterator[Dict]:
        if not self.path.exists():
            return
        with self.path.open() as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


def _plain(v):
    if is_dataclass(v):
        return asdict(v)
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v
