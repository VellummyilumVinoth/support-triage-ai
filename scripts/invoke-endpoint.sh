#!/usr/bin/env bash
# Authenticated inference against the deployed endpoint (SigV4 via the AWS CLI).
# Usage: bash scripts/invoke-endpoint.sh [events/ticket-normal.json]
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AWS_REGION:?Set AWS_REGION}"
export AWS_PAGER=""
endpoint="${TRIAGE_ENDPOINT:-${WORKSHOP_STACK:-support-triage-ai}}"
body="${1:-events/ticket-normal.json}"
out=$(mktemp)
trap 'rm -f "$out"' EXIT

echo "Caller identity (who is signing the request):"
aws sts get-caller-identity --query '{Account:Account,Arn:Arn}' --output table
echo "Endpoint status and live config:"
aws sagemaker describe-endpoint --endpoint-name "$endpoint" \
  --query '{Endpoint:EndpointName,Status:EndpointStatus,Config:EndpointConfigName}' --output table
python3 - "$body" > "$out.req" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
print(json.dumps({"subject": t.get("subject", ""), "message": t["message"]}))
PY
aws sagemaker-runtime invoke-endpoint --endpoint-name "$endpoint" \
  --content-type application/json --accept application/json \
  --body "fileb://$out.req" "$out" >/dev/null
echo "Prediction:"
python3 -m json.tool "$out"
rm -f "$out.req"
