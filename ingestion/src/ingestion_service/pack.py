"""Proof pack for one RFP: everything the officer and director need on one page.

Built on read from the decision register and the bid inputs; nothing is stored. It lists the buyer's
requirements and the proposal response, the suppliers with their licence and export duties, the export route,
the laws that apply with their conditions, and the security and clearance duties found in the tender.
"""
from __future__ import annotations

import re
from typing import Any

from .bidflow import REFERENCE, BidflowService, classify_destination
from .dossier import dossier
from .evidence import evidence_gaps, list_evidence
from .layers import layer_gaps, layer_summary, list_layer_inputs
from .layer_ai import layer_ai_state
from .licence_apps import build_applications

OBLIGATION_CODES = ("classified-handling", "security-of-supply", "offset-obligations", "data-protection-cyber")
DRAFT_PREFIX = "AI draft"
SECTION = re.compile(r"^### R(\d+)\. ([^\n]+)\n(.*?)(?=^### R\d+\. |^## |\Z)", re.S | re.M)


def supplier_duties(country_class: str, regime: str) -> dict[str, Any]:
    """Plain-words planning guidance for a supplier by where it is based and what the items are."""
    leads = REFERENCE["leadTimes"]
    military = regime == "military"
    if country_class == "embargoed":
        return {"licensing": "Do not use: the supplier is in a restricted country.", "exportRule": "No licence route.", "leadDays": None}
    if country_class == "domestic":
        return {"licensing": "Domestic supplier. Check that it holds the Swedish permission it needs to make or supply the items.",
                "exportRule": "No export from the supplier's side. Our own export licence still applies to the final delivery.", "leadDays": None}
    if country_class == "eu":
        return {"licensing": ("The supplier needs a defence transfer licence from its own country (Directive 2009/43/EC). "
                              "A general licence is possible if we are a certified receiver." if military else
                              "Dual-use parts move freely inside the EU, except Annex IV items (Regulation 2021/821 Art. 11)."),
                "exportRule": "Ask the supplier for its licence or the statement that none is needed.",
                "leadDays": leads["euIndividualTransfer"] if military else None}
    if country_class == "third-country":
        return {"licensing": ("The supplier needs an export licence from its own country, and we may need an import or "
                              "re-export permission." if military else
                              "The supplier needs its own export authorisation for dual-use parts."),
                "exportRule": "Check the supplier country's rules, and any re-export limits that come with the parts.",
                "leadDays": leads["exportIndividual"] if military else leads["dualUseAuthorisation"]}
    return {"licensing": "Country is not stated, so duties cannot be worked out.", "exportRule": "Enter the supplier's country.", "leadDays": None}


def _requirements(items: dict[str, dict]) -> dict[str, Any]:
    decision = items["requirements-matrix"]
    rec = decision["recommendation"] or {}
    rows = [{"n": i + 1, **r} for i, r in enumerate(rec.get("requirements") or [])]
    return {"status": decision["status"], "applies": decision["applies"], "rows": rows,
            "open": sum(r["coverage"] != "covered" for r in rows), "missing": rec.get("missing") or [],
            "rationale": rec.get("rationale")}


def _draft(service: BidflowService, rfp_id: str) -> dict[str, Any] | None:
    with service.store.connection() as db:
        row = db.execute("""SELECT name, text, added_at, added_by FROM bid_document
                            WHERE rfp_id = ? AND kind = 'proposal' AND name LIKE ?
                            AND id NOT IN (SELECT document_id FROM bid_document_ai_hold)
                            ORDER BY added_at DESC, id DESC LIMIT 1""",
                         (rfp_id, f"{DRAFT_PREFIX}%")).fetchone()
    if not row:
        return None
    sections = [{"n": int(n), "requirement": req.strip(), "response": body.strip(), "toConfirm": "[TO CONFIRM" in body}
                for n, req, body in SECTION.findall(row["text"])]
    return {"name": row["name"], "addedAt": row["added_at"], "addedBy": row["added_by"], "text": row["text"], "sections": sections}


def _laws(items: dict[str, dict]) -> list[dict[str, Any]]:
    laws = []
    for law in REFERENCE["laws"]:
        used = [{"code": d["code"], "title": d["title"], "status": d["status"]} for d in items.values()
                if d["applies"] and any(m in r for r in d["regulations"] for m in law["match"])]
        if used:
            laws.append({**{k: law[k] for k in ("id", "level", "name", "summary", "conditions")}, "usedBy": used})
    return laws


def _obligations(items: dict[str, dict]) -> list[dict[str, Any]]:
    rows = []
    for code in OBLIGATION_CODES:
        d = items[code]
        if not d["applies"]:
            continue
        rec = d["recommendation"] or {}
        rows.append({"code": code, "title": d["title"], "status": d["status"], "outcome": rec.get("outcome"),
                     "question": d["question"], "trigger": d["trigger"], "rationale": rec.get("rationale"),
                     "evidence": rec.get("evidence") or [], "actions": rec.get("actions") or [], "missing": rec.get("missing") or [],
                     "decidedBy": d["decidedBy"]})
    return rows


def _export(items: dict[str, dict], inputs: dict[str, Any], licences: dict[str, Any]) -> dict[str, Any]:
    cls = items["export-classification"]["recommendation"] or {}
    end_use = items["end-use-destination"]["recommendation"] or {}
    return {"regime": cls.get("regime"), "entries": cls.get("entries") or [], "classificationStatus": items["export-classification"]["status"],
            "products": inputs.get("products") or [], "endUser": inputs.get("endUser"),
            "destinations": end_use.get("destinations") or [{"destination": d, "class": classify_destination(d)} for d in inputs.get("destinations") or []],
            "routes": licences["routes"], "submitBy": licences["submitBy"], "daysToSubmitBy": licences["daysToSubmitBy"],
            "firstDelivery": licences["firstDelivery"]}


def build_pack(service: BidflowService, rfp_id: str) -> dict[str, Any]:
    d = dossier(service, rfp_id)
    decisions = service.decisions(rfp_id)
    items, inputs = {x["code"]: x for x in decisions["decisions"]}, decisions["inputs"]
    regime = (items["export-classification"]["recommendation"] or {}).get("regime") or "unknown"
    countries = {**REFERENCE["euMembers"], **REFERENCE["otherCountries"], **REFERENCE["restrictedCountries"]}
    suppliers = []
    for row in d["suppliers"]:
        kind = classify_destination(row["country"]) if row["country"].strip() else "unspecified"
        suppliers.append({**row, "countryName": countries.get(row["country"].upper(), ""), "countryClass": kind,
                          **supplier_duties(kind, regime)})
    pack = {"id": d["id"], "title": d["title"], "stage": d["stageLabel"], "dueAt": d["dueAt"], "referenceAsOf": REFERENCE["asOf"],
            "requirements": _requirements(items), "draft": _draft(service, rfp_id), "documents": decisions["documents"],
            "suppliers": suppliers, "export": _export(items, inputs, d["licences"]), "laws": _laws(items),
            "obligations": _obligations(items), "flags": d["flags"]}
    pack["evidence"] = list_evidence(service, rfp_id)
    pack["layerInputs"] = list_layer_inputs(service, rfp_id)
    with service.store.connection() as db:
        pack["layerAi"] = layer_ai_state(db, rfp_id)
        pack["heldProposals"] = [dict(row) for row in db.execute(
            "SELECT id, name, text FROM bid_document WHERE rfp_id = ? "
            "AND id IN (SELECT document_id FROM bid_document_ai_hold) ORDER BY added_at, id", (rfp_id,))]
    pack["layers"] = layer_summary(pack["documents"], pack["layerInputs"], pack["layerAi"])
    pack["licenceApplications"] = build_applications(pack)
    pack["gaps"] = (_gaps(pack, inputs) + evidence_gaps(pack["evidence"], pack["obligations"], suppliers)
                    + layer_gaps(pack["layerInputs"]))
    return pack


def _gaps(pack: dict[str, Any], inputs: dict[str, Any]) -> list[str]:
    gaps = []
    if not any(doc["kind"] == "buyer" for doc in pack["documents"]):
        gaps.append("Attach the buyer's ITT or specification. Without it requirements and duties come from the notice only.")
    if not pack["requirements"]["rows"]:
        gaps.append("No requirements have been extracted yet.")
    if not pack["draft"] and not any(doc["kind"] == "proposal" for doc in pack["documents"]):
        gaps.append("No proposal response yet. Create the AI draft or attach your own.")
    if pack["draft"] and any(s["toConfirm"] for s in pack["draft"]["sections"]):
        gaps.append("The draft has items marked [TO CONFIRM] that a person must fill in.")
    if not inputs.get("suppliers"):
        gaps.append("No suppliers entered.")
    if not inputs.get("products"):
        gaps.append("No offered products entered, so the export class is preliminary.")
    if any(doc.get("aiHeld") for doc in pack["documents"]):
        gaps.append("Existing proposals are excluded from AI after a layer permission change. Review them and upload approved copies or create a new draft.")
    return gaps


def to_markdown(pack: dict[str, Any]) -> str:
    out = [f"# Proof pack: {pack['title']}", "",
           f"Stage: {pack['stage']}. Response due: {pack['dueAt'][:10]}. Reference data as of {pack['referenceAsOf']}.",
           "Planning guidance only, not legal advice. The Export-control officer and Bid director decide.", ""]
    if pack["gaps"]:
        out += ["## Still missing", *[f"- {g}" for g in pack["gaps"]], ""]
    req = pack["requirements"]
    out += ["## Buyer requirements and our response", ""]
    for r in req["rows"]:
        out.append(f"{r['n']}. **{r['requirement']}** ({r['coverage']})")
        if r.get("quote"):
            out.append(f"   - Tender says: \"{r['quote']}\"")
        if r.get("proposalQuote"):
            out.append(f"   - Our response: \"{r['proposalQuote']}\"")
    if not req["rows"]:
        out.append("None extracted yet.")
    if pack["draft"]:
        out += ["", f"### {pack['draft']['name']}", "", pack["draft"]["text"]]
    out += ["", "## Suppliers", ""]
    for s in pack["suppliers"]:
        out += [f"- **{s['name']}** ({s['countryName'] or s['country'] or 'country not stated'}, owner: {s['owner'] or 'not stated'}): {s['status']}",
                f"  - Licence: {s['licensing']}", f"  - Export: {s['exportRule']}", *[f"  - Finding: {m}" for m in s["messages"]]]
    if not pack["suppliers"]:
        out.append("None entered.")
    e = pack["export"]
    out += ["", "## Export and licences", "", f"Class: {e['regime'] or 'not classified'}"]
    out += [f"- {x['list']} {x['code']}: {x['reason']}" for x in e["entries"]]
    out += [f"- To {r['destination']}: {r['licence']} ({r['basis']})" for r in e["routes"]]
    if e["submitBy"]:
        out.append(f"- Latest licence application date: {e['submitBy']}")
    out += ["", "## Information layers", ""]
    out += [f"- Layer {x['layer']}, {x['name']} ({x['openness']}): {x['count']} on file. {x['handling']}" for x in pack["layers"]]
    out += [f"  - {i['label']}: {i['title']} (prepared by {i['prepared_by']})" for i in pack["layerInputs"]]
    out += ["", "## Evidence on file (references only)", ""]
    out += [f"- {x['label']}: {x['title']} ({x['reference']}){' EXPIRED' if x['expired'] else ''}" for x in pack["evidence"]] or ["None recorded."]
    out += ["", "## Draft licence applications (simulated layout)", ""]
    out += [a["text"] for a in pack["licenceApplications"]] or ["None needed yet."]
    out += ["", "## Laws that apply and their conditions", ""]
    for law in pack["laws"]:
        out += [f"### {law['name']} ({law['level']})", law["summary"], *[f"- {c}" for c in law["conditions"]], ""]
    out += ["## Security, supply and clearance in this tender", ""]
    for o in pack["obligations"]:
        out += [f"### {o['title']} ({o['status']})", o["rationale"] or "", *[f"- Tender says: \"{q}\"" for q in o["evidence"]],
                *[f"- Action: {a}" for a in o["actions"]], ""]
    if not pack["obligations"]:
        out.append("No such duty found in the documents read.")
    return "\n".join(out) + "\n"
