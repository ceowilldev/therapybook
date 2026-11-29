import datetime as dt
from pathlib import Path

from agent.state_engine import AccountState, BookLevel, OrderBook

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "xauusd_v1.json"
WED_1300 = int(dt.datetime(2026, 12, 2, 13, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
SAT_1200 = int(dt.datetime(2026, 12, 5, 12, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
FRI_2030 = int(dt.datetime(2026, 12, 4, 20, 30, tzinfo=dt.timezone.utc).timestamp() * 1000)


def book(ts, mid=3650.0, spread=0.30, bid_sz=10.0, ask_sz=10.0):
    h = spread / 2
    return OrderBook(ts, (BookLevel(mid - h, bid_sz),), (BookLevel(mid + h, ask_sz),))


def acct(ts, pos=0.0, eq=100_000.0, peak=100_000.0, day_open=100_000.0):
    return AccountState(ts, pos, eq, peak, day_open)


def verdict(direction="long", dp=0.9, q=3, risk="safe", toxic=False, regime="trending", rp=0.8):
    return {"decisions": {
        "regime": {"value": regime, "probability": rp},
        "direction": {"value": direction, "probability": dp},
        "toxic_flow": {"value": toxic, "probability": 0.9},
        "setup_quality": {"value": q},
        "risk_state": {"value": risk},
    }}
