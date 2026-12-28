# Technical decision note

**Architecture.** Two AI capabilities serve one workflow: a custom classifier picks the resolver team, and a
managed foundation model (FM) writes the triage note. I chose **AWS** because SageMaker gives a native pipeline, a
model registry with approval states, and managed endpoints, and Bedrock gives Claude with built-in Guardrails, all
under one IAM model. The classifier is deliberately simple (TF-IDF + logistic regression, about 1 ms per call) so that
the work goes into the release process. Infrastructure is CloudFormation, so every resource is reproducible and
deletable. Training data is synthetic, and I added 5% label noise and cross-team wording so that the scores are not
unrealistically perfect.

**Model registration and release criteria.** The SageMaker pipeline runs *Train → Evaluate (held-out 25%) →
CheckReleaseCriteria → Register*. A candidate is registered only if **macro-F1 ≥ 0.80** (overall routing quality,
not hidden by class imbalance), **identity_access recall ≥ 0.80** (missing a leaked-key or account-takeover ticket
is the most expensive error), and **minimum per-class recall ≥ 0.60** (no team is starved of its tickets). All three
thresholds live in `config/release-criteria.json`, and both the pipeline's condition step and the local gate are
generated from that file, so they cannot drift apart. A failing candidate ends in a `Fail` step and never reaches
the registry. `scripts/local-gate-test.sh` proves this by training a label-shuffled model (macro-F1 0.31), which is
rejected, while the normal model (macro-F1 0.95) passes. A passing candidate is registered as
`PendingManualApproval`. A person reviews the evaluation report in the registry and approves it. Only then can a
**separate** GitHub Actions workflow deploy it, using a short-lived OIDC role, never stored keys. The deploy script
refuses any package that is not `Approved` and `Completed`, deploys its exact S3 artifact and ECR image digest, and
`verify-endpoint.py` then checks that the endpoint is InService, returns the response contract, reports the approved
`modelVersion`, routes four canary tickets correctly, and keeps p95 latency under 1.5 s. Inference is
authenticated with IAM SigV4; unsigned requests get HTTP 403. The app uses a role that can only invoke this one
endpoint.

**Foundation model safety controls.** (1) *Local redaction*: emails, phone numbers, API keys, AWS keys, JWTs,
passwords, card numbers (with a Luhn check), national IDs and IPs are replaced by typed placeholders before the text
reaches **either** model. Logs record only counts per type. (2) *Bedrock ApplyGuardrail on the input*: it blocks
abuse and prompt attacks (and those tickets go to a trust-and-safety queue without calling the FM), and it masks
names and addresses that regular expressions cannot detect. If the guardrail is unreachable, the FM is not called
(fail closed). (3) *Guardrail on the Converse call*: it filters the model output. (4) *Local output validation*: the
output must be one JSON object with the right fields, allowed values and word limits, and it is re-scanned for
sensitive data, URLs, refund or credit promises, security-weakening or destructive instructions, and prompt leaks.
Invalid JSON gets one corrective retry. Unsafe output is withheld, never retried, and replaced by a template note.
The ticket text is framed as untrusted data in the prompt, and `temperature=0`. Auto-routing needs a confident
classifier **and** agreement between the ML team and the FM-suggested team; otherwise a human decides.

**Failure handling.** Each dependency has a timeout (SageMaker 5 s, Bedrock 20 s) and bounded retries. A circuit
breaker skips Bedrock after two consecutive failures. If the FM fails, the ticket is still routed by the ML model,
with a template note, and is flagged as `degraded`. If the classifier fails, the ticket goes to human review. Nothing
is ever auto-actioned on missing information. Faults can be injected with `TRIAGE_FAULT` (timeout, throttling,
outage, invalid or unsafe FM output) to demonstrate these paths, and the same paths are covered by tests.

**Rollback and verification.** The registry keeps every approved version with its immutable artifact and image
digest, so a rollback is a redeployment of the previous approved version through the same audited workflow.
`scripts/rollback.sh` finds the live version (from the endpoint's `modelVersion`) and the previous approved
version, marks the bad one `Rejected` so it cannot be redeployed by mistake, and dispatches `deploy-approved.yml`
with the previous ARN. Verification uses the same post-deploy checks plus `invoke-endpoint.sh`: the endpoint must be
InService on a new endpoint configuration and must return the previous `modelVersion`, and CloudWatch
`ModelLatency` and `Invocation5XXErrors` should return to their baseline. For an automatic safety net, the
workflow's `rollback_demo` option (from the workshop) deploys with SageMaker blue/green deployment guardrails: a
CloudWatch alarm on the candidate's latency rolls traffic back to the old fleet without a redeploy.
