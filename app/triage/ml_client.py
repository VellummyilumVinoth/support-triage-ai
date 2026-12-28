"""Clients for the custom ML model (ticket -> resolver team).

SageMakerClassifier calls the deployed endpoint with SigV4-signed requests
(authenticated by IAM; an unsigned request is rejected with 403). LocalClassifier
loads the packaged artifact for offline rehearsal and tests.
"""

from __future__ import annotations

import json
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from . import faults
from .config import Settings


class ClassifierUnavailable(RuntimeError):
    pass


class SageMakerClassifier:
    def __init__(self, settings: Settings, client=None):
        self.settings = settings
        self.client = client or boto3.client(
            "sagemaker-runtime",
            region_name=settings.region,
            config=Config(connect_timeout=2, read_timeout=settings.sagemaker_read_timeout,
                          retries={"mode": "standard", "max_attempts": settings.max_attempts}),
        )

    def classify(self, subject: str, message: str) -> dict:
        try:
            faults.raise_if(self.settings.fault, "sagemaker_down", "InvokeEndpoint")
            response = self.client.invoke_endpoint(
                EndpointName=self.settings.endpoint_name,
                ContentType="application/json",
                Accept="application/json",
                Body=json.dumps({"subject": subject, "message": message}).encode(),
            )
            return json.loads(response["Body"].read())
        except (ClientError, BotoCoreError, ValueError) as error:
            raise ClassifierUnavailable(type(error).__name__) from error


class LocalClassifier:
    """Offline stand-in that serves the same artifact the endpoint serves."""

    def __init__(self, settings: Settings, model_dir: Path | None = None):
        import os
        import sys
        root = Path(__file__).resolve().parents[2]
        model_dir = model_dir or Path(os.environ.get("TRIAGE_MODEL_DIR", root / "artifacts"))
        sys.path.insert(0, str(root / "src"))
        import joblib
        from serve import classify  # same request/response contract as the container

        self.settings = settings
        self._classify = classify
        self.model = joblib.load(model_dir / "ticket_classifier.joblib")
        self.version = (model_dir / "model-version.txt").read_text().strip()

    def classify(self, subject: str, message: str) -> dict:
        try:
            faults.raise_if(self.settings.fault, "sagemaker_down", "InvokeEndpoint")
        except BotoCoreError as error:
            raise ClassifierUnavailable(type(error).__name__) from error
        return self._classify(self.model, self.version, {"subject": subject, "message": message})
