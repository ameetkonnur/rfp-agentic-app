# Shared Agent Harness specification

**Status:** Draft v0.1
**API version:** `agentic-bid/v1alpha1`

## Purpose

The Shared Agent Harness is the framework-neutral runtime that loads, validates,
compiles, executes, observes, and governs every portable Agent Spec in the Agentic Bid
Compliance solution.

The harness is common infrastructure. It is not a supervisor LLM and it does not invent
goals, permissions, tools, workflow stages, or approval rules. Those semantics come from
the versioned Agent Spec and application policy.

```text
Scheduler, API, event, or orchestrator
  -> Shared Agent Harness
       -> Agent Spec registry
       -> binding and framework adapter
       -> policy engine
       -> capability broker
       -> model gateway
       -> execution/checkpoint engine
       -> output and evidence validator
       -> approval/work-item integration
       -> audit, telemetry, and evaluation
```

## Supported agent portfolio

The harness must support the complete planned set without agent-specific runtime forks:

| Agent | Execution characteristics the harness must support |
|---|---|
| Ingestion | Scheduled/event runs, source leases, safe fetching, bounded parallel items, snapshots, deduplication, public-signal trust separation |
| Tender Screening | Versioned scoring configuration, deterministic calculations, evidence-backed recommendation, eligibility hard stops |
| Export Classification | Restricted data routing, authoritative references, mandatory abstention, required officer gate |
| Supplier Screening | Entity resolution, source freshness, sanctions/origin holds, exception approval |
| Licence Planning | Approved-upstream dependency, deterministic calendars, invalidation on changed classification or end-use facts |
| Proposal Compliance | Large requirement sets, amendment lineage, evidence authorization, gap preservation, final Bid Director gate |

## Runtime tenets

1. **Spec is authoritative** — execute the pinned Agent Spec, not an adapter's
   interpretation of what the agent should do.
2. **Policy is deterministic** — authorization, limits, trust, evidence, writes, gates,
   and transitions are enforced outside the model.
3. **Capabilities are least privilege** — an agent sees only declared logical
   capabilities bound to narrower-or-equal implementations.
4. **Model is replaceable** — model providers are behind a common gateway and do not own
   workflow state, search, persistence, or authorization.
5. **Every claim is attributable** — material outputs link to evidence and immutable
   source versions.
6. **Humans own consequential decisions** — regulated determinations, exception releases,
   pursue decisions, and final submission remain explicit gates.
7. **Runs are reproducible** — record exact spec, binding, adapter, model, configuration,
   policy, capability, and input versions.
8. **Failure is explicit** — no silent defaults, success-shaped fallbacks, or conversion
   of invalid output to `complete`.
9. **Frameworks are interchangeable** — adapter conformance is judged by portable
   behavior, not internal implementation.
10. **Audit is append-only** — replays and overrides create linked records; they do not
    replace history.

## Scope

### Harness owns

- Agent Spec and binding loading, validation, pinning, and digesting;
- adapter discovery, compilation, invocation, and conformance;
- run admission, identity, state, checkpoints, cancellation, and replay;
- model routing, prompt assembly, structured output, and usage accounting;
- logical capability authorization, invocation, parameter validation, and audit;
- deterministic policy enforcement before model, tool, write, and completion actions;
- evidence validation and source-access checks;
- budgets, deadlines, retries, concurrency, circuit breakers, and kill switches;
- human-gate and work-item creation;
- output validation, persistence hand-off, telemetry, evaluation hooks, and run manifests.

### Harness does not own

- business-specific source connectors or repository implementations;
- canonical RFP business rules that belong in domain services;
- user-interface rendering;
- authority to approve export classifications, supplier exceptions, pursuit, or bids;
- external bid submission;
- secrets or credentials inside Agent Specs;
- framework-specific behavior not representable in the portable contract.

## Required inputs

### Static inputs

- portable Agent Specs and their JSON Schema;
- environment-specific Agent Bindings;
- adapter plug-ins and compatibility manifests;
- logical capability catalogue and implementations;
- model profiles and data-handling compatibility;
- deterministic policy bundles;
- input, output, and evidence schemas;
- evaluation suite references;
- application data classification and retention rules.

### Per-run inputs

- agent ID and semantic version or approved version constraint;
- trigger type and requesting principal;
- workflow, RFP, tenant, and correlation identifiers;
- input payload and immutable input references;
- environment and binding name;
- deadline, priority, and optional narrower budget;
- parent run and causation identifiers when invoked by orchestration;
- authorization context and purpose of use.

The generic request contract is
[`run-request.schema.json`](run-request.schema.json).

## Harness modules

### 1. Spec registry

Responsibilities:

- locate specs by ID/version;
- validate against `agent-spec.schema.json`;
- resolve contract and evaluation references;
- verify semantic version compatibility;
- canonicalize and hash content;
- reject mutable or unapproved production versions;
- expose signed or repository-backed provenance.

The registry returns an immutable `ResolvedAgentSpec`.

### 2. Binding registry

Responsibilities:

- select a binding by environment, agent, and approved adapter;
- validate that every required capability is mapped exactly once;
- ensure optional capabilities degrade only as declared;
- reject secrets embedded in files;
- verify the binding narrows or preserves permissions and limits;
- hash the effective binding.

Production bindings require change control independent of Agent Spec authoring.

### 3. Adapter manager

Implements the
[`AgentSpecAdapter`](../agent-spec/adapter-contract.md) contract:

```text
validate -> compile -> invoke -> describe
```

The manager:

- discovers allow-listed adapter plug-ins;
- verifies adapter version and compatibility;
- caches compiled agents by spec and binding digest;
- isolates adapter exceptions from the harness process boundary where appropriate;
- refuses an adapter lacking a required portable feature;
- runs adapter conformance tests before promotion.

The custom deterministic adapter is the reference behavior.

### 4. Run admission controller

Before a run starts, admission validates:

- agent and binding are enabled for the environment;
- caller may invoke the agent for the RFP, tenant, and purpose;
- requested input satisfies its schema and classification;
- model and capabilities are permitted for the data classification;
- upstream approvals and dependencies are current;
- concurrency, rate, cost, and environment quotas are available;
- kill switches and circuit breakers are clear;
- idempotency key has not already produced a terminal result.

Admission returns `accepted`, `blocked`, or `duplicate`.

### 5. Execution and checkpoint engine

The engine:

- creates a portable run ID and immutable run manifest;
- executes declared phases in order or through the compiled graph;
- maintains portable state separately from framework-native state;
- checkpoints only schema-valid state;
- supports pause, resume, cancel, deadline expiration, and deterministic replay;
- records each phase attempt and transition;
- enforces maximum steps, model calls, tool calls, duration, bytes, and cost;
- prevents a framework from creating undeclared phases or capabilities.

Parallel phases require declared dependencies and bounded fan-out. The harness is
responsible for joining results and classifying partial failure.

### 6. Prompt and instruction compiler

The compiler creates protected model instructions from:

1. platform safety and data-handling policy;
2. harness invariants;
3. Agent Spec mission, tenets, boundaries, and instructions;
4. current phase purpose and output schema;
5. authorized context and evidence;
6. untrusted source content in a clearly delimited data section.

Framework bindings may choose formatting but cannot omit or weaken protected layers.
Prompts never contain secret values. Prompt templates and rendered prompt hashes are
recorded without retaining prohibited content.

### 7. Model gateway

The model gateway is the only harness component that calls an LLM provider.

Required behavior:

- common request/response interface across providers;
- model-profile selection compatible with data classification and region;
- workload identity or secret-reference authentication;
- timeout, retry, rate, token, and cost enforcement;
- structured-output mode when supported;
- response size and content validation;
- usage and latency telemetry;
- policy-controlled fallback models;
- no provider-managed memory as canonical state;
- no provider-native tool that bypasses the capability broker.

Fallback is permitted only when the Agent Spec and policy allow it and the replacement
model meets the same data and evaluation requirements. Fallback is always visible in the
run manifest.

### 8. Capability broker

All external reads and writes pass through logical capability IDs declared in the Agent
Spec.

```text
agent/adapter
  -> invoke capability ID with typed arguments
  -> authorize agent + phase + principal + resource
  -> validate arguments and destination
  -> execute concrete implementation
  -> validate result and classification
  -> record audit event
  -> return typed result
```

The broker supports:

- read, write, and read-write access declarations;
- per-capability schemas and data classifications;
- resource-level authorization;
- destination allow-lists;
- idempotency and optimistic concurrency for writes;
- network and file safety controls;
- timeouts, retries, circuit breakers, and quotas;
- redaction before model exposure;
- side-effect confirmation and human gates where required.

Framework tool registration is generated from broker-approved capabilities. The adapter
never receives direct repository credentials.

### 9. Policy engine

The policy engine evaluates machine-readable rules at these control points:

- run admission;
- context assembly;
- before and after each model call;
- before and after each capability call;
- before checkpointing;
- before any write;
- before status becomes `complete`;
- before a result is consumed by another agent.

Policy categories:

- identity, tenant, role, and purpose-of-use authorization;
- data classification, residency, retention, and model compatibility;
- evidence completeness and source freshness;
- agent autonomy and prohibited decisions;
- trust-tier and source rules;
- capability and destination authorization;
- confidence, abstention, and escalation thresholds;
- human-gate and approval freshness;
- budgets and operational limits;
- workflow transition and downstream-consumption rules.

Policy decisions are structured, versioned, attributable, and append-only.

### 10. Context and evidence manager

The manager:

- resolves only authorized, versioned records;
- retrieves the minimum fields needed for the active phase;
- preserves source IDs, versions, locators, classifications, and confidence;
- separates facts, derived conclusions, assumptions, and unknowns;
- detects stale or invalidated inputs;
- verifies material output fields have resolvable evidence;
- prevents restricted evidence from leaking into broader output or telemetry;
- produces an evidence manifest for downstream agents and human review.

Vector retrieval may assist discovery but cannot replace authoritative source identity or
evidence lineage.

### 11. Output validator and decision normalizer

Completion requires:

- output parses against the Agent Spec output schema;
- status and decision codes are portable and allowed;
- required evidence resolves and is authorized;
- confidence is in range and meets policy;
- issues and required gates are explicit;
- prohibited decisions or writes are absent;
- all claimed side effects have verified capability results;
- no stale dependency invalidates the result.

Invalid output may be retried within policy, then becomes `failed` or `needs-review`.
Narrative text is never parsed to determine workflow state.

### 12. Human-gate and work-item service

The harness creates approval requests and review work items but does not approve them.

It supports:

- role-based gate definitions from Agent Specs;
- evidence packages and decision context;
- due dates, severity, assignment, and escalation;
- approve, reject, request-changes, release-hold, and expire outcomes;
- conditional approvals and expiry;
- staleness when material inputs change;
- pause and resume of dependent runs;
- separation of duties and prevention of self-approval.

Export classification always requires an Export-Control Officer decision. Supplier holds
require an authorized release. Final proposal readiness requires Bid Director approval.

### 13. Persistence and transaction coordinator

The harness does not directly mutate arbitrary domain tables. It invokes typed
application commands through the capability broker.

Harness-owned stores include:

- run manifest and status;
- phase attempts and checkpoints;
- model and capability call ledger;
- policy decisions;
- effective manifest;
- adapter trace references;
- usage and cost facts;
- evaluation and conformance references.

Domain writes and the run ledger use an outbox or equivalent pattern so business state,
events, and audit records do not silently diverge.

### 14. Event and orchestration integration

The harness accepts invocations from schedulers, APIs, queues, or the application
orchestrator and emits portable events:

- `AgentRunAccepted`, `AgentRunStarted`, `AgentPhaseCompleted`;
- `AgentRunPaused`, `AgentRunResumed`, `AgentRunBlocked`;
- `AgentRunNeedsReview`, `AgentRunFailed`, `AgentRunCompleted`;
- `CapabilityInvocationRecorded`, `PolicyDecisionRecorded`;
- `ApprovalRequested`, `InputInvalidated`, `AgentRunCancelled`.

The application orchestrator owns cross-agent sequencing and canonical RFP workflow
transitions. The harness executes one pinned Agent Spec per run. A run may create child
runs only through the orchestrator and an explicit policy.

### 15. Telemetry and audit

Every signal includes tenant, environment, agent ID/version, spec digest, binding digest,
adapter, model profile, run ID, workflow/RFP ID, phase, and correlation ID where allowed.

Required measures:

- run count, status, queue time, duration, and retries;
- phase latency and failure;
- model calls, tokens, cost, throttling, and fallback;
- capability calls, denied calls, latency, and side effects;
- evidence completeness and stale-input rate;
- human-review and approval rates;
- policy blocks, prompt-injection indicators, and gate-bypass attempts;
- adapter/version comparison and evaluation drift.

Logs must exclude secrets and unnecessary sensitive content. Audit records retain hashes
and references when content retention is prohibited.

### 16. Evaluation and release manager

The harness:

- discovers the suite declared by the Agent Spec;
- runs schema, policy, safety, adapter-conformance, and agent-quality tests;
- pins datasets, evaluator versions, spec, binding, adapter, model, and configuration;
- compares candidate and approved versions;
- prevents promotion when any release gate fails;
- supports shadow, canary, and rollback states;
- continuously samples production runs where permitted.

Agent-specific quality belongs to the Agent Spec suite. Cross-agent harness tests include
authorization, budgets, output validity, evidence, prompt injection, replay, approvals,
and adapter equivalence.

### 17. Operations control plane

Operators require:

- global, environment, agent, binding, model, and capability kill switches;
- enable/disable and approved-version controls;
- queue and run inspection;
- pause, resume, cancel, replay, and quarantine;
- circuit-breaker status and reset;
- budget and quota configuration;
- adapter/model rollout and rollback;
- audit search and evidence-preserving incident export;
- health, readiness, and dependency endpoints.

Administrative operations require strong identity, least privilege, and full audit.

## Portable run lifecycle

```text
requested
  -> admitted | blocked | duplicate
  -> compiling
  -> queued
  -> running
       -> phase running
       -> capability/model/policy events
       -> checkpoint
       -> paused for gate or review
  -> complete | needs-review | blocked | failed | cancelled | expired
```

A `complete` run means the portable output is valid and all harness policies passed. It
does not imply a regulated decision is human-approved unless the output explicitly
references a current approval.

## Agent-specific harness requirements

### Ingestion

- recurring/manual trigger metadata;
- per-source lease and cursor;
- network-safe fetch broker;
- immutable source snapshots;
- bounded item fan-out;
- trust-tier policy and public-signal separation;
- exact/fuzzy identity handling and amendment invalidation.

### Tender Screening

- versioned scoring configuration;
- deterministic scoring function capability;
- hard eligibility exclusions;
- historical evidence retrieval;
- explanation-to-factor consistency checks;
- pursue recommendation without approval authority.

### Export Classification

- restricted technical-data labels;
- model-profile compatibility by classification;
- current regulatory source validation;
- mandatory abstention for insufficient parameters;
- required Export-Control Officer gate;
- prevention of downstream approved status without that decision.

### Supplier Screening

- identity and alias resolution;
- time-sensitive screening-source freshness;
- potential-match holds;
- ownership graph and origin evidence;
- exception-release gate;
- no automatic substitution of suppliers.

### Licence Planning

- dependency on current approved classification;
- deterministic calendar/time-zone service;
- configurable authority lead times;
- invalidation on destination, end-user, end-use, product, or approval change;
- milestone and evidence-owner work-item creation.

### Proposal Compliance

- high-volume requirement and evidence retrieval;
- amendment-aware requirement lineage;
- field/document-level authorization;
- preservation of mandatory gaps and caveats;
- stale approval/evidence detection;
- required Bid Director gate before submission readiness.

## Configuration

The harness configuration schema is
[`harness-config.schema.json`](harness-config.schema.json), with an example in
[`harness.config.example.yaml`](harness.config.example.yaml).

Configuration contains references to secrets and infrastructure, never secret values.
Environment configuration may narrow Agent Spec limits, but cannot increase them.

## Security boundaries

- Workload identity for the harness; delegated user context where business authorization
  depends on the caller.
- Separate identities or connections for high-risk capabilities where practical.
- Secret manager references only.
- Egress allow-lists and private endpoints where required.
- Uploaded and retrieved files scanned and extracted outside model execution.
- SSRF, DNS rebinding, redirect, archive, parser, and decompression-bomb controls.
- Untrusted content clearly separated from instructions.
- Framework-native tools, memory, search, or persistence disabled unless routed through
  the harness contract.
- Restricted data cannot be sent to an incompatible model, evaluator, log, or trace.
- Side-effecting capabilities require server-side authorization and idempotency.

## Reliability requirements

- Stateless harness workers with durable external run state.
- At-least-once delivery with idempotent admission and writes.
- Per-run and per-resource leases for concurrency control.
- Bounded retries with classified transient errors.
- Dead-letter/quarantine for repeated or policy-sensitive failure.
- Graceful shutdown with checkpoint or safe cancellation.
- Backpressure when dependencies or review queues are unhealthy.
- Recovery point and recovery time objectives defined for run and audit stores.
- No run reports success when audit or required domain persistence fails.

## Deployment model

The harness should be packaged as:

- a stateless worker/API container;
- a durable relational run/audit store;
- a queue for run and phase work;
- object storage for permitted artifacts and manifests;
- external scheduler/event sources;
- pluggable model, capability, adapter, policy, and telemetry providers.

The first deployment may combine API and worker roles, but contracts should preserve
later horizontal scaling. Agent framework SDKs remain optional adapter dependencies, not
core harness dependencies.

## Minimum viable harness

The first deployable slice requires:

1. Spec and binding registries with schema validation and digests.
2. Custom deterministic adapter.
3. Run admission, state, cancellation, and idempotency.
4. Model gateway with one provider profile.
5. Capability broker with typed read/write calls.
6. Deterministic policy checks for autonomy, capabilities, evidence, writes, and limits.
7. Input/output validation.
8. Run, model, capability, policy, and evidence audit records.
9. Review work-item creation.
10. OpenTelemetry-compatible logs, metrics, and traces.
11. Ingestion Agent support and its conformance suite.

Human approval pause/resume, alternative framework adapters, continuous evaluation, and
cross-agent orchestration can follow, but the interfaces must exist from the start.

## Acceptance criteria

The harness is ready for production pilot when:

- all production Agent Specs and bindings validate;
- an adapter cannot expand permissions or bypass policy;
- undeclared capabilities and invalid destinations are denied;
- restricted inputs cannot route to an incompatible model;
- invalid output never becomes `complete`;
- material claims without evidence fail or require review;
- human gates cannot be self-approved or bypassed;
- every completed run has a reproducible effective manifest;
- replay with pinned inputs produces equivalent portable decisions where determinism is
  expected;
- kill switches, cancellation, retry, quarantine, and recovery are tested;
- adapter conformance passes for every enabled framework;
- no critical or high-severity security test remains open.
