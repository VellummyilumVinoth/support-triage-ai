# Demo script (≤ 5 minutes) — local walkthrough

Record your full screen (OBS / Cmd+Shift+5). Have a **Terminal** in the repo with the venv active
(`source .venv/bin/activate && export PYTHONPATH=app`) and your editor open on the repo. Read the
"Say" column aloud while you run the "Show" column. Commands are copy-paste ready.

| Time | Say | Show / run |
|---|---|---|
| 0:00–0:30 | "Support-ticket triage for an API platform. A custom ML model routes each ticket to a team; a foundation model writes the triage note, behind four safety layers. Here's the architecture." | `README.md` top + `docs/architecture/architecture.png` |
| 0:30–1:15 | "A model is registered only if it passes three thresholds held in one config. A good model passes; a deliberately broken one is rejected before the registry — the local failure test the brief asks for." | `config/release-criteria.json`, then `bash scripts/local-gate-test.sh` |
| 1:15–1:45 | "Forty-three automated tests cover redaction, output validation, the Bedrock adapter with stubbed responses, the flow, and the gate." | `python -m pytest -q` |
| 1:45–2:20 | "A normal ticket is auto-routed with a structured note. Routing needs a confident classifier and agreement between the ML team and the FM-suggested team." | `python -m triage --offline events/ticket-normal.json` |
| 2:20–3:00 | "A ticket with personal data: emails, phone, API keys and AWS keys are redacted before either model sees them. The note keeps only placeholders. Low confidence, so it goes to a human, flagged P1 security risk." | `python -m triage --offline events/ticket-identity-pii.json` |
| 3:00–3:30 | "Abuse and prompt-injection are blocked by the input guardrail and sent to trust-and-safety — the foundation model is never called." | `python -m triage --offline events/ticket-abusive.json events/ticket-prompt-injection.json` |
| 3:30–4:05 | "Unsafe model output is withheld and replaced by a safe fallback; invalid JSON gets one retry then is dropped — the ticket is still routed by the ML model." | `TRIAGE_FAULT=fm_unsafe_output python -m triage --offline events/ticket-normal.json` |
| 4:05–4:35 | "If Bedrock times out, tickets are still routed by the ML model, and after two failures the circuit breaker stops calling it." | `TRIAGE_FAULT=bedrock_timeout python -m triage --offline events/ticket-normal.json events/ticket-integration-card.json events/ticket-normal.json` |
| 4:35–5:00 | "The cloud deployment — SageMaker pipeline, manual approval, a separate OIDC deploy workflow, authenticated inference and rollback — is all implemented as infrastructure-as-code; the live run was out of scope on the managed account (see the submission note). Here's the reused-vs-own split." | `scripts/deploy.sh`, `.github/workflows/deploy-approved.yml`, then README "Reused code and own contributions" |

**Tip:** do a silent dry run of every command first so nothing errors on camera. Keep each output on screen
long enough to read the key line (the `status`, the redaction `counts`, the `CIRCUIT_OPEN`).
