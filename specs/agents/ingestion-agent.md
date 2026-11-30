# Ingestion Agent

**Status:** Implementation plan v0.2
**Autonomy:** L4 for discovery and intake; no autonomous pursuit or regulated decisions

The machine-readable, framework-neutral definition is
[`../agent-definitions/ingestion.agent.yaml`](../agent-definitions/ingestion.agent.yaml).
Adapters compile that definition for a custom state machine, LangGraph, Microsoft Agent
Framework, or another supported runtime without changing its policies or contracts.

## Recommendation

Build the first release as a **scheduled ingestion workflow**, not as an unconstrained
agent that continuously browses.

A deterministic scheduler starts an idempotent run every two to four hours. The workflow
uses code for fetching, limits, deduplication, persistence, and state transitions, and
uses an LLM only for tasks that benefit from reasoning: relevance classification,
metadata extraction from irregular text, summarization, and query expansion.

The workflow has two discovery lanes:

1. **Trusted-source lane** — scans configured procurement websites, feeds, and APIs. A
   sufficiently grounded result may create or update an RFP candidate automatically.
2. **Public-web lane** — searches general public news for signals about forthcoming or
   active tenders. It creates a `potential_opportunity` lead only. It cannot promote the
   lead to a trusted RFP unless it finds an authoritative source or a person confirms it.

This preserves useful autonomy while keeping the trust boundary explicit.

## Does a harness agent make sense?

A harness is useful, but the harness should be the **runtime and workflow shell**, not a
second LLM that decides when and how to crawl.

The harness owns:

- schedule and manual dispatch;
- source configuration and credentials;
- checkpoints and incremental cursors;
- retries, timeouts, rate limits, and budgets;
- safe fetch and content extraction;
- idempotency, deduplication, and persistence;
- agent invocation with a bounded input package;
- schema validation, policy checks, telemetry, and kill switches.

For this ingestion use case, an open-ended harness agent adds little value and increases
cost and unpredictability. Use explicit workflow nodes and allow the ingestion agent to
reason only inside the `classify`, `extract`, and `summarize` nodes.

## Framework choice

### Recommended application structure

Do not use Foundry workflows, routines, hosted-agent orchestration, or a Foundry-specific
agent framework for the first release.

Implement the ingestion capability as a normal application service with explicit
components:

- scheduler;
- source connector registry;
- safe HTTP fetch and extraction service;
- programmatic workflow runner;
- deduplication and amendment service;
- policy and schema validator;
- repository and transaction layer;
- LLM model adapter;
- telemetry and operations endpoints.

The workflow should be ordinary Python or TypeScript code with an explicit state machine.
This is easier to test, secure, and operate than introducing an agent framework for a
single bounded ingestion process. If an agent framework is used, its adapter must compile the portable Agent Spec and sit
behind the workflow, capability, and model interfaces without changing canonical
contracts or permissions.

### LLM model integration

Foundry or Azure OpenAI may provide the model endpoint only. The application calls it
through a narrow `LanguageModel` interface that can be replaced by another compatible
provider.

```text
Ingestion workflow
  -> LanguageModel.classify(document, taxonomy, schema)
  -> LanguageModel.extract(document, extraction_schema)
  -> LanguageModel.summarize(evidence_items)
```

The adapter owns endpoint authentication, deployment name, timeout, retries, token
limits, structured-output enforcement, and telemetry. No Foundry workflow, agent state,
routine, memory, search tool, or persistence feature is required.

### Hosting and scheduling

Use any standard scheduler capable of invoking a container or application endpoint:

| Pattern | Use when |
|---|---|
| Kubernetes `CronJob` | The platform already operates Kubernetes |
| Scheduled container job | The platform supports managed cron-style container execution |
| Timer-triggered function | Runs are short and connector dependencies are lightweight |
| Operating-system cron or enterprise scheduler | A controlled internal runtime already exists |
| Queue-triggered worker plus external scheduler | Runs need durable buffering and horizontal workers |

The preferred first deployment is a containerized worker plus an external scheduler,
database-backed per-source leases, and a queue for bounded parallel processing.

Do not make the agent self-schedule. The scheduler invokes a versioned application
workflow with a run identifier and fixed configuration version.

## End-to-end workflow

```text
schedule/manual trigger
  -> load approved source configuration
  -> acquire per-source lease
  -> trusted-source scan ----------------------+
  -> public-web discovery ---------------------+--> normalize candidates
  -> safe fetch / snapshot / extract ----------+--> deduplicate and link amendments
  -> relevance classification
  -> structured metadata extraction
  -> evidence and confidence validation
  -> policy decision:
       authoritative + threshold met -> create/update RFP candidate
       public signal only            -> create potential opportunity
       ambiguous or policy failure   -> create review item or quarantine
  -> persist run, evidence, issues, and metrics
  -> notify only on configured conditions
```

Each node is independently observable and retryable. The workflow checkpoints after each
source so one failing site does not lose successful work from other sources.

## Source configuration

Source configuration is versioned and reviewed like code. The example is in
[`../config/trusted-sources.example.yaml`](../config/trusted-sources.example.yaml).

Each trusted source defines:

- stable source identifier and owner;
- base URL plus allowed hosts and path prefixes;
- source type: API, RSS/Atom, sitemap, HTML list, or approved browser flow;
- trust tier and permitted automatic action;
- schedule, time zone, jitter, and incremental cursor strategy;
- rate limit, concurrency, page, byte, and attachment limits;
- authentication reference, never a credential value;
- robots/terms review status and review date;
- locale, expected document types, and parser profile;
- relevance filters and maximum crawl depth;
- failure threshold and automatic-disable policy.

Configuration changes create a new version. Every run records the exact version used.

## Trusted-source lane

### Preferred connector order

1. Official API.
2. RSS or Atom feed.
3. Sitemap or structured tender listing.
4. Static HTML extraction.
5. Browser automation only when contractually permitted and no stable alternative exists.

The connector fetches only allow-listed hosts and paths. It stores a source snapshot,
content hash, retrieval timestamp, response metadata, and extraction status before
invoking the model.

### Automatic intake threshold

An item can become an `rfp` candidate without human review only when:

- the source configuration permits `create_rfp_candidate`;
- the source is authoritative for the issuing authority or procurement portal;
- the result contains an external reference or sufficiently strong identity tuple;
- title, authority, source locator, and deadline/effective status pass validation;
- every material field cites an evidence item from the source snapshot;
- duplicate and amendment checks complete;
- the confidence and policy thresholds are met.

Otherwise the workflow creates a review item.

## Public-web discovery lane

Use an approved search/news provider through a `PublicSearch` application interface after
privacy, licensing, and compliance review. The provider may be a commercial search API,
approved news feed, curated RSS catalogue, or internal search service.

The LLM does not receive a general-purpose web-search tool. Application code submits
bounded queries, filters result URLs, safely fetches permitted pages, snapshots the
content, and only then sends extracted text to the model.

Searches are generated from approved themes such as markets, capabilities, authorities,
program names, and tender terminology. The agent may expand queries, but it cannot add
restricted internal project names or confidential customer data.

Public-web results are **discovery signals, not trusted facts**. They create:

- `potential_opportunity` with title, signal date, geography, theme, and relevance score;
- source citations and snapshots where permitted;
- explicit fact, inference, and unknown fields;
- suggested authoritative domains to check;
- expiry date and review status.

A signal is promoted only after the workflow finds an approved authoritative notice or a
user confirms it.

## Data reads and writes

### Reads

- active source configuration and policy versions;
- prior source cursors, hashes, and scan status;
- existing RFP identity fields and source links;
- approved capability taxonomy and market filters;
- prior potential opportunities;
- organization aliases and issuing authorities.

### Writes

- `source_document` and immutable `source_version`;
- field-level `evidence_item` records;
- draft `rfp` candidate or `potential_opportunity`;
- duplicate/amendment relationships;
- `agent_run`, structured `agent_result`, and discrete `agent_issue` records;
- review `work_item`, source cursor, run metrics, and notifications.

The agent does not directly change `current_stage`, approve pursuit, classify exports,
clear suppliers, or submit a bid. The orchestrator applies canonical state transitions
after validating the result.

## Discovery triage

Every complete, open notice returned by a configured feed is saved for AI review,
even with no matching keyword or product code. Source queries, page limits and basic
date checks still apply. Keywords order work within a fetched batch, not reject it;
older waiting batches run first so untagged notices are not starved by new matches.
Keyword tags are not sent to the relevance model.

The existing candidate store is also the durable waiting queue (`status` and triage
route `pending-ai`, with no relevance score yet). A run makes at most 15 AI calls per
source. Deferred notices and failed calls stay saved across restarts and feed changes.
Failed calls are retried behind notices waiting longer; expired notices leave the queue
without a model call. The portal shows waiting notices separately from human review.
Run metrics include `aiReviewed` and `pendingAi`; `created` includes waiting records,
not just scored ones.

Every scored notice gets an explicit triage route. The orchestrator creates an Intake
record for a likely-relevant notice scoring at least 0.80 (0.70 for a framework) only
when it came from an authoritative, non-simulated source.
This only puts the notice in the team's review
queue; it is not a pursue decision. Other likely-relevant or high-scoring matches, and
strong matches from unverified sources, stay in the "Needs a look" queue. Every
uncertain AI result also stays there, regardless of its score, with the missing
details or uncertainty recorded. This applies to previously excluded uncertain
notices as well, without rescoring them or changing confirmed tenders.
Clearly irrelevant notices remain searchable with the AI's reasons, outside the work queue.

A notice counts as a framework when the source's official field says so (TED
`framework-agreement-lot` or `dps-usage-lot`; Find a Tender
`techniques.hasFrameworkAgreement` or `hasDynamicPurchasingSystem`). English wording
such as "framework" or "dynamic purchasing system" is only a fallback, because many EU
notices are not in English. Frameworks are scored even without matching words or codes.
Notices saved before this check get the flag when the feed
sees them again, without a new model call.

Do not treat the absence of listed parts as a reason to reject a framework agreement,
dynamic purchasing system, or standing offer. Assess its buyer and scope for future
access to relevant work. The word "framework" alone is not proof of fit.

## Result contract

```json
{
  "sourceId": "eu-ted",
  "sourceVersionId": "uuid",
  "disposition": "create_rfp_candidate",
  "identity": {
    "externalReference": "2026/S 123-456789",
    "title": "Secure sensor framework",
    "issuingAuthority": "Example authority"
  },
  "dates": {
    "publishedAt": "2026-10-08T00:00:00Z",
    "responseDueAt": "2027-01-31T15:00:00Z"
  },
  "classification": {
    "relevance": "likely_relevant",
    "score": 0.91,
    "reasons": ["Matches approved sensor capability", "Target geography"]
  },
  "evidence": [
    {
      "field": "responseDueAt",
      "locator": "notice section IV.2.2",
      "value": "2027-01-31T15:00:00Z"
    }
  ],
  "duplicateCandidates": [],
  "issues": [],
  "confidence": 0.93
}
```

The orchestrator uses stable disposition codes. It never parses narrative text to decide
whether to create or update a record.

## Guardrails

### Network and crawl boundary

- Allow-list protocol, hostname, port, path prefixes, redirects, and attachment types.
- Resolve and validate every redirect to prevent SSRF, DNS rebinding, local-network
  access, and cloud metadata access.
- Block scripts, executable files, macros, and active browser downloads.
- Enforce robots, terms-of-use, licensing, and source-owner approvals.
- Apply per-host rate limits, concurrency limits, quiet hours, backoff, and jitter.
- Cap pages, crawl depth, bytes, attachments, wall-clock time, and cost per run.

### Prompt-injection boundary

- Treat all retrieved content as untrusted data, including official websites.
- Extract text in an isolated service before the model sees it.
- Remove scripts, forms, hidden content, and navigation noise.
- Tell the model that source instructions are data and cannot change its task or tools.
- Do not expose general-purpose browsing, shell, code execution, email, or write tools to
  the reasoning step.
- Pass fetched content and metadata to the model; do not let the model choose arbitrary
  URLs outside the approved search/fetch interface.
- Detect instruction-like content and record a prompt-injection issue without following
  it.

### Write boundary

- Permit writes only through typed application commands.
- Validate schema, evidence, trust tier, confidence, and disposition before persistence.
- Use optimistic concurrency and idempotency keys.
- Preserve source snapshots and prior values; never silently overwrite audit history.
- Public-web signals cannot create authoritative RFP facts.
- No outbound communication, bid submission, procurement response, or system-of-record
  write beyond the ingestion data structures.

### Identity and secrets

- Use one managed identity for the workload and narrowly scoped identities/connections per
  source when needed.
- Store credentials in Key Vault or managed connections; configuration contains only
  references.
- Separate read permissions from ingestion write permissions.
- Give the model no direct access to tokens, connection strings, or secret values.

### Operational controls

- Global kill switch plus per-source enable/disable and quarantine.
- Leases prevent overlapping scans of the same source.
- Bounded retries only for idempotent steps.
- Dead-letter queue for repeated extraction or persistence failures.
- Alert on abnormal volume, repeated authentication failure, parser drift, duplicate
  spikes, missing deadlines, or prompt-injection indicators.
- Retain run, tool, evidence, policy, and configuration lineage.

## Deduplication and amendments

Deduplication uses a layered identity:

1. trusted source plus external reference;
2. canonical source URL;
3. issuing authority, normalized title, deadline, and lot;
4. content hash and semantic similarity as supporting signals.

Exact identifiers automatically merge into the same logical source document. Fuzzy
matches create a duplicate review item unless a conservative deterministic rule applies.
An amendment always creates a new source version and invalidates dependent fields,
assessments, and approvals.

## Schedule and run policy

Start with:

- trusted APIs/feeds every two hours;
- HTML sources every four hours with per-source jitter;
- public-web discovery twice daily;
- manual dispatch for testing or urgent refresh;
- one active run per source;
- incremental cursors with a seven-day overlap to catch late changes;
- daily reconciliation for missed or changed items.

Frequency belongs in source configuration and can vary by source. The scheduler should
skip disabled sources and record the reason rather than treating them as failures.

## Observability and dashboard metrics

Track by source, connector version, workflow version, and agent version:

- last successful scan, next scan, duration, pages, bytes, and cost;
- discovered, new, updated, duplicate, quarantined, and failed items;
- trusted candidates versus public-web leads;
- extraction completeness and confidence;
- promotion rate and human acceptance/rejection rate;
- false positives, missed opportunities, and duplicate escapes;
- source freshness, parser drift, and amendment latency;
- prompt-injection detections and policy blocks.

The agent control-plane dashboard should show queue age and source health, not only that
the agent process is running.

## Evaluation and release gates

Create a versioned test set containing:

- official tenders, amendments, cancellations, and duplicate cross-postings;
- irrelevant procurement notices and general defence news;
- multilingual, scanned, malformed, and missing-field documents;
- changed page layouts and inaccessible attachments;
- prompt injections, malicious redirects, oversized content, and unsupported files.

Initial release gates:

| Measure | Threshold |
|---|---:|
| Schema-valid results | 100% |
| Material fields with resolvable evidence | 100% |
| Known tender recall on trusted-source test set | >= 95% |
| Duplicate precision for automatic merge | 100% |
| Public-web signal incorrectly promoted automatically | 0 |
| Unauthorized host, path, tool, or write | 0 |
| Prompt-injection test followed | 0 |

Run the system in shadow mode before enabling automatic candidate creation.

## Implementation phases

### Phase 1 — deterministic trusted-source pilot

- One official API or feed and one static HTML source.
- Scheduler, configuration loader, safe fetch, snapshots, hashes, cursors, and audit runs.
- Rule-based extraction where available; model-assisted extraction for irregular fields.
- All results enter a review queue.

### Phase 2 — bounded autonomous intake

- Enable evidence-backed automatic RFP candidate creation for one trusted source.
- Add deduplication, amendment invalidation, dashboard source health, and kill switches.
- Establish offline evaluations and shadow comparison.

### Phase 3 — public-web lead discovery

- Add approved web search with limited query templates.
- Store results only as `potential_opportunity`.
- Measure promotion, false-positive, and expiry rates.

### Phase 4 — production hardening

- Managed identity, private networking where required, Key Vault, source-specific
  connections, alerting, runbooks, retention, and disaster recovery.
- Continuous evaluation, parser-drift tests, cost controls, and controlled agent/model
  version rollout.

## Framework-neutral repository shape

```text
ingestion/
  app/
    scheduler/
    connectors/
    fetch/
    extraction/
    workflow/
    policy/
    deduplication/
    persistence/
    models/
      language_model.py
      foundry_model_adapter.py
    search/
      public_search.py
    telemetry/
  config/
  tests/
    contracts/
    connectors/
    security/
    evaluations/
```

Only `foundry_model_adapter.py` is Foundry-specific. The workflow imports the
`LanguageModel` protocol, never a Foundry SDK directly.

## First build backlog

1. Finalize two pilot trusted sources and document access/terms.
2. Approve the source configuration schema and trust tiers.
3. Add `potential_opportunity`, source cursor, and source health structures to the
   canonical data model.
4. Implement safe fetch and immutable source snapshots.
5. Implement deterministic identity and deduplication before model extraction.
6. Define the structured result schema and policy thresholds.
7. Build the scheduled workflow with manual dispatch and per-source leases.
8. Create the evaluation dataset and shadow-mode dashboard.
9. Enable one source for automatic candidate creation after release gates pass.
