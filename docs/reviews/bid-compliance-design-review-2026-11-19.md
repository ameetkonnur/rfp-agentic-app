# Bid compliance design review, 2026-11-19

Scope: all 153 items in the supplied checklist, version 1.0 (18 November 2026), against the current repository working tree.

Commit: `32ca51c` (`agent-framework`). The working tree includes uncommitted and untracked application and configuration changes; this review is not limited to the committed revision.

The ratings assess repository evidence, not accreditation, legal advice, or the deployed Azure environment. Vendor availability and legal claims were not independently verified. A searched location does not prove that no external control exists.

## Summary

| Severity | MET | DESIGNED | PARTIAL | GAP | NOT EVIDENCED | N/A |
|---|---:|---:|---:|---:|---:|---:|
| Blocker | 0 | 9 | 26 | 2 | 23 | 5 |
| High | 0 | 3 | 16 | 2 | 42 | 8 |
| Medium | 0 | 2 | 0 | 0 | 12 | 3 |

## Profiles and inventory

**Profiles.** The repository describes an Azure public-cloud demo, so CLOUD checks apply; this does not imply it meets the production CLOUD controls. Azure Local and an accredited disconnected enclave are not implemented deployment profiles: checks specific to LOCAL or ENCLAVE are N/A, not passes. ALL-profile checks still apply. The actual deployed resources and any controls outside the repository were not checked.

**Inventory** (paths identify inspected areas, not proof that a control exists):

- Architecture and decision records: `specs/architecture.md`, `specs/governance.md`, `docs/adr-0001-agent-runtime.md` through `docs/adr-0005-scale-and-scope.md`, `docs/functional-gaps.md`.
- Infrastructure as code: `infra/main.bicep`, `infra/pg-admin.bicep`, `infra/azuredeploy.json`; deployment scripts in `infra/deploy.ps1`.
- Azure Policy: no policy definitions or assignments were identified in the inspected infrastructure; external assignments were not checked.
- Agent definitions: `specs/agent-registry.yaml`, `specs/agent-definitions/`, `specs/agents/`, `agents/host.py`, and `mockup/src/agents.js`. Specifications and demo autonomy labels are not evidence of enforced permissions.
- Model gateway or router: `ingestion/src/ingestion_service/model.py` and `remote.py`; no enforced class-aware policy gateway was established.
- Retrieval and indexing: `ingestion/src/ingestion_service/layers.py`, `safe_fetch.py`, `dossier.py` and `evidence.py`; class- and bid-filtered security trimming was not established.
- Workflow and approvals: `ingestion/src/ingestion_service/bidflow.py`, `portal.py`, `main.py`, and `mockup/src/orchestrator.js`.
- Portal routes and authorisation: `web/src/routes.js`, `web/src/api.js`, `web/src/pages/`, and `ingestion/src/ingestion_service/main.py`. Caller-supplied identity and role values do not demonstrate authenticated server-side authorisation.
- Evaluation and back-testing: `ingestion/src/ingestion_service/evals.py`, `backtest.py`, `web/src/pages/Evaluations.jsx`, and `Backtest.jsx`.
- CI/CD: `.github/workflows/deploy.yml`.
- Tests: `ingestion/tests/`, `mockup/test/`, and `web/src/format.test.js` and `web/src/stageGuide.test.jsx`.
- Sample-data paths, not inspected as evidence of safe contents: `ingestion/src/ingestion_service/eval_cases.json`, `ingestion/src/ingestion_service/simulated_nato.json`, `mockup/src/data.js`, and `ingestion/src/ingestion_service/sample_rfp.json`.

The registry lists seven roles/agents, including ingestion and back-test (`specs/agent-registry.yaml:10-35`). The five core bid agents declare the following scopes. These are specifications, not proof of runtime enforcement. The Tender Screening spec says L3, while the reference design expects L4.

| Agent | Declared tools/permissions | Declared autonomy | Runtime enforcement |
|---|---|---|---|
| Tender Screening | `rfp.read`, `screening.write`; spec disallows stage changes and external submission. | L3; score/rank/recommend; bid manager decides qualification. | Not established. |
| Export Classification | `rfp.read`, `decision.write` for a proposed decision; spec disallows final classification and external contact. | L2; recommendation with officer gate. | Not established. |
| Supplier Screening | `rfp.read`, `decision.write` for proposed/held decision; spec disallows releasing holds. | L3; officer releases holds. | Not established. |
| Licence Planning | `rfp.read`, `decision.write` for proposed plan; spec disallows application submission. | L3; officer approves/submits. | Not established. |
| Proposal Compliance | `rfp.read`, `decision.write` for proposed decision; spec disallows bid approval/submission. | L3; bid director approval gate. | Not established. |

Spec citations: `specs/agent-definitions/screening.agent.yaml:50-58,73-80,105-112,123-126`; `specs/agent-definitions/export-classification.agent.yaml:46-54,68-75,88-99,112-115`; `specs/agent-definitions/supplier-screening.agent.yaml:44-52,66-73,79-91,104-107`; `specs/agent-definitions/licence-planning.agent.yaml:44-53,67-74,82-98,110-113`; `specs/agent-definitions/proposal-compliance.agent.yaml:45-54,68-75,82-100,112-115`. The decision API accepts caller-provided identity and role values (`ingestion/src/ingestion_service/main.py:556-564,773-779`), so the spec permissions do not establish enforced actor identity.

## Direct security finding

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | `ingestion/src/ingestion_service/main.py` | 553-564, 773-780 | Approval requests accept a caller-supplied name and role. If no external authentication and authorisation layer protects these routes, a reachable caller can impersonate an approver. | 8/10 |
| 2 | 🟠 HIGH | `ingestion/src/ingestion_service/main.py` | 497-508 | The back-test upload path passes uploaded content to processing without the marking guard used on other upload routes. A caller able to reach it could submit controlled content. | 9/10 |

The infrastructure template configures external ingress (`infra/main.bicep:169-170`), but live access and upstream protections were not tested. Derive roles and identity from authenticated claims and enforce authorisation at each endpoint. Add the classified-marking guard to the back-test upload path and test that it rejects marked content.

## Blockers to fix first

- **DATA-01 (DESIGNED):** Universal D0-D5 assignment and unknown-as-D4 default not established. **Fix:** Add class assignment at every entry point with a D4 default.
- **DATA-02 (NOT EVIDENCED):** A single class-aware decision point and network block on direct model calls not established. **Fix:** Route all inference through an enforced policy gateway.
- **DATA-03 (NOT EVIDENCED):** Class-aware fail-closed routing and outage/fallback tests not established. **Fix:** Deny unknown or unauthorised calls; test 429/503 and prohibited fallbacks.
- **DATA-04 (DESIGNED):** Server-side bid and class security trimming not established. **Fix:** Filter retrieval by bid and authorised class before prompts.
- **DATA-05 (PARTIAL):** Marking checks are limited; comprehensive D5 rejection and metadata-only storage not established. **Fix:** Block D5 before extraction and retain only allowed metadata.
- **DATA-06 (PARTIAL):** Layer-3 cloud processing exists; named-account access, buyer permission and layer-4 metadata-only handling are not established. **Fix:** Enforce layer-specific intake and named-user access; allow D3 cloud processing only with recorded buyer permission.
- **DATA-08 (NOT EVIDENCED):** D4-local default and scoped exception controls not established. **Fix:** Block D4 cloud inference except through a recorded, compliant exception.
- **DATA-09 (NOT EVIDENCED):** ITAR/EAR cloud prohibition and local licence-based access not established. **Fix:** Deny US-controlled technical data at the cloud boundary and check local authorisation.
- **DATA-10 (DESIGNED):** Derived data and logs do not have established class propagation. **Fix:** Propagate the highest source class to all derived stores.
- **DATA-12 (DESIGNED):** An implemented outbound D4/D5 permit and channel check not established. **Fix:** Enforce and test one gate for every outbound channel.
- **CLOUD-01 (NOT EVIDENCED):** Approved Azure-sold model and preview/partner policy not established. **Fix:** Add approved-model and eligibility deny policies.
- **CLOUD-02 (NOT EVIDENCED):** A policy denying Global and Developer SKUs not established. **Fix:** Deny forbidden SKUs and validate deployment types.
- **CLOUD-07 (NOT EVIDENCED):** A runtime restriction preventing D1+ agents from using web/Bing tools not established. **Fix:** Enforce and test per-agent tool restrictions.
- **CLOUD-08 (GAP):** Public access is configured; required private networking and egress controls are not established. **Fix:** Disable public data-path access and add private endpoints and controlled egress.
- **CLOUD-09 (GAP):** The deployment uses one app identity, not distinct agent identities; key disablement, PIM and MFA are not established. **Fix:** Configure least-privilege identities, disable keys and enforce privileged access controls.
- **LOCAL-01 (DESIGNED):** Cloud demo described; section 0 class boundaries for each pattern not established. **Fix:** Document and enforce environment-specific class limits.
- **TRACE-03 (PARTIAL):** Approver role and identity are supplied by the caller, not proven authenticated. **Fix:** Enforce officer and director gates using verified identities.
- **TSA-02 (PARTIAL):** Upload support exists; public-only autonomous intake and connector terms are not established. **Fix:** Restrict autonomous collection to approved public feeds with layer checks.
- **TSA-03 (PARTIAL):** Capability, timing, value and region checks exist; all required hard filters and sourced reasons are not established. **Fix:** Add tested eligibility rules and citations.
- **TSA-05 (PARTIAL):** Deadline logic lacks all required time zones, confirmation and reminders. **Fix:** Add confirmed timezone-aware deadline records and reminders.
- **TSA-06 (NOT EVIDENCED):** Corrigenda monitoring, rescreening and alerts not established. **Fix:** Add change detection and alerting.
- **TSA-07 (NOT EVIDENCED):** Screening logic exists; enforceable screening-only permissions are not shown. **Fix:** Restrict agent tools and test forbidden actions.
- **ECA-01 (PARTIAL):** Classification assessment exists; complete item/list/version coverage is not established. **Fix:** Add component, software and technology classifications with list references.
- **ECA-02 (NOT EVIDENCED):** Effective-date lookup and retained list versions are not established. **Fix:** Version lists and test date-specific lookup.
- **ECA-03 (PARTIAL):** A recommendation exists; authenticated officer-only final decisions are not enforced. **Fix:** Separate recommendations and authenticate officer decisions.
- **ECA-05 (PARTIAL):** Classification assessment exists; coverage of all software and technical data is not established. **Fix:** Model all controlled item types and require review.
- **ECA-07 (NOT EVIDENCED):** D4-local routing or scoped exception gate not established. **Fix:** Enforce class-aware routing with default cloud denial.
- **SSA-01 (PARTIAL):** Screening support exists; all parties, owners, lists and change-triggered checks are not established. **Fix:** Add approved feeds, ownership screening and refresh tests.
- **SSA-02 (NOT EVIDENCED):** SAFE cost-share and EDIP/NATO eligibility calculations not established. **Fix:** Implement and test deterministic programme rules.
- **SSA-03 (PARTIAL):** Decision workflow and audit exist; automatic holds, authorised release and false-hold measurement are not established. **Fix:** Authorise and audit releases and measure false holds.
- **LPA-01 (PARTIAL):** Licence planning exists; the full licence map and history-based assumptions are not established. **Fix:** Add route fields and owned lead-time history.
- **LPA-02 (PARTIAL):** Lead time is considered, but a delivery/penalty critical-path gate is not established. **Fix:** Link licences to schedules and flag conflicts before submission.
- **LPA-03 (NOT EVIDENCED):** ISP notification tracking and four-week approval gate not established. **Fix:** Add notification records and a deterministic gate.
- **LPA-04 (NOT EVIDENCED):** Agreement permit triggers not established. **Fix:** Add an agreement register and pre-signature check.
- **LPA-05 (NOT EVIDENCED):** Outbound technical-data and assistance permit checks not established. **Fix:** Gate outbound transfers on a permit and channel check.
- **LPA-06 (NOT EVIDENCED):** US approval, notification and de-minimis handling not established. **Fix:** Add US-content records and tested rules.
- **LPA-08 (PARTIAL):** Application generation exists; enforced submit restrictions and planned/actual dates are not established. **Fix:** Deny submission tools to agents and record dates.
- **LPA-09 (PARTIAL):** Export-control security-of-supply evidence not established. **Fix:** Add evidence templates and validation.
- **PCA-01 (PARTIAL):** Requirement mapping exists; complete extraction, source pages and all matrix fields are not established. **Fix:** Add source/page references and extraction tests.
- **PCA-02 (PARTIAL):** Readiness/gate workflow exists; missing mandatory evidence blocking and authorised reasoned override are not established. **Fix:** Add an enforced evidence gate and identity-backed override audit.
- **PCA-03 (NOT EVIDENCED):** The full set of formal submission checks is not established. **Fix:** Add deterministic checks for format, deadlines, signatures and channel.
- **PCA-04 (PARTIAL):** Exclusion declarations and dated certificates not established. **Fix:** Add certificate records and validity checks.
- **PCA-05 (PARTIAL):** Complete selection-evidence and clearance-capability checks not established. **Fix:** Add an evidence register and tender validation.
- **PCA-06 (PARTIAL):** Subcontractor commitments, clearance levels and validity comparison not established. **Fix:** Add a clearance register and date/level checks.
- **PCA-07 (PARTIAL):** Itemised Article 23 supply evidence not established. **Fix:** Add item-by-item evidence and completion checks.
- **PCA-10 (PARTIAL):** Every draft statement is not verified against company evidence. **Fix:** Require citations and flag unsupported claims.
- **PCA-12 (PARTIAL):** Human portal submission, receipt and follow-up tracking not established. **Fix:** Record human submission, receipt and buyer questions.
- **PRT-02 (NOT EVIDENCED):** Document APIs exist; named-person layer-3 access and layer-4 metadata-only views not established. **Fix:** Enforce layer and membership checks server-side.
- **PRT-06 (PARTIAL):** Approval inbox exists, but identity/role are caller-supplied; step-up and required reasons not established. **Fix:** Authenticate approvers and enforce role, step-up and reasons.
- **PRT-09 (NOT EVIDENCED):** Verified per-request authorisation with role, bid, class, clearance and licence attributes not established. **Fix:** Enforce deny-by-default authentication and attribute-based authorisation.
- **GOV-01 (DESIGNED):** Decision rights are described; runtime tool permissions are not established. **Fix:** Enforce and test per-agent tool allow-lists.
- **GOV-02 (PARTIAL):** Approval status is checked, but roles and identities are caller-supplied; strong authentication and no-self-approval not established. **Fix:** Derive identity from authenticated claims and enforce both gates.
- **GOV-05 (DESIGNED):** Human-release rule is described; outbound enforcement not established. **Fix:** Gate every external-write tool on human release.
- **GOV-06 (NOT EVIDENCED):** Required deterministic hard rules and tests not established. **Fix:** Implement and test each listed hard rule.
- **GOV-08 (DESIGNED):** Per-agent/tender access is specified; bid isolation and competing-consortium barriers not established. **Fix:** Enforce bid-scoped access and isolation tests.
- **GOV-10 (DESIGNED):** Untrusted-input/tool policy described; runtime enforcement and tests not established. **Fix:** Enforce allow-lists and add injection tests.
- **EVAL-02 (NOT EVIDENCED):** In-flight no-write shadow mode and per-gate comparisons not established. **Fix:** Add shadow isolation and human comparison records.
- **EVAL-08 (NOT EVIDENCED):** Production-equivalent classification and routing not established. **Fix:** Apply production policy to all evaluation data and calls.
- **AUD-01 (PARTIAL):** Agent-run records and audit UI exist; append-only protection and all required evidence/version/decision fields not established. **Fix:** Persist required fields in tamper-resistant append-only storage.
- **AUD-02 (NOT EVIDENCED):** Audit classification and matching storage profile not established. **Fix:** Propagate record class and enforce storage placement.

**Not applicable to supported profiles:** LOCAL-03, LOCAL-05, LOCAL-06, LOCAL-10, LOCAL-11. These must be addressed before supporting the corresponding local/enclave profile.

## All findings

| ID | Status | Evidence | What is missing | Proposed fix |
|---|---|---|---|---|
| DATA-01 | DESIGNED | `docs/ai-data.md:18-20` | Universal D0-D5 assignment and unknown-as-D4 default not established. | Add class assignment at every entry point with a D4 default. |
| DATA-02 | NOT EVIDENCED | `README.md:105-117` | A single class-aware decision point and network block on direct model calls not established. | Route all inference through an enforced policy gateway. |
| DATA-03 | NOT EVIDENCED | `specs/architecture.md:61-64` | Class-aware fail-closed routing and outage/fallback tests not established. | Deny unknown or unauthorised calls; test 429/503 and prohibited fallbacks. |
| DATA-04 | DESIGNED | `specs/data-structure.md:297-300` | Server-side bid and class security trimming not established. | Filter retrieval by bid and authorised class before prompts. |
| DATA-05 | PARTIAL | `README.md:156-157`; `docs/ai-data.md:18-20` | Marking checks are limited; comprehensive D5 rejection and metadata-only storage not established. | Block D5 before extraction and retain only allowed metadata. |
| DATA-06 | PARTIAL | `README.md:156-157,174`; `docs/ai-data.md:20` | Layer-3 cloud processing exists; named-account access, buyer permission and layer-4 metadata-only handling are not established. | Enforce layer-specific intake and named-user access; allow D3 cloud processing only with recorded buyer permission. |
| DATA-07 | NOT EVIDENCED | `docs/ai-data.md:18-20` | Per-tender terms do not govern cloud use and sharing. | Store buyer permissions and deny unclear cases. |
| DATA-08 | NOT EVIDENCED | `infra/main.bicep:17,41-55` | D4-local default and scoped exception controls not established. | Block D4 cloud inference except through a recorded, compliant exception. |
| DATA-09 | NOT EVIDENCED | `docs/ai-data.md:20; ingestion/src/ingestion_service/main.py:497-508` | ITAR/EAR cloud prohibition and local licence-based access not established. | Deny US-controlled technical data at the cloud boundary and check local authorisation. |
| DATA-10 | DESIGNED | `specs/data-structure.md:297-300` | Derived data and logs do not have established class propagation. | Propagate the highest source class to all derived stores. |
| DATA-11 | NOT EVIDENCED | `docs/ai-data.md:18-20` | DPIA and minimised clearance-data retention not established. | Record the DPIA and restrict people data and retention. |
| DATA-12 | DESIGNED | `specs/governance.md:9-16` | An implemented outbound D4/D5 permit and channel check not established. | Enforce and test one gate for every outbound channel. |
| DATA-13 | NOT EVIDENCED | `specs/data-structure.md:297-300` (inspected class/access design) | Class-aware translation and binding original-text references not established. | Apply routing to translation and retain original source text. |
| DATA-14 | PARTIAL | `README.md:49`; `.github/workflows/deploy.yml:1-49` | Production-class enforcement in back-tests and source-data scanning not established. | Enforce production routing and scan for non-synthetic data. |
| CLOUD-01 | NOT EVIDENCED | `infra/main.bicep:52-57` | Approved Azure-sold model and preview/partner policy not established. | Add approved-model and eligibility deny policies. |
| CLOUD-02 | NOT EVIDENCED | `infra/main.bicep:17,52-57` | A policy denying Global and Developer SKUs not established. | Deny forbidden SKUs and validate deployment types. |
| CLOUD-03 | NOT EVIDENCED | `docs/ai-data.md:51,74` | Complete version/region/SKU inventory and Global-only plan not established. | Maintain an approved model-region-SKU inventory. |
| CLOUD-04 | PARTIAL | `docs/ai-data.md:18-20` | Abuse-monitoring decision and linked D3 routing rule not established. | Record the decision and enforce buyer restrictions. |
| CLOUD-05 | NOT EVIDENCED | `README.md:105-117` | Foundry Agent Service standard setup with customer-owned state not established. | If Agent Service is used, configure the required owned stores; otherwise document exclusion. |
| CLOUD-06 | NOT EVIDENCED | `docs/ai-data.md:18-20` | D2+ Responses storage/background restrictions and batch cleanup not established. | Enforce storage/background rules and batch cleanup where those APIs are used. |
| CLOUD-07 | NOT EVIDENCED | `specs/governance.md:11-16` | A runtime restriction preventing D1+ agents from using web/Bing tools not established. | Enforce and test per-agent tool restrictions. |
| CLOUD-08 | GAP | `infra/main.bicep:48,169-170` | Public access is configured; required private networking and egress controls are not established. | Disable public data-path access and add private endpoints and controlled egress. |
| CLOUD-09 | GAP | `infra/main.bicep:29-31,178-187`; `docs/adr-0004-private-network-and-rbac.md:3` | The deployment uses one app identity, not distinct agent identities; key disablement, PIM and MFA are not established. | Configure least-privilege identities, disable keys and enforce privileged access controls. |
| CLOUD-10 | NOT EVIDENCED | `infra/main.bicep:34-50` (inspected account configuration) | Applicable customer-managed keys and purge protection not established. | Configure same-region CMKs and purge protection for applicable services. |
| CLOUD-11 | NOT EVIDENCED | `infra/README.md:73-74` (inspected deployment guidance) | Lockbox and support-plan decision not established. | Record the decision and support plan. |
| CLOUD-12 | NOT EVIDENCED | `docs/ai-data.md:41,51-52` | Complete data-path service and preview inventory not established. | Inventory services and prohibit D1+ on unapproved data paths. |
| CLOUD-13 | NOT EVIDENCED | `specs/governance.md:11-16` | Prompt and document attack blocking policies not established. | Configure and test both Prompt Shields. |
| CLOUD-14 | PARTIAL | `README.md:64` | Citation-related functionality does not establish complete independent groundedness verification. | Test an app-owned citation check for every output. |
| CLOUD-15 | PARTIAL | `infra/main.bicep:52-57` | A model version is pinned; retirement ownership and a release regression gate are not established. | Track retirement and require back-tests on model changes. |
| CLOUD-16 | NOT EVIDENCED | `docs/ai-data.md:18-20` | D3+ trace-content suppression or equally protected trace storage not established. | Disable sensitive content capture or enforce matching-class storage. |
| CLOUD-17 | NOT EVIDENCED | `specs/governance.md:18-21` | Purview configuration and complete agent audit coverage not established. | Configure applicable Purview controls and an agent audit log. |
| CLOUD-18 | NOT EVIDENCED | `docs/ai-data.md:52` | Defender decision and DPIA/data-map entry not established. | Record a decision and data flows. |
| CLOUD-19 | NOT EVIDENCED | `infra/main.bicep:5-17` | Approved regional DR and submission-day continuity plan not established. | Define and test class-compliant failover and manual fallback. |
| CLOUD-20 | NOT EVIDENCED | `infra/main.bicep:5-17` (inspected deployment template; management-group assignments not evidenced) | Management-group policy assignments covering the controls not established. | Add and assign management-group deny/audit policies. |
| LOCAL-01 | DESIGNED | `README.md:105-117`; `docs/functional-gaps.md:21` | Cloud demo described; section 0 class boundaries for each pattern not established. | Document and enforce environment-specific class limits. |
| LOCAL-02 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; design clusters before claiming enclave support. |
| LOCAL-03 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; accreditation required before use. |
| LOCAL-04 | N/A | `README.md:105-117` | Azure Local model profile unsupported. | N/A; select a local serving stack before use. |
| LOCAL-05 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; require verified local model sources before use. |
| LOCAL-06 | N/A | `docs/functional-gaps.md:21` | Azure Local model profile unsupported. | N/A; approve model licences before use. |
| LOCAL-07 | N/A | `docs/functional-gaps.md:21` | Azure Local model profile unsupported. | N/A; assess model origin before use. |
| LOCAL-08 | N/A | `docs/functional-gaps.md:21` | Azure Local model profile unsupported. | N/A; compare models and set autonomy before use. |
| LOCAL-09 | N/A | `docs/functional-gaps.md:21` | Azure Local model profile unsupported. | N/A; size GPU capacity before use. |
| LOCAL-10 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; establish controlled imports before use. |
| LOCAL-11 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; establish reviewed exports and approved cryptography before use. |
| LOCAL-12 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; design disconnected identity before use. |
| LOCAL-13 | N/A | `docs/functional-gaps.md:21` | Azure Local profile unsupported. | N/A; establish baseline and detection before use. |
| LOCAL-14 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; establish disconnected monitoring before use. |
| LOCAL-15 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; schedule and test updates before use. |
| LOCAL-16 | NOT EVIDENCED | `README.md:105-117` | Same code and image across cloud and local profiles not verified. | Build and test common images and configuration overlays. |
| LOCAL-17 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; establish encrypted backups and restore tests before use. |
| LOCAL-18 | N/A | `docs/functional-gaps.md:21` | Enclave unsupported. | N/A; assess cost and support before use. |
| SEC-01 | NOT EVIDENCED | `specs/governance.md:3-27` (inspected governance design) | NIS2 applicability assessment not established. | Record legal applicability and the decision owner. |
| SEC-02 | DESIGNED | `specs/governance.md:3-27` | Security controls are described; complete NIS2 measure-to-control mapping and implementation are not established. | Map each measure to an owned control and evidence. |
| SEC-03 | NOT EVIDENCED | `specs/governance.md:3-27` (inspected governance design) | Incident reporting runbook and deadlines not established. | Write and exercise a timed incident runbook. |
| SEC-04 | GAP | `infra/main.bicep`; `docs/adr-0004-private-network-and-rbac.md:3` | Separate agent identities and least-privilege access not established. | Use separate managed identities and scoped roles. |
| SEC-05 | NOT EVIDENCED | `SECURITY-REVIEW.md:13-20,35-45` | Complete CI scans, SBOM, signed images and branch protection not established. | Add scanning, SBOM, image signing and required checks. |
| SEC-06 | NOT EVIDENCED | `SECURITY-REVIEW.md:31-32` | The earlier review reported unpinned agent dependencies; the current full model/package/MCP allow-list has not been verified. | Pin and audit dependencies; approve model and tool sources. |
| SEC-07 | NOT EVIDENCED | `SECURITY-REVIEW.md:13-20` | Penetration test and AI red-team exercise not established. | Commission and record both before go-live. |
| SEC-08 | NOT EVIDENCED | `README.md:105-117` (inspected deployment design) | Recovery objectives and deadline-day manual fallback not established. | Set targets and test fallback procedures. |
| SEC-09 | NOT EVIDENCED | `docs/adr-0004-private-network-and-rbac.md:3` | JIT privileges, workstations and break-glass process not established. | Define and test privileged-access controls. |
| SEC-10 | NOT EVIDENCED | `docs/adr-0004-private-network-and-rbac.md:3` | Security-sensitive activity and procurement assessment not established. | Record the assessment and required consultation. |
| TRACE-01 | PARTIAL | `specs/agent-registry.yaml:10-35; ingestion/src/ingestion_service/bidflow.py:384-438` | Five labels exist; case-aligned scope and runtime permissions are not established. | Enforce per-agent tools and decision rights. |
| TRACE-02 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:475-554,729-740` | A distinct, bid-isolated squad and state are not shown. | Create bid-scoped squads and stores. |
| TRACE-03 | PARTIAL | `ingestion/src/ingestion_service/main.py:556-564,773-779; ingestion/src/ingestion_service/bidflow.py:663-713` | Approver role and identity are supplied by the caller, not proven authenticated. | Enforce officer and director gates using verified identities. |
| TRACE-04 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:406-413` | A reference exists; complete jurisdictions, source ownership and effective dates are not established. | Add an owned, dated jurisdictional catalogue. |
| TRACE-05 | NOT EVIDENCED | `ingestion/tests/test_bidflow.py:1` | No problem-to-feature-to-test matrix covering every named challenge. | Add a traceability matrix and missing tests. |
| TRACE-06 | PARTIAL | `ingestion/src/ingestion_service/backtest.py:1` | All five specified measures are not computed from platform records. | Define owned queries for the five measures. |
| TRACE-07 | NOT EVIDENCED | `ingestion/tests/test_runner.py:1` | Deadline-peak and doubled-volume capacity results are not established. | Add queue design and representative load tests. |
| TSA-01 | PARTIAL | `ingestion/src/ingestion_service/ted.py:28-35; ingestion/src/ingestion_service/main.py:60-75,217-227` | A TED connector exists; required national and NATO coverage, feed monitoring and alerts are not established. | Add and monitor the missing approved sources. |
| TSA-02 | PARTIAL | `ingestion/src/ingestion_service/main.py:369-409,746-760` | Upload support exists; public-only autonomous intake and connector terms are not established. | Restrict autonomous collection to approved public feeds with layer checks. |
| TSA-03 | PARTIAL | `ingestion/src/ingestion_service/screening.py:94-160` | Capability, timing, value and region checks exist; all required hard filters and sourced reasons are not established. | Add tested eligibility rules and citations. |
| TSA-04 | PARTIAL | `ingestion/src/ingestion_service/main.py:346-367` | Opportunity confirmation exists; required named bid/no-bid decisions and undecided-eligible alerts are not established. | Require a decision record and alert on eligible items without one. |
| TSA-05 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:245-270` | Deadline logic lacks all required time zones, confirmation and reminders. | Add confirmed timezone-aware deadline records and reminders. |
| TSA-06 | NOT EVIDENCED | `ingestion/src/ingestion_service/ted.py:76-100` | Corrigenda monitoring, rescreening and alerts not established. | Add change detection and alerting. |
| TSA-07 | NOT EVIDENCED | `specs/agent-definitions/screening.agent.yaml:50-80; ingestion/src/ingestion_service/main.py:783-787` | Screening logic exists; enforceable screening-only permissions are not shown. | Restrict agent tools and test forbidden actions. |
| ECA-01 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:379-405` | Classification assessment exists; complete item/list/version coverage is not established. | Add component, software and technology classifications with list references. |
| ECA-02 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:384-405` | Effective-date lookup and retained list versions are not established. | Version lists and test date-specific lookup. |
| ECA-03 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:663-713` | A recommendation exists; authenticated officer-only final decisions are not enforced. | Separate recommendations and authenticate officer decisions. |
| ECA-04 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:740-790` | No PLM, list, destination or end-use change triggers established. | Add event-triggered reclassification. |
| ECA-05 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:379-405` | Classification assessment exists; coverage of all software and technical data is not established. | Model all controlled item types and require review. |
| ECA-06 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:138-155,406-413` | End-use assessment exists; required catch-all and red-flag rules are not established. | Add deterministic flags and officer review. |
| ECA-07 | NOT EVIDENCED | `ingestion/src/ingestion_service/main.py:151-164,735-760` | D4-local routing or scoped exception gate not established. | Enforce class-aware routing with default cloud denial. |
| SSA-01 | PARTIAL | `ingestion/src/ingestion_service/sanctions.py:1; ingestion/src/ingestion_service/screening.py:169-210` | Screening support exists; all parties, owners, lists and change-triggered checks are not established. | Add approved feeds, ownership screening and refresh tests. |
| SSA-02 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:157-205` | SAFE cost-share and EDIP/NATO eligibility calculations not established. | Implement and test deterministic programme rules. |
| SSA-03 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:663-713` | Decision workflow and audit exist; automatic holds, authorised release and false-hold measurement are not established. | Authorise and audit releases and measure false holds. |
| SSA-04 | NOT EVIDENCED | `ingestion/src/ingestion_service/screening.py:169-210` | Brokering permits and anti-corruption due diligence not established. | Add intermediary checks and records. |
| SSA-05 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:157-205` | Supplier classification, origin and US-content requests and missing-data flags not established. | Add required fields and risk states. |
| SSA-06 | PARTIAL | `ingestion/src/ingestion_service/evidence.py:27-63` | Article 23 supply-chain evidence workflow not established. | Add evidence templates and completion checks. |
| LPA-01 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:206-270` | Licence planning exists; the full licence map and history-based assumptions are not established. | Add route fields and owned lead-time history. |
| LPA-02 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:245-283` | Lead time is considered, but a delivery/penalty critical-path gate is not established. | Link licences to schedules and flag conflicts before submission. |
| LPA-03 | NOT EVIDENCED | `ingestion/src/ingestion_service/licence_apps.py:13-35` | ISP notification tracking and four-week approval gate not established. | Add notification records and a deterministic gate. |
| LPA-04 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:284-295` | Agreement permit triggers not established. | Add an agreement register and pre-signature check. |
| LPA-05 | NOT EVIDENCED | `ingestion/src/ingestion_service/main.py:746-760` | Outbound technical-data and assistance permit checks not established. | Gate outbound transfers on a permit and channel check. |
| LPA-06 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:206-270` | US approval, notification and de-minimis handling not established. | Add US-content records and tested rules. |
| LPA-07 | PARTIAL | `ingestion/src/ingestion_service/licence_apps.py:13-35` | Complete licence register and expiry alerts not established. | Add required register fields and alerts. |
| LPA-08 | PARTIAL | `ingestion/src/ingestion_service/licence_apps.py:13-35; ingestion/src/ingestion_service/main.py:773-779` | Application generation exists; enforced submit restrictions and planned/actual dates are not established. | Deny submission tools to agents and record dates. |
| LPA-09 | PARTIAL | `ingestion/src/ingestion_service/evidence.py:27-63` | Export-control security-of-supply evidence not established. | Add evidence templates and validation. |
| PCA-01 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:414-474` | Requirement mapping exists; complete extraction, source pages and all matrix fields are not established. | Add source/page references and extraction tests. |
| PCA-02 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:296-323,714-727` | Readiness/gate workflow exists; missing mandatory evidence blocking and authorised reasoned override are not established. | Add an enforced evidence gate and identity-backed override audit. |
| PCA-03 | NOT EVIDENCED | `ingestion/src/ingestion_service/bidflow.py:296-323` | The full set of formal submission checks is not established. | Add deterministic checks for format, deadlines, signatures and channel. |
| PCA-04 | PARTIAL | `ingestion/src/ingestion_service/evidence.py:27-63` | Exclusion declarations and dated certificates not established. | Add certificate records and validity checks. |
| PCA-05 | PARTIAL | `ingestion/src/ingestion_service/evidence.py:27-63` | Complete selection-evidence and clearance-capability checks not established. | Add an evidence register and tender validation. |
| PCA-06 | PARTIAL | `ingestion/src/ingestion_service/evidence.py:27-63` | Subcontractor commitments, clearance levels and validity comparison not established. | Add a clearance register and date/level checks. |
| PCA-07 | PARTIAL | `ingestion/src/ingestion_service/evidence.py:63` | Itemised Article 23 supply evidence not established. | Add item-by-item evidence and completion checks. |
| PCA-08 | NOT EVIDENCED | `ingestion/src/ingestion_service/evidence.py:27-63` | Subcontracting-share and range plan not established. | Add fields and tender-rule validation. |
| PCA-09 | NOT EVIDENCED | `ingestion/src/ingestion_service/evidence.py:27-63` | Offset register and handoff to licence planning not established. | Add linked offset and transfer records. |
| PCA-10 | PARTIAL | `ingestion/src/ingestion_service/drafting.py:26-60` | Every draft statement is not verified against company evidence. | Require citations and flag unsupported claims. |
| PCA-11 | NOT EVIDENCED | `ingestion/src/ingestion_service/drafting.py:37-60` | Business-secret marking and justification not established. | Add marking and buyer-instruction checks. |
| PCA-12 | PARTIAL | `ingestion/src/ingestion_service/main.py:610-620,773-787` | Human portal submission, receipt and follow-up tracking not established. | Record human submission, receipt and buyer questions. |
| PCA-13 | NOT EVIDENCED | `ingestion/src/ingestion_service/backtest.py:1` | Written debrief request and evaluation intake not established. | Track requests and use reviewed reasons as evaluation labels. |
| PRT-01 | PARTIAL | `web/src/pages/Funnel.jsx:96-106` | Risk table includes deadline and pending action; all screened tenders, eligibility reasons and eligible-but-undecided highlighting are not established. | Add these fields and decision filters. |
| PRT-02 | NOT EVIDENCED | `web/src/api.js:38-47` | Document APIs exist; named-person layer-3 access and layer-4 metadata-only views not established. | Enforce layer and membership checks server-side. |
| PRT-03 | NOT EVIDENCED | `web/src/pages/Tender.jsx:1-13,95-106` | Matrix view exists; required filters and exact-page links not established. | Add the filters and source-page links. |
| PRT-04 | PARTIAL | `web/src/pages/Tracker.jsx:10-46` | Tracker shows deadlines; specified queues, linked licence timeline, ISP tracker and alerts are not established. | Add missing queues and linked licence data. |
| PRT-05 | NOT EVIDENCED | `web/src/pages/Operations.jsx:12-68` | Clearance register and staff-to-bid comparison not established. | Add clearance records and availability comparisons. |
| PRT-06 | PARTIAL | `web/src/pages/Approvals.jsx:15-49`; `ingestion/src/ingestion_service/main.py:773-780` | Approval inbox exists, but identity/role are caller-supplied; step-up and required reasons not established. | Authenticate approvers and enforce role, step-up and reasons. |
| PRT-07 | NOT EVIDENCED | `web/src/pages/Operations.jsx:12-68` | Five measures and monthly sponsor reporting not established. | Add specified KPI definitions and reporting. |
| PRT-08 | NOT EVIDENCED | `web/src/App.jsx:94-105` | Environment labels and feedback-to-evaluation flow not established. | Add clear environment, source and feedback handling. |
| PRT-09 | NOT EVIDENCED | `ingestion/src/ingestion_service/main.py:730-780` | Verified per-request authorisation with role, bid, class, clearance and licence attributes not established. | Enforce deny-by-default authentication and attribute-based authorisation. |
| GOV-01 | DESIGNED | `specs/governance.md:3-9` | Decision rights are described; runtime tool permissions are not established. | Enforce and test per-agent tool allow-lists. |
| GOV-02 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:767-770`; `ingestion/src/ingestion_service/main.py:773-780` | Approval status is checked, but roles and identities are caller-supplied; strong authentication and no-self-approval not established. | Derive identity from authenticated claims and enforce both gates. |
| GOV-03 | DESIGNED | `specs/evaluation-plan.md:18-26` | Evaluation intent does not establish a promotion record and officer sign-off. | Gate promotion on recorded scores and approval. |
| GOV-04 | NOT EVIDENCED | `specs/evaluation-plan.md:18-26` | Re-evaluation and required demotion triggers not established. | Block promotion on misses and relevant changes pending back-test. |
| GOV-05 | DESIGNED | `specs/governance.md:9-16` | Human-release rule is described; outbound enforcement not established. | Gate every external-write tool on human release. |
| GOV-06 | NOT EVIDENCED | `specs/evaluation-plan.md:3-17` | Required deterministic hard rules and tests not established. | Implement and test each listed hard rule. |
| GOV-07 | DESIGNED | `specs/evaluation-plan.md:13-17` | Expert review is specified; abstention thresholds and implemented handoff not established. | Define thresholds and require human handoff. |
| GOV-08 | DESIGNED | `specs/governance.md:5-9` | Per-agent/tender access is specified; bid isolation and competing-consortium barriers not established. | Enforce bid-scoped access and isolation tests. |
| GOV-09 | DESIGNED | `specs/governance.md:23-27` | Kill switch described; operation and tests not established. | Implement per-agent and bid-wide stop controls. |
| GOV-10 | DESIGNED | `specs/governance.md:11-16` | Untrusted-input/tool policy described; runtime enforcement and tests not established. | Enforce allow-lists and add injection tests. |
| EVAL-01 | GAP | `ingestion/src/ingestion_service/backtest.py:1,87-90` | Replay uses today's rules, not historical control-list versions. | Load dated cases and versioned rules. |
| EVAL-02 | NOT EVIDENCED | `web/src/pages/Evaluations.jsx:13-15,160-172` | In-flight no-write shadow mode and per-gate comparisons not established. | Add shadow isolation and human comparison records. |
| EVAL-03 | NOT EVIDENCED | `ingestion/src/ingestion_service/evals.py:1-8,58-85` | Authority reasons and blind officer review as ground truth not established. | Add sourced labels and a blind-review workflow. |
| EVAL-04 | PARTIAL | `ingestion/src/ingestion_service/evals.py:24-26,153-159` | Metrics exist; all four scorecard measures and zero-missed mandatory requirement target not established. | Add required metrics and release thresholds. |
| EVAL-05 | NOT EVIDENCED | `.github/workflows/deploy.yml:1-49` | Change-triggered regression that blocks promotion not established. | Add a required evaluation gate for all listed changes. |
| EVAL-06 | NOT EVIDENCED | `ingestion/src/ingestion_service/evals.py:1-8` | Same-set cloud/local comparison per agent not established. | Add paired model/profile evaluation. |
| EVAL-07 | NOT EVIDENCED | `specs/evaluation-plan.md:9-26` | D4-cloud and cross-bid leakage red-team cases not established. | Add and run the specified adversarial tests. |
| EVAL-08 | NOT EVIDENCED | `ingestion/src/ingestion_service/evals.py:1-8,101-105` | Production-equivalent classification and routing not established. | Apply production policy to all evaluation data and calls. |
| AUD-01 | PARTIAL | `ingestion/src/ingestion_service/bidflow.py:804-820`; `web/src/pages/Audit.jsx:84-122` | Agent-run records and audit UI exist; append-only protection and all required evidence/version/decision fields not established. | Persist required fields in tamper-resistant append-only storage. |
| AUD-02 | NOT EVIDENCED | `specs/governance.md:18-21` | Audit classification and matching storage profile not established. | Propagate record class and enforce storage placement. |
| AUD-03 | NOT EVIDENCED | `specs/governance.md:18-21` | Applicable legal and contractual retention configuration not established. | Configure and monitor retention per rule and contract. |
| AUD-04 | NOT EVIDENCED | `web/src/pages/Audit.jsx:84-122` | Audit view exists; per-bid and per-licence evidence-pack export not established. | Add reproducible evidence-pack exports. |
| AUD-05 | DESIGNED | `specs/governance.md:18-21` | Replay/pinning specified; re-running with identical inputs and versions not established. | Snapshot and pin inputs, rules, model and prompts. |
| AUD-06 | NOT EVIDENCED | `specs/governance.md:18-27` | Past-breach alert, preservation and escalation not established. | Add alerts, preservation and officer/legal escalation. |
| REG-01 | NOT EVIDENCED | `specs/governance.md:3-27; specs/evaluation-plan.md:3-26` | Documented AI Act assessment not established. | Record a current assessment and accountable owner. |
| REG-02 | NOT EVIDENCED | `specs/governance.md:5-9,18-27` | DPIA, processing records, legal basis, terms and retention not established. | Complete and record GDPR artefacts before pilot. |
| REG-03 | NOT EVIDENCED | `infra/main.bicep:34-50` | Model deployment configured; service-by-service Microsoft terms review not established. | Record applicable terms for every service. |
| REG-04 | NOT EVIDENCED | `specs/governance.md:5-9` | Per-bid buyer and Security Aspects Letter processing decisions not established. | Record terms and enforce each processing decision. |
| REG-05 | NOT EVIDENCED | `specs/governance.md:18-27` | Rule owners, effective/review dates and approval/versioning not established. | Govern and version rule metadata and approvals. |
| REG-06 | NOT EVIDENCED | `specs/governance.md:18-27` | Rule-change monitoring and human task workflow not established. | Monitor approved sources and create person-owned tasks. |
| OPS-01 | NOT EVIDENCED | `specs/governance.md:3-9` | Named owners and full RACI not established. | Record named owners and a RACI. |
| OPS-02 | NOT EVIDENCED | `specs/evaluation-plan.md:18-26` | User training plan and records not established. | Provide role-based training and completion records. |
| OPS-03 | NOT EVIDENCED | `ingestion/src/ingestion_service/evals.py:129-148` | Monthly agreement/false-hold monitoring and alerts not established. | Add monthly metrics, thresholds and alerts. |

## Questions for people

- **Export-control officer:** Is any D4 cloud exception permitted? Which control-list sources and licence lead-time assumptions are approved? Are ISP offer notifications per offer or annual?
- **Security officer:** What is the enclave's accreditation scope? Does the cloud service support security-sensitive activity? Which cryptography and enclave import/export procedures are approved?
- **Data protection officer:** Who owns the DPIA and clearance-data minimisation, and should Defender for AI Services be enabled?
- **Bid director:** What is the completeness-gate override policy, and who owns bid/no-bid decisions?
- **Legal:** What buyer terms permit cloud and AI use per tender? Which local model licences are approved? What are the organisation's NIS2 category and AI Act position?
- **Platform owner:** Should modified abuse monitoring be requested? What is the plan for Global-only models and for tracking model retirements?

## Not reviewed

- Real tender documents, controlled technical data, personal data and classified content were excluded from the review.
- `ingestion/src/ingestion_service/sample_rfp.json`: do not use in the review; recommend removing it from the repository.
- No live Azure configuration, external identity settings, customer contracts, organisational policies, licences, accreditations, operating procedures or external control effectiveness were verified.
- No independent verification of the checklist's legal or current vendor-availability assertions, penetration testing or live system testing was performed.
- NOT EVIDENCED citations identify inspected code or documentation; they do not prove an external control is absent. Live external controls and controls outside the repository remain unverified.
