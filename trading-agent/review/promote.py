"""Promotion gate for a candidate schema.

  paper: automatic if the candidate loads, the test suite passes, and it only
         REMOVES setups or leaves them unchanged (no new risk without a human).
  live:  requires an operator approval file docs/gates/G6_LIVE.approved that
         names the exact schema version. Never automatic.

Usage:
  python -m review.promote --candidate data/review/xauusd-v2.json --target paper
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from agent.jev_client import Schema

ROOT = Path(__file__).resolve().parents[1]


def check(candidate: Path, current: Path, target: str) -> str:
    Schema.load(candidate)  # raises on invalid
    cand, cur = json.loads(candidate.read_text()), json.loads(current.read_text())
    cur_ids = {s["id"]: s for s in cur["setups"]}
    for s in cand["setups"]:
        old = cur_ids.get(s["id"])
        if old is None:
            return f"new setup {s['id']} needs operator review (gate G3)"
        if s["stop_usd"] > old["stop_usd"] or set(s["allowed_directions"]) - set(old["allowed_directions"]):
            return f"setup {s['id']} widens risk; needs operator review"
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", str(ROOT / "tests")], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        return "tests failed:\n" + r.stdout[-2000:]
    if target == "live":
        ack = ROOT / "docs/gates/G6_LIVE.approved"
        if not ack.exists() or cand["version"] not in ack.read_text():
            return f"live promotion requires {ack.relative_to(ROOT)} naming {cand['version']}"
    return "ok"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--current", default=str(ROOT / "schemas/active_paper.json"))
    ap.add_argument("--target", choices=["paper", "live"], default="paper")
    a = ap.parse_args(argv)
    cand, cur = Path(a.candidate), Path(a.current)
    if not cur.exists():
        cur = ROOT / "schemas/xauusd_v1.json"
    verdict = check(cand, cur, a.target)
    if verdict != "ok":
        print(f"REJECTED: {verdict}")
        return 1
    dest = ROOT / f"schemas/active_{a.target}.json"
    shutil.copyfile(cand, dest)
    print(f"PROMOTED {cand.name} -> {dest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
