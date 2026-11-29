from pathlib import Path

import pytest

from agent.calibration import Calibrator
from agent.config import AgentConfig, RiskLimits
from agent.jev_client import Schema, parse_verdict
from agent.policy import decide, kelly_fraction
from agent.risk import Order, RiskManager
from agent.state_engine import StateEngine
from tests.helpers import FRI_2030, SAT_1200, SCHEMA_PATH, WED_1300, acct, book, verdict

CFG = AgentConfig()
SCHEMA = Schema.load(SCHEMA_PATH)


def snap(ts=WED_1300, **kw):
    a = {k: kw.pop(k) for k in ("pos", "eq", "peak", "day_open") if k in kw}
    return StateEngine().update(ts, book(ts, **kw), acct(ts, **a))


def V(setup_id, **kw):
    return parse_verdict(setup_id, verdict(**kw), 1.0)


# ---------------------------------------------------------------- Jev parsing
def test_parse_rejects_off_schema():
    bad = verdict()
    bad["decisions"]["regime"]["value"] = "moon"
    assert parse_verdict("x", bad, 1) is None
    bad = verdict()
    bad["decisions"]["setup_quality"]["value"] = 7
    assert parse_verdict("x", bad, 1) is None
    assert parse_verdict("x", {"oops": 1}, 1) is None


# ---------------------------------------------------------------- Kelly
def test_kelly_capped_at_quarter():
    assert kelly_fraction(0.99, 100, 10, 0, 0.25) <= 0.25


def test_kelly_zero_when_costs_kill_edge():
    assert kelly_fraction(0.5, 10, 10, 1.0, 0.25) == 0.0


# ---------------------------------------------------------------- Gate
def test_gate_passes_and_sizes():
    vs = [V("S2_capitulation_reversal_long", direction="long", dp=0.9, q=3)]
    it = decide(vs, SCHEMA, snap(), CFG, Calibrator())
    assert it.action == "BUY" and 0 < it.kelly_fraction <= 0.25


@pytest.mark.parametrize("kw", [
    dict(dp=0.80), dict(q=1), dict(risk="near_limit"), dict(toxic=True),
    dict(regime="crisis"), dict(direction="short"), dict(direction="neutral"),
])
def test_gate_failures_hold(kw):
    base = dict(direction="long", dp=0.9, q=3)
    base.update(kw)
    it = decide([V("S2_capitulation_reversal_long", **base)], SCHEMA, snap(), CFG, Calibrator())
    assert it.action == "HOLD"


def test_jev_down_holds():
    it = decide([None] * len(SCHEMA.setups), SCHEMA, snap(), CFG, Calibrator())
    assert it.action == "HOLD"


def test_escalates_on_low_conf_with_position():
    vs = [V("S1_trend_short_below_200dma", direction="short", dp=0.55)]
    it = decide(vs, SCHEMA, snap(pos=-5), CFG, Calibrator(), open_setup_id="S1_trend_short_below_200dma")
    assert it.action == "ESCALATE"


def test_escalates_on_crisis_with_position():
    vs = [V("S1_trend_short_below_200dma", direction="short", dp=0.95, regime="crisis", rp=0.9)]
    it = decide(vs, SCHEMA, snap(pos=-5), CFG, Calibrator(), open_setup_id="S1_trend_short_below_200dma")
    assert it.action == "ESCALATE"


def test_uncalibrated_probability_is_shrunk():
    c = Calibrator()
    assert c.p_win(0.95) < 0.65


# ---------------------------------------------------------------- Risk layer
def rm(tmp_path, **kw):
    return RiskManager(RiskLimits(**kw), kill_file=tmp_path / "KILL")


def entry(qty=10, stop=3630.0):
    return Order("BUY", qty, False, stop_px=stop, target_px=3700.0)


def test_kill_switch_trips_on_drawdown_and_latches(tmp_path):
    r = rm(tmp_path)
    s = snap(eq=85_000, peak=100_000, day_open=85_000)
    assert not r.check(entry(), s, WED_1300, 85_000).approved
    assert r.tripped
    # Equity recovers: still latched.
    s2 = StateEngine().update(WED_1300 + 1000, book(WED_1300 + 1000), acct(WED_1300 + 1000))
    assert not r.check(entry(), s2, WED_1300 + 1000, 100_000).approved


def test_kill_allows_reduce_only(tmp_path):
    r = rm(tmp_path)
    s = snap(pos=10, eq=80_000, peak=100_000, day_open=80_000)
    d = r.check(Order("SELL", 10, True), s, WED_1300, 80_000)
    assert d.approved
    assert r.must_flatten(s).startswith("kill:")


def test_kill_file(tmp_path):
    (tmp_path / "KILL").touch()
    r = rm(tmp_path)
    assert not r.check(entry(), snap(), WED_1300, 100_000).approved
    with pytest.raises(PermissionError):
        r.reset_kill("me")


def test_daily_loss(tmp_path):
    r = rm(tmp_path)
    s = snap(eq=96_900, peak=100_000, day_open=100_000)
    assert not r.check(entry(), s, WED_1300, 96_900).approved


def test_position_and_per_trade_risk_caps(tmp_path):
    r = rm(tmp_path)
    d = r.check(entry(qty=500, stop=3640.0), snap(), WED_1300, 100_000)
    assert d.approved and d.order.qty_oz <= 50
    # 1% of 100k = $1000 risk; stop $10 away -> <= 100 oz, position cap 50 binds.
    d = r.check(entry(qty=500, stop=3550.0), snap(), WED_1300, 100_000)
    assert d.order.qty_oz <= 1000 / 100 + 1e-9


@pytest.mark.parametrize("case", ["stale", "spread", "closed", "nostop", "event", "weekend", "reduce_only_adds"])
def test_entry_blocks(tmp_path, case):
    r = rm(tmp_path)
    s, now, o = snap(), WED_1300, entry()
    if case == "stale":
        now = WED_1300 + 10_000
    elif case == "spread":
        s = snap(spread=2.0)
    elif case == "closed":
        s, now = snap(ts=SAT_1200), SAT_1200
    elif case == "nostop":
        o = Order("BUY", 1, False)
    elif case == "event":
        s = StateEngine().update(WED_1300, book(WED_1300), acct(WED_1300), None, [WED_1300 + 10 * 60_000])
    elif case == "weekend":
        s, now = snap(ts=FRI_2030), FRI_2030
    elif case == "reduce_only_adds":
        o = Order("BUY", 1, True)
    assert not r.check(o, s, now, 100_000).approved


def test_weekend_forces_flatten(tmp_path):
    r = rm(tmp_path)
    assert r.must_flatten(snap(ts=FRI_2030, pos=3)) == "weekend_gap_flatten"
