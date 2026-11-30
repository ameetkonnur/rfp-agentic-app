"""Per-RFP risk dossier: where the RFP is, what happened, red flags, next step and owner, deadlines,
supplier risks and licences. Everything is derived from the decision register and the bid inputs; nothing is stored.

The checklist covers the compliance omissions that commonly cause lost bids:
missed clearances, unscreened suppliers and owners, unclassified exports, unplanned licence lead times,
and requirements without evidence in the proposal.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException

from . import usage
from .bidflow import CATALOGUE, DIRECTOR, OFFICER, REFERENCE, ROLES, STAGE_ORDER, BidflowService, classify_destination
from .portal import STAGES
from .evidence import list_evidence, proof_gaps_by_kind
from .layers import layer_gaps, list_layer_inputs

LABELS = dict(STAGES)
RANK = {"ok": 0, "todo": 1, "amber": 2, "red": 3}
WARN_DAYS = 14
LICENCE_WARN_DAYS = 30


def _date(value: str | None) -> date | None:
    return datetime.fromisoformat(value).date() if value else None


def _short(text: str | None, size: int = 220) -> str:
    text = text or ""
    return text if len(text) <= size else text[: size - 1] + "…"


def _supplier_rows(inputs: dict[str, Any], screening: dict[str, Any] | None, assessed: bool) -> tuple[list[dict], list[str]]:
    findings = (screening or {}).get("findings", [])
    general = [f["message"] for f in findings if f["supplier"] == "all"]
    rows = []
    for supplier in inputs.get("suppliers") or []:
        name = supplier.get("name", "")
        own = [f for f in findings if f["supplier"] == name]
        level = max((f["level"] for f in own), key=["review", "hold"].index, default=None)
        details = [{"level": "red" if f["level"] == "hold" else "amber", "message": f["message"]} for f in own]
        if not supplier.get("owner", "").strip() and not own:
            details.append({"level": "amber", "message": "Ultimate owner is not stated."})
            level = "review"
        if not supplier.get("country", "").strip():
            details.append({"level": "amber", "message": "Country of origin is not stated."})
            level = level or "review"
        status = {"hold": "red", "review": "amber"}.get(level) or ("green" if assessed else "grey")
        rows.append({"name": name, "country": supplier.get("country", ""), "owner": supplier.get("owner", ""),
                     "status": status, "messages": [m["message"] for m in details], "details": details})
    return rows, general


def _licences(items: dict[str, dict], today: date) -> dict[str, Any]:
    route, plan = items["licence-route"], items["licence-plan"]
    routes = []
    for r in ((route["recommendation"] or {}).get("routes") or []):
        routes.append({"destination": r["destination"], "class": r["class"], "licence": r["licence"],
                       "authority": r.get("authority"), "leadDays": REFERENCE["leadTimes"].get(r["lead"], 0),
                       "basis": r["basis"], "blocked": bool(r.get("blocked"))})
    plan_rec = plan["recommendation"] or {}
    submit_by = _date(plan_rec.get("submitBy")) if plan_rec.get("leadDays") else None
    return {"routeStatus": route["status"], "planStatus": plan["status"], "routes": routes,
            "submitBy": submit_by.isoformat() if submit_by else None,
            "daysToSubmitBy": (submit_by - today).days if submit_by else None,
            "firstDelivery": plan_rec.get("firstDelivery"), "leadTimesAreAssumptions": True}


def build_dossier(decisions: dict[str, Any], tender: dict[str, Any], today: date | None = None,
                  evidence: list[dict] | None = None, layer_inputs: list[dict] | None = None) -> dict[str, Any]:
    today = today or datetime.now(UTC).date()
    items = {d["code"]: d for d in decisions["decisions"]}
    inputs, docs, stage = decisions["inputs"], decisions["documents"], tender["current_stage"]
    due = _date(tender["response_due_at"])
    days_to_due = (due - today).days
    here = STAGE_ORDER.index(stage)
    checks: list[dict[str, Any]] = []

    def add(at: str, label: str, state: str, detail: str = "", owner: str = OFFICER, *, export=False) -> None:
        checks.append({"stage": at, "label": label, "state": state, "detail": detail, "owner": ROLES[owner],
                       "export": export or at == "licensing"})

    def gap(at: str) -> str:
        return "amber" if here >= STAGE_ORDER.index(at) else "todo"

    def decision(code: str, label: str | None = None, detail: str | None = None) -> None:
        d = items[code]
        if not d["applies"]:
            add(d["stage"], label or d["title"], "ok", "No trigger found in the documents read; not required.", d["role"])
            return
        state = {"approved": "ok", "held": "red", "rejected": "red", "stale": "amber"}.get(d["status"], gap(d["stage"]))
        text = detail if detail is not None else _short((d["recommendation"] or {}).get("rationale"))
        if d["status"] == "approved":
            text = f"Approved by {d['decidedBy'] or 'role holder'}."
        add(d["stage"], label or d["title"], state, text, d["role"],
            export=code in ("export-classification", "end-use-destination", "licence-clause"))

    # Qualification
    add("qualification", "Response deadline", "red" if days_to_due < 0 else "amber" if days_to_due < WARN_DAYS else "ok",
        f"{abs(days_to_due)} day(s) {'overdue' if days_to_due < 0 else 'left'} (due {due}).", DIRECTOR)
    decision("bid-go")
    # Compliance
    buyer = [d for d in docs if d["kind"] == "buyer"]
    add("compliance", "Buyer ITT or specification read",
        "ok" if buyer else gap("compliance"),
        f"{len(buyer)} buyer document(s) attached." if buyer else
        "Only the notice has been read. Clearance, offset and security-of-supply duties are usually in the ITT: attach it.", DIRECTOR)
    add("compliance", "Offered products listed", "ok" if inputs.get("products") else gap("compliance"),
        "" if inputs.get("products") else "Every component must be classified; none entered.", export=True)
    add("compliance", "Destinations and end user named", "ok" if inputs.get("destinations") and inputs.get("endUser") else gap("compliance"),
        "" if inputs.get("destinations") and inputs.get("endUser") else "Needed for end-use and licence decisions.", export=True)
    suppliers = inputs.get("suppliers") or []
    incomplete = [s.get("name", "?") for s in suppliers if not s.get("country") or not s.get("owner", "").strip()]
    add("compliance", "Every supplier has country and ultimate owner",
        "ok" if suppliers and not incomplete else gap("compliance"),
        f"Missing for: {', '.join(incomplete)}." if incomplete else "" if suppliers else "No suppliers entered.")
    decision("export-classification")
    decision("end-use-destination")
    sup_rec = items["supplier-screening"]["recommendation"] or {}
    n_find = len([f for f in sup_rec.get("findings", []) if f["supplier"] != "all"])
    decision("supplier-screening", detail=f"{n_find} finding(s); see the supplier list." if n_find else None)
    for code in ("classified-handling", "security-of-supply", "offset-obligations", "data-protection-cyber"):
        decision(code)
    # Licensing
    add("licensing", "First delivery date entered", "ok" if inputs.get("firstDeliveryDate") else gap("licensing"),
        "" if inputs.get("firstDeliveryDate") else "Without it the licence lead time cannot be planned.")
    delivery = _date(inputs.get("firstDeliveryDate"))
    leads = REFERENCE["leadTimes"]
    shortest = min(leads["euIndividualTransfer"], leads["exportIndividual"], leads["dualUseAuthorisation"]) + leads["bufferDays"]
    if delivery and items["licence-plan"]["status"] in ("pending", "stale") and any(d.upper() != "SE" for d in inputs.get("destinations") or []):
        left = (delivery - today).days
        if left < shortest:
            add("licensing", "Early lead-time warning", "red" if left < 0 else "amber",
                f"First delivery is {left} day(s) away; a licence for a non-Swedish destination usually needs at least "
                f"{shortest} days including buffer (planning assumption). Agree a later date or confirm no licence is needed.")
    decision("licence-route")
    licences = _licences(items, today)
    window = licences["daysToSubmitBy"]
    decision("licence-plan")
    if window is not None and window < LICENCE_WARN_DAYS and items["licence-plan"]["status"] not in ("approved", "held"):
        add("licensing", "Licence application window", "red" if window < 0 else "amber",
            f"Latest submission date {licences['submitBy']} ({window} day(s) {'ago' if window < 0 else 'left'}).")
    # Proposal
    add("proposal", "Proposal draft attached for coverage check", "ok" if any(d["kind"] == "proposal" for d in docs) else gap("proposal"),
        "" if any(d["kind"] == "proposal" for d in docs) else "Without a draft every requirement stays open.", DIRECTOR)
    reqs = (items["requirements-matrix"]["recommendation"] or {}).get("requirements") or []
    open_reqs = [r for r in reqs if r.get("coverage") != "covered"]
    if reqs:
        add("proposal", "Mandatory requirements covered", gap("proposal") if open_reqs else "ok",
            f"{len(open_reqs)} of {len(reqs)} requirement(s) have no verified evidence in the proposal." if open_reqs
            else f"All {len(reqs)} requirement(s) covered.", DIRECTOR)
    decision("requirements-matrix")
    decision("licence-clause")
    # Approval
    decision("submission-approval")

    supplier_rows, general = _supplier_rows(inputs, sup_rec, items["supplier-screening"]["status"] not in ("pending", "na"))
    proof = evidence or []
    obligations = [d for d in items.values() if d["applies"]]
    supplier_proof = [{**s, "countryClass": classify_destination(s["country"]) if s["country"] else "unspecified"}
                      for s in supplier_rows]
    proof_gaps = proof_gaps_by_kind(proof, obligations, supplier_proof)
    for kind, message in proof_gaps:
        state = "red" if "has expired." in message and here >= STAGE_ORDER.index("compliance") else gap("compliance")
        add("compliance", "Proof on file", state, message, export=kind == "supplier-licence")
    for message in layer_gaps(layer_inputs or []):
        add("compliance", "Information layer review", gap("compliance"), message)
    flags = [{"level": c["state"], "stage": c["stage"], "message": f"{c['label']}: {c['detail']}".rstrip(": "),
              "owner": c["owner"], "export": c["export"]}
             for c in checks if c["state"] in ("red", "amber") and c["label"] != "Supplier screening"]
    flags += [{"level": m["level"], "stage": "compliance", "owner": ROLES[OFFICER], "message": f"Supplier {s['name']}: {m['message']}", "export": True}
              for s in supplier_rows for m in s["details"]]
    flags += [{"level": "amber", "stage": "compliance", "owner": ROLES[OFFICER], "message": m, "export": True} for m in general]
    flags.sort(key=lambda f: (-RANK[f["level"]], 0 if f["message"].startswith(("Proof on file", "Supplier ", "Every supplier")) else 1))
    compliance_flags = [f for f in flags if f["stage"] != "qualification"]
    assessed = here >= STAGE_ORDER.index("compliance")
    compliance = {
        "status": ("high" if any(f["level"] == "red" for f in compliance_flags) else "attention" if compliance_flags else "clear")
        if assessed else "not-assessed",
        "issues": compliance_flags, "proofOnFile": len(proof), "proofGaps": len(proof_gaps),
        "expiredProof": sum(e["expired"] for e in proof), "parts": len(inputs.get("products") or []),
        "suppliers": len(supplier_rows),
    }

    return {
        "id": tender["id"], "title": tender["title"], "status": tender["status"], "stage": stage, "stageLabel": LABELS[stage],
        "dueAt": tender["response_due_at"], "daysToDue": days_to_due,
        "enteredStageAt": tender["stage_entered_at"], "daysInStage": max(0, (today - _date(tender["stage_entered_at"])).days),
        "estimatedValue": tender.get("estimated_value"), "currency": tender.get("currency_code"),
        "next": _next_step(items, decisions["gate"], stage, licences, days_to_due, today),
        "timeline": _timeline(tender, today),
        "flags": flags, "counts": {"red": sum(f["level"] == "red" for f in flags), "amber": sum(f["level"] == "amber" for f in flags)},
        "suppliers": supplier_rows, "licences": licences, "checklist": checks, "activity": _activity(decisions, tender),
        "referenceAsOf": decisions["referenceAsOf"],
        "compliance": compliance,
    }


def _next_step(items, gate, stage: str, licences, days_to_due: int, today: date) -> dict[str, Any]:
    if stage == "submitted":
        return {"text": "Submitted. Nothing further to do.", "owner": None, "daysLeft": None}
    if stage == "intake":
        return {"text": "Qualify or decline this opportunity.", "owner": ROLES[DIRECTOR], "daysLeft": days_to_due}
    pending = [d for d in (i for i in CATALOGUE if items[i["code"]]["stage"] == stage)
               if items[d["code"]]["applies"] and items[d["code"]]["status"] != "approved"]
    if not pending:
        owner = ROLES[OFFICER] if stage in ("compliance", "licensing") else ROLES[DIRECTOR]
        target = gate["next"] if gate else "the next stage"
        return {"text": f"All decisions approved. Advance to {LABELS.get(target, target)}.", "owner": owner, "daysLeft": days_to_due}
    ready = [d for d in pending if items[d["code"]]["status"] in ("proposed", "held")]
    first = (ready or pending)[0]
    item = items[first["code"]]
    status = item["status"]
    missing = (item["recommendation"] or {}).get("missing") or []
    how = {"proposed": "ready for your decision", "held": "on hold: a note is needed to release or reject",
           "stale": "re-opened: run the agents again"}.get(status, f"waiting for input ({', '.join(missing)})" if missing else "waiting for the agent or earlier decisions")
    days = days_to_due
    if first["code"] in ("licence-route", "licence-plan") and licences["daysToSubmitBy"] is not None:
        days = licences["daysToSubmitBy"]
    return {"text": f"{item['title']}: {how}.", "code": first["code"], "owner": item["roleLabel"], "daysLeft": days,
            "more": len(pending) - 1}


def _timeline(tender: dict[str, Any], today: date) -> list[dict[str, Any]]:
    entered = {}
    for t in tender["transitions"]:
        entered.setdefault(t["next_stage"], t["created_at"])
    current = STAGE_ORDER.index(tender["current_stage"])
    out = []
    for i, code in enumerate(STAGE_ORDER):
        state = "done" if i < current else "current" if i == current else "todo"
        out.append({"code": code, "label": LABELS[code], "state": state, "enteredAt": entered.get(code)})
    return out


RISK_EVENTS = {"held": "red", "rejected": "red", "stale": "amber", "reopened": "amber", "required": "amber", "triggered": "amber"}


def _activity(decisions: dict[str, Any], tender: dict[str, Any]) -> list[dict[str, Any]]:
    titles = {i["code"]: i["title"] for i in decisions["decisions"]}
    rows = [{"at": t["created_at"], "actor": t["created_by"], "level": "red" if t["reason_code"] == "withdraw" else None,
             "text": f"Moved {LABELS.get(t['previous_stage'], 'start')} to {LABELS.get(t['next_stage'], t['next_stage'])}: {t['rationale']}"}
            for t in tender["transitions"]]
    for e in decisions["history"]:
        level = RISK_EVENTS.get(e["status"]) or RISK_EVENTS.get(e["event"])
        if e["note"] and e["note"].startswith("Manual decision against AI"):
            level, e = "amber", {**e, "event": "manual override"}
        rows.append({"at": e["created_at"], "actor": e["actor"], "level": level,
                     "text": f"{titles.get(e['code'], e['code'])}: {e['event']} ({e['status']})" + (f". {_short(e['note'], 160)}" if e["note"] else "")})
    return sorted(rows, key=lambda r: r["at"], reverse=True)[:60]


def dossier(service: BidflowService, rfp_id: str) -> dict[str, Any]:
    tender = service.store.detail(rfp_id)
    if tender["current_stage"] == "intake":
        raise HTTPException(409, "Qualify the opportunity first; the dossier starts at Fit & eligibility.")
    return {**_supply_risk(service, build_dossier(service.decisions(rfp_id), tender, evidence=list_evidence(service, rfp_id),
                           layer_inputs=list_layer_inputs(service, rfp_id))), "ai": usage.summary(service.store, rfp_id)}


def _supply_risk(service, dossier):
    from .supply import view

    with service.store.connection() as db:
        if not db.execute("SELECT 1 FROM tender_supply_plan WHERE rfp_id = ?", (dossier["id"],)).fetchone():
            return dossier
    data = view(service, dossier["id"])
    flags = [{"level": "red" if i["high"] else "amber", "stage": "compliance", "message": i["message"], "owner": "Export-licence officer",
              "export": i["export"]}
             for i in data["issues"]]
    dossier["flags"] = sorted(flags + dossier["flags"], key=lambda f: -RANK[f["level"]])
    dossier["counts"] = {level: sum(f["level"] == level for f in dossier["flags"]) for level in ("red", "amber")}
    compliance = dossier["compliance"]
    compliance["issues"] = [f for f in dossier["flags"] if f["stage"] != "qualification"]
    if compliance["status"] != "not-assessed":
        compliance["status"] = "high" if any(f["level"] == "red" for f in compliance["issues"]) else "attention" if compliance["issues"] else "clear"
    if dossier["stage"] != "submitted":
        if data["issues"]:
            text, owner = data["issues"][0]["message"], "Export-licence officer"
        elif not data["prepared"]:
            text, owner = "Send the checked items, suppliers and proof to the compliance officer.", "Export-licence officer"
        elif not data["rechecked"]:
            text, owner = "Review the handover and run the final AI check.", "Compliance officer"
        elif not data["released"]:
            text, owner = "Review the final check and release this bid to the bid director.", "Compliance officer"
        else:
            text, owner = "Compliance work released. Complete the business approval and record submission.", "Bid director"
        dossier["next"] = {"text": text, "owner": owner, "daysLeft": dossier["daysToDue"]}
    return dossier


def _row(tender: dict[str, Any], cost: float, d: dict[str, Any] | None) -> dict[str, Any]:
    """The compact per-RFP row used by the overview and the stage lists. Intake has no dossier yet: only the deadline is judged."""
    days = (_date(tender["response_due_at"]) - datetime.now(UTC).date()).days
    if d:
        risk, top, nxt = d["counts"], (d["flags"][0]["message"] if d["flags"] else None), d["next"]
    else:
        risk = {"red": int(days < 0), "amber": int(0 <= days < WARN_DAYS)}
        top = f"Response deadline passed {-days} day(s) ago." if days < 0 else f"Only {days} day(s) to the response deadline." if days < WARN_DAYS else None
        nxt = _next_step({}, None, "intake", {}, days, datetime.now(UTC).date())
    return {"id": tender["id"], "title": tender["title"], "stage": tender["current_stage"], "status": tender["status"],
            "dueAt": tender["response_due_at"], "daysToDue": days,
            "daysInStage": max(0, (datetime.now(UTC).date() - _date(tender["stage_entered_at"])).days),
            "estimatedValue": tender.get("estimated_value"), "currency": tender.get("currency_code"),
            "risk": risk, "atRisk": bool(risk["red"] or risk["amber"]), "topFlag": top, "next": nxt, "aiCostUsd": cost,
            "compliance": d["compliance"] if d else {"status": "not-assessed", "issues": [], "proofOnFile": 0,
                "proofGaps": 0, "expiredProof": 0, "parts": 0, "suppliers": 0}}


def _export_risk(detail):
    licences = detail["licences"] if detail else {}
    issues = [f for f in detail["flags"] if f["export"]] if detail else []
    for route in licences.get("routes", []):
        if route["blocked"]:
            issues.insert(0, {"level": "red", "message": f"{route['destination']}: no licence route available."})
        elif route["licence"] == "Unknown":
            issues.append({"level": "amber", "message": f"{route['destination']}: licence route is not confirmed."})
    reviewed = all(licences.get(key) in ("approved", "na") for key in ("routeStatus", "planStatus"))
    status = ("high" if any(i["level"] == "red" for i in issues) else "attention" if issues else
              "clear" if reviewed else "not-assessed")
    return {"status": status, "issues": issues, "routeStatus": licences.get("routeStatus"),
            "planStatus": licences.get("planStatus"), "submitBy": licences.get("submitBy")}


def rows(service: BidflowService, *, for_tracker=False) -> list[dict[str, Any]]:
    """One row per active tender in every stage."""
    costs = usage.cost_by_rfp(service.store)
    out = []
    for tender in service.store.active():
        detail = None
        if tender["current_stage"] != "intake":
            tender = service.store.detail(tender["id"])
            detail = _supply_risk(service, build_dossier(service.decisions(tender["id"]), tender,
                                  evidence=list_evidence(service, tender["id"]), layer_inputs=list_layer_inputs(service, tender["id"])))
        row = _row(tender, costs.get(tender["id"], 0.0), detail)
        if for_tracker:
            row["exportRisk"] = _export_risk(detail)
        out.append(row)
    return out


def overview(service: BidflowService) -> dict[str, Any]:
    """The first page: how many RFPs, their value, how many per stage, how many are at risk and where, and AI spend."""
    items = rows(service)
    items.sort(key=lambda r: (-r["risk"]["red"], -r["risk"]["amber"], r["daysToDue"], r["id"]))
    stages = []
    for code, label in STAGES:
        here = [r for r in items if r["stage"] == code]
        stages.append({"id": code, "label": label, "count": len(here), "value": _value(here),
                       "atRisk": sum(r["atRisk"] for r in here), "red": sum(bool(r["risk"]["red"]) for r in here),
                       "aiCostUsd": round(sum(r["aiCostUsd"] for r in here), 4)})
    return {"total": {"count": len(items), "value": _value(items), "atRisk": sum(r["atRisk"] for r in items),
                      "red": sum(bool(r["risk"]["red"]) for r in items),
                      "complianceRisk": sum(r["compliance"]["status"] in ("high", "attention") for r in items),
                      "complianceHigh": sum(r["compliance"]["status"] == "high" for r in items)},
            "stages": stages, "ai": usage.summary(service.store), "atRiskTenders": [r for r in items if r["atRisk"]]}


def _value(items: list[dict[str, Any]]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for r in items:
        if r["estimatedValue"] is not None:
            totals[r["currency"]] = totals.get(r["currency"], 0) + int(r["estimatedValue"])
    return totals


def tracker(service: BidflowService) -> dict[str, Any]:
    """All active RFPs, including unassessed Intake tenders; withdrawn RFPs are excluded."""
    items = rows(service, for_tracker=True)
    items.sort(key=lambda r: (-r["risk"]["red"], -r["risk"]["amber"], r["daysToDue"]))
    return {"tenders": [{**r, "stageLabel": LABELS[r["stage"]], "counts": r["risk"]} for r in items]}
