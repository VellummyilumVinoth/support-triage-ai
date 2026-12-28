# Evidence index

This submission demonstrates the system **locally** (no live AWS run — see
[SUBMISSION-NOTE.md](../../SUBMISSION-NOTE.md) for why). The `.txt` files in this folder are **real captured
output** from running the code on this machine. Items marked *code* are implemented and reviewable in the
repository but were not executed against live AWS.

**What is genuinely executed in the evidence below:** the full application safety logic — PII/secret redaction,
output validation, ML/FM-agreement routing, the circuit breaker, and the evaluation gate — all run for real.
The Amazon Bedrock *Converse* and *Guardrail* calls are exercised by the offline mock in the CLI demo and by
botocore-stubbed unit tests (`tests/test_fm_client.py`, `tests/test_guardrail.py`); they were not run live.

Video link: *pending* (record the ≤ 5 min demo per [demo-script.md](../demo-script.md), upload unlisted, paste link).

| Rubric criterion | Evidence in this submission | File |
|---|---|---|
| A1 Automated cloud ML pipeline (10) | *code*: SageMaker pipeline (`scripts/deploy.sh`, `scripts/pipeline-definition.py`, `infra/pipeline.yaml`) | repo |
| A2 Evaluation gate + **local failure test** (10) | **run**: good candidate registers, label-shuffled model rejected; `artifacts/evaluation.json`; `test_gate` | [02-local-gate-test.txt](02-local-gate-test.txt), [00-tests.txt](00-tests.txt) |
| A3 Registry, versioning, approval (10) | *code*: `infra/registry.yaml`, approval guard in the deploy workflow | repo |
| A4 Separate CI/CD deployment workflow (10) | *code*: `.github/workflows/deploy-approved.yml` (refuses unapproved packages), `ci.yml` | repo |
| A5 Authenticated inference + verification (7) | *code*: `scripts/invoke-endpoint.sh`, `unauthenticated-probe.sh` (SigV4 / 403), `verify-endpoint.py` | repo |
| A6 Rollback strategy + verification (3) | *code*: `scripts/rollback.sh`; decision note "Rollback and verification" | repo |
| B1 FM integration + relevance (10) | **run**: normal ticket → AUTO_ROUTED with a structured note; live adapter `app/triage/fm_client.py` | [07-fm-normal.txt](07-fm-normal.txt) |
| B2 Output validation (8) | **run**: invalid FM JSON → INVALID_OUTPUT after one retry, still routed by ML; `test_validation` | [08-validation.txt](08-validation.txt), [00-tests.txt](00-tests.txt) |
| B3 Sensitive data protection (8) | **run**: emails, phone, API key, AWS key redacted before any model; note keeps placeholders; P1 | [09-pii.txt](09-pii.txt) |
| B4 Output safety and guardrails (8) | **run**: abuse + prompt-injection blocked to trust-and-safety; unsafe output withheld + fallback | [10-blocked.txt](10-blocked.txt), [10-unsafe-output.txt](10-unsafe-output.txt) |
| B5 Safe dependency failure (6) | **run**: Bedrock timeout → UNAVAILABLE ×2 → CIRCUIT_OPEN; tickets still routed by ML, flagged degraded | [11-failure-handling.txt](11-failure-handling.txt) |
| C1 Architecture diagram (3) | [architecture.png](../architecture/architecture.png) | repo |
| C2 Repo, config, instructions (3) | [README](../../README.md), [runbook](../aws-runbook.md), `.env.example` | repo |
| C3 Demo + evidence (4) | video link above + this table | |
| Input validation | **run**: malformed ticket rejected early | [12-reject-invalid.txt](12-reject-invalid.txt) |
