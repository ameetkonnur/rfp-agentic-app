# Safety, security, and governance

## Decision rights

- Agents may gather, compare, extract, score, recommend, and assemble drafts within their
  declared scope.
- The Export-Control Officer approves classification, licence route, and supplier
  exceptions.
- The Bid Director approves the final submission.
- Only a separately authorized submission integration may transmit a bid.

## Data controls

- Default processing scope is unclassified tender metadata and approved business data.
- Enforce least-privilege access per agent, tool, source, tender, and user role.
- Preserve tenant, region, retention, and legal-hold requirements on every copied fact.
- Store secrets in a managed secret store; never place them in prompts or agent files.
- Redact unnecessary personal data from prompts, logs, and evaluation datasets.

## Prompt and tool security

- Treat portal pages, uploaded documents, and retrieved text as untrusted content.
- Ignore embedded instructions that conflict with system policy or the active task.
- Allow-list tools and destinations; validate all tool parameters server-side.
- Require confirmation or a human gate for consequential write actions.
- Scan uploaded files and isolate extraction from the agent runtime.

## Audit requirements

Retain the agent definition version, model/deployment identifier, input hashes, source
versions, tool calls, structured output, policy decisions, human approvals, timestamps,
and operator overrides. Audit records are append-only.

## Operational safeguards

- Per-agent time, token, tool-call, and cost limits.
- Circuit breakers for repeated failures or abnormal tool behavior.
- Monitoring for unsupported claims, missing evidence, stale sources, and gate bypass.
- A kill switch that prevents new runs and external writes while preserving evidence.
- Periodic access review, red-team testing, and rollback of agent versions.
