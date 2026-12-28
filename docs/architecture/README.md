# Architecture

![Architecture](architecture.png)

Source: [architecture.mmd](architecture.mmd) (Mermaid; GitHub renders it below). Vector version: [architecture.svg](architecture.svg).

1. **Build, gate, register.** `scripts/deploy.sh` publishes digest-pinned images to ECR and the dataset to S3, then
   starts the SageMaker pipeline. Evaluation output feeds a condition step generated from `config/release-criteria.json`.
2. **Approve and deploy.** Registered versions wait for human approval. The separate `deploy-approved.yml` workflow
   assumes an AWS role through GitHub OIDC, deploys only an *Approved* package with CloudFormation, then verifies it.
3. **Runtime.** The triage app redacts the ticket, calls the endpoint with SigV4 (least-privilege `TriageAppRole`),
   screens the redacted text with Bedrock ApplyGuardrail, asks Claude (Converse + guardrail) for a note, validates the
   note, and routes the ticket, or sends it to human review when anything is uncertain or degraded.

```mermaid
flowchart TB
  classDef aws fill:#fff4e5,stroke:#e8890c,color:#1a1a1a;
  classDef gh fill:#eef2ff,stroke:#4f46e5,color:#1a1a1a;
  classDef safe fill:#e8f7ee,stroke:#16a34a,color:#1a1a1a;
  classDef stop fill:#fdecec,stroke:#dc2626,color:#1a1a1a;

  subgraph BUILD["① Build, gate, register"]
    direction LR
    L["deploy.sh RELEASE<br/>builds images, uploads data,<br/>starts pipeline"]:::gh
    ECR[("ECR<br/>train / serve images<br/>pinned by sha256")]:::aws
    S3[("S3<br/>tickets.csv · model.tar.gz<br/>evaluation.json")]:::aws
    T["TrainModel<br/>TF-IDF + LogReg"]:::aws
    E["EvaluateModel<br/>held-out 25%"]:::aws
    G{"CheckReleaseCriteria<br/>macro-F1 ≥ 0.80<br/>identity recall ≥ 0.80<br/>min class recall ≥ 0.60"}:::aws
    R["RegisterCandidate<br/>PendingManualApproval"]:::aws
    X["RejectBelowThreshold<br/>(never registered)"]:::stop
    L --> ECR & S3 --> T --> E --> G
    G -- pass --> R
    G -- fail --> X
  end

  subgraph RELEASE["② Approve and deploy (separate CD)"]
    direction LR
    MR[("Model Registry<br/>versioned packages")]:::aws
    AP["ML engineer reviews<br/>evaluation → Approve"]:::safe
    CD["GitHub Actions<br/>deploy-approved.yml<br/>OIDC role, no stored keys"]:::gh
    CFN["CloudFormation<br/>Model · EndpointConfig · Endpoint"]:::aws
    VF["verify-endpoint.py<br/>contract · modelVersion<br/>canaries · p95 latency"]:::safe
    MR --> AP --> CD --> CFN
    CD --> VF
  end

  subgraph RUN["③ Ticket triage at runtime"]
    direction LR
    TK["Support ticket"]
    RD["Layer 1: local redaction<br/>email · phone · keys · JWT · card"]:::safe
    EP["SageMaker endpoint<br/>IAM SigV4 auth (TriageAppRole)"]:::aws
    IG["Layer 2: Bedrock ApplyGuardrail<br/>INPUT · abuse · prompt attack · names"]:::safe
    FM["Bedrock Converse<br/>Claude Haiku 4.5<br/>Layer 3: output guardrail"]:::aws
    OV["Layer 4: output validation<br/>JSON schema · PII re-scan<br/>no refunds / URLs / unsafe steps"]:::safe
    FB["Fallback template note<br/>timeouts · retries · circuit breaker"]:::stop
    D{"Route?<br/>confident and<br/>ML = FM team"}
    Q["Resolver team queue"]:::safe
    H["Human review queue"]:::stop
    TK --> RD --> EP --> D
    RD --> IG -- clean / masked --> FM --> OV --> D
    IG -- blocked --> H
    FM -. dependency failure .-> FB --> D
    OV -. unsafe / invalid .-> FB
    D -- yes --> Q
    D -- no --> H
  end

  R --> MR
  CFN --> EP
```
