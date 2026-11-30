# ADR-0002: Distributed agent hosting

Status: accepted (Foundry hosted step pending `azd auth login`)

## Context
Seven agents ran inside one portal container. The brief: build them on Microsoft Agent Framework, host the first two (ingestion, screening) as Foundry hosted agents and each of the rest in its own Container App, with observability in Foundry.

## Decision
- One image, `agents/host.py`, serves any agent: `AGENT_ID` selects the portable spec in `specs/agent-definitions`, and Agent Framework `ResponsesHostServer` exposes `POST /responses` on 8088. The same code runs as a Foundry hosted agent (code deploy, `main.py`) or in a Container App (`agentic-bid-agent` image).
- Container Apps `ca-agent-<id>` (backtest, export-classification, licence-planning, proposal-compliance, supplier-screening): internal ingress, system-assigned identity with the `Foundry User` and `Cognitive Services OpenAI User` roles on the Foundry account, 1 replica.
- The portal stays the orchestrator and owns state, overrides, audit and per-RFP cost. It calls an agent remotely only when `AGENT_URL_<ID>` is set (`remote.py`), recording the `usage` the agent returns.
- Observability: each host sends OpenTelemetry to the Foundry project's Application Insights (`configure_azure_monitor`), so traces appear in Foundry Traces, named by agent.

## Rollback
Unset the `AGENT_URL_*` variables: agents run in-process again. The earlier build is tag `stable-pre-distributed-agents`.

## Trade-offs (A2)
- supplier-screening and licence-planning are deterministic by design (reproducible sanctions and licence rules), so their hosts make no model calls.
- Remote hops add latency (~4s per call measured) and more apps to operate; gained: independent scaling, identity and traces per agent.
- Internal ingress avoids per-call auth between apps; Foundry-hosted agents use Entra bearer tokens.
