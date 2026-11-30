# Agent-Assisted Bid Compliance: Architecture Guide

**An architecture white paper and reference implementation for defence contractors**

[Business problem](#executive-decision) · [Workflow](#what-the-portal-does) · [Architecture](#architecture) · [Design choices](#decisions-taken-and-alternatives-left-out) · [Security and data](#safety-and-data-residency) · [Deployment and operations](#portability-and-day-two-operation) · [Evaluation and adoption](#evaluation-and-adoption) · [Quick start](#quick-start)

## Executive decision

Defence contractors must decide which tenders to pursue, whether they can deliver legally and whether their proposals meet the buyer's requirements. Bid managers, engineers, export-control officers, supplier teams, lawyers and security staff all play a part. They work with public notices, buyer documents, product data, supplier records, licence information and proposal drafts.

A missed requirement, an unverified supplier or a late licence can put a bid at risk. Teams often track this work in spreadsheets and email. When information changes, everyone who depends on it needs to know. Months later, the team may also need to explain how a decision was made.

**Recommendation:** keep each tender and its decisions in one place. Software agents can gather information, apply rules and prepare recommendations. The people responsible for the bid review the evidence and make the decisions. The application manages the workflow. It does not let the AI approve a bid, file a licence or submit a proposal.

**Current status:** this is a demonstrator. It has no user sign-in, and choosing a role in the portal does not verify a person's identity. Its data controls are incomplete. Use public or fictional material only. Do not enter real confidential, restricted, export-controlled or classified information. The sections below describe what must be added before production use.

The design can be adapted for other contractors. Some of the supplied rules and reference data use EU and Swedish examples. These are incomplete and must be checked and adapted to the products, buyers and countries involved.

### The business decisions

| Stakeholder | What they need to decide | What to measure |
|---|---|---|
| Commercial and bid leadership | Whether an opportunity is worth pursuing and the proposal is ready. | Time to a bid/no-bid decision, missed mandatory requirements and reasons for stopping. |
| Export control and legal | Which restrictions and authorisations apply to the products, destinations and end users. | Material errors or omissions, review time and the age of reference data. |
| Supplier assurance and operations | Whether supplier information and delivery plans are sufficient to make a commitment. | Missing ownership information, unresolved checks and conflicts between licence lead time and delivery. |
| Security and information owners | Who may access each tender and where its information may be processed. | Access and handling exceptions, incidents, and time to detect and contain them. |
| Finance and operations leadership | Whether the work saves effort without moving cost or risk elsewhere. | Total cost and human effort per reviewed tender, including corrections and rework. |

Speed matters, but it cannot come at the expense of sound decisions. Before testing, the teams should agree which mistakes matter most. An example is a missed mandatory requirement that could change a bid decision. Measure the current process first so that any improvement can be assessed.

## What the portal does

A tender is a buyer's request for offers. The buyer's Invitation to Tender (ITT) normally describes the requirements, deadlines and response process. The portal brings the tender, supporting information, recommendations and decision history into one place.

An **agent** is a software worker given a task, such as checking supplier information. A **decision gate** checks that the required decisions have been recorded before the team moves to the next stage. A **proof pack** brings decisions and supporting references together for review. Its contents still need to be checked by the team.

| Stage | What the app prepares | Who decides |
|---|---|---|
| Intake | Reads configured public notices, removes duplicates and queues eligible notices for AI review. Keywords and product codes set review order, not eligibility. Strong official matches with open deadlines enter automatically at 0.8 (0.7 for frameworks); other relevant notices go to **Needs a look** and irrelevant ones stay searchable. A NATO feed is simulated. | A person reviews uncertain candidates in **Needs a look**. |
| Fit & eligibility | Checks the opportunity against configured rules and recommends whether to pursue it. An optional setting can move an eligible opportunity found by an agent into review. | The bid director makes the bid/no-bid decision. |
| Compliance review | Suggests product classifications, checks entered destinations and suppliers against configured data, and flags missing information. | The export-control officer and bid director review their assigned decisions. A result is not legal clearance. |
| Licence plan | Estimates a route, lead time and latest application date using entered facts and dated reference data. | The export-control officer reviews the plan. The app does not issue or file a licence. |
| Proposal | Extracts requirements and checks whether a draft appears to address them. | The bid director reviews the proposed coverage and approves the relevant decisions. |
| Approval → submitted | Shows recorded decisions, references and open items in a proof pack. | The bid director records the approval. **Mark submitted** records the status. It does not send the bid. |

The seven agent roles cover ingestion, screening, backtesting, export classification, supplier screening, licence planning and proposal compliance. Some use an AI model. Others follow fixed rules. The agent definitions describe what each agent should do, but do not by themselves enforce permissions. [Agent registry](specs/agent-registry.yaml) · [Decision catalogue](specs/compliance-decisions.md)

### Illustrative example

A contractor is considering a tender for communications equipment. The buyer has set a delivery date, and the contractor plans to use a subcontractor. The team enters the products, destination, delivery date and supplier details. If the supplier's ultimate owner is missing, the app flags it for review. The officer can ask for the information and record a decision. The team can then review the licence plan against the delivery date and check the proof pack for outstanding items.

In the demo, a person can approve an incomplete assessment if they give a reason. The app does not independently verify every piece of evidence. It reopens some decisions when inputs change, but this needs further testing, particularly when people make changes at the same time. Use the [fictional tender pack](samples/defence-tender-demo/README.md) to try the workflow.

## Architecture

The application manages the tender, the workflow and the decision records.

![Working demo and proposed production data boundaries](docs/img/bid-architecture.svg)

[Editable Excalidraw diagram](docs/img/bid-architecture.excalidraw)

The top half shows the demo's components. The bottom half shows possible production environments. The policy gateway, Azure Local deployment and accredited environment have not been built. The diagram describes the design rather than a specific deployment.

| Part | Responsibility | Contract and boundary |
|---|---|---|
| Sources and inputs | Public feeds, entered bid details and uploaded demo documents. | External text must be treated with care. The supplied source lists and legal references are incomplete. |
| Portal and workflow | A React/MUI interface and FastAPI service manage schedules, stages, decisions and audit records. | The application stores each tender and checks decisions before moving it to the next stage. |
| Agent definitions and execution | YAML files describe what agents do, their inputs, outputs and limits. Agents run in the portal or on configured remote hosts. | The definitions do not authenticate agents or enforce their permissions. |
| Rules and AI model | Application rules perform selected checks. Microsoft Foundry / Azure OpenAI supports reading and drafting tasks. The default model adapter uses Microsoft Agent Framework. A direct HTTP adapter is also available. | The `ChatBackend` interface returns text and token usage. The app checks response formats and some quotations. Layer 3 and 4 input requires global permission and a separate tender opt-in. These checks do not classify other entered content. |
| Data and monitoring | PostgreSQL in Azure or SQLite locally stores tenders, decisions, source data, results and usage. Portfolio views use these records. | External product, supplier and legal data may still be out of date. Agent-host monitoring is separate from the application's audit records. |

Foundry provides the model and can optionally host agents. The application retains the decision records, schedules and workflow state. The Azure template runs agents in the application. The current demo is configured to send ingestion and screening AI calls to Foundry endpoints and has separate Container Apps for the other five agents; rule-based checks still run in the portal. Operators can configure separate hosts and move work back into the application by removing the remote-agent URLs. This is a manual change. Model-backed work still needs a model.

Production controls must cover external sources, user access, stored data, calls to agents and models, and movement between security zones. A prompt or network location alone cannot control access. [End-to-end flows and configuration](docs/end-to-end.md) · [Agent contract](specs/agent-contract.md) · [Portable specification](specs/agent-spec/README.md)

### How decisions move through the system

1. **Record the decision.** Give each decision an owner, a stage, a status and any dependencies. Keep the agent's recommendation separate from the approval.
2. **Prepare the information.** Use rules for suitable lookups and date calculations. Use a model where reading or drafting helps. Show missing facts and sources so that a person can check them.
3. **Ask a person to decide.** The demo records whether a decision is pending, proposed, held or approved. A person can approve an incomplete result or override a hold if they give a reason. The gate checks the status, but does not verify the evidence. Production use needs verified identities, decision rights and evidence checks.
4. **Review changes.** The demo reopens some decisions when inputs or documents change. Production use needs to link decisions to exact input versions and handle simultaneous edits safely.

Screening runs on a schedule. A bid/no-bid recommendation can therefore use an earlier Intake assessment. **Run agents now** does not guarantee a fresh screening result. Check the assessment's stage, date and source before relying on it.

### Optional internal knowledge base

Defence tender answers may depend on confidential product information and earlier bid material that is not public. A contractor could maintain an internal knowledge base of approved product documents, technical evidence and reusable answers. If enabled, the application could find relevant passages for an AI model to help draft responses to requirements. This is an optional future capability; it has not been built.

Information owners would decide what may be stored and reused, including any buyer restrictions. Access should respect each user's and tender's permissions, and drafts should identify the sources and versions used. A person must check each answer before use. A self-hosted model may be appropriate for sensitive information, but the knowledge base, application, storage, network and model must all be approved for the data. Any integration must also respect the global and per-tender Layer 3 and 4 permissions.

## Decisions taken and alternatives left out

| Decision | Alternative and why it was not chosen | Cost and when to revisit |
|---|---|---|
| Keep decisions and state in application code. | A hosted workflow or agent graph could coordinate the work, but would tie the decision process more closely to that runtime. An autonomous bidder would also make accountability harder to establish. | The team must maintain the workflow code. A durable job engine may be useful if recovery or backlog demands it. |
| Describe agents in YAML and put model calls behind an interface. | Other frameworks, including LangGraph and Semantic Kernel, could be used. Supporting another runtime now would add work without a proven benefit. | A replacement needs tests for inputs, outputs, failures and permissions. Portability between frameworks has not yet been proven. [ADR 0001](docs/adr-0001-agent-runtime.md) |
| Use a relational decision register. | A separate reporting store or event stream would add systems to maintain and keep in sync. | Some pages make repeated database calls. Measure demand, batch reads and reuse connections before adding a reporting store or cache. |
| Make remote hosting optional. | Running everything in one process is simpler. Separate hosts can be deployed and scaled independently. | Remote calls add delay and more ways for work to fail. Use separate hosts where there is a clear benefit. [ADR 0002](docs/adr-0002-distributed-agent-hosting.md) |
| Combine rules with model assistance. | Fixed rules can miss differences in wording. A model can invent facts or make inconsistent calculations. | Rules and reference lists need regular updates. Model results need testing and human review. |
| Make Layer 3 and 4 AI a configurable choice. | A permanent ban would prevent approved local or enclave processing. Enabling it for every tender would ignore differences in buyer terms and permission. | Both layers default to off. Each needs global permission and a tender opt-in. Operators must approve the model, agent hosts and storage before enabling either layer. |
| Leave submission and sensitive-data routing out of the demo. | Sending bids automatically and putting all documents in one cloud environment would be simpler, but could create legal and security risks. | Staff must handle these steps manually. Integrations, sanctions coverage and document extraction are limited. Add the necessary controls before expanding the system. [ADR 0004](docs/adr-0004-private-network-and-rbac.md) · [ADR 0005](docs/adr-0005-scale-and-scope.md) |

## Safety and data residency

Defence bids can contain confidential business information, controlled technology, personal information and classified material. Laws, contracts, buyer instructions and security approvals determine where that information can be stored, shared and processed. Legal, export-control and information owners must check the requirements for each deployment and tender.

The design considers several risks. An unauthorised person might reach the application. A document might contain instructions intended to mislead the model. Source data might be incomplete or out of date. Sensitive information might leak through model calls, logs or integrations. Software dependencies and deployment tools can also be compromised. The demo has not passed a production security assessment.

| Threat | Demo control or limitation | Before production |
|---|---|---|
| Malicious or misleading source content | Host restrictions, instructions to the model and checks on some answers offer partial protection. | Test hostile documents, restrict tools and outbound connections, check outputs and prevent agents from taking high-impact actions. |
| An unauthorised person changes a decision | Callers supply their own name and role. The configuration admin key protects configuration editing only. | Add user sign-in and check each API request against the person's role and tender access. Protect privileged actions. |
| Protected data is sent, stored or logged in the wrong place | Marking checks catch some obvious labels, but cannot identify all sensitive content. Layers 3 and 4 reach the configured model only when global permission and tender opt-in both allow that layer. The approved Layer 4 route can process marked text. | Classify and authorise data before storing it or sending it to a model. Control what goes into prompts, outputs, logs and backups, and where it can be sent. |
| An answer is wrong or relies on old data | The demo shows some missing facts, source dates and checked quotes. A clear-looking result does not establish legal clearance. | Use approved sources and record their versions and dates. Have experts test missed requirements, false coverage and false holds. Provide a way to escalate for manual review. |
| Audit records or software are altered | The demo keeps application audit records, but they are not independently protected against alteration. Production deployment and dependency controls are incomplete. | Protect build and release tools, scan dependencies, restrict access to secrets and retain decision logs in a separately protected store. |

### Information layers and data placement

The layers below illustrate different handling needs. Information owners must apply the relevant buyer and national rules to the original material, summaries and metadata.

| Tender layer | What to use in the demo | Handling principle for production |
|---|---|---|
| 1. Public notice | Public or fictional notice and intake details. | Confirm the source and permitted use. Keep a record of where the notice came from. |
| 2. Buyer documents | Synthetic ITT, terms and requirements. | Check buyer terms and authorise storage, access and model use separately. Unclassified does not necessarily mean public. |
| 3. Restricted or controlled annex | Simulated annex or a reviewed, fictional requirements list. AI use is off by default. | Keep the original in an approved environment. Enable AI only where both the installation and the tender permit it. Clear any transfer of a summary separately. |
| 4. Classified material | A fictional brief or requirements only. Use no real classified original in this demo. AI use is off by default. | An approved installation inside an accredited environment may use a self-hosted model. The same two permissions apply. Originals, outputs and metadata remain subject to the applicable handling rules. |

### Choosing AI processing for Layers 3 and 4

The application has two separate controls for each layer:

1. **Global permission:** an administrator allows Layer 3 and/or Layer 4 AI in **Configuration > Layer AI**. Both default to off.
2. **Tender opt-in:** the bid team enables the permitted layer for a particular tender under **Proof pack > Information layers**. Both default to off for a new tender. A tender cannot override a global block.

With either permission off, manually entered, unclassified lists and briefs remain available for people to review but are excluded from model input. With both on, the team can ask the configured model to read a PDF or text file from that layer. The original file is not stored by the portal. A person reviews the extracted text before saving it. The saved text can then be used in assessments, requirements extraction, proposal work and live-tender evaluations. A summary of classified information is not automatically unclassified.

The Layer 3 reader permits restricted markings but still rejects secret markings. The separate Layer 4 route permits marked text only with both Layer 4 permissions. General document uploads remain unclassified-only. These checks are deliberately separate so that enabling Layer 4 AI does not remove checks on ordinary uploads.

Changing a permission reopens saved assessments and excludes existing proposal documents from future AI input. The documents and audit events are retained. The team must review and upload approved copies or create a new draft. Global changes affect all tenders. Policy versions are checked around model calls and before saving new assessments, so work prepared under an earlier permission cannot silently become the current result. Calls already dispatched cannot be recalled. On the first start after this feature is installed, earlier assessments are also reopened and proposals excluded because they have no record of layer permission. Information copied by hand into other fields still needs review.

**Model hosting is a separate choice.** The application can use models in different places. For example, the normal Azure model could handle public and other permitted material, while a Layer 3 model runs in Azure and a Layer 4 model runs on premises or on Azure Local in an approved enclave. Each layer can instead use another approved combination. This allows the model location to match the information it is permitted to process.

Administrators set the Layer 3 and Layer 4 endpoints separately in **Configuration > Layer endpoints**. The settings apply across the installation; the global permission and each tender's opt-in still control whether a layer can use AI. Mixed Layer 3 and 4 work uses the Layer 4 endpoint. An empty endpoint falls back to the installation's normal model, so leave it empty only if that model is approved for the layer. The application does not prevent a fallback to a less restricted environment.

Each endpoint must use HTTPS and a DNS host listed in `LAYER_MODEL_ALLOWED_HOSTS`. It can use the Azure OpenAI or an OpenAI-compatible chat API, with managed identity, a server-side API key, or no authentication for an approved private endpoint. Endpoint changes reopen assessments and keep existing proposals out of AI. A locally hosted model needs a compatible API and an approved network path, identity and operating process. `ALLOW_LOCAL_MODEL=true` is a development test stub, not a self-hosted generative model.

Choosing a local model changes where the model call goes; it does not keep the rest of the information inside the enclave. The portal, any separate agent hosts, database, network, logs and backups also handle or may receive that information. They must be located and approved accordingly. The supplied public Azure demo is not an environment for sensitive or classified material, and this repository does not install or validate an Azure Local or enclave deployment.

When upgrading an existing deployment, pause scheduled work and stop old application instances before starting the new version. Old versions do not enforce these permissions.

**Proposed three-zone policy.** An approved cloud deployment could handle public and other permitted data. A locally operated environment such as Azure Local could handle other authorised information. Classified material may require an accredited isolated environment. Each option needs approval for the information it will handle.

A proposed policy gateway would check the sensitivity of the information and its destination before processing. It would block unknown or unauthorised routes and prevent a call from falling back to a less restricted zone. Network controls would need to support the gateway across all model and tool connections. A region or EU data zone alone does not resolve questions about access, retention, support, buyer consent or export controls. **The gateway, Azure Local installation and accredited environment have not been built or validated.** [Current model data flows](docs/ai-data.md) · [Compliance design review](docs/reviews/bid-compliance-design-review-2026-11-19.md) · [Security review](SECURITY-REVIEW.md)

## Portability and day-two operation

### Deployment options

![Azure deployment architecture: a public Container App uses Container Registry, Foundry, PostgreSQL and Log Analytics](docs/img/azure-deployment.svg)

The diagram shows the default Azure demo described in [the deployment guide](infra/README.md#azure-deployment-architecture), rather than a live resource inventory. The system diagram above explains how the application works and how it could be hosted in other environments.

| Option | Suitable use and current status | Decisions and work still needed |
|---|---|---|
| Local development | Run the portal with SQLite and a simple rule-based test model to explore the workflow. | Protect the machine and local database. Some AI assessments need a configured model. Use public or fictional inputs only. |
| Single-app Azure demo | The supplied script and template describe a container app, PostgreSQL and a model deployment. Agents run in the portal by default. | The demo has public access and no user sign-in. Review the [deployment guide](infra/README.md), quotas, cost and validation status. Add production controls before using non-public data. |
| Distributed Azure hosting | Selected agents can run separately from the portal. The portal keeps the workflow state. | Secure calls between services, manage their identities, measure added delay and test failures. An operator must move agents back into the portal if needed. |
| Azure and locally hosted models | Layer 3 and 4 can each use an Azure or compatible on-premises/Azure Local endpoint. | Approve the complete data path and fallback model for each layer. Local inference alone does not keep portal data in the local environment. |
| Azure Local or another customer-operated platform | Layer 3 and 4 AI permission is configurable in the application. Hosting a model locally has not been demonstrated by this repository. | Provide a compatible model API, container platform, identity, database, network controls, monitoring, patching and backups. Check the full data path and model terms before allowing either layer. |
| Accredited isolated environment | The application can permit Layer 4 model input for selected tenders. Actual classified use requires an environment and operating procedures approved by the relevant authority. | Design and validate the application, model, maintenance, personnel access and any permitted transfer within that accreditation. This repository does not deliver or validate such an environment. |

### What portability means here

The application keeps its workflow and database separate from the model interface and optional agent hosts. Agent definitions describe their tasks without depending on a particular framework. The Azure deployment uses PostgreSQL. Local exercises use SQLite.

Moving to a different framework or model takes work. It requires an adapter, suitable identity and storage services, and tests of the results, security and decision rights. A replacement must preserve the workflow's rules and must not give an agent extra permissions. This has yet to be proven across frameworks. Information owners must also approve any move of data or models.

### Reliability, monitoring and cost

The demonstrator is intended for one organisation. When scheduled work is enabled, each portal process starts its own jobs. Running more copies without coordination can duplicate that work. Before adding copies, coordinate the schedules, make repeated jobs safe and test recovery. Measure database connections and queries before adding compute to address slow pages.

| Failure domain | Current impact / response | Production or pilot control to add |
|---|---|---|
| Database unavailable or damaged | The portal shell may respond while decisions and database-backed pages fail. | Separate liveness from readiness, alert on dependency failure, test backup restoration, and agree recovery time and acceptable data loss with the business. |
| Model, remote agent or source unavailable | Recommendations may be delayed or incomplete. Model-backed work still needs a model when run locally. | Show failures and the age of results. Use timeouts and limited retries where safe. Practise a manual review process that respects data boundaries. |
| Work duplicated or approvals become stale | Each process can repeat scheduled work. Some changes reopen decisions, but simultaneous changes need further testing. | Coordinate workers and make repeated writes safe. Test simultaneous updates, recovery and approvals linked to input versions. |
| Slow or costly processing | The current design makes repeated queries and can call remote agents and models. Load targets have not been established. | Measure response time, database calls, queue age, model usage and cost under an agreed workload. Set and test targets before rollout. |
| A rule, model or source changes | Reference data and prompts can become outdated. Changing a model can change recommendations. | Assign owners, review and version changes, rerun tests, watch for changes in results and keep a tested way to roll back. |

Set targets for response times, the age of pending work and recovery after a failure. Record actual results against those targets. Protect sensitive information in logs and give support teams a runbook and someone to contact when problems arise. Include infrastructure, data, integration, support and human review when calculating cost. Model token charges are only one part of it. [Cost tracking](docs/end-to-end.md#6a-ai-usage-and-cost) · [Scale decisions](docs/adr-0005-scale-and-scope.md)

**Demo observation, 19 November 2026:** after database recovery, single requests to Overview and Journey took about 17.9 and 14.1 seconds. Increasing the database from one to two vCPUs made little difference. Connection and query times needed further investigation. These were individual measurements, not a load test or a target for another deployment.

## Evaluation and adoption

### Choose and test the model

First establish which models and deployments are permitted for the data. Compare those options using the same approved inputs. A larger cloud model may handle complex text well but cost more or take longer. A smaller model may suit a narrow task. A local model may meet data-location requirements, but the team must host, update and support it. Record the versions, settings, workload and prices used in each comparison.

The repository's [evaluation tools](ingestion/src/ingestion_service/evals.py) use a small set of fictional examples labelled by developers. They check requirements, quotations, classification, false coverage, invented commitments and consistency. Some matching relies on keywords. A matching quote still needs a person to check its meaning. Tests without labelled answers can show whether quotes match and results are consistent, but cannot establish correctness. The proposed thresholds have not been established as production acceptance criteria or shown to have been met. [Evaluation plan](specs/evaluation-plan.md) · [Example tests](ingestion/tests/test_bidflow.py)

| Measure | How to interpret it |
|---|---|
| Mandatory-requirement recall | Labelled mandatory requirements found ÷ labelled mandatory requirements. Examine missed requirements by consequence, not only the average. |
| False coverage | Requirements marked covered despite missing or inadequate support ÷ labelled unsupported requirements. Review both the cited text and the meaning. |
| Classification and supplier outcomes | Compare recommendations and holds with expert-adjudicated examples, including missing ownership, ambiguous names, conflicting facts and stale lists. |
| Operational quality | Measure response time, failed or incomplete runs, human overrides, rework and cost using the same workload for each option. |
| Security and resilience | Test injection attempts, forbidden data routes, missing identity, concurrent changes and dependency outages. Confirm an unsafe route is blocked rather than silently retried elsewhere. |

Use a representative set of permitted examples, including incomplete and deliberately misleading inputs. Experts should label the expected results and resolve disagreements. Record sample sizes and uncertainty. A small fictional set cannot establish a real-world error rate. Agree on acceptance thresholds and serious failures with business, legal and security owners before testing. Repeat the tests when prompts, models, reference data or integrations change.

### Adopt in stages

1. **Understand the current process.** Record the effort involved, who makes each decision, which data may be used and what would stop a pilot.
2. **Try the demonstrator.** Use public or fictional inputs to compare the current process, rules and model options. Review missed requirements, unsupported claims and the effort needed to correct them. Keep real non-public material out of the demo.
3. **Build the controls needed for a shadow trial.** In a shadow trial, staff make their usual decisions while a separate system produces recommendations without changing live records. The demo does not enforce this separation or route data by classification. Both controls must be built and tested before using approved operational data.
4. **Decide whether to proceed.** Bid leadership, Compliance, Legal, Security and Operations review serious misses, access, data handling, cost, recovery and support. A successful trial with fictional data can inform investment in the missing controls. Further work is needed to establish compliance, production readiness and business value.

### Measure value without inventing results

Compare similar tenders and include all human review and rework. One useful calculation is:

`Net operating saving per reviewed tender = (baseline human hours − assisted human hours) × fully loaded hourly cost − incremental platform cost per tender`

Include checking, corrections and escalation in the assisted hours. Count model, infrastructure, integration and support costs consistently. The result can be negative. Track bid outcomes separately across comparable opportunities and over enough time to judge them. More bids or backlog do not automatically mean more revenue or profit.

## How to reuse this guide

Start with one important decision. Identify its owner, the evidence they need, where that evidence may be processed and which changes would require a new decision. Test missing information, conflicting evidence and changes after approval. Adapt the controls and reference data to the contractor and jurisdiction.

- **Explore:** [Local setup and Azure options](#quick-start) and a [fictional tender pack](samples/defence-tender-demo/README.md).
- **Review:** [End-to-end flows](docs/end-to-end.md), [design gaps](docs/functional-gaps.md), [compliance design review](docs/reviews/bid-compliance-design-review-2026-11-19.md) and [security findings](SECURITY-REVIEW.md). The implementation is not evidence of customer adoption, accreditation or business results.

### Sources and reading map

The sources below provide further guidance. Legal and security owners must determine which requirements apply to their deployment and tenders.

- [EU Directive 2009/81/EC](https://eur-lex.europa.eu/eli/dir/2009/81/oj) on defence and security procurement, and [EU Regulation 2021/821](https://eur-lex.europa.eu/eli/reg/2021/821/oj) on dual-use items. Their applicability depends on the tender, item and jurisdiction.
- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework), for organising AI risk management and evaluation.
- [Microsoft Foundry model data, privacy and security guidance](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy), for assessing a particular Azure model deployment's data handling.
- [Azure Well-Architected Framework](https://learn.microsoft.com/en-us/azure/well-architected/), for reviewing reliability, security, operations, performance and cost trade-offs.

The contractor's legal and security owners must check current national requirements, buyer terms and applicable export controls for each deployment and tender.

## Quick start

Requires Python 3.11+ and Node 20+. Run these commands from the repository root in PowerShell. They start the local demo with a simple rule-based test model.

```powershell
cd web; npm ci; npm run build; cd ..
python -m venv ingestion\.venv
ingestion\.venv\Scripts\python -m pip install -r ingestion\requirements.txt
$env:PYTHONPATH = (Resolve-Path ingestion\src)
$env:FOUNDRY_ENDPOINT = ""       # do not use a cloud model in this example
$env:DATABASE_URL = ""           # use local SQLite
$env:ALLOW_LOCAL_MODEL = "true"
ingestion\.venv\Scripts\uvicorn ingestion_service.main:app --port 8000
```

Open <http://localhost:8000>. By default, the app creates one labelled demo tender per stage. Some AI-backed decisions need a configured model. See [`docs/end-to-end.md`](docs/end-to-end.md#6-configuration) to configure an authorised Azure model or PostgreSQL. Model calls may send entered content to Azure. Use public or fictional inputs only.

Tests:

```powershell
$env:PYTHONPATH = (Resolve-Path ingestion\src)
ingestion\.venv\Scripts\python -m unittest discover -s ingestion\tests
cd web; npm test
```

**Deploy a demo copy to Azure:**

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2Fameetkonnur%2Frfp-agentic-app%2Fmain%2Finfra%2Fazuredeploy.json)

The button opens the Azure portal with the default single-app setup. The template builds its image from a Git source accessible without sign-in, such as a public fork. For a private checkout, the script can build from local source: run `az login`, then `.\infra\deploy.ps1`. Review prerequisites, charges, validation status and demo limits in [`infra/README.md`](infra/README.md) before deploying.


### Demonstrate role hand-offs

Choose a preset persona from **Demo role** in the header. The selection is saved in this browser; names and permissions are fixed, not configurable. All personas can read tender stages, proof packs, the tracker and audit history.

To plan reviews across active RFPs, open **Tools > Compliance risk tracker** or **Tools > Export control tracker**. Filter to flagged bids, then sort by earliest bid deadline or highest estimated value within each currency. The export view also shows missing permissions, licence plan status and the planned application date, which can fall before the bid deadline. Intake RFPs without an assessment are labelled **Not yet assessed**, not cleared.

| Persona | Available actions |
|---|---|
| Alex Morgan - Bid director | Add and qualify tenders, withdraw them, change screening rules, run backtests, prepare proposals and approve assigned bid, security and submission decisions. Advances Qualification, Proposal and Approval. |
| Sam Taylor - Export-control officer | Update compliance inputs and buyer documents, approve assigned classification, destination, supplier and licence decisions. Advances Compliance and Licensing after all required decisions, including the director's, are approved. |
| Casey Patel - Administrator | Open Configuration, Operations and AI evaluations. Cannot approve bids or change tender records. Configuration editing still requires the server admin key. |
| Jordan Lee - Viewer | Read-only; no tender changes, approvals or administration tools. |

Both decision-making roles can run tender agents, maintain proof references and information layers, and set tender-level AI permissions. **My approvals** shows decisions assigned to the selected role and links to the relevant stage. Switch roles for the next person's work; open forms and configuration access reset on a switch. Switching does not cancel requests already sent.

This is a **demo screen policy, not production access control**. A role selector does not authenticate anyone, and direct API calls are not protected by it. Real deployment needs sign-in and server-side role and tender-access checks. Automatic agent schedules continue independently of the selected persona.

### Configure the portal

Select the **Administrator** demo role and open **Configuration** to view the AI task prompts, data sources, discovery settings, layer permissions and layer-specific model endpoints. To enable editing, set a strong `PORTAL_CONFIG_ADMIN_KEY` as a server secret, then enter it on that page. The key is not prefilled or returned to the browser. Without the key configured, the page is read-only. This is a demo admin control, not a substitute for sign-in and roles.

- **AI prompts:** Change instructions for intake, screening, backtests, compliance, Layer 3 and 4 extraction and proposal work. Evaluations use the same prompts. Changes apply to future model calls, including calls to separately hosted agents. Saved assessments do not change automatically. Keep the requested output fields. Safety rules and standing instructions from the Agent Specs are read-only.
- **Data sources:** Switch TED or the manual NATO simulation on or off, edit public HTTPS notice and OCDS URLs on deployment-approved hosts (`ALLOWED_HOSTS`), and select from the sanctions lists provisioned by the administrator (`SANCTIONS_LISTS_FILE`). Do not put credentials in intake URLs. Export-control and other legal references remain a dated snapshot.
- **Layer AI:** Allow Layer 3 and Layer 4 separately at installation level. Each still needs an opt-in under the tender's **Proof pack > Information layers**. Saving a permission change reopens assessments and excludes existing proposals from AI. Approve the processing environment first.
- **Layer endpoints:** Set separate endpoints for Layer 3 and Layer 4. Add their DNS hosts to `LAYER_MODEL_ALLOWED_HOSTS` on the server first. Managed identity uses the server identity; API keys are read from a named server environment variable and are not stored in the portal database. Empty endpoints use the normal installation model. Use **Use normal model for both** to clear both endpoint overrides.
- **Discovery:** The Discovery tab controls the TED search query, AI score cut-offs (0.8 for notices, 0.7 for frameworks), pages per run (6), AI reviews per source per run (15), notice age limit (30 days), keyword tags, product-code prefixes and defence words. Keywords and product codes prioritize AI review; they do not reject notices before AI reads them. Notices beyond the run limit wait for later runs. Changes require the configuration key. Restore defaults returns these settings to the current values.
- **Screening:** The Rules page controls built-in rule values, Pursue and Review score cut-offs (65 and 40), and AI checks per run (60). Auto-qualify remains on by default at a minimum score of 75. These Rules page edits do not currently require the configuration key; this demo has no real sign-in or role-based API security.
- **Still fixed:** Country lists and aliases, fallback words for identifying framework notices, the maximum notice text sent to AI, screening timing formula and prompt safety instructions are code defaults. Agent run intervals are set with server environment variables.

Overrides are stored in the portal database. Use **Restore default** to remove a prompt override or **Restore defaults** to return all sources to the deployment settings.

## Repository layout

| Path | Contents |
|---|---|
| `ingestion/` | FastAPI service, agents, decision register, tests, Dockerfile |
| `web/` | React + MUI portal |
| `specs/` | Agent Specs, governance, data structure, compliance decisions |
| `docs/` | End-to-end architecture, white paper, detailed reference |
| `infra/` | Azure deployment script and notes |
| `mockup/` | Original in-memory simulation (served at `/simulation/`) |

The previous detailed README is kept as [`docs/reference.md`](docs/reference.md).
