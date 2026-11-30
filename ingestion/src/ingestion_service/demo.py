"""Repeatable fictional showcase data. Never modifies an existing tender or calls a model."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from .bidflow import CATALOGUE, ROLES, classify_destination, licence_routes, plan_licence
from .portal import STAGES, TenderInput

ACTOR = "Simulated demo fixture"
SCENARIOS = (
    ("intake", "intake", "Arctic field communications - awaiting qualification", "ready"),
    ("qualification", "qualification", "Mobile command shelters - bid decision pending", "ready"),
    ("supplier-owner", "compliance", "Coastal radar - supplier ownership missing", "owner"),
    ("expired-clearance", "compliance", "Secure radios - expired facility clearance", "expired"),
    ("complete-compliance", "compliance", "Rescue communications - complete proof pack", "ready"),
    ("banned-supplier", "compliance", "Satellite terminals - selected supplier blocked", "banned"),
    ("missing-licence", "licensing", "Airfield sensors - supplier licence proof missing", "licence"),
    ("late-licence", "licensing", "Deployable relay - licence window missed", "late"),
    ("proposal-gaps", "proposal", "Training network - mandatory response evidence missing", "proposal"),
    ("complete-proposal", "proposal", "Field service kit - complete response", "ready"),
    ("approval", "approval", "Emergency communications - awaiting final signature", "ready"),
    ("submitted", "submitted", "Nordic support package - submitted with complete proof", "ready"),
)
REQUIREMENTS = (
    ("Facility clearance", "The bidder shall provide facility security clearance evidence."),
    ("Security of supply", "The bidder shall provide a security-of-supply continuity statement."),
    ("Cyber test report", "The bidder shall provide a cyber test report for the offered configuration."),
)


def identifier(key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"bid-portal-showcase-v1/{key}"))


def seed(store) -> None:
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        _seed(store, db)


def _seed(store, db) -> None:
    today = datetime.now(UTC)
    stages = [code for code, _ in STAGES]
    for index, (key, stage, title, issue) in enumerate(SCENARIOS):
        rid = identifier(key)
        if db.execute("SELECT 1 FROM rfp WHERE id = ?", (rid,)).fetchone():
            continue
        now = today.isoformat()
        entered = (today - timedelta(days=2 + index)).isoformat()
        due = today + timedelta(days=45 + index * 3)
        delivery = today + timedelta(days=20 if issue == "late" else 300)
        tender = TenderInput(title=f"[SIMULATED] {title}", external_reference=f"SIM-DEMO-{index + 1:02}",
                             procurement_framework="NATO" if index % 2 else "EU EDIP",
                             region_codes=["NO" if index % 2 else "FI"], response_due_at=due,
                             estimated_value=(index + 1) * 12_000_000)
        store._create(db, tender, rid, "intake", (today - timedelta(days=25)).isoformat(),
                      "demo_seed", "Fictional showcase only; no real procurement or approval.")
        workflow = db.execute("SELECT id FROM workflow_instance WHERE rfp_id = ?", (rid,)).fetchone()["id"]
        for previous, following in zip(stages, stages[1:stages.index(stage) + 1]):
            store._transition(db, workflow, previous, following, "demo_seed",
                              "Simulated progression for demonstration; not a real approval.", entered, ACTOR)
        db.execute("UPDATE rfp SET current_stage = ?, updated_at = ? WHERE id = ?", (stage, now, rid))
        db.execute("UPDATE workflow_instance SET current_stage = ?, stage_entered_at = ? WHERE id = ?",
                   (stage, entered, workflow))
        suppliers = [
            {"name": "Demo Nordic Assemblies (fictional)", "country": "SE", "owner": "Demo Nordic Holding (fictional)"},
            {"name": "Demo Baltic Components (fictional)", "country": "DE", "owner": "" if issue == "owner" else "Demo Baltic Holding (fictional)"},
            {"name": "Demo Fjord Power (fictional)", "country": "NO", "owner": "Demo Fjord Holding (fictional)"},
        ]
        products = [
            {"name": "SIM-RAD-01 radio assembly", "description": f"Fictional communications assembly; supplier: {suppliers[0]['name']}."},
            {"name": "SIM-SEN-02 sensor module", "description": f"Fictional sensor component; supplier: {suppliers[1]['name']}."},
            {"name": "SIM-PWR-03 power module", "description": f"Fictional rugged power supply; supplier: {suppliers[2]['name']}."},
        ]
        inputs = {"products": products, "suppliers": suppliers, "destinations": tender.region_codes,
                  "endUser": "Demo allied emergency services (fictional)", "firstDeliveryDate": delivery.date().isoformat()}
        db.execute("INSERT INTO bid_input (rfp_id, inputs_json, updated_at, updated_by) VALUES (?, ?, ?, ?)",
                   (rid, json.dumps(inputs), now, ACTOR))
        buyer = ("SIMULATED - UNCLASSIFIED - NOT A REAL TENDER\n" + title + "\n" +
                 "\n".join(text for _, text in REQUIREMENTS) +
                 "\nIndustrial participation: an offset plan is required. All suppliers and ultimate owners must be identified. "
                 "All parts and proof documents in this example are fictional.")
        response = "SIMULATED - UNCLASSIFIED - NOT A REAL BID\n" + "\n".join(
            f"{label}: fictional proof is recorded in the proof register."
            for label, _ in REQUIREMENTS if issue != "proposal" or label == "Facility clearance")
        documents = [("buyer", "SIMULATED buyer ITT and component specification.txt", buyer)]
        if stage in ("proposal", "approval", "submitted"):
            documents.append(("proposal", "SIMULATED response and evidence references.txt", response))
        for kind, name, text in documents:
            db.execute("INSERT INTO bid_document (id, rfp_id, kind, name, text, added_at, added_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (identifier(f"{key}/{kind}"), rid, kind, name, text, now, ACTOR))
        for kind, text in (
            ("annex-requirements", "SIMULATED unclassified review: component traceability and configuration test results are required."),
            ("unclassified-brief", "SIMULATED unclassified brief: evidence of authorised handling is required. No classified content is stored."),
        ):
            db.execute("INSERT INTO bid_layer_input (id, rfp_id, kind, title, text, prepared_by, added_at, added_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (identifier(f"{key}/{kind}"), rid, kind, f"SIMULATED {kind}", text, "Demo reviewer (fictional)", now, ACTOR))
        proof = [("facility-clearance", "Facility clearance", ""),
                 ("security-of-supply", "Continuity statement", ""), ("offset", "Industrial participation plan", ""),
                 ("other", "Cyber test report", ""),
                 *[("supplier-licence", "Supplier licence statement", s["name"]) for s in suppliers[1:]],
                 ("other", "Our company delivery export permission", "")]
        for number, (kind, label, supplier) in enumerate(proof):
            if issue == "licence" and supplier == suppliers[2]["name"]:
                continue
            if issue == "proposal" and kind == "other":
                continue
            expiry = today + timedelta(days=-5 if issue == "expired" and kind == "facility-clearance" else 365)
            filename = "our-export" if number == 6 else "supplier-licence" if supplier else kind
            db.execute("""INSERT INTO bid_evidence
                (id, rfp_id, kind, title, reference, supplier, valid_until, note, added_at, added_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (identifier(f"{key}/proof/{number}"), rid, kind, f"SIMULATED {label}",
                        f"/demo-proofs/{filename}.txt", supplier, expiry.date().isoformat(),
                        "Fictional proof for demonstration only. Not a real certificate, clearance or licence.", now, ACTOR))
        _supply_plan(db, key, rid, inputs, issue, now)
        if stage == "intake":
            continue
        routes = licence_routes({"regime": "military"}, {"destinations": [
            {"destination": d, "class": classify_destination(d)} for d in tender.region_codes]})
        plan = plan_licence(routes, delivery.date(), today.date(), due.date())
        for item in CATALOGUE:
            code = item["code"]
            status = "approved" if stages.index(item["stage"]) < stages.index(stage) else "proposed"
            if issue == "ready" and key in ("complete-compliance", "complete-proposal") and item["stage"] == stage:
                status = "approved"
            rec = {"outcome": "recommend", "rationale": "SIMULATED assessment for demonstration; not a model result or legal clearance.",
                   "evidence": [], "missing": [], "simulated": True, "ai": False}
            extra = {}
            if code == "export-classification":
                extra = {"regime": "military", "entries": [{"list": "military", "code": "ML11", "reason": "Simulated classification only."}]}
            elif code == "end-use-destination":
                extra = {"destinations": [{"destination": d, "class": classify_destination(d)} for d in tender.region_codes], "endUser": inputs["endUser"]}
            elif code == "supplier-screening":
                extra = {"findings": [{"supplier": suppliers[1]["name"], "level": "review", "message": "Ultimate owner is not stated."}] if issue == "owner" else []}
                if issue == "owner":
                    status, rec["outcome"] = "proposed", "review"
                    rec["rationale"] = "SIMULATED: identify and screen the component supplier's ultimate owner."
            elif code == "licence-route":
                extra = {"routes": routes}
            elif code == "licence-plan":
                extra = plan
                if issue == "late":
                    status = "held"
            elif code == "requirements-matrix":
                extra = {"requirements": [
                    {"requirement": label, "quote": quote,
                     "coverage": "open" if issue == "proposal" and n > 0 else "covered" if stage in ("proposal", "approval", "submitted") else "open",
                     "proposalQuote": f"{label}: fictional proof is recorded in the proof register."
                     if stage in ("proposal", "approval", "submitted") and (issue != "proposal" or n == 0) else None}
                    for n, (label, quote) in enumerate(REQUIREMENTS)]}
                if issue == "proposal":
                    status, rec["outcome"] = "proposed", "review"
                    rec["rationale"] = "SIMULATED: two mandatory requirements have no response evidence."
            elif code == "licence-clause":
                extra = {"clause": "SIMULATED: Delivery is conditional on the required export authorisations."}
            if issue == "expired" and code == "classified-handling":
                status, rec["outcome"] = "held", "hold"
                rec["rationale"] = "SIMULATED: facility clearance has expired; obtain renewed proof."
            if stage == "submitted":
                status = "approved"
            # Future decisions have no assessment: the existing agents assess them when their stage is reached.
            assessed = stages.index(item["stage"]) <= stages.index(stage) or code == "requirements-matrix" and stages.index(stage) >= stages.index("compliance")
            status = status if assessed else "pending"
            rec.update(extra)
            rec["rationale"] = "SIMULATED: " + rec["rationale"].removeprefix("SIMULATED: ")
            db.execute("""INSERT INTO bid_decision
                (id, rfp_id, code, stage, applies, trigger_text, status, recommendation_json, agent_id,
                 assessed_at, decided_by, decided_at, decision_note, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (identifier(f"{key}/{code}"), rid, code, item["stage"], "Fictional ITT obligations", status,
                        json.dumps(rec) if assessed else None, ACTOR if assessed else None, now if assessed else None,
                        f"{ROLES[item['role']]} (SIMULATED)" if status == "approved" else None,
                        now if status == "approved" else None,
                        "Simulated approval for demonstration only." if status == "approved" else None, now, now))
            db.execute("""INSERT INTO bid_decision_event (id, rfp_id, code, event, status, actor, note, created_at)
                VALUES (?, ?, ?, 'demo-seeded', ?, ?, ?, ?)""",
                       (identifier(f"{key}/event/{code}"), rid, code, status, ACTOR,
                        "Fictional scenario; no real person approved and no model was called.", now))


def _supply_plan(db, key, rid, inputs, issue, now):
    from .supply import Plan

    suppliers = [{"id": f"s{i}", **s, "screening": "review" if issue == "owner" and i == 1 else "clear",
                  "screening_reference": "SIMULATED manual list check (not an actual sanctions screening)",
                  "screening_note": "Fictional supplier for demonstration only.", "screened_on": now[:10]}
                 for i, s in enumerate(inputs["suppliers"])]
    suppliers.append({"id": "blocked", "name": "Demo East Components (fictional)", "country": "RU",
                      "owner": "Demo East Holding (fictional)", "screening": "blocked",
                      "screening_reference": "SIMULATED restricted-country finding", "screened_on": now[:10]})
    parts = [{"id": "system", "name": "Tender communications system", "purchased": False},
             {"id": "sensor-assembly", "name": "Sensor assembly", "parent_id": "system", "purchased": False}]
    options = []
    for i, product in enumerate(inputs["products"]):
        part = f"part-{i}"
        parts.append({"id": part, "name": product["name"], "description": product["description"],
                      "parent_id": "sensor-assembly" if i == 1 else "system"})
        for alternate, supplier in enumerate((suppliers[i], suppliers[(i + 1) % 3], suppliers[3])):
            selected = alternate == (2 if issue == "banned" and i == 0 else 0)
            number = 4 if supplier["id"] == "s1" else 5
            supplier_proof = [] if supplier["country"] in ("SE", "RU") or issue == "licence" and supplier["id"] == "s2" else [identifier(f"{key}/proof/{number}")]
            licences = [
                {"id": "supplier-transfer", "holder": "supplier", "from_country": supplier["country"], "to_country": "SE",
                 "permission": "Supplier permission to supply this component to our assembly site",
                 "status": "not_needed" if supplier["country"] == "SE" else "unknown" if supplier["country"] == "RU" else "granted",
                 "reference": "SIM-SUPPLIER-PERMISSION", "note": "Simulated domestic supply; no cross-border transfer." if supplier["country"] == "SE" else "Simulated part-specific transfer only.",
                 "proof_ids": supplier_proof},
                {"id": "our-delivery", "holder": "our_company", "from_country": "SE", "to_country": inputs["destinations"][0],
                 "permission": "Our export/transfer permission for this component in the final delivery",
                 "status": "applied" if issue == "late" else "granted", "reference": "SIM-OUR-EXPORT-PERMISSION",
                 "note": "SIMULATED permission; not a real authorisation.", "proof_ids": [identifier(f"{key}/proof/6")]},
            ]
            options.append({"id": f"{part}/{supplier['id']}", "part_id": part, "supplier_id": supplier["id"],
                             "selected": selected, "classification": "military", "control_entry": "ML11 (simulated)",
                             "checked": issue not in ("owner", "licence", "late", "banned"), "licences": licences})
    plan = Plan.model_validate({"destinations": inputs["destinations"], "end_user": inputs["endUser"],
                                 "delivery_date": inputs["firstDeliveryDate"], "parts": parts, "suppliers": suppliers, "options": options})
    db.execute("""INSERT INTO tender_supply_plan (rfp_id, version, plan_json, workflow_json, updated_at, updated_by)
        VALUES (?, 1, ?, '{}', ?, ?)""", (rid, plan.model_dump_json(), now, ACTOR))
