# Initial data model

The demo currently runs in memory. `data/schema.sql` is the first normalized persistence
model for replacing sample objects with a database without changing the portal concepts.

The canonical production-oriented structure, including agent read/write ownership,
evidence lineage, workflow transitions, approvals, and dashboard projections, is defined
in [`../../specs/data-structure.md`](../../specs/data-structure.md).

## Core relationships

```mermaid
erDiagram
  TENDERS ||--o{ TENDER_UPDATES : records
  TENDERS ||--o{ AGENT_RUNS : executes
  TENDERS ||--o{ TENDER_REGULATIONS : governed_by
  REGULATIONS ||--o{ TENDER_REGULATIONS : applies_to
  TENDERS ||--o{ TENDER_PRECEDENTS : compared_with
  HISTORICAL_PROJECTS ||--o{ TENDER_PRECEDENTS : informs
  TENDERS ||--o{ TENDER_RISKS : has
  TENDERS ||--o{ LICENCE_REQUIREMENTS : requires
  TENDERS ||--o{ TENDER_COMPETITORS : may_face
  COMPETITORS ||--o{ TENDER_COMPETITORS : considered_for
  ORGANIZATIONS ||--o{ TENDERS : supplies
```

## Design choices

- A tender holds its current stage and primary dates; the audit trail is in `tender_updates`.
- Every automated execution is an `agent_run` with versioned inputs, output JSON, status,
  timing, and human-gate requirement.
- Regulations, historical precedents, risks, licences, and competitors are independent
  records so their evidence and status can evolve.
- Potential competitors default to `confirmed_bidder = 0`. The demo infers them from
  public market positioning and never presents them as confirmed participation.
- Indicative schedule values retain confidence fields so sourced dates are distinguishable
  from agent estimates.

SQLite syntax is used for the local starting point. The entity boundaries map directly to
Azure SQL or PostgreSQL if the demo later gains an API and persistent backend.
