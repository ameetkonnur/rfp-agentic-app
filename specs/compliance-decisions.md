# Bid decisions and gates

One decision register per RFP, from Qualification to Submitted. Agents prepare each decision; a named role approves it. A stage can only be left when every applicable decision of that stage is approved. Implementation: `ingestion/src/ingestion_service/bidflow.py`. Reference data: `compliance_reference.json` (a configured snapshot, not an authoritative feed).

Autonomy levels: Export Classification L2, Supplier Screening, Licence Planning and Proposal Compliance L3. Classified content stays outside the portal (`security_classification` is always `unclassified`).

| Stage | Decision | Decides | Agent | Method | Compliance / licence impact | Basis |
|---|---|---|---|---|---|---|
| Qualification | Bid / no-bid | Bid director | Screening | rules | Opens the compliance work | Directive 2009/81/EC |
| Compliance | Export classification | Export-control officer | Export Classification | AI + control lists | Decides military vs dual-use, so the licence regime | Reg. (EU) 2021/821 Annex I; Common Military List; Act 1992:1300 |
| Compliance | End-use and destination | Export-control officer | Export Classification | rules | Embargoed destination holds; unspecified end user needs review | Reg. 2021/821 Art. 4; CP 2008/944/CFSP |
| Compliance | Supplier screening | Export-control officer | Supplier Screening | rules | Restricted country, watchlist or origin finding holds; an empty watchlist forces manual screening | EU restrictive measures; EDIP/SAFE origin (threshold to confirm) |
| Compliance | Classified handling* | Bid director | Proposal Compliance | AI | Clearance and facility security obligations | Säkerhetsskyddslagen 2018:585 |
| Compliance | Security of supply* | Bid director | Proposal Compliance | AI | Supply commitments | Directive 2009/81/EC |
| Compliance | Offset / industrial participation* | Bid director | Proposal Compliance | AI | Offset obligations | National offset policy |
| Compliance | Data protection and cyber* | Bid director | Proposal Compliance | AI | Personal data, cyber duties | GDPR 2016/679; NIS2 2022/2555 |
| Licensing | Licence route | Export-control officer | Licence Planning | rules | Licence type and authority per destination | Directive 2009/43/EC; Reg. 2021/821 Art. 3, 11, 12; Act 1992:1300 |
| Licensing | Licence plan and timeline | Export-control officer | Licence Planning | rules | Back-planned dates; flags infeasible schedules or filing before the bid deadline | as above |
| Proposal | Mandatory requirements | Bid director | Proposal Compliance | AI | Requirements list; coverage stays "open" | Directive 2009/81/EC |
| Proposal | Licence-conditional delivery clause | Bid director | Proposal Compliance | rules | Delivery conditional on the planned licences | as above |
| Approval | Submission approval | Bid director | Proposal Compliance | rules | Everything approved, current, licence date still feasible | all |

\* Conditional: not applicable unless the notice text triggers it or an officer marks it applicable with a reason.

## Rules

- Statuses: not applicable, waiting, proposed, held, approved, rejected, stale.
- A decision is assessed only when the tender reached its stage and its dependencies are approved.
- Approving needs the decision's role. A held decision, a non-"recommend" outcome or any rejection needs a note of at least 10 characters.
- Changing an input, or re-opening a decision, sends it back to waiting and marks approved dependants stale.
- AI answers must quote evidence verbatim from the notice; quotes that do not appear in it are removed and reported. Without a model the AI decisions stay "insufficient" instead of guessing.
- Every agent run is audited in `agent_run` with agent version and Agent Spec digest.

## RFP dossier and tracker

`GET /api/tenders/{id}/dossier` and `GET /api/tracker` (`dossier.py`) derive, with no extra storage, where each RFP is, days in stage and to the deadline, the next step with its owning role, red/amber flags, a per-supplier risk list, the licences required with the latest submission date, a compliance checklist for every stage (ITT read, products, destinations, supplier country and owner, classification, sanctions, clearance, offset, security of supply, data/NIS2, licence window, proposal coverage, licence clause, approval) and the activity trail. Red means a hold, a missed deadline or a passed licence window; amber means missing input or evidence.

## Limits

- Reference lists, restricted countries and lead times are configured and dated; replace with current EU/national sources. Suppliers and owners are screened against every enabled list in `sanctions_lists.json` (EU consolidated list by default; add UN, national or private API lists as config entries, downloaded and cached 24h; `SANCTIONS_LIST_URL` overrides the EU URL, empty drops it). Lists not configured are not covered; a hit prompts the officer and is not a legal finding.
- Roles are selected in the UI and not authenticated.
- Buyer ITT/specification PDFs or text can be attached per RFP and are read with the notice (scanned PDFs unsupported). An attached proposal draft lets the agent mark requirements covered/partial only when it quotes the proposal verbatim; otherwise they stay open.
- Regulation references are guidance for the officer, not legal advice.
