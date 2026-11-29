import json
from types import SimpleNamespace

from agent.broker import PaperBroker
from agent.calibration import Calibrator
from agent.config import AgentConfig
from agent.escalation import EscalationResult, parse_escalation
from agent.jev_client import Schema, ScriptedJev
from agent.journal import Journal
from agent.loop import Agent
from agent.risk import RiskManager
from review import nightly, promote
from tests.helpers import SCHEMA_PATH, WED_1300, book, verdict


def make_agent(tmp_path, verdicts, escalator=None):
    cfg = AgentConfig()
    return Agent(cfg=cfg, schema=Schema.load(SCHEMA_PATH), jev=ScriptedJev(verdicts),
                 broker=PaperBroker(100_000.0, cfg.costs),
                 risk=RiskManager(cfg.risk, kill_file=tmp_path / "KILL"),
                 journal=Journal(tmp_path / "journal.jsonl"), calibrator=Calibrator(),
                 escalator=escalator)


def test_full_trade_cycle_and_nightly_review(tmp_path):
    sid = "S2_capitulation_reversal_long"
    a = make_agent(tmp_path, {sid: verdict(direction="long", dp=0.92, q=3)})
    t = WED_1300
    r = a.step(t, book(t, mid=3600.0))
    assert r.startswith("BUY:")
    qty = a.broker.position
    assert 0 < qty <= 50
    # Risk to stop must respect 1% of equity (+ entry costs).
    assert qty * 25.0 <= 1000 + 1e-6
    # Price rallies through target (+60).
    for i, m in enumerate([3610, 3630, 3650, 3665], start=1):
        a.step(t + i * 60_000, book(t + i * 60_000, mid=m))
    assert a.broker.position == 0
    kinds = [r["kind"] for r in Journal(tmp_path / "journal.jsonl").read()]
    assert "trade_closed" in kinds

    out = tmp_path / "review"
    assert nightly.main(["--journal", str(tmp_path / "journal.jsonl"),
                         "--schema", str(SCHEMA_PATH), "--out", str(out)]) == 0
    report = next(out.glob("report_*.md")).read_text()
    assert "Brier" in report
    cand = json.loads((out / "xauusd-v2.json").read_text())
    assert cand["status"] == "candidate" and cand["parent"] == "xauusd-v1"


def test_escalation_reduces_on_low_confidence(tmp_path):
    sid = "S2_capitulation_reversal_long"
    v = {sid: verdict(direction="long", dp=0.92, q=3)}
    class Esc:
        def review(self, *a):
            return EscalationResult("flatten", "test", True)
    a = make_agent(tmp_path, v, Esc())
    a.step(WED_1300, book(WED_1300, mid=3600.0))
    assert a.broker.position > 0
    a.jev.v[sid] = verdict(direction="long", dp=0.5, q=1)
    assert a.step(WED_1300 + 60_000, book(WED_1300 + 60_000, mid=3598.0)) == "ESCALATE:flatten"
    assert a.broker.position == 0


def test_escalation_cannot_open(tmp_path):
    bad = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text='{"action":"buy","reason":"x"}')])
    assert parse_escalation(bad).action == "reduce"
    ref = SimpleNamespace(stop_reason="refusal", content=[])
    assert parse_escalation(ref).action == "reduce"


def test_promotion_rejects_risk_widening(tmp_path):
    cand = json.loads(SCHEMA_PATH.read_text())
    cand["version"] = "xauusd-v2"
    cand["setups"][0]["stop_usd"] *= 2
    p = tmp_path / "c.json"
    p.write_text(json.dumps(cand))
    assert "widens risk" in promote.check(p, SCHEMA_PATH, "paper")
