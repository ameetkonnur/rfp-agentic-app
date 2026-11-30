# System architecture and orchestration

## Logical components

1. **Experience layer** — portfolio dashboard, tender brief, work queues, approvals, and
   audit export.
2. **Orchestrator** — creates workflow instances, enforces stage transitions, dispatches
   agents, validates outputs, and pauses at human gates.
3. **Agent runtime** — application-owned workers compiled from a portable Agent Spec.
   Framework adapters translate the same semantic definition into a custom state machine,
   LangGraph, Microsoft Agent Framework, or another supported runtime. Model inference may
   use Foundry or Azure OpenAI, but orchestration and state do not depend on Foundry.
4. **Knowledge and integration layer** — procurement portals, document management,
   supplier master, sanctions data, export-control references, CRM/ERP, and historical
   project outcomes.
5. **Control plane** — identity, role-based access, policy enforcement, secrets,
   telemetry, model routing, cost controls, and incident response.
6. **Evidence store** — source snapshots, extracted facts, decisions, approvals, and
   immutable run metadata.

The common runtime is specified in
[`harness/README.md`](harness/README.md). It loads every portable Agent Spec, resolves a
framework binding, and provides shared policy, capability, model, state, approval,
telemetry, and evaluation services.

## Orchestration sequence

```text
source detected or uploaded
  -> ingestion and deduplication
  -> fit and eligibility
  -> export classification + supplier screening (parallel)
  -> export-control approval / supplier exception gate
  -> licence planning
  -> proposal compliance assembly
  -> bid-director approval
  -> submission hand-off and monitoring
```

The orchestrator, not an individual agent, owns state transitions. Parallel tasks may
complete independently, but downstream stages consume only schema-valid outputs whose
evidence is still available and whose required approvals are current.

The orchestrator is standard application code. Scheduling uses the deployment platform's
job scheduler or timer, and durable state uses the canonical application database and
queue. Foundry workflows, routines, hosted-agent state, search tools, and persistence are
out of scope.

The portable Agent Spec is the source of truth for mission, tenets, contracts,
capabilities, autonomy, policy, limits, and evaluation. Framework bindings may provide
implementation details but cannot expand those permissions or alter run-result semantics.

## Workflow states

`intake`, `qualification`, `compliance`, `licensing`, `proposal`, `approval`,
`submitted`, `rejected`, `withdrawn`, and `needs-review`.

Every transition records the previous state, next state, actor, reason, input versions,
output references, approval references, and timestamp.

## Failure and recovery

- Tool and model failures retry only when the operation is idempotent.
- Invalid or incomplete output routes to `needs-review`; it never becomes a successful
  result through a silent default.
- A changed source document invalidates dependent results and returns affected stages to
  review.
- Agents cannot bypass a gate, approve their own result, or submit a bid.
- Operators can replay a run using pinned inputs and agent versions without overwriting
  the original audit record.
