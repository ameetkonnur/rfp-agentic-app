# Application data structure

**Status:** Draft v0.1
**Scope:** Canonical metadata, workflow tracking, agent interactions, human decisions, and
dashboard projections for the Agentic Bid Compliance application.

## Design intent

The application uses one canonical RFP record and append-only operational records around
it. Agents do not pass private copies of an RFP between themselves. They read authorized,
versioned records and write structured results linked to the same RFP, workflow, source,
and evidence identifiers.

Dashboards read the canonical entities and purpose-built projections. They do not infer
business state from agent narrative, prompts, or chat history.

## Data domains

| Domain | Purpose | Primary records |
|---|---|---|
| RFP portfolio | Identity, commercial metadata, dates, ownership, and current state | `rfp`, `organization`, `rfp_party` |
| Source and evidence | Original notices, files, amendments, extracted facts, and lineage | `source_document`, `source_version`, `evidence_item` |
| Discovery leads | Public-web signals that are not yet authoritative RFPs | `potential_opportunity` |
| Requirements | Atomic tender requirements and response coverage | `requirement`, `requirement_response` |
| Workflow | Current stage plus an immutable transition history | `workflow_instance`, `workflow_transition`, `work_item` |
| Agent operations | Versioned runs, inputs, outputs, issues, and tool activity | `agent_definition`, `agent_run`, `agent_result`, `agent_issue` |
| Decisions and approvals | Human gates, decisions, overrides, and expiry | `approval_request`, `approval_decision` |
| Compliance | Classification, suppliers, licences, risks, and controls | `classification_assessment`, `supplier_assessment`, `licence_plan`, `risk` |
| Bid delivery | Proposal evidence, readiness, submission, and outcome | `proposal_status`, `submission`, `project_outcome` |
| Analytics | Stable dashboard dimensions, facts, and snapshots | `portfolio_snapshot`, `agent_kpi_snapshot`, dashboard views |

## Identity and versioning rules

- Every business record uses a stable UUID. External identifiers are attributes, not
  primary keys.
- Every record includes `created_at`, `created_by`, `updated_at`, and `version`.
- Agent-produced records also include `agent_run_id`, `agent_version`, and
  `source_version_ids`.
- Material source changes create a new `source_version`; they do not overwrite the prior
  content.
- Decisions, transitions, runs, and approvals are append-only. Corrections are new records
  linked with `supersedes_id`.
- Timestamps are stored in UTC. User interfaces render the viewer's configured time zone.
- Enumerations use stable machine codes and separate display labels.

## Canonical entities

### `rfp`

One record per distinct procurement opportunity.

| Field | Type | Required | Meaning |
|---|---|---:|---|
| `id` | UUID | Yes | Internal stable identifier |
| `external_reference` | String | No | Authority or portal reference |
| `title` | String | Yes | Current official title |
| `status` | Enum | Yes | `active`, `submitted`, `won`, `lost`, `withdrawn`, `archived` |
| `current_stage` | Enum | Yes | Current orchestrated workflow stage |
| `source_type` | Enum | Yes | `autonomous`, `manual`, `integration` |
| `procurement_framework` | String | Yes | EU, NATO, national, or other framework |
| `issuing_authority_id` | UUID | No | Link to `organization` |
| `region_codes` | String array | Yes | Applicable countries or market regions |
| `published_at` | Timestamp | No | Publication time from evidence |
| `response_due_at` | Timestamp | Yes | Bid deadline |
| `delivery_start_at` | Timestamp | No | Sourced or estimated delivery start |
| `estimated_value` | Decimal | No | Commercial value |
| `currency_code` | String | No | ISO 4217 code |
| `fit_score` | Decimal | No | Current approved screening score |
| `business_owner_id` | UUID | No | Accountable bid owner |
| `security_classification` | Enum | Yes | Data handling classification |
| `created_at` | Timestamp | Yes | Record creation |
| `updated_at` | Timestamp | Yes | Most recent material update |
| `version` | Integer | Yes | Optimistic concurrency version |

### `organization` and `rfp_party`

`organization` stores authorities, customers, suppliers, partners, competitors, and end
users. `rfp_party` relates an organization to an RFP with a role, validity period, source,
and confidence. Potential competitors must remain explicitly unconfirmed until supported
by evidence.

### `source_document` and `source_version`

`source_document` identifies a logical notice, amendment, attachment, uploaded file, or
reference dataset. `source_version` preserves each retrieved version with:

- retrieval time, source URL or repository locator, MIME type, language, and hash;
- malware-scan and extraction status;
- storage location and authorization label;
- relationship to a prior version or amendment;
- effective and expiry dates when applicable.

Agents cite a `source_version`, never only a mutable URL.

### `potential_opportunity`

A public-web or other low-trust discovery signal that may lead to an RFP. It stores the
signal title, source citations, themes, geography, relevance score, explicit inferences,
unknowns, suggested authoritative sources, expiry, and review status.

It is intentionally separate from `rfp`. Promotion requires an approved authoritative
source or a recorded human confirmation.

### `evidence_item`

An atomic fact or permitted excerpt extracted from a source version.

```json
{
  "id": "uuid",
  "rfp_id": "uuid",
  "source_version_id": "uuid",
  "evidence_type": "deadline",
  "locator": "page 14, section 3.2",
  "value": "2027-09-30T15:00:00Z",
  "value_type": "timestamp",
  "confidence": 0.99,
  "extracted_by_run_id": "uuid",
  "review_status": "accepted"
}
```

Material fields on `rfp` should reference the evidence item that supports their current
value.

### `requirement`

One atomic requirement per record, linked to its exact source location and amendment.

| Field | Meaning |
|---|---|
| `id`, `rfp_id` | Stable identity and parent RFP |
| `parent_requirement_id` | Optional hierarchy |
| `code` | Source identifier or generated stable code |
| `text` | Normalized requirement text |
| `requirement_type` | Eligibility, technical, commercial, security, submission, or other |
| `mandatory` | Whether failure can disqualify the bid |
| `owner_id` | Accountable person or team |
| `due_at` | Internal completion deadline |
| `source_version_id`, `locator` | Evidence lineage |
| `status` | `unassessed`, `covered`, `gap`, `not_applicable`, `needs_review` |
| `superseded_by_id` | Amendment lineage |

`requirement_response` links the requirement to response text, evidence, responsible
owner, review state, and approval state.

### `workflow_instance`, `workflow_transition`, and `work_item`

`workflow_instance` holds the current orchestrated state for an RFP. Every state change
creates a `workflow_transition` containing:

- previous and next stage;
- transition reason code;
- triggering run, user, or integration;
- policy version and gate references;
- timestamp and correlation identifier.

`work_item` is the actionable queue record shown to people and agents. It contains owner,
priority, due date, status, blocking dependencies, and the RFP context needed to complete
the task.

### `agent_definition`, `agent_run`, and `agent_result`

`agent_definition` versions the agent's identity, owner, instructions, allowed tools,
input/output schemas, autonomy level, and evaluation policy.

`agent_run` records one execution:

| Field | Meaning |
|---|---|
| `id`, `rfp_id`, `workflow_id` | Correlation identifiers |
| `agent_definition_id`, `agent_version` | Exact implementation version |
| `status` | `queued`, `running`, `complete`, `blocked`, `needs_review`, `failed`, `cancelled` |
| `input_snapshot_id` | Immutable input manifest |
| `model_deployment` | Auditable model/deployment identifier |
| `started_at`, `completed_at` | Runtime timing |
| `token_usage`, `cost_amount` | Operational metering |
| `error_code` | Stable failure code |
| `supersedes_run_id` | Replay or correction lineage |

`agent_result` stores schema-valid decision codes, confidence, summary, output payload,
and required gate. `agent_issue` stores each discrete risk, gap, or exception with
severity, owner, evidence links, and recommended action.

Prompts and narrative are not used as workflow state.

### `approval_request` and `approval_decision`

An approval request names the decision, requested role, scope, supporting agent result,
expiry, and current state. A decision records the approving user, outcome, rationale,
conditions, timestamp, and the versions of data reviewed.

Approvals become stale when a material input changes. Staleness is recorded; the old
decision is never deleted.

### Compliance records

- `classification_assessment` — jurisdiction, item, candidate control entry,
  recommendation, technical evidence, confidence, and approval status.
- `supplier_assessment` — supplier, screened identities, ownership, origin, sources,
  disposition, matches, source freshness, and exception gate.
- `licence_plan` — approved classification reference, route, authority, lead-time
  assumptions, milestones, evidence requirements, owners, and schedule status.
- `risk` — category, severity, likelihood, impact, evidence, mitigation, owner, due date,
  and lifecycle state.

### Bid delivery records

`proposal_status` is the current aggregate readiness record derived from requirements,
evidence, risks, and approvals. `submission` records the approved package version,
destination, authorized submitter, verifiable external receipt, and submission timestamp.
`project_outcome` captures won/lost/withdrawn results and delivery lessons for future
screening.

## Agent read/write ownership

Agents write only their owned result records. The orchestrator validates those results
and performs canonical state transitions.

| Agent | Reads | Writes | Must not write |
|---|---|---|---|
| Ingestion | Source documents, existing RFP identity candidates | Source versions, evidence items, draft RFP metadata, duplicate/amendment links | Fit, classifications, approvals |
| Tender Screening | RFP metadata, requirements, strategy, capacity, historical outcomes | Screening result, fit factors, eligibility issues, recommendation | Canonical stage, regulated decisions |
| Export Classification | Product facts, destination/end use, regulatory sources | Classification assessment and officer approval request | Approved classification or licence |
| Supplier Screening | Party identity, ownership, origin, sanctions and tender rules | Supplier assessment, matches, issues, hold/review request | Supplier master or exception approval |
| Licence Planning | Approved classification, dates, evidence requirements | Licence plan, milestones, schedule risks, work items | Classification or authority status |
| Proposal Compliance | Requirements, responses, evidence, approved results, amendments | Requirement coverage, proposal status, gaps, Bid Director request | Approval or external submission |
| Orchestrator | Validated results, policies, approvals, workflow state | Workflow transitions, work items, invalidation events | Agent-owned analysis |
| Human approver | Evidence package and requested decision | Approval decision, conditions, override rationale | Prior audit records |

Canonical `rfp` fields such as current stage and approved fit score are updated through an
orchestrator command that references the supporting run or approval. Agents do not update
those fields directly.

## Dashboard projections

Dashboards should query stable projections built from the canonical records. Suggested
views are:

### `portfolio_dashboard_v`

One row per active RFP with stage, owner, deadline, value, fit score, readiness, open risk
count, pending approvals, last material update, and source freshness.

Supports portfolio KPIs, funnel counts, value by stage, deadlines, and work-queue filters.

### `rfp_decision_brief_v`

One row or document per RFP containing current facts plus nested references to applicable
requirements, regulations, precedent, risks, supplier assessments, licence plans, and
competition assumptions.

Supports the selected-RFP detail panel. Every displayed conclusion retains evidence and
confidence.

### `agent_operations_v`

Aggregates runs by agent version, status, queue age, duration, cost, failure code,
confidence, and human-review rate.

Supports the agent control-plane cards, health monitoring, and evaluation drift alerts.

### `approval_queue_v`

Lists pending and stale approvals with RFP, requested role, decision type, severity,
requested time, due time, and underlying result.

Supports Export-Control Officer and Bid Director queues.

### `compliance_readiness_v`

Aggregates mandatory requirements, evidence coverage, active holds, licence critical
path, unresolved high risks, and final approval status.

Supports readiness percentages and prevents a narrative-only "green" status.

### Snapshot facts

Daily `portfolio_snapshot` and `agent_kpi_snapshot` facts preserve historical movement.
Without snapshots, dashboards can show current state but cannot reliably explain stage
velocity, ageing, forecast changes, or agent performance over time.

## Event and invalidation model

The application emits domain events such as:

- `RfpCreated`, `SourceVersionAdded`, `RequirementSuperseded`;
- `PotentialOpportunityCreated`, `PotentialOpportunityPromoted`, `PotentialOpportunityExpired`;
- `AgentRunCompleted`, `AgentRunBlocked`, `IssueRaised`;
- `ApprovalRequested`, `ApprovalGranted`, `ApprovalRejected`, `ApprovalStale`;
- `WorkflowTransitioned`, `WorkItemCreated`, `SubmissionRecorded`.

When an amendment or master-data change arrives, an invalidation service finds dependent
evidence, results, plans, and approvals. Affected records are marked stale and new work
items are created. Historical records remain queryable.

## Access and data classification

Every source, evidence item, result, and attachment carries a classification and access
policy. Authorization is evaluated at read time and before tool execution. Dashboard
projections must preserve row-level and field-level security rather than copying
restricted content into a broadly accessible cache.

## Relationship to the current mockup

The current SQLite starting point is in
[`../mockup/data/schema.sql`](../mockup/data/schema.sql). It already models RFPs as
`tenders`, updates, agent runs, regulations, historical projects, risks, licence
requirements, organizations, and competitors.

The production-oriented model in this document adds the missing structures needed for
safe multi-agent read/write behavior:

1. source documents, immutable versions, and field-level evidence;
2. atomic requirements and proposal responses;
3. workflow instances, transitions, and work queues;
4. versioned agent definitions, structured results, and issues;
5. explicit approval requests and decisions with staleness;
6. supplier and classification assessment records;
7. submission receipts and historical dashboard snapshots.

These additions can be introduced incrementally while retaining the mockup's current
entity names at the user-interface boundary.
