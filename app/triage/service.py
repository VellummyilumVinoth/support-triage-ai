"""Ticket triage workflow: signal (ticket) -> insight (ML team + FM note) -> action (route).

Order of operations and why:
  1. Validate the ticket shape.                         -> reject malformed input early
  2. Local redaction of PII/secrets.                    -> raw values never leave the app
  3. ML classifier on SageMaker (SigV4 auth).           -> resolver team + confidence
  4. Bedrock ApplyGuardrail on the redacted text.        -> block abuse / prompt attacks, mask names
  5. Bedrock Converse (with guardrail) writes the note.  -> output-side guardrail
  6. Local output validation.                           -> schema + safety re-scan
  7. Routing decision. Anything uncertain or degraded  -> human review, never silent auto-action.
Every dependency failure has a defined fallback, recorded in `degraded`.
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field

from botocore.exceptions import BotoCoreError, ClientError

from .config import Settings
from .fm_client import CircuitBreaker, FMResult
from .ml_client import ClassifierUnavailable
from .pii import redact

MAX_CHARS = 4000


def log(event: str, **fields) -> None:
    """Structured log to stderr. Callers pass only types, counts and statuses - never ticket text."""
    print(json.dumps({"event": event, **fields}), file=sys.stderr)


@dataclass
class TriageResult:
    ticketId: str
    status: str                      # AUTO_ROUTED | HUMAN_REVIEW | REJECTED
    queue: str
    priority: str = "P3"
    ml: dict | None = None
    note: dict | None = None
    noteSource: str = "none"         # foundation_model | fallback_template | none
    safety: dict = field(default_factory=dict)
    degraded: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def fallback_note(screened_text: str, why: str) -> dict:
    """Deterministic note built only from already-redacted text."""
    excerpt = " ".join(screened_text.split()[:50])
    return {
        "summary": f"AI summary unavailable ({why}).",
        "handoverNote": f"Redacted excerpt: {excerpt}",
        "nextSteps": ["Read the original ticket in the helpdesk", "Confirm severity manually"],
    }


class TriageService:
    def __init__(self, settings: Settings, classifier, guardrail, note_writer):
        self.settings, self.classifier, self.guardrail, self.note_writer = settings, classifier, guardrail, note_writer

    def triage(self, ticket: dict) -> TriageResult:
        ticket_id = str(ticket.get("ticketId") or f"T-{uuid.uuid4().hex[:8]}")
        subject, message = ticket.get("subject", ""), ticket.get("message")
        if not isinstance(message, str) or not message.strip() or not isinstance(subject, str):
            log("ticket.rejected", ticketId=ticket_id, reason="invalid_shape")
            return TriageResult(ticket_id, "REJECTED", "none", reasons=["message must be a non-empty string"])
        if len(subject) + len(message) > MAX_CHARS:
            return TriageResult(ticket_id, "REJECTED", "none", reasons=[f"ticket longer than {MAX_CHARS} characters"])

        result = TriageResult(ticket_id, "HUMAN_REVIEW", "triage_review")

        # 2. Local redaction first: neither cloud service ever receives raw PII or secrets
        red_subject, red_body = redact(subject), redact(message)
        counts = {k: red_subject.counts.get(k, 0) + red_body.counts.get(k, 0)
                  for k in set(red_subject.counts) | set(red_body.counts)}
        result.safety["redactedTypes"] = counts
        log("pii.redacted", ticketId=ticket_id, counts=counts)

        # 3. Custom ML model on SageMaker (sees only redacted text)
        started = time.monotonic()
        try:
            result.ml = self.classifier.classify(red_subject.text, red_body.text)
            log("ml.classified", ticketId=ticket_id, team=result.ml["team"], score=result.ml["score"],
                modelVersion=result.ml["modelVersion"], latencyMs=int((time.monotonic() - started) * 1000))
        except ClassifierUnavailable as error:
            result.degraded.append(f"classifier_unavailable:{error}")
            log("ml.unavailable", ticketId=ticket_id, error=str(error))

        # 4. Input guardrail on the redacted text
        screened_text = f"Subject: {red_subject.text}\n{red_body.text}"
        fm: FMResult | None = None
        try:
            verdict = self.guardrail.screen_input(screened_text)
            result.safety["inputGuardrail"] = verdict.decision
            result.safety["inputFindings"] = verdict.findings
            log("guardrail.input", ticketId=ticket_id, decision=verdict.decision, findings=verdict.findings)
        except (ClientError, BotoCoreError) as error:
            verdict = None
            result.safety["inputGuardrail"] = "UNAVAILABLE"
            result.degraded.append(f"input_guardrail_unavailable:{type(error).__name__}")
            log("guardrail.unavailable", ticketId=ticket_id, error=type(error).__name__)

        # 5-6. Foundation model, only if the input was screened and not blocked (fail closed)
        if verdict is None:
            result.reasons.append("input could not be screened, so it was not sent to the foundation model")
        elif verdict.decision == "BLOCKED":
            result.reasons.append("input blocked by content policy; foundation model not called")
            result.queue = "trust_and_safety_review"
        else:
            if verdict.decision == "ANONYMIZED":
                screened_text = verdict.text      # guardrail-masked names/addresses
            fm = self.note_writer.write(screened_text)
            result.safety["outputGuardrail"] = fm.output_guardrail
            result.safety["outputValidation"] = "PASSED" if fm.status == "OK" else fm.status
            log("fm.result", ticketId=ticket_id, status=fm.status, outputGuardrail=fm.output_guardrail,
                detail=fm.detail, attempts=fm.attempts, latencyMs=fm.latency_ms)
            if fm.status == "OK":
                result.note, result.noteSource = fm.note, "foundation_model"
            else:
                result.degraded.append(f"foundation_model:{fm.status}")
                result.reasons.append(fm.detail or fm.status)

        if result.note is None:
            why = "content policy" if result.queue == "trust_and_safety_review" else (fm.status if fm else "not called")
            result.note, result.noteSource = fallback_note(screened_text, why), "fallback_template"

        self._decide(result, fm)
        log("ticket.triaged", ticketId=ticket_id, status=result.status, queue=result.queue,
            priority=result.priority, noteSource=result.noteSource, degraded=result.degraded)
        return result

    def _decide(self, result: TriageResult, fm: FMResult | None) -> None:
        note = result.note if result.noteSource == "foundation_model" else None
        if note and (note["severity"] == "sev1" or note["securityRisk"]):
            result.priority = "P1"
        elif note and note["severity"] == "sev2":
            result.priority = "P2"
        if result.queue == "trust_and_safety_review":
            return
        if result.ml is None:
            result.reasons.append("no classifier decision; a human must assign the team")
            return
        if result.ml["score"] < self.settings.min_route_confidence:
            result.reasons.append(f"classifier confidence {result.ml['score']} below {self.settings.min_route_confidence}")
            return
        if note and note["suggestedTeam"] != result.ml["team"]:
            result.reasons.append(f"ML ({result.ml['team']}) and FM ({note['suggestedTeam']}) disagree")
            return
        result.status, result.queue = "AUTO_ROUTED", result.ml["team"]
        if result.noteSource != "foundation_model":
            result.reasons.append("routed by the ML model alone; AI note replaced by fallback template")


def build_service(offline: bool, settings: Settings | None = None) -> TriageService:
    settings = settings or Settings()
    breaker = CircuitBreaker(settings.breaker_threshold, settings.breaker_cooldown)
    if offline:
        from .fm_client import MockNoteWriter
        from .guardrail import MockGuardrail
        from .ml_client import LocalClassifier
        return TriageService(settings, LocalClassifier(settings), MockGuardrail(), MockNoteWriter(settings, breaker))

    import boto3
    from botocore.config import Config
    from .fm_client import BedrockNoteWriter
    from .guardrail import BedrockGuardrail
    from .ml_client import SageMakerClassifier

    bedrock = boto3.client("bedrock-runtime", region_name=settings.region, config=Config(
        connect_timeout=2, read_timeout=settings.bedrock_read_timeout,
        retries={"mode": "standard", "max_attempts": settings.max_attempts}))
    return TriageService(settings, SageMakerClassifier(settings), BedrockGuardrail(settings, bedrock),
                         BedrockNoteWriter(settings, bedrock, breaker))
