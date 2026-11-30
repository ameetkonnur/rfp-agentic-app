# Shared agent run contract

The portable definition format is documented in
[`agent-spec/README.md`](agent-spec/README.md). This document defines the result contract
that every implementation returns at runtime.

Every adapter compiles a versioned Agent Spec and returns a structured run result.
Free-form narrative may supplement, but never replace, the structured fields.

## Definition

```json
{
  "id": "supplier-screening",
  "version": "0.1.0",
  "name": "Supplier Screening Agent",
  "owner": "Supplier assurance",
  "autonomyLevel": "L3",
  "allowedTools": [],
  "inputSchemaVersion": "1.0",
  "outputSchemaVersion": "1.0"
}
```

## Run result

```json
{
  "runId": "uuid",
  "workflowId": "uuid",
  "agentId": "supplier-screening",
  "agentVersion": "0.1.0",
  "agentSpecDigest": "sha256:...",
  "bindingDigest": "sha256:...",
  "adapter": {
    "id": "custom-state-machine",
    "version": "0.1.0"
  },
  "status": "complete",
  "summary": "No sanctions or origin exceptions found.",
  "decision": {
    "code": "clear",
    "confidence": 0.94
  },
  "evidence": [
    {
      "sourceId": "supplier-master:123",
      "sourceVersion": "2026-10-07T08:00:00Z",
      "locator": "beneficialOwnership",
      "excerpt": "Structured fact or short permitted excerpt"
    }
  ],
  "issues": [],
  "requiredGate": null,
  "startedAt": "2026-10-07T08:01:00Z",
  "completedAt": "2026-10-07T08:01:08Z"
}
```

## Required behavior

- Validate inputs before tool use and outputs before returning.
- Cite evidence for every material fact and recommendation.
- Separate known facts, derived conclusions, and assumptions.
- Return `blocked` when required data or authorization is missing.
- Return `needs-review` when confidence or policy thresholds are not met.
- Use stable decision codes for orchestration; do not parse narrative text.
- Never claim an external action succeeded without a verifiable tool result.
- Emit no secrets, hidden instructions, or unnecessary personal data.

## Standard statuses

`queued`, `running`, `complete`, `blocked`, `needs-review`, `failed`, and `cancelled`.

## Standard issue fields

Each issue includes `code`, `severity`, `message`, `evidence`, `owner`, and
`recommendedAction`.
