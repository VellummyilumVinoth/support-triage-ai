#!/usr/bin/env bash
# Separate CD step: deploy ONE approved model package to the real-time endpoint.
# The approval gate here refuses any package that is not Approved and Completed,
# so an unapproved model can never reach the endpoint through this workflow.
set -euo pipefail
cd "$(dirname "$0")/.."

pkg="${1:?Usage: bash scripts/deploy-approved.sh MODEL_PACKAGE_ARN}"
: "${AWS_REGION:?Set AWS_REGION}"
: "${MODEL_EXECUTION_ROLE_ARN:?Set MODEL_EXECUTION_ROLE_ARN}"
stack="${WORKSHOP_STACK:-support-triage-ai}"
export AWS_PAGER=""

# --- Approval gate -----------------------------------------------------------
read -r approval status <<< "$(aws sagemaker describe-model-package \
  --model-package-name "$pkg" --region "$AWS_REGION" \
  --query '[ModelApprovalStatus,ModelPackageStatus]' --output text)"
if [[ "$approval" != Approved || "$status" != Completed ]]; then
  echo "Deployment blocked: the package must be Approved and Completed (found $approval / $status)." >&2
  exit 3
fi
echo "Approved package accepted: $pkg"

# --- Deploy the approved package --------------------------------------------
ts=$(date +%Y%m%d%H%M%S)
model="${stack}-model-${ts}"
config="${stack}-config-${ts}"
aws sagemaker create-model --model-name "$model" \
  --execution-role-arn "$MODEL_EXECUTION_ROLE_ARN" \
  --containers "[{\"ModelPackageName\":\"$pkg\"}]" --region "$AWS_REGION" >/dev/null
aws sagemaker create-endpoint-config --endpoint-config-name "$config" \
  --production-variants "[{\"VariantName\":\"AllTraffic\",\"ModelName\":\"$model\",\"InstanceType\":\"ml.t2.medium\",\"InitialInstanceCount\":1}]" \
  --region "$AWS_REGION" >/dev/null

if aws sagemaker describe-endpoint --endpoint-name "$stack" --region "$AWS_REGION" >/dev/null 2>&1; then
  echo "Updating endpoint $stack with the approved package..."
  aws sagemaker update-endpoint --endpoint-name "$stack" --endpoint-config-name "$config" --region "$AWS_REGION" >/dev/null
else
  echo "Creating endpoint $stack from the approved package..."
  aws sagemaker create-endpoint --endpoint-name "$stack" --endpoint-config-name "$config" --region "$AWS_REGION" >/dev/null
fi
aws sagemaker wait endpoint-in-service --endpoint-name "$stack" --region "$AWS_REGION"
echo "Endpoint $stack is InService with the approved package."

# --- Deployed-model verification (authenticated smoke test) ------------------
out=$(mktemp)
trap 'rm -f -- "$out"' EXIT
aws sagemaker-runtime invoke-endpoint --endpoint-name "$stack" --region "$AWS_REGION" \
  --content-type application/json --body fileb://events/ticket-normal.json "$out" >/dev/null
echo "Deployed model verification (authenticated inference):"
cat "$out"; echo
