#!/usr/bin/env bash
# Deploy the Bedrock guardrail and the least-privilege app role (OWN CONTRIBUTION).
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AWS_REGION:?Set AWS_REGION}"
export AWS_PAGER=""
stack="${WORKSHOP_STACK:-support-triage-ai}"
revision="${1:-1}"

aws cloudformation deploy --template-file infra/bedrock-guardrail.yaml --stack-name "$stack-guardrail" \
  --no-fail-on-empty-changeset --parameter-overrides "PolicyRevision=$revision"
out() { aws cloudformation describe-stacks --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue | [0]" --output text; }
gid=$(out "$stack-guardrail" GuardrailId)
gver=$(out "$stack-guardrail" GuardrailVersion)

aws cloudformation deploy --template-file infra/app-iam.yaml --stack-name "$stack-app-iam" \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
  --parameter-overrides "EndpointName=$stack" "GuardrailId=$gid"
role=$(out "$stack-app-iam" TriageAppRoleArn)

cat <<MSG
Guardrail and app role are ready. Add these to your shell (or .env, which is git-ignored):
  export BEDROCK_GUARDRAIL_ID=$gid
  export BEDROCK_GUARDRAIL_VERSION=$gver
  export TRIAGE_APP_ROLE_ARN=$role
To run the app as the least-privilege role, add to ~/.aws/config:
  [profile triage-app]
  role_arn = $role
  source_profile = ${AWS_PROFILE:-default}
  region = $AWS_REGION
MSG
