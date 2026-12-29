# Evidence index

Supporting evidence for the assessment. The `.txt` files here are real captured output: the unit tests, the
release gate, **live authenticated inference against the deployed SageMaker endpoint**, the **live Amazon
Bedrock** call, and the safety / failure-handling scenarios.

**Video link:** *pending* — the ≤ 5 minute demonstration (upload unlisted and paste the link here).

| Assessment area | Evidence | File |
|---|---|---|
| Cloud ML pipeline (train → evaluate → gate → register) | `scripts/pipeline-definition.py`, `scripts/deploy.sh`, `infra/pipeline.yaml` | repo |
| Evaluation gate + local failure test | good candidate registers; label-shuffled model (0.31 macro-F1) rejected; `tests/test_gate.py` | [02-local-gate-test.txt](02-local-gate-test.txt), [00-tests.txt](00-tests.txt) |
| Model registry, versioning, manual approval | `support-triage-ai-registry` v1 — registered then **Approved** (live) | see demo / [05-authenticated-inference.txt](05-authenticated-inference.txt) |
| Separate CI/CD deployment workflow | `.github/workflows/deploy-approved.yml` (OIDC, no stored keys) + `ci.yml` green on GitHub Actions; the deploy step **refuses unapproved packages** | [14-cd-approval-gate.txt](14-cd-approval-gate.txt) |
| **Authenticated inference + 403** | **live** signed `invoke-endpoint` (correct routing) + unsigned request → HTTP 403 | [05-authenticated-inference.txt](05-authenticated-inference.txt) |
| Rollback strategy + verification | `scripts/rollback.sh`; decision note "Rollback and verification" | repo |
| **Foundation-model integration** | **live** Claude (Bedrock Converse) triage note | shown in the demonstration video |
| Output validation | invalid FM JSON → INVALID_OUTPUT after one retry, still routed by ML; `tests/test_validation.py` | [08-validation.txt](08-validation.txt), [00-tests.txt](00-tests.txt) |
| Sensitive-data protection (PII) | emails, phone, API/AWS keys redacted before any model; note keeps placeholders; P1 | [09-pii.txt](09-pii.txt) |
| Output safety and guardrails | **live** Bedrock Guardrail blocks abuse + prompt-injection and anonymizes PII; app-side withholding of unsafe output | [13-guardrail.txt](13-guardrail.txt), [10-blocked.txt](10-blocked.txt), [10-unsafe-output.txt](10-unsafe-output.txt) |
| Safe dependency failure | Bedrock timeout → UNAVAILABLE ×2 → CIRCUIT_OPEN; tickets still routed by ML | [11-failure-handling.txt](11-failure-handling.txt) |
| Full application flow (ML + FM + validation + routing) | normal ticket → AUTO_ROUTED with a structured note | [07-fm-normal.txt](07-fm-normal.txt) |
| Input validation | malformed ticket rejected early | [12-reject-invalid.txt](12-reject-invalid.txt) |
| Architecture diagram | [architecture.png](../architecture/architecture.png) | repo |
