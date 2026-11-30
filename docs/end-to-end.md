# End-to-end architecture, flows, decisions and constraints

How the running system works, from a notice appearing in a feed to a submitted bid.
Product intent and agent contracts live in [`specs/`](../specs/README.md); this page
describes what is built. Compliance decisions are detailed in
[`specs/compliance-decisions.md`](../specs/compliance-decisions.md).

## 1. Architecture

The diagram and deployment choices below describe the supplied single-app template; the current demo configures Foundry endpoints for ingestion and screening AI calls and separate Container Apps for the other five agents.

```mermaid
flowchart LR
  subgraph Sources
    TED[EU TED API]
    OCDS[OCDS feed]
    URL[Single notice URL]
    UP[Uploads: ITT, proposal, past RFPs]
    SAN[EU sanctions list]
  end
  subgraph App["FastAPI app (one Container App)"]
    SPA[React + MUI SPA]
    API[REST API]
    SCHED[Scheduler: intake, screening]
    ING[Ingestion agent]
    SCR[Screening agent]
    BF[Bidflow: decisions, gates, agents]
    DOS[Dossier + tracker derivation]
    BT[Backtest]
    LLM[Model adapter]
  end
  DB[(PostgreSQL / SQLite)]
  SNAP[(Snapshot store: local or Blob)]
  FDY[Foundry / Azure OpenAI model]

  Sources --> ING
  UP --> BF
  UP --> BT
  SAN --> BF
  SPA <--> API
  API --> ING & SCR & BF & DOS & BT
  SCHED --> ING & SCR
  ING & SCR & BF & BT --> LLM --> FDY
  ING --> SNAP
  ING & SCR & BF & BT --> DB
  DOS --> DB
```

| Layer | Implementation |
|---|---|
| UI | `web/` React + MUI + Vite. Pages: Funnel, Stage, Tender, Tracker, Journey, Approvals, Audit, Rules, Backtest. Served as static files by FastAPI. |
| API | `ingestion/src/ingestion_service/main.py` (FastAPI). No auth; the acting role is passed in the request. |
| Agents | `ingestion` (`runner.py`, `ted.py`, `ocds.py`), `screening.py`, and four bid agents in `bidflow.py` (export classification, supplier screening, licence planning, proposal compliance). Behaviour is defined in portable Agent Spec YAML under `specs/agent-definitions/`. |
| Orchestration | Plain application code and timers in the app process. No Foundry workflows or routines; remote agent endpoints are optional. |
| Model access | A replaceable adapter uses Foundry for model inference; configured remote agent endpoints can also use Foundry. |
| Persistence | `portal.py` + `database.py`: SQLite locally and in tests, Azure PostgreSQL when `DATABASE_URL` is set (Entra token from the managed identity). Schema in `portal_schema.sql`, created idempotently at start-up. |
| Derived views | `dossier.py` computes the per-RFP status and the tracker on read from existing tables. Nothing extra is stored. |
| Hosting | Azure Container Apps (single instance), ACR, PostgreSQL Flexible Server, Foundry account. See [`infra/README.md`](../infra/README.md). |

Main tables: `rfp_candidate`, `agent_run`, `rfp`, `workflow_instance`,
`workflow_transition`, `source_document`/`source_version`, `screening_rule`,
`screening_setting`, `screening_result`, `backtest_case`, `bid_input`, `bid_document`,
`bid_decision`, `bid_decision_event`.

## 2. Flows

### 2.1 Stage flow for one RFP

```mermaid
flowchart LR
  I[Intake] -->|confirm + qualify, or auto-qualify| Q[Qualification]
  Q -->|bid-go approved| C[Compliance]
  C -->|all applicable decisions approved| L[Licensing]
  L -->|route + plan approved| P[Proposal]
  P -->|requirements + licence clause approved| A[Approval]
  A -->|submission approved| S[Submitted]
  I -.discard.-> W[Withdrawn]
  Q -.discard.-> W
```

A stage advances only when every applicable decision of that stage is `approved`
(`POST /api/tenders/{id}/advance`). Agents cannot advance, approve or submit.

### 2.2 Intake and screening

1. The scheduler (`INGEST_INTERVAL_SECONDS`) or "Run agent now" fetches TED, an OCDS feed
   or a single notice through the safe fetcher (host allow-list, size and redirect limits).
2. Every notice is reviewed by the model. Keyword and CPV tags only set the review order.
   A notice enters Intake when the model says it is relevant and the score is at least
   0.8 (0.7 for framework tenders); lower scores go to "Needs a look". These cut-offs,
   the per-run limits, the TED query, keyword tags and CPV codes are set on
   Configuration → Discovery (admin key needed; defaults shown).
3. A person can confirm a "Needs a look" notice, which creates the RFP in Intake.
4. The Screening agent scores Intake and Qualification tenders: deterministic rules
   (portfolio match, time, value, market, classified handling) plus plain-language rules
   judged by the model. It is advisory. Auto-qualify (default on, minimum score 75) moves
   feed-originated tenders without a hard failure to Qualification. Rule values, the
   Pursue/Review cut-offs (65/40) and the AI check limit (60 per run) are set on the
   Rules page.
5. Every run is logged in `agent_run` and shown on the Audit page.

### 2.3 Decision lifecycle (Compliance to Approval)

```mermaid
stateDiagram-v2
  [*] --> na: conditional, no trigger found
  [*] --> pending: applies, waiting for inputs
  na --> pending: trigger text found in documents
  pending --> proposed: agent recommends
  pending --> held: agent finds a blocker
  proposed --> approved: role approves
  proposed --> rejected: role rejects
  held --> approved: release with note (10+ chars)
  approved --> stale: upstream decision changed
  stale --> proposed: agents re-run
```

- Inputs (destinations, end user, products, suppliers with country and owner, first
  delivery date) are entered under "Bid inputs". Uploading a buyer ITT or a proposal
  draft re-checks the conditional decisions and re-opens affected upstream decisions.
- Approving a non-recommended result, or releasing a hold, requires a note.
- Changing a decision cascades `stale` to its dependents.
- Every event is appended to `bid_decision_event` (actor, role, note, time).

### 2.4 Dossier and tracker

`GET /api/tenders/{id}/dossier` and `GET /api/tracker` derive, on each read:
current stage and days in it, days to the response deadline, next step and owning role,
red and amber flags, per-supplier risk rows, licences with the latest submit-by date, the
stage checklist and the activity trail. Under **Tools**, the **Compliance risk tracker**
and **Export control tracker** list all active RFPs, including unassessed Intake tenders.
Both views can filter flagged risks and sort by risk, bid submission date or estimated
value (highest first within each currency, unstated values last). The export view
shows classification, supplier and licensing issues, route and plan status, and a
separate sort for the planned licence application date. That date is a planning
estimate, not the bid deadline or proof that an application has been filed.

Flags are red for a blocker (restricted destination or supplier country, sanctions match,
held decision, passed licence window, missing mandatory input) and amber for a warning
(early lead-time warning, unconfirmed owner, pending decision).

### 2.5 Backtest

Upload past RFPs (PDF or text, 5 MB max). The model extracts metadata, then Intake,
auto-qualify and Qualification are replayed with today's rules as of 30 days before the
deadline. The recorded outcome (won, lost, no bid) is compared with the agent's opinion.
Backtest cases never create live tenders.

## 3. Architecture decision points

| # | Decision | Choice | Why / consequence |
|---|---|---|---|
| A1 | Agent framework | Portable Agent Spec YAML plus adapters; runtime is plain Python | No lock-in to Agent Framework, LangGraph or Foundry. Adapters cannot widen permissions. |
| A2 | Foundry usage | Model inference; optional agent hosting | Scheduling, state, search and persistence stay in the app. |
| A3 | Orchestrator | Application code owns all stage transitions | Agents cannot bypass gates or approve their own output. |
| A4 | Database | SQLite for local/tests, PostgreSQL in Azure, one `connect()` helper | Same SQL for both; schema changes beyond `CREATE IF NOT EXISTS` need a manual `ALTER`. |
| A5 | DB auth | Entra token from the managed identity, no password | No stored secret. Server auto-stop makes APIs hang until restarted. |
| A6 | Derived dossier | Computed on read, not stored | One source of truth, no sync bugs. Cost is recomputation per request, fine at this scale. |
| A7 | Deployment | Template: one Container App; demo: separate agent hosts | The scheduler remains in the portal process. |
| A8 | UI | React + MUI SPA served by the API | One deployable artifact. Deep links fall back to `index.html`. |
| A9 | Model failure | Result becomes `pending` or the rule is left out, never a silent default | Honest "no result" beats a fabricated one. |
| A10 | Audit | Append-only `agent_run`, `workflow_transition`, `bid_decision_event` | Full history; nothing is overwritten. |
| A11 | Fetching | Allow-listed hosts, size limits, safe redirects | Limits SSRF and oversized input. |
| A12 | Sanctions data | Public EU consolidated list, cached 24 h, injectable for tests | No vendor dependency; EU list only. |

## 4. Functional decision points

The 13 decisions below are prepared by an agent and approved by a named role. The four
conditional ones start as `na` unless trigger text is found in the notice or ITT.

| Stage | Decision | Approver | Drives |
|---|---|---|---|
| Qualification | `bid-go` bid / no-bid | Bid director | Whether compliance work starts |
| Compliance | `export-classification` | Export-control officer | Licence regime and route |
| Compliance | `end-use-destination` | Export-control officer | Restricted destinations, end-user risk |
| Compliance | `supplier-screening` | Export-control officer | Sanctions, ownership, country of origin |
| Compliance | `classified-handling` (conditional) | Bid director | Clearances, classified enclave |
| Compliance | `security-of-supply` (conditional) | Bid director | Supply commitments |
| Compliance | `offset-obligations` (conditional) | Bid director | Industrial participation |
| Compliance | `data-protection-cyber` (conditional) | Bid director | GDPR, NIS2 |
| Licensing | `licence-route` | Export-control officer | Licence type, lead time |
| Licensing | `licence-plan` | Export-control officer | Submit-by dates vs delivery date |
| Proposal | `requirements-matrix` | Bid director | Mandatory requirements covered |
| Proposal | `licence-clause` | Bid director | Delivery conditional on licences |
| Approval | `submission-approval` | Bid director | Final release |

Rules that apply across all of them:

- Approve means a person accepts the agent's recommendation; the decision records who,
  when and why.
- A hold must be released with a note; it cannot be approved while `pending`.
- Licence lead times (general EU transfer 10 d, individual EU transfer 45 d, export
  individual 60 d, dual-use 45 d, plus a 14 d buffer) come from
  `compliance_reference.json`. The early warning is amber under about 59 days to first
  delivery and red once the submit-by date has passed.
- The checks follow common causes of lost defence bids: compliance omissions, licence
  lead times missing from delivery plans, classification, clearances, supplier sanctions
  and origin, offsets, security of supply, NIS2 and GDPR.

## 5. Constraints and limits

**Security and access**
- No user authentication or authorisation. Roles are chosen in the UI. Do not use for
  real classified or personal data; this is an unclassified demo.
- ACR admin credentials are used for image pull in the demo.

**Data and compliance**
- Regulation references, the reference snapshot (dated 2026-10-30) and lead times are
  planning guidance, not legal advice. The EDIP/SAFE origin threshold is to be confirmed.
- Sanctions screening covers the EU list only (no UK, US or UN). A hit prompts the officer;
  it is not a legal finding. Name matching can miss aliases and spelling variants.
- The model sees metadata, the notice text and uploaded document text (first 12,000
  characters for screening and backtest). Scanned PDFs without a text layer are rejected.
- Proposal coverage is AI-assisted; quoted evidence is checked verbatim against the
  uploaded text.
- Default screening rules, markets, weights and the 65/40 thresholds are placeholders for
  real policy.

**Platform**
- Single app instance; scheduler runs in process.
- No connection pool and no migration tool. Schema is created on start.
- PostgreSQL Flexible Server auto-stops; start it before use.
- AI decisions need a model (`FOUNDRY_ENDPOINT`, or `ALLOW_LOCAL_MODEL=true` for local
  runs); without one they stay `pending`.
- Public feeds can rate-limit or block automation (the NCIA site returns 403).

## 6. Configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL libpq string; unset uses SQLite (`PORTAL_DB_PATH`) |
| `FOUNDRY_ENDPOINT`, `FOUNDRY_DEPLOYMENT`, `FOUNDRY_API_VERSION` | Model endpoint and model name (`infra/set-model.ps1` switches it everywhere; see `docs/ai-data.md`) |
| `MODEL_TEMPERATURE` | Default `0`. Empty leaves it out, which newer models such as `gpt-5.5` need |
| `ALLOW_LOCAL_MODEL` | Local fake model for development |
| `PORTAL_CONFIG_ADMIN_KEY` | Server secret required to edit prompts, sources, global layer AI permissions and layer model endpoints |
| `LAYER_MODEL_ALLOWED_HOSTS` | Comma-separated DNS hostnames allowed for Layer 3 and Layer 4 model endpoints |
| `INGEST_INTERVAL_SECONDS`, `SCREENING_INTERVAL_SECONDS` | Scheduler intervals (0 disables) |
| `TED_ENABLED`, `OCDS_FEED_URL`, `SOURCE_URL`, `ALLOWED_HOSTS` | Intake sources and allow-list |
| `SANCTIONS_LISTS_FILE` | Path to a different sanctions list config (default `sanctions_lists.json`; add lists there) |
| `SANCTIONS_LIST_URL` | Override the EU list URL; empty drops the EU list |
| `SEED_DEMO_TENDERS` | Seed one labelled demo tender per stage |
| `AZURE_STORAGE_ACCOUNT_URL`, `AZURE_STORAGE_CONTAINER` | Blob snapshot store (optional) |

### Layer AI permissions

Layer 3 and Layer 4 AI are both off by default, globally and for every new tender.
An administrator can allow each layer in **Configuration > Layer AI**. A bid team
must also opt the tender into that layer under **Proof pack > Information layers**.
Both permissions are required for file extraction, saved layer text in assessments,
proposal work and live-tender evaluations. A global block takes precedence.

The same API controls are `PUT /api/configuration/layer-ai` (configuration key required)
and `PUT /api/tenders/{id}/layer-ai`. Both accept `layer3` and `layer4` booleans. The
tender endpoint also accepts the existing demo `name` and `role` fields for the audit
record. These fields are not verified identity. Settings persist in `portal_setting`.

The file reader accepts `POST /api/tenders/{id}/annex-extract?ack=true&layer=3`
or `layer=4`. Layer 4 can process marked text only when both permissions allow it.
The original is not stored. A person saves reviewed output as a layer input.
Ordinary uploads remain unclassified-only. Turning off AI still allows manual,
unclassified lists or briefs to be kept for people to review.

### Layer-specific model endpoints

Set separate Layer 3 and Layer 4 model endpoints in **Configuration > Layer endpoints**.
Each endpoint can use the Azure OpenAI chat API or an OpenAI-compatible chat API.
Use the server's managed identity, a key named by a server environment variable, or
no authentication for an approved private endpoint. The portal never stores or returns
the key value. Add each endpoint's DNS hostname to `LAYER_MODEL_ALLOWED_HOSTS` before
saving it. Endpoints must use HTTPS and cannot contain credentials, query strings or
fragments. IP-address URLs are not accepted.

An empty endpoint uses the normal model configured for the installation. Mixed Layer 3
and 4 context uses the Layer 4 endpoint. These settings are global, not per tender;
the existing global permission and tender opt-in are still required. Endpoint changes
reopen assessments and exclude existing proposals from later model calls. The update
does not recall calls already sent. `LAYER_MODEL_ALLOWED_HOSTS` is a server setting;
endpoint details are stored in the portal database. For API-key authentication, set
the named environment variable as a server secret. An Azure Local or enclave model
must provide a compatible HTTPS API and its network path and identity must be approved.
This setting does not deploy or validate such a model.

Permission changes reopen assessments and mark existing proposals in
`bid_document_ai_hold`, keeping them out of AI context until reviewed and uploaded
again or replaced by a new draft. Global changes affect all tenders. The first
startup after upgrading also applies this reset to older records. Policy revisions
are checked around model calls and before assessment writes. In-flight requests
already sent cannot be recalled. Manually copied content needs separate review.

Layer endpoints are shared across the installation, not set on each tender. Azure Local
or enclave use requires a compatible chat API and an approved environment. The default
model adapter targets Azure OpenAI. `ALLOW_LOCAL_MODEL` is only a development stub.
See the [architecture guide](../README.md#choosing-ai-processing-for-layers-3-and-4).

## 6a. AI usage and cost

Model calls run on Microsoft Agent Framework through the `ChatBackend` contract (see [ADR 0001](adr-0001-agent-runtime.md)); `MODEL_BACKEND=direct` rolls back to plain HTTP.
Every model call goes through one method (`AzureFoundryModel._chat`), which stores the token counts the backend returns in the `ai_usage` table
(RFP, agent, stage, purpose, model, input/output tokens, estimated USD). The calling code only sets the context (`usage.scope(rfp_id=..., agent=..., stage=...)`).
Intake classification is linked to the RFP through the notice reference; metadata extraction on upload has no RFP yet and counts in the portfolio total only.
Prices come from `AI_PRICE_IN_PER_M` / `AI_PRICE_OUT_PER_M` (default: gpt-4.1-mini list price) and are estimates. The portfolio view is on the first page and each RFP page shows its own.

Why not API Management first: the per-RFP attribution needs the business context, which only the application has, so the database record is the source of truth.
APIM as an AI gateway (token limits, token metrics to Application Insights) can be put in front of Foundry later by changing `FOUNDRY_ENDPOINT`; no code change.

Manual override: a person in the responsible role can approve or reject any decision, including when the AI gave no usable answer; a note is required, it is stored, and the audit trail shows the event as an override.

## 7. Open items

- Authentication and role-based access.
- Additional sanctions lists and a supplier master.
- Migrations and connection pooling.
- OCR for scanned documents.
- Private networking for Storage and PostgreSQL; managed-identity `AcrPull`.
