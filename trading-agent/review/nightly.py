"""Overnight review: read every fill and every miss, score calibration, propose
the next schema. Runs after the NY close (e.g. 21:15 UTC) before the Asia open.

Outputs (in --out):
  report_<date>.md          human-readable review
  calibrator.json           refit P(win | direction_p) table (live loop reads it)
  <next_version>.json       CANDIDATE schema (status=candidate). Never live until promoted.

Usage:
  python -m review.nightly --journal data/journal.jsonl --schema schemas/xauusd_v1.json --out data/review
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from agent.calibration import Calibrator
from agent.journal import Journal

MIN_TRADES_TO_JUDGE = 30


def brier(pairs: List[Tuple[float, bool]]) -> Optional[float]:
    if not pairs:
        return None
    return sum((p - float(y)) ** 2 for p, y in pairs) / len(pairs)


def counterfactual(decisions: List[Dict], start: int, direction: str,
                   stop: float, target: float) -> Optional[bool]:
    """Did a skipped signal hit target before stop, using only later mids in the journal?"""
    entry = decisions[start]["mid"]
    sgn = 1 if direction == "long" else -1
    for d in decisions[start + 1:]:
        move = (d["mid"] - entry) * sgn
        if move <= -stop:
            return False
        if move >= target:
            return True
    return None    # unresolved


def analyse(journal_path: Path, schema: Dict) -> Dict:
    recs = list(Journal(journal_path).read())
    setups = {s["id"]: s for s in schema["setups"]}
    closed = [r for r in recs if r["kind"] == "trade_closed"]
    decisions = [r for r in recs if r["kind"] == "decision"]

    per = defaultdict(lambda: {"n": 0, "wins": 0, "pnl": 0.0})
    for t in closed:
        p = per[t["setup_id"]]
        p["n"] += 1
        p["wins"] += int(t["won"])
        p["pnl"] += t["pnl"]

    dir_pairs = [(t["direction_p"], t["won"]) for t in closed]
    win_pairs = [(t["p_win"], t["won"]) for t in closed]

    # Misses: verdicts that failed ONLY on confidence or quality; resolve counterfactually.
    misses = defaultdict(lambda: {"n": 0, "would_win": 0, "would_lose": 0})
    for i, d in enumerate(decisions):
        for v in d.get("verdicts") or []:
            if not v or v["direction"] == "neutral":
                continue
            near = (0.70 <= v["direction_p"] <= 0.80) or v["setup_quality"] == 1
            if not near or v["toxic_flow"] or v["risk_state"] != "safe":
                continue
            s = setups.get(v["setup_id"])
            if not s or v["direction"] not in s["allowed_directions"]:
                continue
            out = counterfactual(decisions, i, v["direction"], s["stop_usd"], s["target_usd"])
            m = misses[v["setup_id"]]
            m["n"] += 1
            if out is True:
                m["would_win"] += 1
            elif out is False:
                m["would_lose"] += 1

    escalations = [r for r in recs if r["kind"] == "escalation"]
    blocks = defaultdict(int)
    for r in recs:
        if r["kind"] == "risk" and not r["decision"]["approved"]:
            blocks[r["decision"]["reason"].split(" ")[0]] += 1

    return {
        "n_decisions": len(decisions), "n_trades": len(closed),
        "brier_direction_p": brier(dir_pairs), "brier_p_win": brier(win_pairs),
        "base_rate": (sum(y for _, y in win_pairs) / len(win_pairs)) if win_pairs else None,
        "per_setup": dict(per), "misses": dict(misses),
        "n_escalations": len(escalations), "risk_blocks": dict(blocks),
        "dir_pairs": dir_pairs,
    }


def propose_schema(schema: Dict, stats: Dict) -> Tuple[Dict, List[str]]:
    """Deterministic, conservative edits only. Text rewrites are proposed
    separately (optionally by Opus) and still land in the candidate file."""
    new = json.loads(json.dumps(schema))
    changes: List[str] = []
    keep = []
    for s in new["setups"]:
        p = stats["per_setup"].get(s["id"])
        if p and p["n"] >= MIN_TRADES_TO_JUDGE and p["pnl"] < 0:
            changes.append(f"DISABLE {s['id']}: n={p['n']} pnl={p['pnl']:.2f} < 0")
            continue
        keep.append(s)
    new["setups"] = keep
    major, _, minor = schema["version"].rpartition("v")
    try:
        new["version"] = f"{major}v{int(minor) + 1}"
    except ValueError:
        new["version"] = schema["version"] + "-next"
    new["status"] = "candidate"
    new["created"] = dt.date.today().isoformat()
    new["parent"] = schema["version"]
    if not changes:
        changes.append("no deterministic changes (insufficient evidence or all setups non-negative)")
    return new, changes


def render(stats: Dict, changes: List[str], schema_version: str) -> str:
    def f(x):
        return "n/a" if x is None else f"{x:.4f}"
    lines = [
        f"# Nightly review: {dt.date.today().isoformat()} (schema {schema_version})", "",
        f"- Decisions: {stats['n_decisions']}  Trades closed: {stats['n_trades']}  Escalations: {stats['n_escalations']}",
        f"- Brier (Jev direction_p vs outcome): {f(stats['brier_direction_p'])}",
        f"- Brier (calibrated p_win vs outcome): {f(stats['brier_p_win'])}",
        f"- Base win rate: {f(stats['base_rate'])}  (Brier of always predicting the base rate = p(1-p))", "",
        "## Per setup", "| setup | n | wins | pnl |", "|---|---|---|---|",
    ]
    for k, v in sorted(stats["per_setup"].items()):
        lines.append(f"| {k} | {v['n']} | {v['wins']} | {v['pnl']:.2f} |")
    lines += ["", "## Misses (near-gate signals, counterfactual)", "| setup | n | would win | would lose |", "|---|---|---|---|"]
    for k, v in sorted(stats["misses"].items()):
        lines.append(f"| {k} | {v['n']} | {v['would_win']} | {v['would_lose']} |")
    lines += ["", "## Risk-layer blocks"] + [f"- {k}: {v}" for k, v in sorted(stats["risk_blocks"].items())]
    lines += ["", "## Proposed schema changes (candidate only)"] + [f"- {c}" for c in changes]
    lines += ["", "Counterfactuals use journal mids only: no spread, slippage or queue position. Treat as optimistic."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--journal", required=True)
    ap.add_argument("--schema", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    schema = json.loads(Path(a.schema).read_text())
    stats = analyse(Path(a.journal), schema)

    cal = Calibrator()
    cal.fit(stats.pop("dir_pairs"))
    cal.save(out / "calibrator.json")

    cand, changes = propose_schema(schema, stats)
    (out / f"{cand['version']}.json").write_text(json.dumps(cand, indent=2))
    (out / f"report_{dt.date.today().isoformat()}.md").write_text(render(stats, changes, schema["version"]))
    print(json.dumps({"candidate": cand["version"], "changes": changes}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
