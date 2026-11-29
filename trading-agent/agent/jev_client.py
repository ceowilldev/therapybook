"""Jev (TypeSafe System One) client: the REFLEX layer.

Jev only judges. It returns typed values and probabilities. It never sees
limits, sizes, equity or orders, and nothing it returns can widen risk.

IMPORTANT: the wire format below is an adapter written from third-party
descriptions of the System One API (see docs/RESEARCH... sources). It must be
checked against docs.typesafe.ai at gate G2 before any live use. Every parse
failure, timeout or unknown value fails closed (returns None -> HOLD).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Protocol

DEFAULT_ENDPOINT = os.environ.get("JEV_ENDPOINT", "https://api.typesafe.ai/v1/systemone")
DEFAULT_MODEL = os.environ.get("JEV_MODEL", "jev-latest")


@dataclass(frozen=True)
class Setup:
    id: str
    allowed_directions: tuple
    stop_usd: float
    target_usd: float
    context: str


@dataclass(frozen=True)
class Schema:
    version: str
    decisions: tuple
    setups: tuple

    @staticmethod
    def load(path: str | Path) -> "Schema":
        raw = json.loads(Path(path).read_text())
        names = {d["name"] for d in raw["decisions"]}
        required = {"regime", "direction", "toxic_flow", "setup_quality", "risk_state"}
        missing = required - names
        if missing:
            raise ValueError(f"schema {raw['version']} missing decisions {missing}")
        setups = []
        for s in raw["setups"]:
            if s["stop_usd"] <= 0 or s["target_usd"] <= 0:
                raise ValueError(f"setup {s['id']} needs positive stop/target")
            setups.append(Setup(s["id"], tuple(s["allowed_directions"]),
                                float(s["stop_usd"]), float(s["target_usd"]), s["context"]))
        return Schema(raw["version"], tuple(raw["decisions"]), tuple(setups))


@dataclass(frozen=True)
class Verdict:
    setup_id: str
    regime: str
    regime_p: float
    direction: str
    direction_p: float
    toxic_flow: bool
    toxic_p: float
    setup_quality: int
    risk_state: str
    latency_ms: float


class DecisionModel(Protocol):
    def score(self, snapshot_text: str, schema: Schema) -> List[Optional[Verdict]]: ...


_CHOICES = {
    "regime": {"trending", "mean_reverting", "high_vol", "crisis"},
    "direction": {"long", "short", "neutral"},
    "risk_state": {"safe", "near_limit", "reduce"},
}


def parse_verdict(setup_id: str, payload: Dict, latency_ms: float) -> Optional[Verdict]:
    """Strict parse. Anything off-schema -> None (fail closed)."""
    try:
        d = payload["decisions"]
        def val(k):
            return d[k]["value"], float(d[k].get("probability", 0.0))
        regime, rp = val("regime")
        direction, dp = val("direction")
        toxic, tp = val("toxic_flow")
        quality, _ = val("setup_quality")
        risk_state, _ = val("risk_state")
        if regime not in _CHOICES["regime"] or direction not in _CHOICES["direction"] \
                or risk_state not in _CHOICES["risk_state"]:
            return None
        if not isinstance(toxic, bool):
            return None
        q = int(quality)
        if not (0 <= q <= 3) or not (0 <= dp <= 1) or not (0 <= rp <= 1):
            return None
        return Verdict(setup_id, regime, rp, direction, dp, toxic, tp, q, risk_state, latency_ms)
    except (KeyError, TypeError, ValueError):
        return None


class JevClient:
    """One request per setup, issued together; ordering of results matches schema.setups."""

    def __init__(self, api_key: Optional[str] = None, endpoint: str = DEFAULT_ENDPOINT,
                 model: str = DEFAULT_MODEL, timeout_ms: int = 250):
        self.api_key = api_key or os.environ.get("JEV_API_KEY")
        if not self.api_key:
            raise RuntimeError("JEV_API_KEY not set")
        self.endpoint, self.model, self.timeout_s = endpoint, model, timeout_ms / 1000

    def _request_body(self, snapshot_text: str, schema: Schema) -> Dict:
        return {
            "model": self.model,
            "requests": [
                {"id": s.id, "input": snapshot_text, "context": s.context,
                 "decisions": list(schema.decisions)}
                for s in schema.setups
            ],
        }

    def score(self, snapshot_text: str, schema: Schema) -> List[Optional[Verdict]]:
        body = json.dumps(self._request_body(snapshot_text, schema)).encode()
        req = urllib.request.Request(self.endpoint, data=body, method="POST", headers={
            "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                payload = json.loads(r.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            return [None] * len(schema.setups)
        lat = (time.perf_counter() - t0) * 1000
        by_id = {res.get("id"): res for res in payload.get("results", []) if isinstance(res, dict)}
        return [parse_verdict(s.id, by_id[s.id], lat) if s.id in by_id else None
                for s in schema.setups]


class ScriptedJev:
    """Deterministic stand-in for tests and offline replay."""

    def __init__(self, verdicts_by_setup: Dict[str, Dict]):
        self.v = verdicts_by_setup

    def score(self, snapshot_text: str, schema: Schema) -> List[Optional[Verdict]]:
        return [parse_verdict(s.id, self.v[s.id], 1.0) if s.id in self.v else None
                for s in schema.setups]
