"""Tender items, supplier options and versioned preparation/review. Demo roles are not authentication."""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import usage
from .bidflow import INPUT_SECTIONS, OFFICER, REFERENCE, _now
from .evidence import KINDS, proof_gaps_by_kind
from .guard import reject_classified
from .layer_ai import guarded_ask, layer_ai_state
from .layers import layer_gaps
from .prompt_config import task

PREPARER = "export_licence_officer"
ROLE_LABELS = {PREPARER: "Export-licence officer", OFFICER: "Compliance officer"}


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Part(Record):
    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    parent_id: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=1500)
    quantity: int = Field(default=1, ge=1, le=1000000)
    purchased: bool = True


class Supplier(Record):
    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    country: str = Field(default="", pattern=r"^([A-Z]{2})?$")
    owner: str = Field(default="", max_length=200)
    screening: Literal["not_checked", "clear", "review", "blocked"] = "not_checked"
    screening_reference: str = Field(default="", max_length=1000)
    screening_note: str = Field(default="", max_length=2000)
    screened_on: date | None = None


class Licence(Record):
    id: str = Field(min_length=1, max_length=80)
    holder: Literal["supplier", "our_company"]
    from_country: str = Field(default="", pattern=r"^([A-Z]{2})?$")
    to_country: str = Field(default="", pattern=r"^([A-Z]{2})?$")
    permission: str = Field(default="", max_length=200)
    status: Literal["unknown", "needed", "applied", "granted", "not_needed", "refused"] = "unknown"
    reference: str = Field(default="", max_length=300)
    valid_until: date | None = None
    note: str = Field(default="", max_length=2000)
    proof_ids: list[str] = Field(default_factory=list, max_length=20)


class Option(Record):
    id: str = Field(min_length=1, max_length=80)
    part_id: str = Field(min_length=1, max_length=80)
    supplier_id: str = Field(min_length=1, max_length=80)
    selected: bool = False
    classification: Literal["unknown", "military", "dual-use", "not-controlled"] = "unknown"
    control_entry: str = Field(default="", max_length=100)
    checked: bool = False
    note: str = Field(default="", max_length=2000)
    licences: list[Licence] = Field(default_factory=list, max_length=40)


class Plan(Record):
    assembly_country: str = Field(default="SE", pattern=r"^[A-Z]{2}$")
    destinations: list[str] = Field(default_factory=list, max_length=20)
    end_user: str = Field(default="", max_length=200)
    delivery_date: date | None = None
    parts: list[Part] = Field(default_factory=list, max_length=100)
    suppliers: list[Supplier] = Field(default_factory=list, max_length=100)
    options: list[Option] = Field(default_factory=list, max_length=300)

    @model_validator(mode="after")
    def relationships(self):
        parts, suppliers = {p.id: p for p in self.parts}, {s.id for s in self.suppliers}
        if len(parts) != len(self.parts) or len(suppliers) != len(self.suppliers) or len({o.id for o in self.options}) != len(self.options):
            raise ValueError("Item, supplier and option identifiers must be unique.")
        for part in self.parts:
            seen, parent = {part.id}, part.parent_id
            while parent:
                if parent not in parts or parent in seen:
                    raise ValueError("Each parent must exist, and items cannot contain themselves.")
                seen.add(parent)
                parent = parts[parent].parent_id
        for option in self.options:
            if option.part_id not in parts or option.supplier_id not in suppliers:
                raise ValueError("Every supplier option must link to an existing item and supplier.")
            if len({lic.id for lic in option.licences}) != len(option.licences):
                raise ValueError("Licence identifiers must be unique within an option.")
        if any(len(d) != 2 or not d.isalpha() or not d.isupper() for d in self.destinations):
            raise ValueError("Destinations must be two-letter uppercase country codes.")
        return self


class SavePlan(Record):
    version: int = Field(ge=0)
    plan: Plan
    role: str
    name: str = Field(min_length=1, max_length=80)


class Review(Record):
    fingerprint: str = Field(min_length=64, max_length=64)
    role: str
    name: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=2000)


def _role(role, expected, name):
    if role != expected:
        raise HTTPException(403, f"Only the {ROLE_LABELS[expected]} can do this.")
    return f"{ROLE_LABELS[expected]} ({name})"


def _initial(inputs):
    return Plan(end_user=inputs.get("endUser", ""), destinations=inputs.get("destinations", []),
                delivery_date=inputs.get("firstDeliveryDate") or None,
                parts=[Part(id=f"p{i}", name=p["name"], description=p.get("description", "")) for i, p in enumerate(inputs.get("products") or [])],
                suppliers=[Supplier(id=f"s{i}", name=s["name"], country=s.get("country", ""), owner=s.get("owner", ""))
                           for i, s in enumerate(inputs.get("suppliers") or [])]).model_dump(mode="json")


def snapshot(service, rid, db):
    tender = db.execute("SELECT id, title, status, current_stage, response_due_at FROM rfp WHERE id = ?", (rid,)).fetchone()
    if not tender:
        raise HTTPException(404, "Tender not found")
    row = db.execute("SELECT * FROM tender_supply_plan WHERE rfp_id = ?", (rid,)).fetchone()
    inputs = db.execute("SELECT inputs_json FROM bid_input WHERE rfp_id = ?", (rid,)).fetchone()
    inputs = json.loads(inputs[0]) if inputs else {}
    plan = json.loads(row["plan_json"]) if row else _initial(inputs)
    proof = [dict(e) for e in db.execute("SELECT * FROM bid_evidence WHERE rfp_id = ? ORDER BY id", (rid,))]
    for e in proof:
        e.update(expired=bool(e["valid_until"]) and e["valid_until"] < date.today().isoformat(), label=KINDS.get(e["kind"], e["kind"]))
    docs = [dict(d) for d in db.execute("""SELECT id, name, kind, text, id IN (SELECT document_id FROM bid_document_ai_hold) AS ai_held
        FROM bid_document WHERE rfp_id = ? ORDER BY id""", (rid,))]
    files = [dict(f) for f in db.execute("""SELECT id, evidence_id, file_name, media_type, content_hash, text
        FROM bid_proof_file WHERE rfp_id = ? ORDER BY id""", (rid,))]
    decisions = [service._row(d) for d in db.execute("SELECT * FROM bid_decision WHERE rfp_id = ? ORDER BY code", (rid,))]
    layers = [dict(d) for d in db.execute("SELECT kind, title, text FROM bid_layer_input WHERE rfp_id = ? ORDER BY id", (rid,))]
    policy = layer_ai_state(db, rid)
    material = {"tender": dict(tender), "plan": plan, "inputs": inputs, "proof": proof, "files": files,
                "documents": docs, "decisions": decisions, "layers": layers, "policy": policy}
    signed_material = {**material, "tender": {k: v for k, v in dict(tender).items() if k != "current_stage"},
                       "decisions": [d for d in decisions if d["code"] != "submission-approval"]}
    fingerprint = hashlib.sha256(json.dumps(signed_material, sort_keys=True).encode()).hexdigest()
    return {**material, "fingerprint": fingerprint, "version": row["version"] if row else 0,
            "workflow": json.loads(row["workflow_json"]) if row else {}}


def issues(data, final=False):
    plan, proof = data["plan"], {p["id"]: p for p in data["proof"]}
    needed_until = max(date.today().isoformat(), plan["delivery_date"] or "")
    suppliers = {s["id"]: s for s in plan["suppliers"]}
    result = []

    def add(message, part_id="", supplier_id="", high=False, *, export=True):
        result.append({"message": message, "part_id": part_id, "supplier_id": supplier_id, "high": high, "export": export})

    if not plan["parts"]:
        add("List what the tender needs and the parts that must be supplied.")
    if not plan["destinations"] or not plan["end_user"] or not plan["delivery_date"]:
        add("Name the destination, end user and first delivery date.")
    if any(d in REFERENCE["restrictedCountries"] for d in plan["destinations"]):
        add("A delivery destination is on the configured restricted-country list.", high=True)
    for part in plan["parts"]:
        if not part["purchased"]:
            if not any(p["parent_id"] == part["id"] for p in plan["parts"]):
                add(f"{part['name']}: grouping item has no child parts.", part["id"])
            continue
        options = [o for o in plan["options"] if o["part_id"] == part["id"] and o["selected"]]
        if not options:
            add(f"{part['name']}: choose at least one supplier option.", part["id"])
        for option in options:
            supplier = suppliers[option["supplier_id"]]
            prefix = f"{part['name']} / {supplier['name']}"
            def problem(message, high=False):
                add(f"{prefix}: {message}", part["id"], supplier["id"], high)
            if not supplier["country"] or not supplier["owner"]:
                problem("supplier country or the company that owns it is missing.")
            if supplier["country"] in REFERENCE["restrictedCountries"] or supplier["screening"] == "blocked":
                problem("selected supplier is blocked; use an acceptable alternative or resolve the restriction.", True)
            elif supplier["screening"] != "clear":
                problem("supplier and owner screening is not clear.")
            if not supplier["screening_reference"] or not supplier["screened_on"]:
                problem("record the screening source/reference and date.")
            elif (date.today() - date.fromisoformat(supplier["screened_on"])).days > 30 or supplier["screened_on"] > date.today().isoformat():
                problem("refresh supplier screening (over 30 days old or dated in the future).")
            if not option["checked"]:
                problem("export-licence officer has not marked the option checked.")
            if option["classification"] == "unknown" or option["classification"] != "not-controlled" and not option["control_entry"]:
                problem("confirm this part's export classification and control entry.")
            expected = [("supplier", supplier["country"], plan["assembly_country"]),
                        *[("our_company", plan["assembly_country"], d) for d in plan["destinations"]]]
            for holder, origin, destination in expected:
                matches = [lic for lic in option["licences"] if (lic["holder"], lic["from_country"], lic["to_country"]) == (holder, origin, destination)]
                if len(matches) != 1:
                    problem(f"record one {'supplier transfer' if holder == 'supplier' else 'our delivery'} permission for {origin or '?'} to {destination}.")
                    continue
                lic = matches[0]
                label = f"{('supplier' if holder == 'supplier' else 'our company')} permission {origin} to {destination}"
                if lic["status"] == "not_needed":
                    if not lic["note"].strip():
                        problem(f"{label}: explain why no licence is needed.")
                elif lic["status"] != "granted":
                    problem(f"{label}: {lic['status'].replace('_', ' ')}; permission is not in hand.", lic["status"] == "refused")
                else:
                    if not lic["reference"]:
                        problem(f"{label}: authorisation reference is missing.")
                    if lic["valid_until"] and lic["valid_until"] < needed_until:
                        problem(f"{label}: permission expires before delivery or has already expired.", True)
                    valid = [proof[p] for p in lic["proof_ids"] if p in proof and (not proof[p]["valid_until"] or proof[p]["valid_until"] >= needed_until)]
                    if holder == "supplier":
                        valid = [p for p in valid if p["supplier"].casefold() == supplier["name"].casefold()]
                    if not valid:
                        problem(f"{label}: attach current proof for the named licence holder.")
    obligations = [d for d in data["decisions"] if d["applies"]]
    for kind, gap in proof_gaps_by_kind(data["proof"], obligations, []):
        add(gap, high="has expired." in gap, export=kind == "supplier-licence")
    layers = [{**i, "layer": 3 if i["kind"] == "annex-requirements" else 4} for i in data["layers"]]
    for gap in layer_gaps(layers):
        add(gap, export=False)
    if final:
        if not any(d["kind"] == "buyer" for d in data["documents"]):
            add("Attach the buyer's requirements before the final check.", export=False)
        if not any(d["kind"] == "proposal" and not d["ai_held"] for d in data["documents"]):
            add("Attach a current, AI-permitted proposal response before the final check.", export=False)
        requirements = next((d["recommendation"] or {} for d in data["decisions"] if d["code"] == "requirements-matrix"), {})
        if not requirements.get("requirements"):
            add("Extract and review the buyer's mandatory requirements before the final check.", export=False)
        for req in requirements.get("requirements") or []:
            if req.get("coverage") != "covered":
                add(f"Proposal evidence is missing for: {req['requirement']}.", export=False)
    return sorted(result, key=lambda r: not r["high"])


def view(service, rid):
    service.register(rid)
    with service.store.connection() as db:
        data = snapshot(service, rid, db)
    blockers = issues(data)
    workflow, fingerprint = data["workflow"], data["fingerprint"]
    current = lambda name: workflow.get(name, {}).get("fingerprint") == fingerprint
    return {**data, "documents": [{k: d[k] for k in ("id", "name", "kind", "ai_held")} for d in data["documents"]],
            "files": [{k: f[k] for k in ("id", "evidence_id", "file_name", "media_type")} for f in data["files"]],
            "layers": [{"kind": i["kind"], "title": i["title"]} for i in data["layers"]],
            "issues": blockers, "final_issues": issues(data, final=True),
            "prepared": current("prepared"), "signed_off": current("signed_off"),
            "rechecked": current("recheck") and workflow["recheck"].get("outcome") == "clear",
            "released": current("released"), "stale": bool(workflow) and not current("prepared")}


def _editable(data):
    if data["tender"]["status"] != "active" or data["tender"]["current_stage"] == "submitted":
        raise HTTPException(409, "This tender is no longer open for changes.")


def save(service, rid, body):
    actor = _role(body.role, PREPARER, body.name)
    plan = body.plan.model_dump(mode="json")
    reject_classified(plan)
    service.register(rid)
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        data = snapshot(service, rid, db)
        _editable(data)
        if data["version"] != body.version:
            raise HTTPException(409, "Someone changed this tender. Reload before saving.")
        known = {p["id"] for p in data["proof"]}
        if any(p not in known for o in plan["options"] for lic in o["licences"] for p in lic["proof_ids"]):
            raise HTTPException(422, "Proof must belong to this tender's evidence register.")
        db.execute("""INSERT INTO tender_supply_plan (rfp_id, version, plan_json, workflow_json, updated_at, updated_by)
            VALUES (?, ?, ?, '{}', ?, ?) ON CONFLICT(rfp_id) DO UPDATE SET version = excluded.version,
            plan_json = excluded.plan_json, workflow_json = excluded.workflow_json, updated_at = excluded.updated_at, updated_by = excluded.updated_by""",
                   (rid, body.version + 1, json.dumps(plan), _now(), actor))
        selected_suppliers = {o["supplier_id"] for o in plan["options"] if o["selected"]}
        inputs = {**data["inputs"], "destinations": plan["destinations"], "endUser": plan["end_user"],
                  "firstDeliveryDate": plan["delivery_date"] or "",
                  "products": [{"name": p["name"], "description": p["description"]} for p in plan["parts"] if p["purchased"]],
                  "suppliers": [{"name": s["name"], "country": s["country"], "owner": s["owner"]} for s in plan["suppliers"] if s["id"] in selected_suppliers]}
        db.execute("""INSERT INTO bid_input (rfp_id, inputs_json, updated_at, updated_by) VALUES (?, ?, ?, ?)
            ON CONFLICT(rfp_id) DO UPDATE SET inputs_json = excluded.inputs_json, updated_at = excluded.updated_at, updated_by = excluded.updated_by""",
                   (rid, json.dumps(inputs), _now(), actor))
        for field, codes in INPUT_SECTIONS.items():
            if inputs.get(field) != data["inputs"].get(field):
                for code in codes:
                    service._reopen(db, rid, code, actor, "Item/supplier plan changed.")
        service._event(db, rid, "supply-plan", "saved", "draft", actor, "Updated items, suppliers and permissions. Previous review no longer applies.")
    return view(service, rid)


def _action(service, rid, body, expected, action, require=()):
    actor = _role(body.role, expected, body.name)
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        data = snapshot(service, rid, db)
        _editable(data)
        if not data["version"] or data["fingerprint"] != body.fingerprint:
            raise HTTPException(409, "The tender changed. Save/reload and review the current record.")
        if issues(data):
            raise HTTPException(409, "Resolve the item, supplier and proof gaps before handing over or signing off.")
        workflow = data["workflow"]
        if any(workflow.get(step, {}).get("fingerprint") != body.fingerprint for step in require):
            raise HTTPException(409, "The export-licence officer must hand over the current version first.")
        workflow[action] = {"fingerprint": body.fingerprint, "by": actor, "at": _now(), "note": body.note}
        for stale in ("signed_off", "recheck", "released") if action == "prepared" else ("recheck", "released"):
            workflow.pop(stale, None)
        db.execute("UPDATE tender_supply_plan SET workflow_json = ? WHERE rfp_id = ?", (json.dumps(workflow), rid))
        service._event(db, rid, "supply-plan", action, action, actor, body.note)
    return data


def prepare(service, rid, body):
    _action(service, rid, body, PREPARER, "prepared")
    return view(service, rid)


def return_for_changes(service, rid, body):
    actor = _role(body.role, OFFICER, body.name)
    if len(body.note.strip()) < 10:
        raise HTTPException(422, "Explain what needs changing (at least 10 characters).")
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        data = snapshot(service, rid, db)
        _editable(data)
        if data["fingerprint"] != body.fingerprint:
            raise HTTPException(409, "The tender changed. Reload before sending it back.")
        workflow = {"returned": {"by": actor, "at": _now(), "note": body.note}}
        db.execute("UPDATE tender_supply_plan SET workflow_json = ? WHERE rfp_id = ?", (json.dumps(workflow), rid))
        service._event(db, rid, "supply-plan", "returned", "changes-needed", actor, body.note)
    return view(service, rid)


RECHECK = task("submission-recheck", "Proposal", "Final item, supplier and proof recheck", (
    "Recheck the supplied unclassified tender record before a person releases it for submission. "
    "Match required items and subparts to selected suppliers, licence holder, origin, destination, end user and proof. "
    "Look for missing, expired, contradictory or mismatched proof and unsupported proposal claims. "
    "Company permissions are not the same as a supplier or shipment-specific authorisation. "
    "Restricted/classified layer text is excluded; do not claim to verify it. Reviewed manual entries remain a human responsibility. "
    'Return JSON {"outcome": "clear" or "issues", "findings": ["specific issue and affected item/supplier"]}. '
    "Clear means no additional gap found in this supplied record, not legal clearance or actual submission."
))


def review(service, rid, body):
    data = _action(service, rid, body, OFFICER, "signed_off", ("prepared",))
    findings = [i["message"] for i in issues(data, final=True)]
    outcome = "issues" if findings else "unavailable"
    if not findings:
        sanctions = service.sanctions() if callable(service.sanctions) else service.sanctions
        try:
            if not sanctions or not sanctions.ensure():
                findings.append("The configured ban list is unavailable. Supplier/owner checks must be refreshed before release.")
            else:
                status = sanctions.status() if hasattr(sanctions, "status") else []
                statuses = status if isinstance(status, list) else [status]
                if any(s.get("error") or not s.get("loaded") for s in statuses):
                    findings.append("One or more configured ban lists could not be refreshed. Release remains blocked.")
                selected = {o["supplier_id"] for o in data["plan"]["options"] if o["selected"]}
                for supplier in data["plan"]["suppliers"]:
                    if supplier["id"] not in selected:
                        continue
                    for party in (supplier["name"], supplier["owner"]):
                        if sanctions.screen(party):
                            findings.append(f"{supplier['name']}: '{party}' has a possible or confirmed ban-list match; review it before release.")
        except Exception:
            findings.append("Supplier ban-list checking failed. Release remains blocked.")
        if findings:
            outcome = "issues"
    if not findings:
        # Only unclassified buyer/proposal/proof text is sent. Layer 3/4 content never enters this request.
        payload = {"tender": data["tender"], "supply_plan": data["plan"], "proof": data["proof"],
                   "proof_documents": data["files"], "documents": [d for d in data["documents"] if not d["ai_held"]],
                   "manual_layer_reviews": [{"kind": i["kind"], "recorded": True} for i in data["layers"]]}
        if len(json.dumps(payload)) > 160000:
            findings = ["Record is too large for a complete AI recheck; reduce the uploaded text or review it separately. Release remains blocked."]
        else:
            ask = ((lambda prompt, content, tokens: service.layer_ask(2, rid, prompt, content, tokens))
                   if service.layer_ask else service.ask)
            if not ask:
                findings = ["No AI model is configured. A final AI recheck has not completed."]
            else:
                try:
                    with usage.scope(rfp_id=rid, agent="proposal-compliance", stage="approval", purpose="Final submission recheck", layer=2):
                        result = guarded_ask(service, rid, data["policy"]["revision"], ask)(RECHECK, payload, 3000)
                    if not isinstance(result, dict) or result.get("outcome") not in ("clear", "issues") or not isinstance(result.get("findings"), list):
                        raise ValueError("Incomplete AI result")
                    findings = [str(f)[:2000] for f in result["findings"]][:30]
                    outcome = "clear" if result["outcome"] == "clear" and not findings else "issues"
                    if outcome == "issues" and not findings:
                        findings = ["AI reported unresolved issues without usable details; recheck is required."]
                except Exception:
                    outcome, findings = "unavailable", ["AI recheck failed or permissions changed. No release was granted; retry after checking the model configuration."]
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        current = snapshot(service, rid, db)
        if current["fingerprint"] != body.fingerprint or current["workflow"].get("signed_off") != data["workflow"].get("signed_off"):
            raise HTTPException(409, "The record or sign-off changed during the AI check. Review the current version again.")
        workflow = current["workflow"]
        workflow["recheck"] = {"fingerprint": body.fingerprint, "outcome": outcome, "findings": findings, "at": _now(), "by": "Rules + AI"}
        db.execute("UPDATE tender_supply_plan SET workflow_json = ? WHERE rfp_id = ?", (json.dumps(workflow), rid))
        service._event(db, rid, "supply-plan", "final-recheck", outcome, "Rules + AI", "; ".join(findings)[:2000] or "No additional gaps found; human release still required.")
    return view(service, rid)


def release(service, rid, body):
    actor = _role(body.role, OFFICER, body.name)
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        data = snapshot(service, rid, db)
        _editable(data)
        workflow = data["workflow"]
        if data["fingerprint"] != body.fingerprint or any(workflow.get(step, {}).get("fingerprint") != body.fingerprint
                                                         for step in ("prepared", "signed_off", "recheck")):
            raise HTTPException(409, "A current handover, compliance sign-off and AI recheck are required.")
        if workflow["recheck"].get("outcome") != "clear" or issues(data, final=True):
            raise HTTPException(409, "The final check has gaps. Release is blocked.")
        workflow["released"] = {"fingerprint": body.fingerprint, "by": actor, "at": _now(), "note": body.note}
        db.execute("UPDATE tender_supply_plan SET workflow_json = ? WHERE rfp_id = ?", (json.dumps(workflow), rid))
        service._event(db, rid, "supply-plan", "released", "released", actor, "Compliance released the current record to the bid director. Nothing submitted externally.")
    return view(service, rid)


def require_release(service, rid, db):
    if not db.execute("SELECT 1 FROM tender_supply_plan WHERE rfp_id = ?", (rid,)).fetchone():
        return
    data = snapshot(service, rid, db)
    if data["workflow"].get("released", {}).get("fingerprint") != data["fingerprint"] or issues(data, final=True):
        raise HTTPException(409, "Compliance must release the current item/supplier record after a clear final recheck.")


def add_proof(service, rid, evidence_id, name, content, text, role, user):
    actor = _role(role, PREPARER, user)
    reject_classified(text)
    if not name.lower().endswith((".txt", ".md", ".pdf")) or any(c in name for c in ("/", "\\", "\r", "\n")):
        raise HTTPException(422, "Use a PDF or text filename without path characters.")
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        data = snapshot(service, rid, db)
        _editable(data)
        if evidence_id not in {e["id"] for e in data["proof"]}:
            raise HTTPException(422, "Choose an evidence entry belonging to this tender.")
        db.execute("""INSERT INTO bid_proof_file
            (id, rfp_id, evidence_id, file_name, media_type, content_base64, content_hash, text, added_at, added_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                   (str(uuid4()), rid, evidence_id, name[:200], "application/pdf" if content.startswith(b"%PDF") else "text/plain",
                    base64.b64encode(content).decode(), hashlib.sha256(content).hexdigest(), text, _now(), actor))
        service._event(db, rid, "evidence", "proof-uploaded", "uploaded", actor, name[:200])
    return view(service, rid)


def supplier_portfolio(store):
    with store.connection() as db:
        rows = db.execute("""SELECT r.id, r.title, r.current_stage, r.response_due_at, p.plan_json FROM rfp r JOIN tender_supply_plan p ON p.rfp_id = r.id
            WHERE r.status = 'active' ORDER BY r.title""").fetchall()
        evidence = {e["id"]: dict(e) for e in db.execute("SELECT id, supplier, valid_until FROM bid_evidence")}
    grouped = {}
    for r in rows:
        plan = json.loads(r["plan_json"])
        needed_until = max(date.today().isoformat(), plan["delivery_date"] or "")
        parts = {p["id"]: p["name"] for p in plan["parts"]}
        for s in plan["suppliers"]:
            key = (s["name"].casefold(), s["country"], s["owner"].casefold())
            supplier = grouped.setdefault(key, {"id": hashlib.sha256(json.dumps(key).encode()).hexdigest()[:20],
                                                "name": s["name"], "country": s["country"], "owner": s["owner"], "uses": [], "requests": []})
            for o in plan["options"]:
                if o["supplier_id"] == s["id"]:
                    supplier["uses"].append({"tender_id": r["id"], "tender": r["title"], "part": parts[o["part_id"]],
                                             "selected": o["selected"], "screening": s["screening"], "stage": r["current_stage"]})
                    if not o["selected"] or r["current_stage"] == "submitted":
                        continue
                    requests = []
                    if not s["owner"]:
                        requests.append("Provide the ultimate owner's name and ownership details.")
                    if not s["country"]:
                        requests.append("Confirm the supplier's country.")
                    licences = [lic for lic in o["licences"] if (lic["holder"], lic["from_country"], lic["to_country"]) == ("supplier", s["country"], plan["assembly_country"])]
                    if not licences:
                        requests.append("Confirm the permission needed to supply this part, or explain why none is needed.")
                    for lic in licences:
                        route = f"{lic['from_country'] or '?'} to {lic['to_country'] or '?'}"
                        if lic["status"] == "not_needed":
                            if not lic["note"]:
                                requests.append(f"Provide a statement explaining why no supplier permission is needed ({route}).")
                            continue
                        if lic["status"] != "granted":
                            requests.append(f"Provide supplier permission for this part ({route}); currently {lic['status'].replace('_', ' ')}.")
                        if not lic["reference"]:
                            requests.append(f"Provide the supplier permission number ({route}).")
                        if lic["valid_until"] and lic["valid_until"] < needed_until:
                            requests.append(f"Renew supplier permission so it covers the first delivery ({route}).")
                        valid = [evidence[p] for p in lic["proof_ids"] if p in evidence and evidence[p]["supplier"].casefold() == s["name"].casefold()
                                 and (not evidence[p]["valid_until"] or evidence[p]["valid_until"] >= needed_until)]
                        if not valid:
                            requests.append(f"Send current proof of supplier permission for this part ({route}).")
                    supplier["requests"].extend({"tender_id": r["id"], "tender": r["title"], "part": parts[o["part_id"]],
                                                 "needed_by": r["response_due_at"][:10], "request": request} for request in requests)
    for supplier in grouped.values():
        selected = [u for u in supplier["uses"] if u["selected"] and u["stage"] != "submitted"]
        supplier["dependent_bids"] = len({u["tender_id"] for u in selected})
        supplier["selected_parts"] = len(selected)
        supplier["alternative_bids"] = len({u["tender_id"] for u in supplier["uses"] if not u["selected"] and u["stage"] != "submitted"})
        supplier["requests"].sort(key=lambda request: (request["needed_by"], request["tender"], request["part"]))
    return {"suppliers": sorted(grouped.values(), key=lambda s: (not any(u["screening"] == "blocked" for u in s["uses"]), s["name"]))}
