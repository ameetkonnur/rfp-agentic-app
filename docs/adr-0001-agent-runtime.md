# ADR 0001: Run agents on Microsoft Agent Framework behind a model contract

Status: accepted (12 Nov 2026). Rollback: see the end.

## Context

The agents (ingestion, screening, bid decisions) called the model with hand-written HTTP. That worked but made the runtime, the audit trail
and the cost capture one piece of code, and it was not an agent framework. The assessment looks for deliberate patterns, named alternatives, and
agent behaviour that is not a scripted flow (A1, A2, A6, A7).

## Decision

- Agent **behaviour** stays in portable Agent Spec YAML (`specs/agent-definitions/`).
- Agent **runtime** is Microsoft Agent Framework (`agent-framework-core`, `agent-framework-openai`), reached only through the `ChatBackend`
  contract in `model.py`: `run(system, user, max_tokens, name) -> (text, {prompt_tokens, completion_tokens})`.
- Two adapters implement the contract: `maf.py` (Agent Framework, default) and `direct.py` (plain HTTP). `MODEL_BACKEND` picks one.
- Token and cost capture stays in the application (`usage.py`), because it must be per RFP. It reads the usage the adapter returns, so it does not
  depend on the framework.
- Decisions, overrides and the audit trail stay in the application database. The framework runs the model call; it does not own business state.

## Alternatives considered

| Option | Why not chosen |
|---|---|
| Keep hand-written HTTP only | No agent runtime; weaker case for A7; nothing to host in Foundry |
| LangGraph / Semantic Kernel | Equivalent capability, but Agent Framework is the Microsoft-supported path and maps to Foundry hosted agents |
| Foundry-managed prompt agents for everything | Business context (RFP, stage, overrides) lives in the app; per-RFP cost attribution would be lost |
| Put APIM in front of the model now | Useful for limits and metrics, but cannot attribute cost to an RFP; can be added later by changing `FOUNDRY_ENDPOINT` |

## Consequences

- One extra dependency set; adds start-up time and image size.
- A model runtime can be replaced by writing one class that satisfies `ChatBackend`.
- Agents can later be hosted in Foundry without changing the specs or the database.

## Rollback

1. Config only: set `MODEL_BACKEND=direct` on the container app (no rebuild).
2. Image: `az containerapp update ... --image <registry>.azurecr.io/agentic-bid-ingestion:8fc3dcc`.
3. Source: git tag `stable-pre-agent-framework` (commit `8fc3dcc`).
