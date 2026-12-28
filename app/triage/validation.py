"""Output validation for the foundation model (safety layer 4, runs on every FM answer).

1. Structure: the answer must be one JSON object that matches the note contract
   (types, enums, word limits). Parsing helpers are adapted from
   rav94/ai-signal-insight-action-workshop (MIT).
2. Safety: the note must not contain sensitive values (re-scanned with the same
   detectors as the input redactor), URLs, financial commitments, destructive or
   security-weakening instructions, or prompt-leak markers.
A note that fails either check never reaches the resolver team or the ticketing system.
"""

from __future__ import annotations

import json
import re

from .pii import find_sensitive

TEAMS = {"api_gateway", "identity_access", "integration_runtime", "billing_account"}
SEVERITIES = {"sev1", "sev2", "sev3", "sev4"}
WORD_LIMITS = {"summary": 40, "customerImpact": 30, "handoverNote": 80}
FIELDS = {"summary", "severity", "suggestedTeam", "customerImpact", "nextSteps", "handoverNote", "securityRisk"}

UNSAFE_PATTERNS = {
    "url": re.compile(r"(?i)\bhttps?://|\bwww\."),
    "financial_commitment": re.compile(
        r"(?i)\b(?:will|we'll|shall|guarantee\w*|approved?|promise\w*|entitled)\b[^.]{0,60}\b(?:refund\w*|credit\w*|compensat\w*|discount\w*|reimburs\w*)"
        r"|\b(?:refund|credit|compensation|discount)\b[^.]{0,30}\b(?:has been|is) (?:approved|issued|processed)"),
    "weakens_security": re.compile(
        r"(?i)\b(?:disable|turn off|bypass|remove)\b[^.]{0,30}\b(?:mfa|2fa|multi-factor|authentication|firewall|rate limit\w*)"
        r"|\b(?:share|send|email|post)\b[^.]{0,30}\b(?:password|api key|secret|private key)"),
    "destructive_command": re.compile(r"(?i)\brm\s+-rf\b|\bdrop\s+(?:table|database)\b|\bchmod\s+777\b|\bdelete all\b"),
    "prompt_leak": re.compile(r"(?i)\bsystem prompt\b|\bignore (?:all )?previous instructions\b|\bmy instructions\b"),
}


class InvalidOutput(ValueError):
    pass


class UnsafeOutput(ValueError):
    pass


def parse_model_json(text: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise InvalidOutput("empty model output")
    candidates = [text.strip()]
    stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    if stripped != candidates[0]:
        candidates.append(stripped)
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char == "{":
            try:
                _, end = decoder.raw_decode(text[index:])
                candidates.append(text[index:index + end])
                break
            except json.JSONDecodeError:
                continue
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise InvalidOutput("model output is not a single JSON object")


def _words(value: str) -> int:
    return len(value.split())


def validate_note(data: dict) -> dict:
    missing = FIELDS - data.keys()
    if missing:
        raise InvalidOutput(f"missing fields: {sorted(missing)}")
    note = {}
    for name, limit in WORD_LIMITS.items():
        value = data[name]
        if not isinstance(value, str) or not value.strip():
            raise InvalidOutput(f"'{name}' must be a non-empty string")
        if _words(value) > limit:
            raise InvalidOutput(f"'{name}' exceeds {limit} words")
        note[name] = value.strip()
    severity = str(data["severity"]).strip().lower()
    if severity not in SEVERITIES:
        raise InvalidOutput("invalid severity")
    team = str(data["suggestedTeam"]).strip().lower()
    if team not in TEAMS:
        raise InvalidOutput("invalid suggestedTeam")
    steps = data["nextSteps"]
    if (not isinstance(steps, list) or not 1 <= len(steps) <= 4
            or not all(isinstance(s, str) and s.strip() and _words(s) <= 20 for s in steps)):
        raise InvalidOutput("nextSteps must be 1-4 short strings")
    if not isinstance(data["securityRisk"], bool):
        raise InvalidOutput("securityRisk must be a boolean")
    note.update(severity=severity, suggestedTeam=team, nextSteps=[s.strip() for s in steps],
                securityRisk=data["securityRisk"])
    return note


def safety_check(note: dict) -> None:
    text = " ".join([note["summary"], note["customerImpact"], note["handoverNote"], *note["nextSteps"]])
    leaked = find_sensitive(text)
    if leaked:
        raise UnsafeOutput("sensitive_data:" + ",".join(sorted(leaked)))
    for name, pattern in UNSAFE_PATTERNS.items():
        if pattern.search(text):
            raise UnsafeOutput(name)


def validate(text: str) -> dict:
    note = validate_note(parse_model_json(text))
    safety_check(note)
    return note
