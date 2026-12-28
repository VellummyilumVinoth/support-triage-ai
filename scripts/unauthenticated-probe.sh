#!/usr/bin/env bash
# Shows that the inference endpoint rejects requests that are not signed with IAM credentials.
set -euo pipefail
: "${AWS_REGION:?Set AWS_REGION}"
endpoint="${TRIAGE_ENDPOINT:-${WORKSHOP_STACK:-support-triage-ai}}"
url="https://runtime.sagemaker.$AWS_REGION.amazonaws.com/endpoints/$endpoint/invocations"
echo "POST $url  (no SigV4 signature)"
curl -sS -o /dev/stderr -w '\nHTTP status: %{http_code}\n' -X POST "$url" \
  -H 'Content-Type: application/json' --data '{"message":"I was charged twice"}' || true
