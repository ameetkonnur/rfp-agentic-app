# Fictional defence tender: end-to-end demo

Everything in this folder is invented, unclassified test material. The buyer,
suppliers, framework, requirements and evidence references are fictional. Nothing
here is a real procurement, clearance, licence or statement of legal compliance.
No real restricted, export-controlled or classified information is included.

## Files and portal handling

| File | Purpose | How to use it |
| --- | --- | --- |
| `01-public-notice.txt` | Layer 1: sample notice and intake details | Read it and create a tender manually with the values below. The portal does not import this text file as a notice. |
| `02-buyer-itt.txt` | Layer 2: buyer's invitation and requirements | In Compliance review, open **Documents** and choose **Add buyer document**. |
| `03-simulated-technical-annex.txt` | Layer 3: safe, synthetic annex for the demo | In **Proof pack > Information layers**, enter the requirements manually as a Layer 3 list. The optional AI reader needs global Layer 3 permission and this tender's opt-in. It sends text to the configured model. Use this simulated file only. |
| `04-unclassified-brief.txt` | Layer 4: a fictional unclassified brief | Copy its short brief into **Proof pack > Information layers**, choosing the Layer 4 brief. To test the Layer 4 AI reader, both Layer 4 permissions must be on. Use only this fictional file, never real classified content. |
| `05-proposal-draft.txt` | Bidder's draft response | Under **Documents**, choose **Add proposal draft**. It intentionally contains gaps to review. |
| `06-bid-inputs-and-proof.txt` | Test products, suppliers and evidence references | Copy the values to **Bid inputs** and, if desired, enter the clearly fictional references under **Proof on file**. |

## Suggested walkthrough

1. In Intake, select **Add tender**. Enter title `Training and Logistics Support Workstations`, reference `FDLA-2026-042`, framework `Fictional Defence Procurement Framework`, region `SE`, deadline `2027-03-31 16:00` local time and potential value `8000000` SEK. Leave the optional attachment URL empty. These values match the notice; the form does not capture every notice field.
2. Qualify the tender with a reason. Open its overview and review the screening assessment, including the assessment stage and date. Choose **Open stage decisions**, review **Bid / no-bid** as Bid director, approve it when appropriate, and select **Advance**.
3. In Compliance review, upload `02-buyer-itt.txt` as a buyer document. Enter the products, suppliers, destination, end user and first delivery date from `06-bid-inputs-and-proof.txt` under **Bid inputs**, then select **Save and re-run agents**. Review each recommendation and missing item; the example does not prove a licence, supplier status or clearance.
4. Open **Proof pack > Information layers**. Enter the Layer 3 requirements and Layer 4 brief using the files above. Enter your own name in the prepared-by field and make the declaration only if it is true. Both layers default to manual review, excluded from AI. To test AI with these fictional files, first enable the desired layer in **Configuration > Layer AI** using the configuration key, then opt this tender into that layer and save. Permission changes reopen assessments and exclude existing proposals from AI. Return to Compliance review and re-run or review the affected decisions. Upload the proposal in the next step after setting permissions.
5. To exercise proposal coverage, upload `05-proposal-draft.txt` under **Documents > Add proposal draft** when available. It deliberately omits the support response-time commitment and leaves the subcontractor confirmation open. Review the resulting gaps rather than treating AI output as proof.
6. Record demo-only evidence references from `06-bid-inputs-and-proof.txt` if testing the proof register on this fictional tender. They are placeholders, not actual certificates; the demo may count a registered reference as proof without verifying it. Complete the applicable decisions as the indicated role, proceed through Licence plan, Proposal and Approval, and review the Proof pack. **Mark submitted** changes status only; it does not send a bid.

The role selector is a demo control, not authentication. Agents can be delayed,
use earlier screening results, or report missing information. Check the stage,
assessment date and source text, and make human decisions. Do not use this sample
as legal or export-control advice. Never enter real classified material here;
real controlled annexes must remain in their approved environment.
