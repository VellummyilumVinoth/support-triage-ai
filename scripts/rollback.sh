#!/usr/bin/env bash
# Roll back to the previously approved model version (OWN CONTRIBUTION).
#
#   bash scripts/rollback.sh            # dry run: show current release and the rollback target
#   bash scripts/rollback.sh --execute  # reject the current version and redeploy the previous one
#
# Rollback re-uses the normal release path: the same GitHub Actions workflow deploys the
# previous *Approved* package ARN, so the rollback is audited, uses the immutable S3 archive
# and ECR digest recorded in the registry, and is verified the same way as a release.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AWS_REGION:?Set AWS_REGION}"
export AWS_PAGER=""
stack="${WORKSHOP_STACK:-support-triage-ai}"
group="$stack-registry"

probe=$(mktemp)
trap 'rm -f "$probe" "$probe.json"' EXIT
printf '{"message":"rollback probe"}' > "$probe.json"
aws sagemaker-runtime invoke-endpoint --endpoint-name "$stack" --content-type application/json \
  --body "fileb://$probe.json" "$probe" >/dev/null
live_version=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["modelVersion"])' "$probe")
echo "Live modelVersion: $live_version"

approved=$(aws sagemaker list-model-packages --model-package-group-name "$group" \
  --model-approval-status Approved --sort-by CreationTime --sort-order Descending \
  --query 'ModelPackageSummaryList[].ModelPackageArn' --output text)
current="" target=""
for arn in $approved; do
  v=$(aws sagemaker describe-model-package --model-package-name "$arn" \
      --query 'CustomerMetadataProperties.ReleaseVersion' --output text)
  printf '  Approved: %s  (ReleaseVersion=%s)\n' "$arn" "$v"
  if [[ -z "$current" && "$v" == "$live_version" ]]; then current="$arn"
  elif [[ -n "$current" && -z "$target" ]]; then target="$arn"; target_version="$v"
  fi
done
if [[ -z "$current" || -z "$target" ]]; then
  echo "Need the live version and at least one older Approved version in $group." >&2
  exit 2
fi
echo "Rollback target: $target (ReleaseVersion=$target_version)"
[[ "${1:-}" == "--execute" ]] || { echo "Dry run only. Re-run with --execute."; exit 0; }

aws sagemaker update-model-package --model-package-arn "$current" --model-approval-status Rejected \
  --approval-description "Rolled back: replaced by $target_version"
gh workflow run deploy-approved.yml --ref main -f model_package_arn="$target" -f rollback_demo=false
echo "Deployment workflow dispatched. Verify with:"
echo "  gh run watch \$(gh run list --workflow deploy-approved.yml --limit 1 --json databaseId -q '.[0].databaseId')"
echo "  bash scripts/invoke-endpoint.sh   # modelVersion must be $target_version"
