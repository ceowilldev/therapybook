"""Escalation to the BRAIN (Claude Opus 5.5) for a deep re-read.

Triggered by code (policy.py) when Jev confidence on an open position drops
below 0.60 or Jev reports a crisis regime. Opus can ONLY de-risk: its answer is
constrained to hold | reduce | flatten. It cannot open, add, or touch limits.
Any failure (network, refusal, bad output) maps to "reduce".
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

ALLOWED = ("hold", "reduce", "flatten")

SYSTEM = (
    "You are the risk reviewer for an automated XAUUSD (spot gold) strategy. "
    "The fast model flagged low confidence or a crisis regime while a position "
    "is open. You may only keep the position, cut it by half, or close it. You "
    "cannot open or add risk. Prefer survival over profit. Base your answer only "
    "on the snapshot and context given; if they are insufficient, choose reduce."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": list(ALLOWED)},
        "reason": {"type": "string"},
    },
    "required": ["action", "reason"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class EscalationResult:
    action: str
    reason: str
    ok: bool


class OpusEscalator:
    def __init__(self, model: str = "claude-opus-5-5", client=None):
        if client is None:
            import anthropic  # lazy: tests and replay don't need the SDK
            client = anthropic.Anthropic(timeout=60.0, max_retries=1)
        self.client, self.model = client, model

    def review(self, snapshot_text: str, position_oz: float, trigger: str,
               setup_context: str) -> EscalationResult:
        prompt = (
            f"Trigger: {trigger}\nPosition (oz, signed): {position_oz}\n"
            f"Snapshot: {snapshot_text}\nPlaybook context: {setup_context}"
        )
        try:
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=2000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=SYSTEM,
                output_config={"effort": "high",
                               "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": prompt}],
            )
        except Exception as e:  # any transport/API error -> de-risk
            return EscalationResult("reduce", f"escalation error: {type(e).__name__}", False)
        return parse_escalation(resp)


def parse_escalation(resp) -> EscalationResult:
    if getattr(resp, "stop_reason", None) == "refusal":
        return EscalationResult("reduce", "model refused", False)
    text: Optional[str] = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), None)
    try:
        data = json.loads(text or "")
        action = data["action"]
        if action not in ALLOWED:
            raise ValueError(action)
        return EscalationResult(action, str(data.get("reason", ""))[:500], True)
    except (ValueError, KeyError, TypeError):
        return EscalationResult("reduce", "unparseable escalation output", False)
