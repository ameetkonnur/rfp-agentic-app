# Agent Spec adapter contract

An adapter translates a portable Agent Spec into a framework-native runtime without
changing its semantics.

## Required interface

```text
AgentSpecAdapter
  validate(spec, binding) -> ValidationReport
  compile(spec, binding) -> CompiledAgent
  invoke(compiledAgent, runInput, runContext) -> PortableRunResult
  describe(compiledAgent) -> EffectiveAgentManifest
```

## `validate`

Validation must:

- validate the core spec against `agent-spec.schema.json`;
- resolve input, output, and capability references;
- reject unsupported required features;
- verify the binding does not expand permissions or limits;
- verify every required capability has exactly one approved implementation;
- verify model and tool credentials are references, not secret values;
- calculate immutable spec and binding digests.

Warnings cannot be used for unsupported security or output-contract features.

## `compile`

Compilation maps portable concepts to framework-native constructs:

| Portable concept | Adapter responsibility |
|---|---|
| `mission`, `tenets`, `instructions` | Render protected system/developer instructions |
| `capabilities` | Bind logical IDs to approved tools or application functions |
| `execution.phases` | Build graph, workflow, state machine, or controlled loop |
| `inputContract` | Validate before invocation |
| `outputContract` | Enforce structured output and post-validate |
| `policies` | Install deterministic pre-tool, post-tool, and pre-write enforcement |
| `limits` | Configure application-side budgets, timeouts, and concurrency |
| `escalation` | Produce portable `blocked` or `needs-review` results and work items |
| `evaluation` | Attach the shared conformance and quality suite |

Security controls must remain application-side even when a framework offers similar
middleware.

## `invoke`

Invocation must:

1. pin the spec, binding, model, configuration, and input versions;
2. create a framework-independent run identifier;
3. enforce limits outside the model;
4. record capability calls using logical capability IDs;
5. return the portable run-result contract;
6. preserve framework trace identifiers as optional implementation metadata;
7. never convert an invalid or incomplete framework result into `complete`.

## Effective manifest

`describe` returns the effective runtime for audit and conformance review:

```json
{
  "agentId": "ingestion",
  "agentSpecVersion": "0.1.0",
  "specDigest": "sha256:...",
  "adapter": "langgraph",
  "adapterVersion": "1.0.0",
  "bindingDigest": "sha256:...",
  "model": "provider/model-deployment",
  "capabilities": [
    {
      "id": "source.fetch",
      "implementation": "safe-http-fetcher",
      "permissions": ["read"]
    }
  ]
}
```

## Capability binding rules

- Core specs reference semantic IDs such as `source.fetch`, `source.snapshot`,
  `rfp.find-candidates`, and `review.create`.
- Binding files map those IDs to concrete application functions, MCP tools, HTTP clients,
  or framework tools.
- The implementation validates all parameters independently of the model.
- Adapters expose only capabilities declared by the spec.
- Missing optional capabilities degrade only through behavior explicitly defined in the
  spec.
- An adapter cannot bind a read capability to a write-capable implementation unless the
  write operation is technically blocked.

## Framework examples

### Custom state-machine adapter

Maps execution phases to ordinary application functions and invokes the model only for
declared reasoning phases. This is the reference implementation because it has the
smallest semantic gap.

### LangGraph adapter

Maps phases to graph nodes, portable state to typed graph state, escalation to terminal or
human-review nodes, and application checkpoints to the selected checkpointer.

### Microsoft Agent Framework adapter

Maps phases to workflow executors or agent invocations, capabilities to approved tools,
and portable run results to the shared output contract.

Framework adapters are optional packages. The application and Agent Spec do not import
them.

## Conformance suite

Every adapter must pass:

- schema-validation fixtures;
- capability allow/deny cases;
- policy and budget enforcement cases;
- prompt-injection fixtures;
- invalid structured-output cases;
- blocked and needs-review cases;
- deterministic replay metadata checks;
- equivalent decision-code tests across adapters;
- evidence completeness checks;
- attempts by bindings to expand permissions.

An adapter is conforming only when externally observable results meet the same assertions
as the reference custom adapter.
