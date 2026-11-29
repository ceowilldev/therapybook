# XAUUSD autonomous trading agent (paper-only until gate G6)

Two layers that never blur:

- **BRAIN: Claude Opus 5.5.** Research (`docs/RESEARCH_XAUUSD_2026-11-29.md`), schema authoring, escalation reviews (`agent/escalation.py`) and the nightly review (`review/`). It can only **de-risk** live: hold, reduce or flatten.
- **REFLEX: Jev (TypeSafe System One).** Scores every snapshot against each playbook in one batched call (`agent/jev_client.py`). It returns typed verdicts only.
- **CODE** owns every threshold, size and side effect: `agent/config.py`, `agent/policy.py`, `agent/risk.py`.

```
order book ─► state_engine (causal, <400-token snapshot)
                 │
                 ├─► Jev: regime/direction/toxic_flow/setup_quality/risk_state × 5 playbooks
                 │
                 ▼
             policy.decide  (gate: q≥2, p>0.80, safe, !toxic, !crisis → calibrated ¼-Kelly)
                 │            (escalate: open position & p<0.60, or crisis → Opus: hold|reduce|flatten)
                 ▼
             risk.check   (kill switch latch, 15% DD, 3% daily, 50 oz, 1%/trade, spread,
                 │          stale data, event blackout, weekend flatten, mandatory stop)
                 ▼
             PaperBroker ─► journal.jsonl ─► review/nightly.py ─► candidate schema ─► promote (gated)
```

## Run

```bash
cd trading-agent
python3 -m pytest                                  # 39 tests, stdlib only
JEV_API_KEY=... python3 -m agent.replay --csv data/xauusd_quotes.csv     # paper shadow
python3 -m review.nightly --journal data/journal.jsonl --schema schemas/xauusd_v1.json --out data/review
touch KILL                                         # emergency: latches kill switch, flattens
```

Escalation needs `pip install anthropic` and Anthropic credentials. Server-side refusal fallback is enabled (`fallbacks="default"`).

## Status

- No live broker adapter. `live_trading_enabled=False`.
- The Jev wire format is an adapter based on third-party docs. Verify it at G2.
- No backtest yet. The playbooks are hypotheses.

See `docs/BUILD_PLAN.md` for the gates.
