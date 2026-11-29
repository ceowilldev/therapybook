"""Paper replay / shadow runner (gate G4).

Feeds a CSV of top-of-book quotes through the exact live loop with the
PaperBroker. Use recorded data for replay, or a live quote tail for shadow mode.

CSV columns: ts_ms,bid,ask,bid_size,ask_size
Usage: JEV_API_KEY=... python -m agent.replay --csv data/xauusd_quotes.csv --equity 100000
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .broker import PaperBroker
from .calibration import Calibrator
from .config import AgentConfig
from .jev_client import JevClient, Schema
from .journal import Journal
from .loop import Agent
from .risk import RiskManager
from .state_engine import BookLevel, OrderBook

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--equity", type=float, default=100_000.0)
    ap.add_argument("--schema", default=str(ROOT / "schemas/xauusd_v1.json"))
    ap.add_argument("--journal", default=str(ROOT / "data/journal.jsonl"))
    ap.add_argument("--calibrator", default=str(ROOT / "data/review/calibrator.json"))
    ap.add_argument("--escalate", action="store_true", help="call Opus on escalations (costs money)")
    a = ap.parse_args(argv)

    cfg = AgentConfig()
    esc = None
    if a.escalate:
        from .escalation import OpusEscalator
        esc = OpusEscalator(cfg.escalation_model)
    agent = Agent(cfg=cfg, schema=Schema.load(a.schema),
                  jev=JevClient(timeout_ms=cfg.jev_timeout_ms),
                  broker=PaperBroker(a.equity, cfg.costs),
                  risk=RiskManager(cfg.risk, kill_file=ROOT / "KILL"),
                  journal=Journal(a.journal), calibrator=Calibrator.load(a.calibrator),
                  escalator=esc)
    with open(a.csv) as f:
        for row in csv.DictReader(f):
            ts = int(row["ts_ms"])
            ob = OrderBook(ts, (BookLevel(float(row["bid"]), float(row["bid_size"])),),
                           (BookLevel(float(row["ask"]), float(row["ask_size"])),))
            agent.step(ts, ob)
    acct = agent.broker.account(ts)
    print(f"final equity {acct.equity:.2f}  peak {acct.peak_equity:.2f}  fills {len(agent.broker.fills)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
