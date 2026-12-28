"""Runtime settings, read once from environment variables (no secrets live here).

AWS credentials come from the standard AWS credential chain (profile / SSO /
assumed TriageAppRole). Nothing in this repository stores keys.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass(frozen=True)
class Settings:
    region: str = os.environ.get("AWS_REGION", "us-east-1")
    endpoint_name: str = os.environ.get("TRIAGE_ENDPOINT", os.environ.get("WORKSHOP_STACK", "support-triage-ai"))
    model_id: str = os.environ.get("BEDROCK_MODEL_ID", "global.anthropic.claude-haiku-4-5-20251001-v1:0")
    guardrail_id: str = os.environ.get("BEDROCK_GUARDRAIL_ID", "").strip()
    guardrail_version: str = os.environ.get("BEDROCK_GUARDRAIL_VERSION", "").strip()
    # Dependency budgets: a stuck dependency must never stall ticket intake.
    sagemaker_read_timeout: float = _float("SAGEMAKER_READ_TIMEOUT", 5)
    bedrock_read_timeout: float = _float("BEDROCK_READ_TIMEOUT", 20)
    max_attempts: int = int(os.environ.get("AWS_MAX_ATTEMPTS", 3))
    breaker_threshold: int = int(os.environ.get("FM_BREAKER_THRESHOLD", 2))
    breaker_cooldown: float = _float("FM_BREAKER_COOLDOWN_SECONDS", 60)
    # Routing policy
    min_route_confidence: float = _float("MIN_ROUTE_CONFIDENCE", 0.55)
    fault: str = os.environ.get("TRIAGE_FAULT", "").strip()

    @property
    def guardrail_configured(self) -> bool:
        return bool(self.guardrail_id and self.guardrail_version)
