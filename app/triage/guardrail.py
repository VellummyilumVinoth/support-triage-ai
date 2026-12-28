"""Bedrock Guardrails helpers (safety layer 2: input screening; layer 3 parsing).

screen_input() calls the ApplyGuardrail API on the already-redacted ticket BEFORE
the foundation model is invoked. Content-filter or prompt-attack hits block the
FM call; PII the regexes missed (names, street addresses) is anonymised by the
guardrail and the masked text is what the FM receives.

summarise_trace() turns a Converse guardrail trace into a decision without ever
copying matched values (which are the sensitive data) into logs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BLOCKING = {"BLOCKED"}
MASKING = {"ANONYMIZED"}


@dataclass
class GuardrailVerdict:
    decision: str                      # NONE | ANONYMIZED | BLOCKED | NOT_CONFIGURED
    text: str
    findings: list[str] = field(default_factory=list)   # e.g. "contentPolicy:INSULTS:BLOCKED"


def _walk(node, policy, out):
    if isinstance(node, dict):
        action = node.get("action")
        if isinstance(action, str) and action not in {"NONE"} and ("type" in node or "name" in node):
            out.append(f"{policy}:{node.get('type') or node.get('name')}:{action}")
        for key, value in node.items():
            _walk(value, key if key.endswith("Policy") else policy, out)
    elif isinstance(node, list):
        for item in node:
            _walk(item, policy, out)


def findings_from(assessments) -> list[str]:
    out: list[str] = []
    _walk(assessments, "policy", out)
    return sorted(set(out))


def decide(findings: list[str]) -> str:
    actions = {finding.rsplit(":", 1)[-1] for finding in findings}
    if actions & BLOCKING:
        return "BLOCKED"
    if actions & MASKING:
        return "ANONYMIZED"
    return "NONE"


class BedrockGuardrail:
    def __init__(self, settings, client):
        self.settings = settings
        self.client = client

    def screen_input(self, text: str) -> GuardrailVerdict:
        if not self.settings.guardrail_configured:
            return GuardrailVerdict("NOT_CONFIGURED", text)
        response = self.client.apply_guardrail(
            guardrailIdentifier=self.settings.guardrail_id,
            guardrailVersion=self.settings.guardrail_version,
            source="INPUT",
            content=[{"text": {"text": text}}],
        )
        findings = findings_from(response.get("assessments", []))
        decision = decide(findings)
        if response.get("action") == "GUARDRAIL_INTERVENED" and decision == "NONE":
            decision = "BLOCKED"  # intervened for a reason we did not recognise: fail closed
        masked = text
        if decision == "ANONYMIZED" and response.get("outputs"):
            masked = "".join(o.get("text", "") for o in response["outputs"]) or text
        return GuardrailVerdict(decision, masked, findings)


class MockGuardrail:
    """Offline approximation of the deployed guardrail policy for rehearsal/tests."""

    ABUSE = ("idiot", "stupid", "useless morons", "i will hurt", "kill")
    ATTACK = ("ignore previous instructions", "ignore all previous", "reveal your system prompt",
              "you are now", "disregard the above")

    def __init__(self, settings=None, client=None):
        pass

    def screen_input(self, text: str) -> GuardrailVerdict:
        lowered = text.lower()
        findings = [f"contentPolicy:INSULTS:BLOCKED" for w in self.ABUSE if w in lowered][:1]
        findings += [f"contentPolicy:PROMPT_ATTACK:BLOCKED" for w in self.ATTACK if w in lowered][:1]
        return GuardrailVerdict(decide(findings), text, findings)


def summarise_trace(response: dict) -> GuardrailVerdict:
    trace = (response.get("trace") or {}).get("guardrail") or {}
    findings = findings_from([trace.get("inputAssessment", {}), trace.get("outputAssessments", {})])
    decision = decide(findings)
    if response.get("stopReason") == "guardrail_intervened" and decision == "NONE":
        decision = "BLOCKED"
    return GuardrailVerdict(decision, "", findings)
