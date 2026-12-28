# Proposal

**Use case: support-ticket triage for an API management and integration platform (AWS).**
In my work on a cloud integration platform, customer tickets (API gateway errors, login and token problems,
failing integration flows, billing questions) arrive in one queue, and level-1 support engineers must read each
one, decide which resolver team owns it and write a handover note. This is slow, and misrouted security tickets
are costly. The target users are the level-1 support engineers and the resolver teams (API Gateway, Identity &
Access, Integration Runtime, Billing & Account). In the proposed workflow, a new ticket is first classified by a
**custom ML model** (TF-IDF with logistic regression), trained and released through an Amazon SageMaker pipeline,
which predicts the resolver team and a confidence score. A **managed foundation model** (Anthropic Claude on Amazon
Bedrock, behind Bedrock Guardrails) then writes a structured triage note: summary, severity, customer impact, next
steps and handover note. Confident tickets on which both models agree are routed automatically; the rest go to a
human review queue. The data is a **synthetic, seeded ticket dataset** generated for this project (240 labelled
tickets), plus test tickets with fabricated personal data; the cloud platform is **AWS** (SageMaker AI, Bedrock,
S3, ECR, CloudFormation) with GitHub Actions for CI/CD. A **potential failure scenario** is a ticket that contains a
leaked API key and the customer's contact details: if this text were sent to the foundation model unfiltered, or
the generated note repeated the key, email or a promise of a refund into the ticketing system, it would create a
data-protection and security incident. A related failure is a Bedrock outage or throttling during an incident
spike, which would stall triage exactly when ticket volume is highest. The design therefore redacts sensitive
data before any model call, validates every model output, and falls back to ML-only routing or human review when
a dependency fails.
