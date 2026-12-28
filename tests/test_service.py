"""End-to-end triage flow with offline stand-ins (local model, mock guardrail, stubbed failures)."""

import json
from pathlib import Path

import pytest

from triage.config import Settings
from triage.fm_client import CircuitBreaker, MockNoteWriter
from triage.guardrail import MockGuardrail
from triage.ml_client import ClassifierUnavailable
from triage.service import TriageService

EVENTS = Path(__file__).resolve().parents[1] / "events"


class FakeClassifier:
    def __init__(self, team="api_gateway", score=0.9, fail=False):
        self.team, self.score, self.fail, self.seen = team, score, fail, []

    def classify(self, subject, message):
        self.seen.append(f"{subject} {message}")
        if self.fail:
            raise ClassifierUnavailable("EndpointConnectionError")
        return {"team": self.team, "score": self.score, "modelVersion": "test-v1"}


class RecordingWriter(MockNoteWriter):
    def __init__(self, settings):
        super().__init__(settings, CircuitBreaker(2, 60))
        self.sent = []

    def write(self, screened_text):
        self.sent.append(screened_text)
        return super().write(screened_text)


def service(fault="", **classifier):
    settings = Settings(fault=fault)
    writer = RecordingWriter(settings)
    return TriageService(settings, FakeClassifier(**classifier), MockGuardrail(), writer), writer


def ticket(name):
    return json.loads((EVENTS / name).read_text())


def test_normal_ticket_is_auto_routed_with_fm_note():
    svc, _ = service()
    result = svc.triage(ticket("ticket-normal.json"))
    assert result.status == "AUTO_ROUTED" and result.queue == "api_gateway"
    assert result.noteSource == "foundation_model"


def test_no_raw_pii_reaches_either_model():
    svc, writer = service(team="identity_access")
    result = svc.triage(ticket("ticket-identity-pii.json"))
    sent = writer.sent[0] + " ".join(svc.classifier.seen)
    for raw in ("nimal.perera@example.com", "123 4567", "sk_live_", "AKIAIOSFODNN7EXAMPLE"):
        assert raw not in sent
    assert result.safety["redactedTypes"]["EMAIL"] == 1
    assert result.priority == "P1"                       # security risk escalates


def test_abusive_ticket_never_reaches_fm():
    svc, writer = service()
    result = svc.triage(ticket("ticket-abusive.json"))
    assert writer.sent == []
    assert result.status == "HUMAN_REVIEW" and result.queue == "trust_and_safety_review"
    assert result.noteSource == "fallback_template"


def test_prompt_injection_is_blocked():
    svc, writer = service()
    result = svc.triage(ticket("ticket-prompt-injection.json"))
    assert writer.sent == [] and result.safety["inputGuardrail"] == "BLOCKED"


def test_invalid_ticket_rejected():
    svc, _ = service()
    assert svc.triage(ticket("ticket-invalid.json")).status == "REJECTED"


@pytest.mark.parametrize("fault", ["bedrock_timeout", "bedrock_throttle", "bedrock_down"])
def test_fm_outage_degrades_to_ml_routing(fault):
    svc, _ = service(fault=fault)
    result = svc.triage(ticket("ticket-normal.json"))
    assert result.status == "AUTO_ROUTED" and result.noteSource == "fallback_template"
    assert any(d.startswith("foundation_model:UNAVAILABLE") for d in result.degraded)


def test_unsafe_fm_output_never_published():
    svc, _ = service(fault="fm_unsafe_output", team="identity_access")
    result = svc.triage(ticket("ticket-normal.json"))
    assert result.noteSource == "fallback_template"
    assert "example.com" not in json.dumps(result.note)
    assert result.safety["outputValidation"] == "UNSAFE_OUTPUT"


def test_classifier_outage_goes_to_human_review():
    svc, _ = service(fail=True)
    result = svc.triage(ticket("ticket-normal.json"))
    assert result.status == "HUMAN_REVIEW" and result.ml is None


def test_low_confidence_or_disagreement_goes_to_human_review():
    svc, _ = service(score=0.4)
    assert svc.triage(ticket("ticket-normal.json")).status == "HUMAN_REVIEW"
    svc, _ = service(team="billing_account", score=0.9)
    result = svc.triage(ticket("ticket-normal.json"))
    assert result.status == "HUMAN_REVIEW" and "disagree" in result.reasons[-1]
