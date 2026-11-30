# ADR-0003: Agent identity and AI-governance readiness

Status: accepted (governance tooling itself is deferred)

## Context
Every agent needs a distinct, auditable identity so a later AI-governance layer (risk review, policy, access review) can attach to it without code changes.

## Decision
- `specs/agent-registry.yaml` is the single record per agent: a stable `agentId` (`agt-<name>`), `riskTier`, `sponsor`, `dataClassification`, `humanOversight`, `model`, `host`, `identity` and a `governance` block (`status: not-assessed`, target frameworks, evidence list). Served at `GET /api/agents/registry` and shown in the Operations view.
- Identity is the platform one, no secrets: Foundry hosted agents (ingestion, screening) have an Entra Agent ID created by Foundry (blueprint plus instance identity); Container App agents use their managed identity, with the "Foundry User" role as their only grant.
- The ID travels with the work: the portal sends `x-agent-id` on each remote call, and each host sets `gen_ai.agent.id` on its OpenTelemetry resource, so traces and cost can be filtered by agent.

## Later (not built)
Entra Agent ID blueprints for the Container App agents (needs a Graph app registration; Azure CLI tokens are rejected by those APIs), a named sponsor per agent, Purview / Defender policies, evaluation evidence linked in `governance.evidence`.

## Rollback
Registry is read-only metadata: delete the file and the portal shows no IDs; nothing else depends on it.
