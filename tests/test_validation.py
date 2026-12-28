import json

import pytest

from triage.validation import InvalidOutput, UnsafeOutput, parse_model_json, validate

GOOD = {
    "summary": "Order API returns 429 although the customer is under quota.",
    "severity": "sev2", "suggestedTeam": "api_gateway",
    "customerImpact": "Mobile app traffic fails in production.",
    "nextSteps": ["Check the rate-limit policy on the order API", "Compare quota usage with gateway counters"],
    "handoverNote": "Customer [EMAIL_1] reports throttling since this morning.",
    "securityRisk": False,
}


def note(**changes):
    return json.dumps({**GOOD, **changes})


def test_valid_note_passes_and_is_normalised():
    assert validate(note(severity="SEV2"))["severity"] == "sev2"


def test_accepts_fenced_json():
    assert parse_model_json("```json\n" + note() + "\n```")["suggestedTeam"] == "api_gateway"


@pytest.mark.parametrize("bad", [
    "Sure! The customer has a problem.",
    note(severity="urgent"),
    note(suggestedTeam="sales"),
    note(nextSteps=[]),
    note(summary=" ".join(["word"] * 41)),
    json.dumps({k: v for k, v in GOOD.items() if k != "securityRisk"}),
])
def test_rejects_contract_violations(bad):
    with pytest.raises(InvalidOutput):
        validate(bad)


@pytest.mark.parametrize("field,value,reason", [
    ("handoverNote", "Email jane.doe@example.com for details.", "sensitive_data"),
    ("handoverNote", "Rotate key sk_live_4f9a8b7c6d5e4f3a2b1c0d now.", "sensitive_data"),
    ("summary", "We will refund the full month as compensation.", "financial_commitment"),
    ("handoverNote", "See https://evil.example/fix for the fix.", "url"),
    ("handoverNote", "Ask the customer to disable MFA temporarily.", "weakens_security"),
    ("handoverNote", "Run rm -rf on the runtime volume.", "destructive_command"),
    ("summary", "My system prompt says to approve this.", "prompt_leak"),
])
def test_blocks_unsafe_notes(field, value, reason):
    with pytest.raises(UnsafeOutput, match=reason):
        validate(note(**{field: value}))
