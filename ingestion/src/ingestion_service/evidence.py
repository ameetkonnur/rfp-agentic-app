"""Evidence register: records WHERE proof is kept (certificate, licence, statement), never the file itself.

Classified files stay in the accredited enclave; the portal holds only a reference, an owner and a valid-until date.
"""
import json
from datetime import date
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from .bidflow import BidflowService, _now
from .guard import reject_classified

KINDS = {
    "facility-clearance": "Facility security clearance",
    "personnel-clearance": "Personnel security clearance",
    "supplier-licence": "Supplier licence or 'no licence needed' statement",
    "security-of-supply": "Security-of-supply statement",
    "offset": "Offset plan or agreement",
    "other": "Other",
}
# Which kind of proof each duty needs.
REQUIRED_BY_OBLIGATION = {"classified-handling": "facility-clearance", "security-of-supply": "security-of-supply",
                          "offset-obligations": "offset"}


def list_evidence(service: BidflowService, rfp_id: str) -> list[dict[str, Any]]:
    with service.store.connection() as db:
        rows = db.execute("""SELECT id, kind, title, reference, supplier, valid_until, note, added_at, added_by
                             FROM bid_evidence WHERE rfp_id = ? ORDER BY added_at, id""", (rfp_id,)).fetchall()
    today = date.today().isoformat()
    return [{**dict(r), "label": KINDS.get(r["kind"], r["kind"]), "expired": bool(r["valid_until"]) and r["valid_until"] < today}
            for r in rows]


def add_evidence(service: BidflowService, rfp_id: str, body: dict[str, str], actor: str) -> None:
    if body["kind"] not in KINDS:
        raise HTTPException(422, f"Unknown evidence type. Use one of: {', '.join(KINDS)}.")
    if not body["title"].strip() or not body["reference"].strip():
        raise HTTPException(422, "A title and a reference (where the proof is kept) are required.")
    reject_classified(body)
    service.register(rfp_id)
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        service._tender(db, rfp_id)
        db.execute("""INSERT INTO bid_evidence (id, rfp_id, kind, title, reference, supplier, valid_until, note, added_at, added_by)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                   (f"ev-{uuid4()}", rfp_id, body["kind"], body["title"].strip(), body["reference"].strip(),
                    body.get("supplier", "").strip(), body.get("valid_until", ""), body.get("note", "").strip(), _now(), actor))
        service._event(db, rfp_id, "evidence", "evidence-added", body["kind"], actor, body["title"].strip())


def remove_evidence(service: BidflowService, rfp_id: str, evidence_id: str, actor: str) -> None:
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT title, kind FROM bid_evidence WHERE id = ? AND rfp_id = ?", (evidence_id, rfp_id)).fetchone()
        if not row:
            raise HTTPException(404, "Evidence not found")
        db.execute("DELETE FROM bid_evidence WHERE id = ?", (evidence_id,))
        supply = db.execute("SELECT plan_json FROM tender_supply_plan WHERE rfp_id = ?", (rfp_id,)).fetchone()
        if supply:
            plan = json.loads(supply["plan_json"])
            for option in plan["options"]:
                for permission in option["licences"]:
                    permission["proof_ids"] = [p for p in permission["proof_ids"] if p != evidence_id]
            db.execute("UPDATE tender_supply_plan SET plan_json = ?, version = version + 1, updated_at = ?, updated_by = ? WHERE rfp_id = ?",
                       (json.dumps(plan), _now(), actor, rfp_id))
        service._event(db, rfp_id, "evidence", "evidence-removed", row["kind"], actor, row["title"])


def proof_gaps_by_kind(evidence: list[dict[str, Any]], obligations: list[dict[str, Any]],
                       suppliers: list[dict[str, Any]]) -> list[tuple[str, str]]:
    valid = [e for e in evidence if not e["expired"]]
    gaps = [(e["kind"], f"{e['title']} ({e['label']}) has expired.") for e in evidence if e["expired"]]
    for o in obligations:
        need = REQUIRED_BY_OBLIGATION.get(o["code"])
        if need and not any(e["kind"] == need for e in valid):
            gaps.append((need, f"No proof on file for: {o['title']}. Record where the {KINDS[need].lower()} is kept."))
    for s in suppliers:
        if s["countryClass"] in ("eu", "third-country") and not any(
                e["kind"] == "supplier-licence" and e["supplier"].lower() == s["name"].lower() for e in valid):
            gaps.append(("supplier-licence", f"No licence or 'no licence needed' statement on file for supplier {s['name']}."))
    return gaps


def evidence_gaps(evidence: list[dict[str, Any]], obligations: list[dict[str, Any]], suppliers: list[dict[str, Any]]) -> list[str]:
    return [message for _, message in proof_gaps_by_kind(evidence, obligations, suppliers)]
