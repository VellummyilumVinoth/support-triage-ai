# AWS runbook: set up, run, capture evidence, clean up

Follow the steps in order. Each **📸 Evidence** line is something to screenshot or save into `docs/evidence/`
(see the [evidence index](evidence/README.md)). Budget: about 2–3 hours, a few US dollars.

## 0. Prerequisites (one time)

| Need | How |
|---|---|
| AWS account you control | Use a personal/sandbox account, **not** an employer account. Create an **AWS Budget** alert at USD 10 first (Billing → Budgets). |
| Region | `us-east-1` (SageMaker, Bedrock and Claude all available). Use the same region everywhere. |
| AWS CLI v2 | `brew install awscli`, then `aws configure sso` (or an IAM user profile with admin rights for setup). Check: `aws sts get-caller-identity` |
| Docker with buildx | Rancher Desktop (container engine **dockerd/moby**) or Docker Desktop must be running: `docker info` |
| GitHub CLI | `gh auth login` |
| Python 3.12+ | `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt` |
| Bedrock model access | Bedrock console → **Model catalog** → Anthropic **Claude Haiku 4.5** → submit the one-time Anthropic use-case form if asked. Test with the snippet below. |
| Quotas | Service Quotas → SageMaker: `ml.t3.large for training job usage`, `ml.t3.medium for processing job usage`, `ml.t2.medium for endpoint usage` ≥ 1 (2 for the optional blue/green drill). |

```bash
aws bedrock-runtime converse --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0 \
  --messages '[{"role":"user","content":[{"text":"Say OK"}]}]' --query 'output.message.content[0].text'
```

If a newer Haiku inference profile appears in your Model catalog, you can set `BEDROCK_MODEL_ID` to it; the
code does not change.

## 1. Put the repository on GitHub and configure the shell

```bash
cd support-triage-ai
git init -b main && git add . && git commit -m "Support-ticket triage prototype"
gh repo create support-triage-ai --private --source . --push
cp .env.example .env      # edit: AWS_PROFILE, AWS_REGION, WORKSHOP_ACCOUNT_ID
source .env
```

📸 **Evidence:** GitHub **Actions → CI** run is green (unit tests, gate failure test, container contract).

## 2. Run the cloud ML pipeline (release v1)

```bash
bash scripts/deploy.sh release-v1
```

This deploys the assets/Studio/registry/pipeline stacks, pushes the training and serving images to ECR (pinned by
digest), uploads `tickets.csv` to S3 and starts the pipeline. It prints the pipeline execution ARN.

Open **SageMaker AI → Domains → support-triage-ai-studio → Open Studio → workshop-instructor → Pipelines →
support-triage-ai-pipeline → Executions**.

📸 **Evidence:** execution graph with `TrainModel → EvaluateModel → CheckReleaseCriteria → RegisterCandidate`
all green; the `EvaluateModel` output `evaluation.json` (macro-F1, identity recall, min class recall).

### 2b. Show the gate rejecting a candidate in the cloud (cheap, recommended)

Same pipeline, but the threshold parameter is raised so the real model cannot pass:

```bash
aws sagemaker start-pipeline-execution --pipeline-name support-triage-ai-pipeline \
  --pipeline-parameters Name=MinimumMacroF1,Value=0.99 \
  --pipeline-execution-description "Gate failure demo" --query PipelineExecutionArn --output text
```

📸 **Evidence:** graph ending in **RejectBelowThreshold (Failed)** and *no* new version in the Model Registry.
Also save the output of `bash scripts/local-gate-test.sh` (the local failure test the brief asks for).

## 3. One-time GitHub deployment access (OIDC, no stored keys)

```bash
github_subject=$(gh api repos/{owner}/support-triage-ai \
  --jq '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id):ref:refs/heads/main"')
# For repositories using the older subject format: github_subject="repo:OWNER/support-triage-ai:ref:refs/heads/main"
bash scripts/setup-github-iam.sh "$github_subject"
```

Copy the printed outputs into **GitHub → Settings → Secrets and variables → Actions → Variables**:
`AWS_DEPLOY_ROLE_ARN`, `AWS_MODEL_EXECUTION_ROLE_ARN`, `AWS_REGION`, `WORKSHOP_ACCOUNT_ID`, `WORKSHOP_STACK=support-triage-ai`.

📸 **Evidence:** the variables page (values are not secret, but crop the account ID if you prefer).

## 4. Approval gate: blocked before approval, deployed after

Get the package ARN registered by the run in step 2:

```bash
execution_arn='<ARN printed by deploy.sh>'
package_arn=$(aws sagemaker list-pipeline-execution-steps --pipeline-execution-arn "$execution_arn" \
  --query "PipelineExecutionSteps[?StepName=='RegisterCandidate'].Metadata.RegisterModel.Arn | [0]" --output text)
echo "$package_arn"
```

1. **Before approving**, run the deployment: `gh workflow run deploy-approved.yml -f model_package_arn="$package_arn" -f rollback_demo=false`
   📸 **Evidence:** the run fails with *"Deployment blocked. The package must be Approved and Completed"*.
2. In Studio → **Models → Model groups → support-triage-ai-registry → Version 1**: review **Evaluate → Model quality**,
   then **Approve**, with a comment.
   📸 **Evidence:** version 1 status *Approved*, and the evaluation card.
3. Run the workflow again. 📸 **Evidence:** green run log showing the approved package, the image digest,
   `InService`, and the **verify-endpoint** summary (p50/p95 latency, canaries, `Deployed model verification passed`).

## 5. Authenticated inference against the deployed model

```bash
bash scripts/invoke-endpoint.sh events/ticket-normal.json   # caller identity, endpoint InService, prediction
bash scripts/unauthenticated-probe.sh                       # same endpoint without a signature -> HTTP 403
```

📸 **Evidence:** both outputs. The prediction shows `team`, `score` and `modelVersion: release-v1`, which matches the
approved registry version.

## 6. Foundation model integration and safety

```bash
bash scripts/deploy-guardrail.sh       # guardrail + least-privilege TriageAppRole; prints exports and a profile
# add the printed [profile triage-app] block to ~/.aws/config, then:
export BEDROCK_GUARDRAIL_ID=... BEDROCK_GUARDRAIL_VERSION=1 PYTHONPATH=app
export AWS_PROFILE=triage-app          # app runs with endpoint-invoke + Bedrock-only permissions
python -m triage events/ticket-normal.json
```

| Scenario | Command | What to show |
|---|---|---|
| Successful FM call + output validation | `python -m triage events/ticket-normal.json` | `noteSource: foundation_model`, `outputValidation: PASSED`, `AUTO_ROUTED` |
| PII protection | `python -m triage events/ticket-identity-pii.json` | stderr `pii.redacted` counts; `inputGuardrail: ANONYMIZED` (name/address); note contains placeholders only; `P1` |
| Unsafe input blocked | `python -m triage events/ticket-abusive.json events/ticket-prompt-injection.json` | `inputGuardrail: BLOCKED`, FM not called, `trust_and_safety_review` |
| Unsafe output withheld | `TRIAGE_FAULT=fm_unsafe_output python -m triage events/ticket-normal.json` | `outputValidation: UNSAFE_OUTPUT`, fallback note, no email/refund text |
| Dependency timeout + circuit breaker | `TRIAGE_FAULT=bedrock_timeout python -m triage events/ticket-normal.json events/ticket-integration-card.json events/ticket-normal.json` | first two `UNAVAILABLE`, third `CIRCUIT_OPEN`; tickets still routed by ML |
| Real dependency failure | `BEDROCK_MODEL_ID=anthropic.not-a-model python -m triage events/ticket-normal.json` | `Bedrock call failed: ValidationException`, safe fallback |
| Real timeout (fail closed) | `BEDROCK_READ_TIMEOUT=0.01 AWS_MAX_ATTEMPTS=1 python -m triage events/ticket-normal.json` | input guardrail times out → `inputGuardrail: UNAVAILABLE`, FM **not** called with unscreened text, ticket still routed by ML |
| Least privilege | `AWS_PROFILE=triage-app aws sagemaker list-endpoints` | `AccessDenied`: the app role can invoke but not manage |

📸 **Evidence:** each output. Also the guardrail page in **Bedrock → Guardrails** (filters and PII actions), and
**CloudWatch → Bedrock metrics** if you enabled invocation logging (optional).

## 7. Rollback (strategy and verification; a live rollback is optional)

Build and approve a second version so that there is something to roll back to:

```bash
bash scripts/deploy.sh release-v2          # approve version 2 in Studio, then deploy it via the workflow
bash scripts/rollback.sh                    # dry run: live = release-v2, target = release-v1
```

📸 **Evidence:** the dry-run output (live version, approved versions, rollback target). Optionally run
`bash scripts/rollback.sh --execute` and capture: version 2 marked `Rejected`, the workflow run, and
`invoke-endpoint.sh` returning `modelVersion: release-v1`.
*Optional automatic rollback drill (from the workshop):* dispatch the workflow with a newer approved ARN and
`rollback_demo=true`; the CloudWatch latency alarm triggers SageMaker's blue/green auto-rollback (needs quota for 2
endpoint instances).

## 8. Clean up

Delete as soon as the evidence is captured. The endpoint is billed per hour even when idle.

```bash
stack=support-triage-ai
aws cloudformation delete-stack --stack-name $stack && aws cloudformation wait stack-delete-complete --stack-name $stack
aws cloudformation delete-stack --stack-name $stack-app-iam
aws cloudformation delete-stack --stack-name $stack-guardrail
aws cloudformation delete-stack --stack-name $stack-studio      # see workshop docs/costing.md if the VPC is stuck
aws cloudformation delete-stack --stack-name $stack-pipeline
for arn in $(aws sagemaker list-model-packages --model-package-group-name $stack-registry --query 'ModelPackageSummaryList[].ModelPackageArn' --output text); do
  aws sagemaker delete-model-package --model-package-name "$arn"; done
aws cloudformation delete-stack --stack-name $stack-registry
aws cloudformation delete-stack --stack-name $stack-github-iam
bucket=$(aws cloudformation describe-stacks --stack-name $stack-assets --query "Stacks[0].Outputs[?OutputKey=='ArtifactBucket'].OutputValue" --output text)
aws s3 rm "s3://$bucket" --recursive && aws cloudformation delete-stack --stack-name $stack-assets
aws sagemaker list-endpoints --query 'Endpoints[].EndpointName'   # must be empty
```

📸 **Evidence:** the empty endpoint list and CloudFormation showing the stacks deleted.

**Rough cost:** a few minutes of `ml.t3.large` training and `ml.t3.medium` processing per pipeline run, the
`ml.t2.medium` endpoint per hour while it exists, Bedrock Haiku tokens and guardrail text units for a few dozen
calls, and cents of S3/ECR/CloudWatch. Check current regional prices on the SageMaker and Bedrock pricing pages.
