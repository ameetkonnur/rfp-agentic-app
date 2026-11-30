# Functional gaps against the Agentic Architecture Brief

What the brief asks for, what the app does now, and why anything is missing. "Simulated" means the real
information is not public, so the app uses invented data and says so on screen.

## Added in this round

| Brief item | What was added | Real or simulated |
|---|---|---|
| Classified content stays out; agents see unclassified data only | A marking check on typed inputs, proposal text, evidence entries and buyer documents. Text with a marking such as NATO SECRET or HEMLIG is rejected. A buyer document may still *mention* "NATO RESTRICTED" as a requirement; only a marking on a line of its own is rejected. | Real, but simple. It catches obvious markings only and does not replace the accredited enclave. |
| Proposal agent assembles clearances and security-of-supply proof | An evidence register per tender: facility clearance, personnel clearance, supplier licence, security-of-supply statement, offset plan. It stores *where* the proof is kept, who owns it and when it expires. Missing or expired proof shows in the pack's "Still missing" list. | Real. Files are not uploaded on purpose: classified files must stay in the enclave. |
| Licence Planning agent prepares applications | A draft licence application per destination that needs a licence, filled from the tender data. The officer completes and submits. | **Simulated layout.** The authority's real form fields (for Sweden, the Inspectorate of Strategic Products) are not public in a usable form. |
| Tender Screening agent monitors NATO portals | "Scan NATO (simulated)" on the Intake page adds three invented NATO notices (one is deliberately irrelevant) through the same screening path. | **Simulated.** NATO portals (NSPA, NCIA) publish no public machine-readable feed. Notices are labelled SIMULATED. |

## Not done, with reasons

| Gap | Why |
|---|---|
| Screening is not fully autonomous (brief says L4) | A conscious choice. A person confirms each candidate so a wrong notice never becomes a bid. Moving to L4 needs a measured track record from the Backtest page first. |
| Sanctions lists other than the EU list | **Now configurable.** Add any list as a web address in `ingestion/src/ingestion_service/sanctions_lists.json` (CSV or JSON, optional API key read from an environment variable). Only the EU list is switched on, because I could not check the other public lists' formats and addresses from here. A hit is a prompt for the officer, not a legal finding. |
| Sovereign hosting in an Azure Local enclave | Needs an Azure Local cluster on the customer's hardware and an accreditation process. It cannot be shown from a cloud demo. The app is designed so the Container Apps and database can move there. |
| NIS2 controls checked | NIS2 is an EU law on cyber security. It asks a company to run risk management, report incidents fast, secure its supply chain, and protect its systems. The app does this: it spots when a tender mentions NIS2 and shows what the law asks. The app does not check whether *the company* meets it. That needs the company's own facts (who is accountable, incident process, patching, supplier checks, audit results). They are private, are not public, and the app has no place to hold them. Next step: add a short checklist where the team ticks each control and links proof in "Proof on file". |
| Sign-in, roles and private network | Required for real use but not built (ADR-0004). Each tender stage is its own page, so adding access by role later is one change in `web/src/routes.js` plus API checks. |
| Real export-control list data (EU Annex I, Common Military List) | The text of both lists is public (EU Dual-Use Regulation 2021/821 Annex I, and the EU Common Military List). Not copied in full: each has thousands of items, they are updated often (Annex I about once a year), and a stale copy would give a wrong answer with a confident look. The app holds a small dated snapshot and says so. The Swedish national list is a separate source again. Next step: load the official lists through the same kind of config file, with their date. Until then the officer checks the current official text. |
| Evidence files stored in the app | Left out on purpose; see the classified-content point above. |
