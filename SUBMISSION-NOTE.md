# Submission note — scope of the live demonstration

*(Please review and edit this note before submitting; adjust to your tutor's expectations.)*

## What this submission contains

- A complete, reviewable implementation of the full design:
  - the **SageMaker ML pipeline** (train → evaluate → evaluation-based gate → register) in
    `scripts/pipeline-definition.py`, `scripts/deploy.sh` and `infra/pipeline.yaml`;
  - **model registry, manual approval and a separate GitHub Actions deployment workflow**
    (`infra/registry.yaml`, `.github/workflows/deploy-approved.yml`) that refuses any package that is not Approved;
  - **authenticated inference, verification and rollback** scripts (`scripts/invoke-endpoint.sh`,
    `unauthenticated-probe.sh`, `verify-endpoint.py`, `rollback.sh`);
  - the **guarded foundation-model integration** (`app/triage/`): local PII/secret redaction, Bedrock
    ApplyGuardrail input screening, Converse note generation, output validation, circuit breaker and safe fallbacks;
  - CloudFormation for every resource, a synthetic dataset, an architecture diagram, a proposal, a one-page
    technical decision note, and 43 automated tests.

## What was executed, and what was not

The application's **safety and quality logic was run for real** and captured in `docs/evidence/`:
PII/secret redaction, output validation, ML/FM-agreement routing, the circuit breaker, and the evaluation gate
(a label-shuffled model is correctly rejected). All **43 tests pass**. The Amazon Bedrock *Converse* and
*Guardrail* calls are exercised by the offline mock in the CLI demo and by botocore-stubbed unit tests.

The **live AWS cloud run was not completed.** The AWS accounts available for this work were
organization-managed sandbox accounts whose **Service Control Policies explicitly deny `cloudformation:*` and
`bedrock:CreateGuardrail`**, which blocks deploying the infrastructure and the guardrail. The accounts also had a
**SageMaker training-instance quota of 0** (increase requested) and a pending first-use Anthropic model form.
A standalone personal AWS account (outside any organization, without Service Control Policies) would run the
full pipeline unchanged; the `docs/aws-runbook.md` records the exact steps and the evidence to capture.

## Honest mapping to the rubric

Items that run locally are backed by captured output (see `docs/evidence/README.md`). Items that depend on a
live cloud deployment — the pipeline execution graph, registry approval screen, CI/CD run, endpoint invocation
and rollback — are provided as reviewable **infrastructure-as-code and scripts** rather than live screenshots.
