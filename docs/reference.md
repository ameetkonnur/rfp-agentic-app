# Agentic Bid Compliance

This repository contains an interactive demo and an initial specification set for a
multi-agent tender compliance platform.

## Repository layout

- [`docs/end-to-end.md`](docs/end-to-end.md) — end-to-end architecture, flows, architecture
  and functional decision points, constraints, configuration (including the Tracker, the
  per-RFP dossier and `SANCTIONS_LIST_URL`).
- [`mockup/`](mockup/) — local-first demo website, representative data model, and tests.
- [`specs/`](specs/) — v0.1 product, orchestration, governance, and individual agent specs.
- [`specs/data-structure.md`](specs/data-structure.md) — canonical RFP metadata, agent
  read/write ownership, tracking, evidence, approvals, and dashboard projections.
- [`ingestion/`](ingestion/) — executable first ingestion agent, API, tests, and container.
- [`infra/`](infra/) — Azure deployment script and operating notes.

## Run the SQLite portal

Use Python 3.11 or newer (the container uses 3.12).

Build the Material UI front end (`web/`, React + MUI + Vite) first; FastAPI serves
`web/dist`:

```powershell
cd web; npm install; npm run build; npm test; cd ..
python -m venv ingestion\.venv
ingestion\.venv\Scripts\python -m pip install -r ingestion\requirements.txt
$env:PYTHONPATH = (Resolve-Path ingestion\src)
ingestion\.venv\Scripts\uvicorn ingestion_service.main:app --port 8000
```

For front-end development run `npm run dev` in `web/` (proxies `/api` to port 8000).
The original simulation is at `/simulation/demo.html`.

The intake agent runs on a schedule when `INGEST_INTERVAL_SECONDS` (> 0) and a source are set.
Sources: `OCDS_FEED_URL` (a real OCDS feed, verified: UK Find a Tender,
`https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=50&stages=tender`;
its host must be in `ALLOWED_HOSTS`), `TED_ENABLED=true` (EU TED search API for Swedish buyers and
EU defence/telecom CPV groups; host `api.ted.europa.eu`) and/or `SOURCE_URL` (single JSON notice). Every feed notice is
reviewed by the model (keyword/CPV tags only set the order); high scores enter Intake, the rest wait
in "Needs a look". Cut-offs, limits, TED query, tags and CPV codes are stored in the portal setting
`discovery` and edited via `PUT /api/configuration/discovery` (admin key; body `null` restores defaults). Status: `/api/agents/status`; `Run agent now` triggers a run.

The Tender Screening agent (`specs/agent-definitions/screening.agent.yaml`) runs when
`SCREENING_INTERVAL_SECONDS` (> 0) is set, or via `POST /api/screening/run`. It scores Intake and
Qualification tenders against configurable rules, lists eligibility failures, risks and assumptions,
and is advisory only: `GET /api/tenders/{id}/screening`. Stage lists are ranked eligible first, then by
score. Every Intake and Screening run is logged in `agent_run` and shown on the portal's Audit page
(`GET /api/audit`, `GET /api/audit/{runId}`); idle Screening runs are not logged. Rules live in the database and are edited on the portal's Rules page or via
`/api/screening/rules` (GET, POST, PUT `/{id}`, DELETE `/{id}` for custom rules). Thirteen rules ship by
default, written from the perspective of an example Swedish defence and security company needing
Swedish export licences (these are assumptions, not any real company's policy). Portfolio match, response time, value,
preferred market and classified handling are deterministic. Export licence and
policy, offset and local content, competitive position and delivery capacity are written in plain
language and judged by the Foundry model. Every Intake and Qualification tender gets both views, so the
agent gives an autonomous qualification opinion before a person decides. A hard rule only fails when
the data clearly shows a breach (an obvious "no"); doubtful cases lower the score instead (a soft "no").
The model sees tender metadata only, not the tender documents. Add your own plain-language rules;
changing any rule re-scores tenders. Without a model, AI rules are left out of the score. The
default markets, weights and the 65/40 recommendation thresholds are placeholders for your real policy.

Auto-qualify (`GET`/`PUT /api/screening/settings`, also on the Rules page; on by default, minimum score 75)
moves an Intake tender confirmed from a feed candidate to Qualification when it has no hard-rule failure and
meets the score. Manually entered tenders are never moved automatically. Four more rules apply to
Qualification only (bid economics, contract risk, security clearances, role and partners), so they run
in the same Screening run as the move. At Qualification the AI rules also read the notice text the feeds
return (scope, selection and award criteria, clearances, subcontracting); results show whether they were
based on the "full notice" or "metadata only". The buyer's separate tender documents are not read.
A person can discard a tender in Qualification, and the move
and the discard are both recorded in the tender history (actor "Screening agent" for auto-qualify) and
flagged "Auto-qualified" in the Audit page.

### Backtest

The Backtest page replays past RFPs through the agents using today's rules and settings. Upload PDF or
text files (one RFP each, up to 5 MB; the request body is the raw file, `POST /api/backtests?name=...`).
The model extracts the metadata, then the replay runs Intake triage, the auto-qualify decision and
Qualification with the whole document as notice text (the first 12,000 characters). Compliance,
Licensing, Proposal and Approval have no agent yet and are shown as such. The as-of date defaults to 30
days before the extracted deadline so the timing rule is judged as it would have been then. Record the
historic outcome (won, lost or no bid) to see whether the agent would have agreed; "Replay all" re-runs
every case after you change the rules. Cases live in `backtest_case`, never create live tenders, and each
replay is logged in the Audit page as agent `backtest`. Scanned PDFs without a text layer are rejected.

Open `http://localhost:8000`. The home page shows counts, potential revenue (separated by
currency), average elapsed days in the current stage, and last material update. Select
a stage to list tenders; open a tender for metadata, versioned attachment links, and
append-only decision history.

Intake supports manual metadata entry, confirmation of discovered candidates, sending a
tender to qualification, and withdrawal. A rationale and current record version are
required for decisions. Other stages are read-only in this release; no agent fit score
or regulated approval is fabricated.

**PostgreSQL.** Set `DATABASE_URL` to a libpq string (for example
`host=<server>.postgres.database.azure.com dbname=portal user=<entra-identity> sslmode=require`)
to use Azure Database for PostgreSQL instead of SQLite. Without `password=` in the URL the
app authenticates with a Microsoft Entra token from its managed identity (`DefaultAzureCredential`).
The schema is created idempotently at start-up; later column changes need an explicit `ALTER`.
SQLite remains the local and test default.

The service creates `ingestion/data/portal.sqlite3` locally or `/app/data/portal.sqlite3`
in the container. Set `PORTAL_DB_PATH` to choose a durable SQLite location and
`SEED_DEMO_TENDERS=false` to disable demo seeding. By default, each stage receives a
clearly labelled demo tender with working sample attachment links. Restarting preserves
existing tenders and decisions. Ingestion candidates and append-only completed/failed
run records share the SQLite database; candidates enter the canonical portfolio only
after explicit source confirmation. Existing JSON/blob candidates are imported without
overwriting newer SQLite records. Raw source snapshots remain in the configured local
or blob snapshot store. Confirmed candidates link to their tender instead of offering
another confirmation; later ingestion updates do not silently change a confirmed RFP.
Use a persistent mounted volume for the database in a container (single service instance).

The incremental schema in `ingestion/src/ingestion_service/portal_schema.sql` implements
the canonical RFP, workflow, source-version, and ingestion-run entities from
`specs/data-structure.md`, with a separate draft candidate queue.
API/UI tender names and stage codes retain the conventions in `mockup/data/schema.sql`.
This is an unclassified, unauthenticated demo, not a production authorization system.

### Bid decisions and gates

From Qualification on, each tender has a decision register (`specs/compliance-decisions.md`): export
classification, end-use/destination, supplier screening, licence route and plan, requirements,
licence clause, conditional regulatory items and submission approval. Four agents (Export
Classification, Supplier Screening, Licence Planning, Proposal Compliance; Agent Specs in
`specs/agent-definitions/`) prepare recommendations; the Export-control officer or Bid director
approves them in the tender page, and a stage advances only when its decisions are approved.
Enter destinations, products, suppliers and the first delivery date under "Bid inputs". Reference
data is a dated configured snapshot, roles are not authenticated, and AI decisions need the model.
API: `GET /api/tenders/{id}/decisions`, `PUT .../inputs`, `POST .../decisions/{code}`,
`POST .../advance`, `POST .../agents/run`.

## Run the original local simulation

```powershell
Set-Location mockup
npm start
```

Open `http://localhost:4173/demo.html`. No package installation is required; the simulation
uses plain HTML, CSS, and JavaScript. The multi-page portal requires FastAPI, not a static
HTTP server.

## Test

```powershell
Set-Location mockup
npm test
```

Run the ingestion and portal tests from the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path ingestion\src)
ingestion\.venv\Scripts\python -m unittest discover -s ingestion\tests
```

The original simulation models autonomous and manual tender intake, agent-owned pipeline stages,
explainable decision briefs, human approval gates, and an auditable submission path.

## Run the ingestion service locally

```powershell
python -m venv ingestion\.venv
ingestion\.venv\Scripts\pip install -r ingestion\requirements.txt
$env:PYTHONPATH = (Resolve-Path ingestion\src)
$env:ALLOW_LOCAL_MODEL = "true"
$env:SOURCE_URL = "https://your-approved-source.example/sample-rfp.json"
$env:ALLOWED_HOSTS = "your-approved-source.example"
ingestion\.venv\Scripts\uvicorn ingestion_service.main:app --reload
```

The deployed service uses Microsoft Foundry only through its model endpoint; scheduling,
safe fetching, workflow state, evidence, and persistence remain application-owned.