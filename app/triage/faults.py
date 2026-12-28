"""Fault injection for the failure-handling demo and tests (OWN CONTRIBUTION).

Set TRIAGE_FAULT to one of the names below. The fault is raised at the exact
point where the real dependency would fail, using the same botocore exception
types, so the production error-handling path is what gets exercised.
"""

from __future__ import annotations

from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError

FAULTS = {
    "bedrock_timeout",      # Bedrock does not answer within the read timeout
    "bedrock_throttle",     # Bedrock returns ThrottlingException (quota exhausted)
    "bedrock_down",         # network / regional outage
    "sagemaker_down",       # SageMaker endpoint unreachable
    "fm_invalid_json",      # model returns prose instead of the JSON contract
    "fm_unsafe_output",     # model output leaks PII and makes a refund promise
}


def raise_if(active: str, name: str, operation: str) -> None:
    if active != name:
        return
    if name.endswith("timeout"):
        raise ReadTimeoutError(endpoint_url=f"https://injected-fault/{operation}")
    if name.endswith("throttle"):
        raise ClientError({"Error": {"Code": "ThrottlingException", "Message": "Injected fault: rate exceeded"}}, operation)
    raise EndpointConnectionError(endpoint_url=f"https://injected-fault/{operation}")
