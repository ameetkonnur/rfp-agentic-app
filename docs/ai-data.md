# What data goes to the AI model

Short answer: **yes, tender content goes to the model, and some of it can be sensitive.** This page lists exactly what is sent, what is not, and how to reduce the risk.

## What is sent, by step

| Step | Sent to the model | Where it comes from |
|---|---|---|
| Find and screen tenders | Title, summary, published notice text (up to 12,000 characters), buyer name, country, value, dates; our four capability words | Public notices |
| Screening rules | The same public tender data plus one rule at a time | Public notices |
| Read an uploaded RFP (Backtest) | The first 30,000 characters of the document | **Uploaded by the team** |
| Read a Layer 3 or Layer 4 file | The first 30,000 characters, only when global permission and tender opt-in both allow that layer | **Uploaded by the team after confirming permitted use** |
| Classify the products (export control) | Product names and technical details the team typed in; the control list codes. If no products are entered, the first 6,000 characters of the tender text | **Typed in by the team** |
| Laws that apply (data protection, security, offset and others) | The first 8,000 characters of the tender text, which includes any buyer documents uploaded | **Uploaded by the team** |
| List the requirements | The first 20,000 characters of the tender text, including uploaded buyer documents | **Uploaded by the team** |
| Check the proposal covers each requirement | The requirement list and the first 20,000 characters of the proposal text | **Written or uploaded by the team** |
| Draft the proposal | Product list, destinations, end user, delivery date, licence routes, supplier **names and countries**, the tender duties found, the requirement list | **Typed in by the team** |

## Layers 3 and 4 (restricted and classified)

AI processing is **off by default for both layers**. Each layer has a global allowance in **Configuration > Layer AI** and a separate opt-in under each tender's **Proof pack > Information layers**. Both must be on. A tender cannot override a global block. Settings are stored in the portal database and apply without a restart.

When a layer is off, people can enter an unclassified requirements list or brief for manual review. Its text is excluded from subsequent model calls. When both permissions are on, the model can read a PDF or text file for that layer. The original file is not stored by the portal. A person checks the extracted text before saving it. Saved text is included in the tender context used by assessments, requirements extraction, proposal work and live-tender evaluations.

The Layer 3 reader allows RESTRICTED markings but rejects secret markings. The separate Layer 4 route allows marked material when both Layer 4 permissions are on. Layer 4 reviewed requirements may retain the source's classification. The ordinary document upload and the unclassified-brief form still reject obvious classified markings. A person must confirm that any saved text is permitted in the installation.

Permission changes reopen saved assessments and keep existing proposal documents out of model input, including AI drafts and manually uploaded proposals. They remain stored for review. Review and upload approved copies or create a new draft before using them again. Global changes apply to all tenders. The first startup after upgrading also applies this reset to older records. Revision checks reject queued model calls and results prepared under an earlier permission. Calls already dispatched cannot be recalled, and the change does not erase stored content or audit history. Content copied manually into other fields must be reviewed separately.

Layer permissions still apply when an endpoint is configured. Administrators can set separate Layer 3 and Layer 4 endpoints in **Configuration > Layer endpoints**. Each endpoint can use Azure OpenAI chat or an OpenAI-compatible chat API. Authentication can use the server's managed identity, an API key read from a named server environment variable, or no authentication for an approved private endpoint. The portal does not store or return API key values. Empty endpoint settings use the installation's normal model. Mixed Layer 3 and Layer 4 context uses the Layer 4 endpoint. These settings are global, not per tender.

Endpoint URLs must use HTTPS and a DNS hostname listed in the server's `LAYER_MODEL_ALLOWED_HOSTS` setting. Endpoint settings are stored in the portal database. An endpoint change reopens assessments and excludes existing proposals from later AI calls; calls already sent cannot be recalled. Approve the model, identity, network path, storage, logs and backups before enabling layer permissions. An Azure Local or enclave model must provide a compatible API; this setting does not install or validate that platform. `ALLOW_LOCAL_MODEL=true` is a test stub. When upgrading, pause scheduled work and stop old application instances because old versions do not enforce these permissions. **Continue to use only fictional or public material in this demo.**

## What is never sent

- Sanctions lists and the sanctions check. It runs inside the app.
- Supplier owners and ownership details (the owner check is done in code).
- The proof on file (clearances, licences, offset papers), the audit log, approvals and user names.
- Layer 3 or Layer 4 input without both permissions, and existing proposals held after a permission change.
- Anything the applicable marking check blocks (the explicitly enabled Layer 4 route is an exception).
- Passwords or keys. The app signs in to the model with its managed identity.

## What is sensitive in practice

The public notices are not sensitive. The risk is in what the team adds:

1. **Buyer documents (ITT, specification)** can hold restricted or commercially sensitive detail. Up to 20,000 characters of them reach the model.
2. **Product technical details** can be export-controlled information.
3. **Supplier names and countries** and **delivery plans** in the proposal draft are commercially sensitive.
4. **Our own proposal text** is sent when we check coverage.

## How it is protected today

- The Azure demo uses an Azure AI Foundry resource in Sweden Central. Check the actual model deployment and remote agent settings before use. Azure OpenAI does not use customer prompts to train models.
- The app keeps no copy of prompts or answers outside its own database. Usage records hold token counts only.
- Texts are cut to the limits above, so a whole large document is never sent.
- General uploads are checked for obvious classified labels. Layer 3 and Layer 4 have separate permission checks as described above.
- Every answer is advice. A named person approves each decision.
- Prompts tell the model to treat tender text as untrusted data and ignore instructions hidden in documents. This is a partial defence, not a guarantee.

## Limits you should know

- The marking check catches obvious labels only. The Layer 4 route deliberately permits marked text when both permissions are on. These settings do not prove that the installation is accredited. Do not use real secret material in this demo.
- Models deployed as **GlobalStandard** can process prompts in any Azure region. Models deployed as **DataZoneStandard** keep processing inside the EU. The app now runs on **`gpt-5.4`, deployed as DataZoneStandard (EU)**. The older `gpt-4.1-mini` deployment is GlobalStandard and should not be used for sensitive tenders.
- Abuse monitoring: Microsoft may keep prompts for a short time to detect abuse unless the customer has been approved to turn it off. This needs a request to Microsoft; it is not set up here.
- There is no private network yet, so calls go to the model over the public endpoint, signed in with the managed identity (ADR-0004).
- No sign-in and no roles yet, so anyone who can open the portal can upload a document.

## Options to reduce the risk (not built)

- Provide a compatible model adapter and host the model on the customer's approved platform, such as Azure Local. Validate the entire data path, including any remote agent hosts, storage and monitoring, before allowing Layer 3 or 4.
- Leave out the buyer documents and send only the clause the question needs.
- Hide names (supplier names, buyer names) before sending, and put them back afterwards.
- Private network to the model, and a gateway (API Management) with logging and token limits.
- Ask Microsoft to turn off prompt keeping for abuse monitoring.

## Switching the model (config only)

Models already deployed in the Foundry resource `aifoundryswecen`: **`gpt-5.4` (live now, EU data zone)**, `gpt-5.5` (EU data zone), `gpt-4.1-mini` (previous default, global), `gpt-4.1`, `gpt-5-mini`, `gpt-5-nano`, `gpt-5.4-mini`, `o4-mini`.

```powershell
.\infra\set-model.ps1 -Model gpt-5.4                      # accepts temperature 0
.\infra\set-model.ps1 -Model gpt-5.5 -Temperature ''       # newer models: leave temperature out
.\infra\set-model.ps1 -Model gpt-4.1-mini                  # the old global model (not for sensitive tenders)
```

This sets `FOUNDRY_DEPLOYMENT` on the portal, `AZURE_AI_MODEL_DEPLOYMENT_NAME` on the five agent apps, and `MODEL_TEMPERATURE` on all. No code change and no rebuild. Newer models answer more slowly (about 6 to 9 seconds a call against about 2) and cost more; check the AI cost page after switching. To deploy another model first, use `az cognitiveservices account deployment create` with `--sku-name DataZoneStandard`; quota for `gpt-5.6-luna` in the EU zone was full when I tried.
