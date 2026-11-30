# ADR-0005: Scale, concurrency and scope (deliberate limits)

Status: accepted

## Context
The system supports a small bid team working on a modest number of large, high-value tenders (tens to low hundreds in flight, not millions). Users are few and mostly work one tender at a time.

## Decisions
- **Sized for the real workload.** One portal instance, one PostgreSQL server, 1 replica per agent app. No sharding, queues, caching layers or autoscaling rules.
- **Concurrency is limited by design.** Agents run on a schedule; overrides and decisions are last-write-wins with an audit trail. No optimistic locking, pool tuning or load tests were done.
- **Not a multi-industry SaaS.** A generic rule engine was considered and rejected: rules, eligibility and compliance gates here are defence-specific (export control, sanctions, security of supply, offset), and generalizing them would add a rules language, tenancy and configuration cost without serving the real users. Behaviour stays in per-agent specs and code that a domain owner can read.
- **Modular where it is cheap:** agent specs, the agent registry, the model backend and agent hosts are replaceable, so a different industry would mean new specs and gates, not a new platform.

## Known limits (A5)
- Not validated for high volume or many concurrent users; intake and lists load whole result sets, and the portal keeps some state in process.
- Single instance, so a restart pauses scheduled agents until it comes back.
- Cost and latency were measured only on the current data (about 4 s per remote agent call).

## If the workload grows
Add a job queue and worker replicas for agent runs, paging on the list APIs, database indexes and a connection pool, then load-test before raising replica counts. Multi-tenancy would be a separate decision, not an extension of this one.

## Linked
ADR-0002 (hosting topology), ADR-0004 (private network and access control).
