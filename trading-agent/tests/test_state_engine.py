import pytest

from agent.state_engine import LookaheadError, MacroTick, StateEngine, session_for
from tests.helpers import FRI_2030, SAT_1200, WED_1300, acct, book


def test_rejects_future_book():
    e = StateEngine()
    with pytest.raises(LookaheadError):
        e.update(WED_1300, book(WED_1300 + 1), acct(WED_1300))


def test_rejects_future_macro():
    e = StateEngine()
    with pytest.raises(LookaheadError):
        e.update(WED_1300, book(WED_1300), acct(WED_1300), MacroTick(WED_1300 + 5, 0.001, -2.0))


def test_rejects_non_monotonic_clock():
    e = StateEngine()
    e.update(WED_1300, book(WED_1300), acct(WED_1300))
    with pytest.raises(LookaheadError):
        e.update(WED_1300, book(WED_1300), acct(WED_1300))


def test_rejects_crossed_book():
    e = StateEngine()
    with pytest.raises(ValueError):
        e.update(WED_1300, book(WED_1300, spread=-0.1), acct(WED_1300))


def test_snapshot_fields_computed_in_code():
    e = StateEngine()
    s = e.update(WED_1300, book(WED_1300, mid=3650, spread=0.4, bid_sz=30, ask_sz=10),
                 acct(WED_1300, pos=5, eq=90_000, peak=100_000, day_open=95_000))
    assert s.mid == pytest.approx(3650)
    assert s.spread == pytest.approx(0.4)
    assert s.imbalance == pytest.approx(0.5)
    assert s.drawdown_pct == pytest.approx(0.10)
    assert s.daily_pnl_pct == pytest.approx(90_000 / 95_000 - 1)
    assert s.session == "overlap"


def test_compact_snapshot_under_token_budget():
    e = StateEngine()
    s = e.update(WED_1300, book(WED_1300), acct(WED_1300), MacroTick(WED_1300, 0.0012, -3.5), [WED_1300 + 3_600_000])
    text = s.to_compact()
    # Conservative bound: <= 4 chars/token would be ~len/4; we assert len/2 < 400.
    assert len(text) / 2 < 400
    assert "evt_min=60" in text


def test_sessions():
    assert session_for(SAT_1200) == "closed"
    assert session_for(WED_1300) == "overlap"
    assert session_for(FRI_2030) == "ny"
