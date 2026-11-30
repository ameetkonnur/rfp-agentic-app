# Agentic Bid Compliance specifications

**Status:** Draft v0.1
**Purpose:** Define the first implementation boundary for the agents represented in the
`mockup` demo.

The application architecture is framework-neutral. Foundry or Azure OpenAI may be used
for LLM model inference, but agent orchestration, scheduling, workflow state, search, and
persistence remain application-owned.

Agent behavior is defined once in a portable
[Agent Spec](agent-spec/README.md). Adapters compile the same semantic definition for a
custom runtime, LangGraph, Microsoft Agent Framework, or another supported framework.

## Product objective

Reduce the time and risk involved in qualifying and preparing defence and dual-use bids
while preserving accountable human decisions for export control, supplier exceptions,
and final submission.

## Planned agent set

| Agent | Primary outcome | Autonomy | Human boundary |
|---|---|---|---|
| [Ingestion](agents/ingestion-agent.md) | Normalized, deduplicated tender record | L4 autonomous intake | Cannot make pursue/no-pursue decisions |
| [Tender Screening](agents/tender-screening-agent.md) | Explainable fit and eligibility assessment | L4 autonomous recommendation | Cannot approve regulated or final decisions |
| [Export Classification](agents/export-classification-agent.md) | Evidence-backed classification and licence-route recommendation | L2 recommendation | Export-Control Officer must approve |
| [Supplier Screening](agents/supplier-screening-agent.md) | Sanctions, ownership, and origin disposition | L3 action with hold | Officer releases exceptions and holds |
| [Licence Planning](agents/licence-planning-agent.md) | Licence schedule and evidence checklist | L3 draft and schedule | Relies on approved classification |
| [Proposal Compliance](agents/proposal-compliance-agent.md) | Requirement matrix and evidence pack | L3 draft and assemble | Bid Director approves submission |

## Shared specifications

- [Portable Agent Spec](agent-spec/README.md)
- [Shared Agent Harness](harness/README.md)
- [Harness configuration example](harness/harness.config.example.yaml)
- [Framework adapter contract](agent-spec/adapter-contract.md)
- [System architecture and orchestration](architecture.md)
- [Application data structure](data-structure.md)
- [Shared agent contract](agent-contract.md)
- [Safety, security, and governance](governance.md)
- [Evaluation plan](evaluation-plan.md)

## Configuration examples

- [Trusted sources and public-web discovery](config/trusted-sources.example.yaml)
- [Ingestion Agent Spec](agent-definitions/ingestion.agent.yaml)
- [Custom runtime binding](bindings/custom/ingestion.binding.example.yaml)
- [LangGraph binding](bindings/langgraph/ingestion.binding.example.yaml)
- [Microsoft Agent Framework binding](bindings/microsoft-agent-framework/ingestion.binding.example.yaml)

## Initial delivery scope

The first production slice should support one tender source, one document repository,
manual approval gates, immutable run records, and the six-agent path above. External
actions remain disabled until identity, authorization, evidence lineage, and evaluation
thresholds are proven in a non-production environment.

## Open decisions

1. Authoritative procurement sources and their permitted access methods.
2. Systems of record for supplier, export-control, project-history, and bid documents.
3. Hosting and model configuration for each data classification.
4. Named owners and service-level objectives for human approval queues.
5. Retention, residency, and legal-hold requirements for prompts, evidence, and outputs.
