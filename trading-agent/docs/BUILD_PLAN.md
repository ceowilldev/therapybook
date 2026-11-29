# Build plan: six phases, one operator gate each

The prompt asked for this to be driven through **AgenKit (agenkit.xyz)**. I could not verify that AgenKit exists. A web search on 2026-11-29 returned only similarly named, unrelated projects. I did **not** install it. This plan follows the same six-phase discipline (spec → architecture → plan → test-first build → review → ship) and is tool-agnostic. Each gate is a file the operator signs in `docs/gates/`. If you verify AgenKit and want to use it, point it at this file and `docs/gates/`.

| Phase | Output (exact paths) | Gate file | Pass criteria |
|---|---|---|---|
| 1. Spec | `docs/RESEARCH_XAUUSD_2026-11-29.md`, `README.md` | `docs/gates/G1_SPEC.md` | Operator checks every [REPORTED] figure against the primary source. Venue chosen (OANDA / MT5 broker / CME GC via IBKR / other). Capital and limits in `agent/config.py` confirmed. |
| 2. Architecture | `agent/config.py`, `agent/jev_client.py` (adapter), `agent/escalation.py` | `docs/gates/G2_ARCH.md` | Jev wire format verified against docs.typesafe.ai. p50/p99 latency measured. Venue fees, swap and spread entered into `CostModel`. |
| 3. Plan / schema | `schemas/xauusd_v1.json` | `docs/gates/G3_SCHEMA.md` | Operator approves each playbook's stop/target and allowed directions. |
| 4. Test-first build | `agent/state_engine.py`, `agent/policy.py`, `agent/risk.py`, `agent/broker.py`, `agent/loop.py`, `tests/` | `docs/gates/G4_PAPER.md` | `pytest` green. **≥4 weeks / ≥100 closed trades** in paper shadow via `agent/replay.py`. Positive expectancy after costs. Max DD < 7.5% (half the hard limit). Brier(p_win) < base-rate Brier. |
| 5. Review | `review/nightly.py`, `review/promote.py` | `docs/gates/G5_REVIEW.md` | Two weeks of nightly reports read by the operator. No unexplained risk blocks or escalations. |
| 6. Ship | Live `Broker` adapter (not yet written), `live_trading_enabled=True` | `docs/gates/G6_LIVE.approved` (names the schema version) | Start at ≤10% of intended capital, kill-switch drill done, flatten-all tested on the venue. |

## Nightly loop (runs while the operator sleeps)

```
21:15 UTC  (after the 21:00 daily break opens)
  python -m review.nightly --journal data/journal.jsonl --schema schemas/active_paper.json --out data/review
  python -m review.promote --candidate data/review/<next>.json --target paper   # auto, de-risk-only edits
22:00 UTC  market reopens. Live loop reloads schemas/active_paper.json + data/review/calibrator.json
```

Promotion to **paper** is automatic only for edits that *remove* setups or keep them unchanged, and only if tests pass. Anything that adds or widens risk, and any promotion to **live**, needs the operator. This is a deliberate departure from "ship before the next open": an unattended self-modifying strategy that can add risk is the main way systems like this blow up.
