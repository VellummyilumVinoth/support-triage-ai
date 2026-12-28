# Support-ticket triage with a custom ML model and a guarded foundation model

**MSc in Data Science and AI, University of Moratuwa: Continuous Assessment, Applied AI Deployment (Nov 2026).**
Cloud platform: **AWS** (SageMaker AI, Bedrock, CloudFormation), with **GitHub Actions** for CI/CD.

A support desk for an API-management and integration platform receives tickets that must reach the right
resolver team quickly. This prototype:

1. **routes each ticket** with a custom ML classifier (TF-IDF + logistic regression) that is trained, evaluated,
   gated, registered, approved and deployed through a SageMaker pipeline and a separate GitHub Actions workflow, and
2. **writes a structured triage note** with Claude on Amazon Bedrock, behind four safety layers (local redaction,
   Bedrock input guardrail, Bedrock output guardrail, local output validation) and with safe fallbacks when a
   dependency fails.

| Document | What it covers |
|---|---|
| [Proposal](docs/proposal.md) | One-paragraph use-case proposal |
| [Technical decision note](docs/technical-decision-note.md) | One page: architecture, release criteria, FM safety, failure handling, rollback |
| [Architecture](docs/architecture/README.md) | Diagram ([PNG](docs/architecture/architecture.png) · [Mermaid source](docs/architecture/architecture.mmd)) |
| [AWS runbook](docs/aws-runbook.md) | Step-by-step cloud setup, execution, evidence capture and clean-up |
| [Demo script](docs/demo-script.md) | Timed plan for the 5-minute recording |
| [Evidence index](docs/evidence/README.md) | Rubric criterion → screenshot / log / link |

![Architecture](docs/architecture/architecture.png)

## Repository layout

```
src/                 ML model: dataset split, training, evaluation, local gate, serving container entrypoint
config/              release-criteria.json: the single source of truth for the registration gate
scripts/             launch pipeline, deploy approved model, verify, invoke, rollback, gate test
infra/               CloudFormation: assets, Studio, pipeline, registry, endpoint, GitHub OIDC, guardrail, app IAM
.github/workflows/   ci.yml (tests + gate failure test + container contract), deploy-approved.yml (CD)
app/triage/          application layer: redaction, Bedrock adapter, guardrails, validation, routing, CLI
data/                synthetic ticket generator and the generated tickets.csv (no real data)
events/              synthetic test tickets, including fabricated PII, abuse and prompt-injection cases
tests/               43 unit/integration tests, all offline
docs/                proposal, decision note, architecture, runbook, demo script, evidence
```

## Quick start (local, no AWS needed)

Requires Python 3.12+ (the containers use 3.13).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python data/generate_tickets.py              # regenerate the synthetic dataset (seeded, reproducible)
bash scripts/package-model.sh local-v1       # train + package artifacts/model.tar.gz
python -m pytest -q                          # 43 tests: redaction, validation, Bedrock adapter, flow, gate
bash scripts/local-gate-test.sh              # good candidate registers, broken candidate is rejected
export PYTHONPATH=app
python -m triage --offline events/ticket-normal.json events/ticket-identity-pii.json events/ticket-abusive.json
TRIAGE_FAULT=bedrock_timeout python -m triage --offline events/ticket-normal.json   # failure handling
```

`--offline` uses the packaged model and mock FM/guardrail so the whole flow can be rehearsed without cost.
Remove `--offline` (and set the variables in `.env.example`) to use the deployed SageMaker endpoint and Bedrock.

## Cloud execution (summary)

Full detail, including prerequisites and evidence to capture, is in [docs/aws-runbook.md](docs/aws-runbook.md).

```bash
source .env                                          # AWS_PROFILE, AWS_REGION, WORKSHOP_ACCOUNT_ID ...
bash scripts/deploy.sh release-v1                    # build images, start SageMaker pipeline (train → evaluate → gate → register)
# Studio → Model Registry → review evaluation → Approve version 1
bash scripts/setup-github-iam.sh "$github_subject"   # once: GitHub OIDC deploy role
gh workflow run deploy-approved.yml -f model_package_arn=<approved ARN> -f rollback_demo=false
bash scripts/invoke-endpoint.sh                      # authenticated (SigV4) inference
bash scripts/unauthenticated-probe.sh                # unsigned request → 403
bash scripts/deploy-guardrail.sh                     # Bedrock guardrail + least-privilege app role
AWS_PROFILE=triage-app python -m triage events/ticket-identity-pii.json
bash scripts/rollback.sh                             # dry run: shows the previous approved version
```

## Configuration and secrets

No credentials, keys or account IDs are committed. AWS access comes from the AWS CLI profile (locally) and from
GitHub OIDC role assumption (in Actions); the workflow uses repository **variables** only, not secrets.
Settings are environment variables (see [.env.example](.env.example) and [app/triage/config.py](app/triage/config.py)).
`.env`, credential CSVs and `artifacts/` are git-ignored.

## Reused code and own contributions

This project builds on the two public workshop repositories shared in the Applied AI session by
Ravindu Fernando (both MIT-licensed; licences kept in [third_party/](third_party/)):
[rav94/sagemaker-ai-signal-to-action-workshop](https://github.com/rav94/sagemaker-ai-signal-to-action-workshop) and
[rav94/ai-signal-insight-action-workshop](https://github.com/rav94/ai-signal-insight-action-workshop).
Every reused or adapted file says so in its header.

| Area | Reused from the workshop | Own contribution |
|---|---|---|
| Use case and data | Complaint-classifier idea | Support-ticket triage for an integration platform; seeded synthetic generator with cross-team tickets and label noise ([data/generate_tickets.py](data/generate_tickets.py)); fabricated-PII test tickets |
| Infrastructure | `infra/bootstrap, studio, pipeline, registry, template, github-deploy-iam.yaml` (unchanged apart from names) | `infra/bedrock-guardrail.yaml` (credential blocking, PII anonymisation, prompt-attack filter, custom regexes), `infra/app-iam.yaml` (least-privilege runtime role) |
| Pipeline and gate | Pipeline structure, training/processing steps, single-metric condition | Multi-metric gate driven by [config/release-criteria.json](config/release-criteria.json) (macro-F1, security-team recall, minimum class recall) used by both the cloud condition step and the local gate ([src/gate.py](src/gate.py)); degraded-candidate failure test ([scripts/local-gate-test.sh](scripts/local-gate-test.sh), [tests/test_gate.py](tests/test_gate.py)) |
| Deployment | `deploy.sh`, `deploy-approved.sh`, OIDC setup, CloudWatch blue/green drill | Post-deploy verification (contract, approved version, canary routing, p95 latency: [scripts/verify-endpoint.py](scripts/verify-endpoint.py)); authenticated/unauthenticated invocation scripts; rollback-to-previous-approved script ([scripts/rollback.sh](scripts/rollback.sh)) |
| Foundation model | Converse adapter pattern, tolerant JSON parsing, guardrail concept | The whole [app/triage](app/triage) package: local PII/secret redaction applied before **both** models, ApplyGuardrail input screening with fail-closed handling, guardrail trace parsing, output safety validation (PII re-scan, refund promises, URLs, unsafe instructions, prompt leaks), timeouts/retries/circuit breaker, fallback notes, ML-vs-FM agreement routing, fault injection, and the offline test suite |
| CI | Container contract smoke test | Unit tests and gate failure test in CI |

**Use of AI tools:** parts of this repository were drafted with an AI coding assistant and then reviewed,
run and tested by the author. *(Edit this statement to match your university's AI-use policy.)*

## Cost and clean-up

Expected spend is a few US dollars if resources are removed the same day (see the cost section of the
[runbook](docs/aws-runbook.md#8-clean-up)). Delete the endpoint first; it is the only resource billed while idle.
