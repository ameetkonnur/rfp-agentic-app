# Portable Agent Spec

**Status:** Draft `agentic-bid/v1alpha1`

The Agent Spec is the framework-neutral source of truth for an agent's identity, mission,
tenets, autonomy, inputs, outputs, capabilities, policies, evidence requirements, and
evaluation gates.

Frameworks are implementation details. An adapter reads the same spec and constructs the
equivalent runtime for Microsoft Agent Framework, LangGraph, a custom state machine, or
another supported implementation.

All adapters run inside the common
[Shared Agent Harness](../harness/README.md), which supplies the runtime controls shared
by every agent.

## Design principles

1. **Semantic, not procedural** — the spec declares what the agent must accomplish and
   preserve. It does not embed framework classes, graph nodes, decorators, or SDK calls.
2. **Portable contracts** — inputs, outputs, decision codes, evidence, and failure
   semantics remain identical across adapters.
3. **Least capability** — tools are referenced by logical capability identifiers. The
   adapter binds them to approved implementations.
4. **Policy before prompt** — hard boundaries and write permissions are machine-readable
   and enforced outside the model.
5. **Versioned and replayable** — every run records the exact Agent Spec, binding,
   configuration, model, and input versions.
6. **Testable conformance** — adapters must pass the same contract, policy, and evaluation
   suite before they can run the agent.

## File layout

```text
specs/
  agent-spec/
    agent-spec.schema.json
    adapter-contract.md
    README.md
  agent-definitions/
    ingestion.agent.yaml
  bindings/
    custom/
      ingestion.binding.example.yaml
    langgraph/
      ingestion.binding.example.yaml
    microsoft-agent-framework/
      ingestion.binding.example.yaml
```

The core Agent Spec is portable. Binding files are optional deployment overlays and are
the only place where framework-specific names may appear.

## Core versus binding

### Core Agent Spec

Defines:

- stable identity and semantic version;
- mission, outcomes, and tenets;
- autonomy and prohibited decisions;
- typed input and output contracts;
- logical capabilities and permissions;
- execution phases and invariants;
- evidence, confidence, and escalation rules;
- operational limits and evaluation gates.

### Framework binding

Defines:

- selected adapter and adapter version;
- model/provider deployment;
- logical capability to concrete tool mapping;
- checkpointer, queue, storage, and telemetry implementations;
- framework-specific runtime options.

A binding may narrow permissions or limits. It cannot expand the Agent Spec's autonomy,
allowed writes, hosts, tools, or policy boundaries.

## Lifecycle

```text
load spec
  -> validate schema and references
  -> resolve environment binding
  -> verify binding is a policy-preserving subset
  -> compile runtime representation
  -> run conformance tests
  -> execute with immutable spec and binding digests
  -> validate result against portable output contract
  -> persist run lineage
```

## First conforming definition

[`../agent-definitions/ingestion.agent.yaml`](../agent-definitions/ingestion.agent.yaml)
is the first machine-readable Agent Spec. The narrative
[`../agents/ingestion-agent.md`](../agents/ingestion-agent.md) explains its architecture
and operating model.

## Portability boundary

The following must produce equivalent externally observable behavior in every adapter:

- accepted and rejected inputs;
- logical capability permissions;
- decision and status codes;
- output structure and evidence requirements;
- escalation and human-gate behavior;
- retry and failure classification;
- budget ceilings;
- policy and evaluation outcomes.

Internal graph shape, prompt rendering, middleware composition, checkpoint technology,
and SDK APIs may differ.
