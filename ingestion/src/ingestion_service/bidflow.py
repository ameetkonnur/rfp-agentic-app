"""Per-RFP decision register for the compliance, licensing, proposal and approval stages.

Agents prepare a recommendation for each decision; a named role approves it. A stage can only be
left when every applicable decision of that stage is approved. Reference data is a configured
snapshot (compliance_reference.json), not an authoritative feed.
"""
from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from fastapi import HTTPException

from . import usage
from .layer_ai import active_tender_layer, check_revision, guarded_ask, layer_ai_state
from .portal import STAGES, PortalStore
from .prompt_config import TaskPrompt, task

REFERENCE = json.loads((Path(__file__).parent / "compliance_reference.json").read_text(encoding="utf-8"))
STAGE_ORDER = [code for code, _ in STAGES]
ROLES = {"export_control_officer": "Compliance officer", "bid_director": "Bid director",
         "export_licence_officer": "Export-licence officer"}
OUTCOMES = ("recommend", "review", "hold", "insufficient")
MIN_NOTE = 10
AskJson = Callable[[str, dict[str, Any], int], dict[str, Any]]

OFFICER, DIRECTOR = "export_control_officer", "bid_director"

_AI_TRIGGERS = {
    "classified-handling": r"classified|security clearance|nato (?:restricted|secret)|säkerhetsskydd|facility security|personnel security",
    "security-of-supply": r"security of supply|supply chain|surge capacity|obsolescence|through-life|long-term support",
    "offset-obligations": r"offset|industrial participation|industrial cooperation|local content",
    "data-protection-cyber": r"personal data|gdpr|cyber|nis2|information security|iso ?27001|data protection",
}

CATALOGUE: list[dict[str, Any]] = [
    {"code": "bid-go", "stage": "qualification", "title": "Bid / no-bid", "role": DIRECTOR, "agent": "screening",
     "question": "Do we pursue this tender?", "regulations": ["Directive 2009/81/EC (defence procurement)"],
     "impacts": ["compliance"], "mandatory": True, "depends_on": []},
    {"code": "export-classification", "stage": "compliance", "title": "Export classification", "role": OFFICER,
     "agent": "export-classification", "question": "Is the offered equipment military or dual-use controlled, and under which entries?",
     "regulations": ["Regulation (EU) 2021/821 Annex I", "EU Common Military List", "Military Equipment Act 1992:1300"],
     "impacts": ["compliance", "licence"], "mandatory": True, "depends_on": []},
    {"code": "end-use-destination", "stage": "compliance", "title": "End-use and destination", "role": OFFICER,
     "agent": "export-classification", "question": "Where does it go, who uses it, and is the destination permitted?",
     "regulations": ["Regulation (EU) 2021/821 Art. 4", "Common Position 2008/944/CFSP", "EU arms embargoes"],
     "impacts": ["compliance", "licence"], "mandatory": True, "depends_on": []},
    {"code": "supplier-screening", "stage": "compliance", "title": "Supplier screening", "role": OFFICER,
     "agent": "supplier-screening", "question": "Are the named suppliers and their owners clear to work with?",
     "regulations": ["EU restrictive measures (sanctions)", "Directive 2009/81/EC", "EDIP/SAFE origin rules (confirm threshold)"],
     "impacts": ["compliance", "licence"], "mandatory": True, "depends_on": []},
    {"code": "classified-handling", "stage": "compliance", "title": "Classified information handling", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "Does the bid require classified handling or security clearance?",
     "regulations": ["Säkerhetsskyddslagen 2018:585", "Directive 2009/81/EC security of information"],
     "impacts": ["compliance"], "mandatory": False, "depends_on": []},
    {"code": "security-of-supply", "stage": "compliance", "title": "Security of supply", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "What security-of-supply commitments are required?",
     "regulations": ["Directive 2009/81/EC"], "impacts": ["compliance"], "mandatory": False, "depends_on": []},
    {"code": "offset-obligations", "stage": "compliance", "title": "Offset / industrial participation", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "Are offset or industrial-participation obligations required?",
     "regulations": ["National offset policy", "Directive 2009/81/EC"], "impacts": ["compliance"],
     "mandatory": False, "depends_on": []},
    {"code": "data-protection-cyber", "stage": "compliance", "title": "Data protection and cyber", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "Which data-protection and cyber obligations apply?",
     "regulations": ["GDPR (EU) 2016/679", "NIS2 Directive (EU) 2022/2555"], "impacts": ["compliance"],
     "mandatory": False, "depends_on": []},
    {"code": "licence-route", "stage": "licensing", "title": "Licence route", "role": OFFICER,
     "agent": "licence-planning", "question": "Which licence or authorisation is needed per destination?",
     "regulations": ["Directive 2009/43/EC", "Regulation (EU) 2021/821 Art. 3, 11, 12", "Military Equipment Act 1992:1300"],
     "impacts": ["licence"], "mandatory": True, "depends_on": ["export-classification", "end-use-destination"]},
    {"code": "licence-plan", "stage": "licensing", "title": "Licence plan and timeline", "role": OFFICER,
     "agent": "licence-planning", "question": "Can the licence be obtained before first delivery?",
     "regulations": ["Directive 2009/43/EC", "Regulation (EU) 2021/821"], "impacts": ["licence"],
     "mandatory": True, "depends_on": ["licence-route", "supplier-screening"]},
    {"code": "requirements-matrix", "stage": "proposal", "title": "Mandatory requirements", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "What must the proposal comply with, and is each item covered?",
     "regulations": ["Directive 2009/81/EC"], "impacts": ["compliance"], "mandatory": True, "depends_on": []},
    {"code": "licence-clause", "stage": "proposal", "title": "Licence-conditional delivery clause", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "Is delivery made conditional on the licences planned?",
     "regulations": ["Directive 2009/43/EC", "Regulation (EU) 2021/821"], "impacts": ["licence", "compliance"],
     "mandatory": True, "depends_on": ["licence-plan"]},
    {"code": "submission-approval", "stage": "approval", "title": "Submission approval", "role": DIRECTOR,
     "agent": "proposal-compliance", "question": "Is everything approved, current and still feasible?",
     "regulations": ["All of the above"], "impacts": ["compliance", "licence"], "mandatory": True, "depends_on": []},
]
BY_CODE = {item["code"]: item for item in CATALOGUE}
# Read-only analysis that is useful before its own stage; the decision is still approved at its stage.
ASSESS_FROM = {"requirements-matrix": "compliance"}
INPUT_SECTIONS = {
    "destinations": ["end-use-destination"], "endUser": ["end-use-destination"],
    "products": ["export-classification"], "suppliers": ["supplier-screening"],
    "firstDeliveryDate": ["licence-plan"],
}
AGENT_IDS = ["export-classification", "supplier-screening", "licence-planning", "proposal-compliance"]
# Decisions whose AI assessment reads the documents; they are re-assessed when documents change.
DOCUMENT_DEPENDENTS = {
    "buyer": ["export-classification", "licence-clause", "requirements-matrix", *_AI_TRIGGERS],
    "proposal": ["requirements-matrix"],
}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _snippet(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    return text[max(0, match.start() - 60): match.end() + 60].replace("\n", " ").strip()


def _result(outcome: str, rationale: str, **extra: Any) -> dict[str, Any]:
    return {"outcome": outcome, "rationale": rationale, "evidence": [], "missing": [], **extra}


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


# ---- deterministic assessments -------------------------------------------------------------

def classify_destination(code: str) -> str:
    code = code.strip().upper()
    if code in REFERENCE["restrictedCountries"]:
        return "embargoed"
    if code == "SE":
        return "domestic"
    if code == "EU" or code in REFERENCE["euMembers"]:
        return "eu"
    if code in REFERENCE["otherCountries"] or re.fullmatch(r"[A-Z]{2}", code):
        return "third-country"
    return "unspecified"


def assess_end_use(ctx: dict[str, Any]) -> dict[str, Any]:
    inputs = ctx["inputs"]
    destinations = inputs.get("destinations") or ctx["tender"]["region_codes"]
    rows = [{"destination": d.strip().upper(), "class": classify_destination(d)} for d in destinations]
    end_user = (inputs.get("endUser") or "").strip()
    facts = {"destinations": rows, "endUser": end_user or None, "referenceAsOf": REFERENCE["asOf"]}
    if not rows:
        return _result("insufficient", "No destination is known.", missing=["destinations"], **facts)
    classes = {row["class"] for row in rows}
    if "embargoed" in classes:
        bad = ", ".join(r["destination"] for r in rows if r["class"] == "embargoed")
        return _result("hold", f"Destination {bad} is on the restricted-country list; delivery cannot proceed "
                       "without an explicit export-control decision.", **facts)
    missing = (["endUser"] if not end_user else []) + (["a specific country"] if "unspecified" in classes else [])
    if missing:
        return _result("review", "Destination or end user is not specific enough to confirm.", missing=missing, **facts)
    return _result("recommend", "Destinations are permitted by the configured list and an end user is named.", **facts)


def assess_suppliers(ctx: dict[str, Any]) -> dict[str, Any]:
    suppliers = ctx["inputs"].get("suppliers") or []
    if not suppliers:
        return _result("insufficient", "No suppliers have been entered.", missing=["suppliers"])
    watch = [_norm(item) for item in REFERENCE["sanctionsWatchlist"]]
    sanctions = ctx.get("sanctions")
    listed = bool(sanctions and sanctions.ensure())
    framework = f"{ctx['tender'].get('procurement_framework') or ''} {ctx['text']}"
    eu_origin_rule = bool(re.search(r"\b(?:SAFE|EDIP)\b", framework))
    allowed = set(REFERENCE["euMembers"]) | set(REFERENCE["originEligible"])
    findings, outcome = [], "recommend"
    rank = {"recommend": 0, "review": 1, "hold": 2}

    def flag(level: str, supplier: str, message: str) -> None:
        nonlocal outcome
        findings.append({"supplier": supplier, "level": level, "message": message})
        if rank[level] > rank[outcome]:
            outcome = level

    for supplier in suppliers:
        name, country, owner = supplier.get("name", ""), supplier.get("country", "").upper(), supplier.get("owner", "")
        if country in REFERENCE["restrictedCountries"]:
            flag("hold", name, f"Supplier is based in restricted country {country}.")
        if any(entry and (entry in _norm(name) or entry in _norm(owner)) for entry in watch):
            flag("hold", name, "Supplier or owner matches the sanctions watchlist.")
        if listed:
            for label, party in (("Supplier", name), ("Owner", owner)):
                hit = sanctions.screen(party) if party.strip() else None
                if hit:
                    top = hit["entries"][0]
                    kind = "matches" if hit["level"] == "match" else "may match"
                    flag("hold" if hit["level"] == "match" else "review", name,
                         f"{label} '{party}' {kind} sanctions entry '{top['name']}' ({top.get('list', 'EU list')}, {top['reference']}, {top['programme']}).")
        if not owner.strip():
            flag("review", name, "Ultimate owner is not stated.")
        elif _norm(owner) and (supplier.get("ownerCountry", "") or "").upper() in REFERENCE["restrictedCountries"]:
            flag("hold", name, "Owner is based in a restricted country.")
        if eu_origin_rule and country not in allowed:
            flag("review", name, f"Origin {country or 'unknown'} may not meet the EDIP/SAFE origin rules; confirm the threshold.")
    if not watch and not listed:
        flag("review", "all", "No sanctions list could be loaded: the officer must screen against the official lists and record the result.")
    texts = [f"{f['supplier']}: {f['message']}" for f in findings]
    rationale = "; ".join(texts) if texts else "No findings."
    if listed:
        rationale += f" Screened against: {sanctions.generated}. Lists not configured are not covered; add them in sanctions_lists.json."
    return _result(outcome, rationale, findings=findings, referenceAsOf=REFERENCE["asOf"],
                   sanctionsListDate=sanctions.generated if listed else None)


def licence_routes(classification: dict[str, Any], end_use: dict[str, Any]) -> list[dict[str, Any]]:
    regime = classification.get("regime", "unknown")
    routes = []
    for row in end_use["destinations"]:
        dest, kind = row["destination"], row["class"]
        route = {"destination": dest, "class": kind, "lead": "none", "authority": None, "licence": "None expected", "basis": ""}
        if kind == "embargoed":
            route.update(licence="Not available", lead="none", basis="Restricted destination: no route; officer decision required.", blocked=True)
        elif kind == "unspecified" or regime == "unknown":
            route.update(licence="Unknown", basis="Classification or destination not confirmed.", unknown=True)
        elif regime == "military" and kind == "eu":
            route.update(licence="Intra-EU transfer licence", lead="euIndividualTransfer", authority="ISP",
                         basis="Directive 2009/43/EC; a general licence may shorten this if the recipient is certified.")
        elif regime == "military" and kind == "third-country":
            route.update(licence="Export licence", lead="exportIndividual", authority="ISP",
                         basis="Military Equipment Act 1992:1300; assessed against Common Position 2008/944/CFSP.")
        elif regime == "dual-use" and kind == "third-country":
            route.update(licence="Dual-use export authorisation", lead="dualUseAuthorisation", authority="ISP",
                         basis="Regulation (EU) 2021/821 Art. 3 and 12 (individual or global authorisation).")
        elif regime == "dual-use" and kind == "eu":
            route.update(basis="Generally free within the EU; Annex IV items still need authorisation (Art. 11).")
        else:
            route.update(basis="Domestic delivery or not controlled; catch-all end-use controls (Art. 4) still apply.")
        routes.append(route)
    return routes


def assess_licence_route(ctx: dict[str, Any]) -> dict[str, Any]:
    classification = ctx["approved"]["export-classification"]
    routes = licence_routes(classification, ctx["approved"]["end-use-destination"])
    if any(r.get("blocked") for r in routes):
        return _result("hold", "At least one destination has no licence route.", routes=routes)
    if any(r.get("unknown") for r in routes):
        return _result("review", "Some routes could not be determined.", routes=routes, missing=["confirmed classification or destination"])
    needed = [r for r in routes if r["lead"] != "none"]
    text = (f"{len(needed)} destination(s) need a licence." if needed else "No licence expected.")
    return _result("recommend", text, routes=routes)


def plan_licence(routes: list[dict[str, Any]], delivery: date, today: date, bid_due: date | None) -> dict[str, Any]:
    leads = REFERENCE["leadTimes"]
    needed = [r for r in routes if r["lead"] != "none"]
    lead = max((leads[r["lead"]] for r in needed), default=0)
    buffer = leads["bufferDays"] if needed else 0
    submit_by = delivery - timedelta(days=lead + buffer)
    milestones = []
    if needed:
        milestones = [
            {"date": (submit_by - timedelta(days=14)).isoformat(), "step": "Evidence pack ready for officer review"},
            {"date": submit_by.isoformat(), "step": "Latest date for officer to submit the application"},
            {"date": (submit_by + timedelta(days=lead)).isoformat(), "step": "Authority decision expected (planning assumption)"},
            {"date": delivery.isoformat(), "step": "Licence needed in hand for first delivery"},
        ]
    plan = {"leadDays": lead, "bufferDays": buffer, "submitBy": submit_by.isoformat(), "milestones": milestones,
            "firstDelivery": delivery.isoformat(), "leadTimesAreAssumptions": True}
    if needed and submit_by < today:
        return _result("hold", f"Latest submission date {submit_by} has already passed; delivery cannot be met "
                       "unless the date moves or the authority is faster than the assumption.", **plan)
    if needed and bid_due and submit_by < bid_due:
        return _result("review", f"Application would have to be filed by {submit_by}, before the bid deadline {bid_due}; "
                       "agree timing with the buyer.", **plan)
    text = f"Submit by {submit_by}; first delivery {delivery}." if needed else "No licence step is expected on this schedule."
    return _result("recommend", text, **plan)


def assess_licence_plan(ctx: dict[str, Any]) -> dict[str, Any]:
    raw = ctx["inputs"].get("firstDeliveryDate")
    if not raw:
        return _result("insufficient", "First delivery date is needed to plan the licence timeline.", missing=["firstDeliveryDate"])
    try:
        delivery = date.fromisoformat(raw)
    except ValueError:
        return _result("insufficient", "First delivery date is not a valid date.", missing=["firstDeliveryDate"])
    due = ctx["tender"].get("response_due_at")
    bid_due = datetime.fromisoformat(due).date() if due else None
    return plan_licence(ctx["approved"]["licence-route"]["routes"], delivery, ctx["today"], bid_due)


def assess_licence_clause(ctx: dict[str, Any]) -> dict[str, Any]:
    plan, routes = ctx["approved"]["licence-plan"], ctx["approved"]["licence-route"]["routes"]
    needed = [r for r in routes if r["lead"] != "none"]
    if not needed:
        return _result("recommend", "No licence is expected; no conditional clause is proposed.", clause=None)
    names = "; ".join(sorted({f"{r['licence']} for {r['destination']}" for r in needed}))
    clause = (f"Delivery is conditional on the grant of the following export licences: {names}. The Supplier will apply "
              f"promptly after contract award. Delivery dates are extended by the time the authority takes to decide, "
              f"and the Supplier is not liable for refusal or delay. Planned first delivery: {plan['firstDelivery']}.")
    return _result("recommend", "Draft clause prepared from the approved licence plan; the Bid director approves the wording.", clause=clause)


def assess_readiness(ctx: dict[str, Any]) -> dict[str, Any]:
    blockers = [f"{BY_CODE[c]['title']} is {s}" for c, s in ctx["statuses"].items()
                if c != "submission-approval" and s not in ("approved", "na")]
    plan = ctx["approved"].get("licence-plan")
    if plan and plan.get("leadDays"):
        if date.fromisoformat(plan["submitBy"]) < ctx["today"]:
            blockers.append("Licence submission date has passed")
    if blockers:
        return _result("hold", "; ".join(blockers) + ".", blockers=blockers)
    return _result("recommend", "All applicable decisions are approved and the licence plan is still feasible.",
                   notes=["Requirement coverage is attested by the Bid director, not verified by an agent."])


def assess_bid_go(ctx: dict[str, Any]) -> dict[str, Any]:
    screening = ctx["screening"]
    if not screening:
        return _result("insufficient", "No screening result exists yet.", missing=["screening"])
    eligible, rec = screening.get("eligible", True), screening.get("recommendation")
    summary = f"Screening score {screening.get('score')} ({rec})."
    if not eligible:
        return _result("hold", summary + " A hard eligibility rule failed.", score=screening.get("score"))
    if rec == "not-recommended":
        return _result("hold", summary, score=screening.get("score"))
    return _result("recommend" if rec == "pursue-review" else "review", summary, score=screening.get("score"))


# ---- AI-backed assessments -----------------------------------------------------------------

def _verified(items: Any, text: str) -> tuple[list[str], int]:
    """Keep only evidence quotes that appear verbatim in the source text."""
    haystack, kept, dropped = _norm(text), [], 0
    for item in items if isinstance(items, list) else []:
        quote = _norm(str(item)).strip("\"'“”‘’ ")  # some models wrap a quote in quotation marks
        if quote and quote in haystack:
            kept.append(str(item).strip())
        else:
            dropped += 1
    return kept[:5], dropped


def _ask(ctx: dict[str, Any], instructions: str, payload: dict[str, Any], tokens: int = 900) -> dict[str, Any] | dict[str, str]:
    if ctx["ask"] is None:
        return {"error": "No AI model is available for this decision."}
    try:
        answer = ctx["ask"](instructions, payload, tokens)
    except Exception:
        return {"error": "The AI model call failed."}
    return answer if isinstance(answer, dict) else {"error": "The AI model returned an unusable answer."}


def _finish(answer: dict[str, Any], ctx: dict[str, Any], **extra: Any) -> dict[str, Any]:
    if "error" in answer:
        return _result("insufficient", answer["error"])
    outcome = answer.get("outcome") if answer.get("outcome") in OUTCOMES else "review"
    evidence, dropped = _verified(answer.get("evidence"), ctx["text"])
    missing = [str(m) for m in answer.get("missing", []) if m][:6] if isinstance(answer.get("missing"), list) else []
    if dropped:
        missing.append(f"{dropped} evidence quote(s) could not be verified in the notice and were removed.")
    return {"outcome": outcome, "rationale": str(answer.get("rationale", ""))[:1200], "evidence": evidence,
            "missing": missing, "confidence": answer.get("confidence") if answer.get("confidence") in ("low", "medium", "high") else "low",
            **extra}


SHAPE = ('Return JSON {"outcome": "recommend|review|hold|insufficient", "confidence": "low|medium|high", '
         '"rationale": str, "evidence": [verbatim quotes from the text], "missing": [str]')
CLASSIFICATION = task("export-classification", "Compliance", "Export classification", (
    "Classify the offered equipment against the control lists supplied. " + SHAPE +
    ', "regime": "military|dual-use|not-controlled|unknown", "entries": [{"list": str, "code": str, "reason": str}]}. '
    "Only use codes from the supplied lists. Choose unknown if the data does not support a regime."
))
REGULATORY = task("regulatory-obligations", "Compliance", "Regulatory obligations", SHAPE +
    ', "actions": [short actions the bid team must take]}. Use review when obligations exist; recommend only if the text shows none.')
REQUIREMENTS = task("mandatory-requirements", "Compliance and proposal", "Mandatory requirements", (
    "Extract the mandatory requirements a bidder must meet. " + SHAPE +
    ', "requirements": [{"requirement": str, "quote": verbatim}]}.'
))
COVERAGE = task("proposal-coverage", "Proposal", "Proposal coverage", (
    "For each numbered requirement say whether the proposal draft addresses it. Answer JSON: "
    '{"coverage": [{"n": int, "status": "covered"|"partial"|"open", "quote": verbatim proposal text}]}. '
    "Use covered only when the proposal text clearly commits to the requirement."
))


def _valid_code(code: str, known: set[str]) -> bool:
    prefix = re.match(r"ML\d+", code.upper())
    return code in known or code[:1] in known or bool(prefix and prefix.group(0) in known)


def assess_classification(ctx: dict[str, Any]) -> dict[str, Any]:
    products = ctx["inputs"].get("products") or []
    if not products and not ctx["text"]:
        return _result("insufficient", "No product data or tender text to classify.", missing=["products"])
    refs = REFERENCE["controlLists"]
    answer = _ask(ctx, CLASSIFICATION,
        {"products": products, "tenderText": ctx["text"][:6000] if not products else None, "controlLists": refs})
    result = _finish(answer, ctx, regime="unknown", entries=[], basis="product data" if products else "tender text")
    if "error" in answer:
        return result
    regime = answer.get("regime") if answer.get("regime") in ("military", "dual-use", "not-controlled", "unknown") else "unknown"
    known = {str(k) for lst in refs.values() for k in lst["categories"]}
    entries = [e for e in answer.get("entries", []) if isinstance(e, dict) and _valid_code(str(e.get("code", "")), known)][:8]
    result.update(regime=regime, entries=entries)
    if not products:
        result["outcome"] = "review" if result["outcome"] == "recommend" else result["outcome"]
        result["missing"].append("Preliminary: classified from tender text; product technical parameters are needed.")
    if regime == "unknown" and result["outcome"] == "recommend":
        result["outcome"] = "review"
    return result


def assess_regulatory(ctx: dict[str, Any], code: str) -> dict[str, Any]:
    item = BY_CODE[code]
    answer = _ask(ctx, TaskPrompt(REGULATORY.key, prefix=(
        f"Decision: {item['title']}. Question: {item['question']} Regulations: {', '.join(item['regulations'])}. ")),
        {"tenderText": ctx["text"][:8000]})
    return _finish(answer, ctx, actions=[str(a) for a in answer.get("actions", [])][:6] if isinstance(answer.get("actions"), list) else [])


def assess_requirements(ctx: dict[str, Any]) -> dict[str, Any]:
    if not ctx["text"]:
        return _result("insufficient", "No notice text or buyer document is available.", missing=["noticeText"])
    answer = _ask(ctx, REQUIREMENTS, {"tenderText": ctx["text"][:20000]}, 2000)
    result = _finish(answer, ctx)
    if "error" in answer:
        return result
    found = []
    for req in answer.get("requirements", []):
        if isinstance(req, dict) and req.get("requirement"):
            quote, dropped = _verified([req.get("quote")], ctx["text"])
            found.append({"requirement": str(req["requirement"])[:300], "quote": quote[0] if quote else None, "coverage": "open"})
    found = found[:25]
    result["requirements"] = found
    if found and ctx.get("proposal"):
        _check_coverage(ctx, found, result)
    else:
        result["missing"].append("Coverage is open: no proposal draft has been attached to check against.")
    if not found:
        result["outcome"] = "insufficient"
    elif result["outcome"] == "insufficient":
        result["outcome"] = "review"
    return result


def _check_coverage(ctx: dict[str, Any], found: list[dict[str, Any]], result: dict[str, Any]) -> None:
    """Mark a requirement covered only when the model cites proposal text that exists verbatim."""
    answer = _ask(ctx, COVERAGE,
        {"requirements": [{"n": i, "requirement": r["requirement"]} for i, r in enumerate(found)],
         "proposalText": ctx["proposal"][:20000]}, 2000)
    if "error" in answer or not isinstance(answer.get("coverage"), list):
        result["missing"].append("Coverage could not be checked; treated as open.")
        return
    for entry in answer["coverage"]:
        n = entry.get("n") if isinstance(entry, dict) else None
        if not isinstance(n, int) or not 0 <= n < len(found):
            continue
        quote, _ = _verified([entry.get("quote")], ctx["proposal"])
        status = entry.get("status")
        if status in ("covered", "partial") and quote:
            found[n]["coverage"], found[n]["proposalQuote"] = status, quote[0]
    open_count = sum(1 for r in found if r["coverage"] != "covered")
    if open_count:
        result["missing"].append(f"{open_count} of {len(found)} requirements are not fully covered by the proposal draft.")
        result["outcome"] = "review"
    elif result["outcome"] == "review" and not result["missing"]:
        result["outcome"] = "recommend"


ASSESSORS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "bid-go": assess_bid_go, "export-classification": assess_classification, "end-use-destination": assess_end_use,
    "supplier-screening": assess_suppliers, "licence-route": assess_licence_route, "licence-plan": assess_licence_plan,
    "licence-clause": assess_licence_clause, "requirements-matrix": assess_requirements,
    "submission-approval": assess_readiness,
    **{code: (lambda ctx, code=code: assess_regulatory(ctx, code)) for code in _AI_TRIGGERS},
}
AI_DECISIONS = {"export-classification", "requirements-matrix", *_AI_TRIGGERS}


# ---- service -------------------------------------------------------------------------------

class BidflowService:
    def __init__(self, store: PortalStore, agents: dict[str, tuple[str, str]], ask: AskJson | None = None, screening=None,
                 sanctions=None, layer_ask=None):
        self.store, self.agents, self.ask, self.screening, self.sanctions, self.layer_ask = (
            store, agents, ask, screening, sanctions, layer_ask)

    # context
    def _tender(self, db, rfp_id: str) -> tuple[dict[str, Any], str, str | None]:
        row = db.execute("""SELECT r.*, c.candidate_json FROM rfp r
                            LEFT JOIN rfp_candidate c ON c.id = r.origin_candidate_id WHERE r.id = ?""", (rfp_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Tender not found")
        candidate = json.loads(row["candidate_json"]) if row["candidate_json"] else {}
        tender = self.store._record(row)
        parts = [tender["title"], candidate.get("summary"), candidate.get("noticeText")]
        # Placed before the long buyer documents so the per-step text limit never cuts them off.
        allowed = layer_ai_state(db, rfp_id)["effective"]
        for item in db.execute("SELECT kind, text FROM bid_layer_input WHERE rfp_id = ? ORDER BY added_at, id", (rfp_id,)):
            layer = 3 if item["kind"] == "annex-requirements" else 4
            if not allowed[f"layer{layer}"]:
                continue
            label = ("Hard requirements from restricted annexes, listed by an authorised person"
                     if layer == 3 else "Reviewed Layer 4 requirements or brief, prepared by cleared staff")
            parts.append(f"{label}:\n{item['text']}")
        parts += [d["text"] for d in db.execute(
            "SELECT text FROM bid_document WHERE rfp_id = ? AND kind = 'buyer' ORDER BY added_at, id", (rfp_id,))]
        text = "\n".join(str(p) for p in parts if p)
        return tender, text, candidate.get("issuingAuthority")

    def proposal_text(self, rfp_id: str) -> str:
        with self.store.connection() as db:
            return "\n".join(d["text"] for d in db.execute(
                "SELECT text FROM bid_document WHERE rfp_id = ? AND kind = 'proposal' "
                "AND id NOT IN (SELECT document_id FROM bid_document_ai_hold) ORDER BY added_at, id", (rfp_id,)))

    def documents(self, rfp_id: str) -> list[dict[str, Any]]:
        with self.store.connection() as db:
            rows = db.execute("""SELECT id, kind, name, length(text) AS chars, added_at, added_by,
                                 id IN (SELECT document_id FROM bid_document_ai_hold) AS ai_held FROM bid_document
                                 WHERE rfp_id = ? ORDER BY added_at, id""", (rfp_id,)).fetchall()
        documents = [dict(r) for r in rows]
        for document in documents:
            document["aiHeld"] = bool(document.pop("ai_held"))
        return documents

    def add_document(self, rfp_id: str, kind: str, name: str, text: str, actor: str,
                     policy_revision=None, replace_prefix: str | None = None) -> dict[str, Any]:
        """Attach buyer documents (ITT, specification) or the proposal draft; dependent AI decisions are re-opened."""
        self.register(rfp_id)
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if policy_revision is not None:
                check_revision(db, rfp_id, policy_revision)
            self._tender(db, rfp_id)
            if replace_prefix:
                db.execute("DELETE FROM bid_document WHERE rfp_id = ? AND kind = ? AND name LIKE ?",
                           (rfp_id, kind, f"{replace_prefix}%"))
            db.execute("""INSERT INTO bid_document (id, rfp_id, kind, name, text, added_at, added_by)
                          VALUES (?, ?, ?, ?, ?, ?, ?)""", (f"bd-{uuid4()}", rfp_id, kind, name, text, _now(), actor))
            self._event(db, rfp_id, "documents", "document-added", kind, actor, name)
            self._reopen_for_documents(db, rfp_id, kind, actor, f"Document added: {name}")
        return self.decisions(rfp_id)

    def remove_document(self, rfp_id: str, doc_id: str, actor: str) -> dict[str, Any]:
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT kind, name FROM bid_document WHERE id = ? AND rfp_id = ?", (doc_id, rfp_id)).fetchone()
            if not row:
                raise HTTPException(404, "Document not found")
            db.execute("DELETE FROM bid_document WHERE id = ?", (doc_id,))
            self._event(db, rfp_id, "documents", "document-removed", row["kind"], actor, row["name"])
            self._reopen_for_documents(db, rfp_id, row["kind"], actor, f"Document removed: {row['name']}")
        return self.decisions(rfp_id)

    def _reopen_for_documents(self, db, rfp_id: str, kind: str, actor: str, note: str) -> None:
        for code in (DOCUMENT_DEPENDENTS[kind]):
            self._reopen(db, rfp_id, code, actor, note)

    def inputs(self, rfp_id: str) -> dict[str, Any]:
        with self.store.connection() as db:
            row = db.execute("SELECT inputs_json FROM bid_input WHERE rfp_id = ?", (rfp_id,)).fetchone()
        return json.loads(row["inputs_json"]) if row else {}

    def _row(self, row) -> dict[str, Any]:
        item = BY_CODE[row["code"]]
        return {
            **{k: item[k] for k in ("code", "title", "question", "role", "agent", "regulations", "impacts", "mandatory", "depends_on")},
            "roleLabel": ROLES[item["role"]], "stage": row["stage"], "applies": bool(row["applies"]),
            "trigger": row["trigger_text"], "status": row["status"], "assessedAt": row["assessed_at"],
            "recommendation": json.loads(row["recommendation_json"]) if row["recommendation_json"] else None,
            "decidedBy": row["decided_by"], "decidedAt": row["decided_at"], "note": row["decision_note"],
        }

    # register
    def register(self, rfp_id: str) -> None:
        """Create the decision rows once the tender reaches Qualification. Conditional ones start as n/a."""
        with self.store.connection() as db:
            row = db.execute("SELECT current_stage FROM rfp WHERE id = ?", (rfp_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Tender not found")
            if STAGE_ORDER.index(row["current_stage"]) < 1:
                return
            have = {r["code"]: r for r in db.execute("SELECT code, status FROM bid_decision WHERE rfp_id = ?", (rfp_id,))}
            # Document text is only needed to look for triggers of optional decisions that are not active yet.
            if all(item["code"] in have and (item["mandatory"] or have[item["code"]]["status"] != "na")
                   for item in CATALOGUE):
                return
            _, text, _ = self._tender(db, rfp_id)
            now = _now()
            for item in CATALOGUE:
                if item["code"] in have:
                    # a document added later may trigger a conditional decision that was n/a
                    trigger = _snippet(text, _AI_TRIGGERS[item["code"]]) if not item["mandatory"] and have[item["code"]]["status"] == "na" else None
                    if trigger:
                        db.execute("""UPDATE bid_decision SET applies = 1, trigger_text = ?, status = 'pending', updated_at = ?
                                      WHERE rfp_id = ? AND code = ?""", (trigger, now, rfp_id, item["code"]))
                        self._event(db, rfp_id, item["code"], "triggered", "pending", "system", f"Found in documents: {trigger[:200]}")
                    continue
                trigger = None
                applies = item["mandatory"]
                if not applies:
                    trigger = _snippet(text, _AI_TRIGGERS[item["code"]])
                    applies = trigger is not None
                db.execute(
                    """INSERT INTO bid_decision (id, rfp_id, code, stage, applies, trigger_text, status, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (f"bd-{uuid4()}", rfp_id, item["code"], item["stage"], int(applies), trigger,
                     "pending" if applies else "na", now, now))

    def decisions(self, rfp_id: str) -> dict[str, Any]:
        self.register(rfp_id)
        with self.store.connection() as db:
            row = db.execute("SELECT * FROM rfp WHERE id = ?", (rfp_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Tender not found")
            tender = self.store._record(row)
            rows = db.execute("SELECT * FROM bid_decision WHERE rfp_id = ?", (rfp_id,)).fetchall()
            events = db.execute("""SELECT code, event, status, actor, note, created_at FROM bid_decision_event
                                   WHERE rfp_id = ? ORDER BY created_at, id""", (rfp_id,)).fetchall()
        order = {item["code"]: i for i, item in enumerate(CATALOGUE)}
        items = sorted((self._row(r) for r in rows), key=lambda d: order[d["code"]])
        stage = tender["current_stage"]
        gate = self._gate(stage, items) if tender["status"] == "active" else None
        return {"stage": stage, "inputs": self.inputs(rfp_id), "decisions": items, "gate": gate,
                "documents": self.documents(rfp_id),
                "history": [dict(e) for e in events], "referenceAsOf": REFERENCE["asOf"]}

    def overview(self) -> dict[str, Any]:
        """Every active tender between Qualification and Submitted with its decision statuses, for the journey views."""
        with self.store.connection() as db:
            tenders = [dict(r) for r in db.execute("""SELECT id, title, current_stage FROM rfp
                WHERE status = 'active' AND current_stage <> 'intake' ORDER BY created_at DESC""")]
        out = []
        for t in tenders:
            data = self.decisions(t["id"])
            out.append({"id": t["id"], "title": t["title"], "stage": t["current_stage"], "gate": data["gate"],
                        "decisions": [{k: d[k] for k in ("code", "title", "stage", "role", "roleLabel", "applies", "status")}
                                      for d in data["decisions"]]})
        return {"tenders": out}

    @staticmethod
    def _gate(stage: str, items: list[dict[str, Any]]) -> dict[str, Any] | None:
        if stage not in STAGE_ORDER[1:-1]:
            return None
        blocking = [d["code"] for d in items if d["stage"] == stage and d["applies"] and d["status"] != "approved"]
        return {"stage": stage, "next": STAGE_ORDER[STAGE_ORDER.index(stage) + 1], "canAdvance": not blocking, "blocking": blocking}

    # actions
    def _event(self, db, rfp_id, code, event, status, actor, note=None) -> None:
        db.execute("""INSERT INTO bid_decision_event (id, rfp_id, code, event, status, actor, note, created_at)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (f"be-{uuid4()}", rfp_id, code, event, status, actor, note, _now()))

    def _reopen(self, db, rfp_id: str, code: str, actor: str, note: str) -> None:
        """Send a decision back to pending and mark approved decisions that depend on it as stale."""
        row = db.execute("SELECT status, applies FROM bid_decision WHERE rfp_id = ? AND code = ?", (rfp_id, code)).fetchone()
        if not row or row["status"] == "na":
            return
        now = _now()
        db.execute("""UPDATE bid_decision SET status = 'pending', recommendation_json = NULL, decided_by = NULL,
                      decided_at = NULL, decision_note = NULL, updated_at = ? WHERE rfp_id = ? AND code = ?""", (now, rfp_id, code))
        self._event(db, rfp_id, code, "reopened", "pending", actor, note)
        self._cascade(db, rfp_id, code, actor, now)

    def _cascade(self, db, rfp_id: str, code: str, actor: str, now: str) -> None:
        for item in CATALOGUE:
            if code in item["depends_on"]:
                dep = db.execute("SELECT status FROM bid_decision WHERE rfp_id = ? AND code = ?", (rfp_id, item["code"])).fetchone()
                if dep and dep["status"] in ("approved", "proposed", "held"):
                    db.execute("""UPDATE bid_decision SET status = 'stale', recommendation_json = NULL, decided_by = NULL,
                                  decided_at = NULL, updated_at = ? WHERE rfp_id = ? AND code = ?""", (now, rfp_id, item["code"]))
                    self._event(db, rfp_id, item["code"], "stale", "stale", actor, f"{code} changed")
                    self._cascade(db, rfp_id, item["code"], actor, now)

    def save_inputs(self, rfp_id: str, inputs: dict[str, Any], actor: str) -> dict[str, Any]:
        self.register(rfp_id)
        old = self.inputs(rfp_id)
        now = _now()
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._tender(db, rfp_id)
            exists = db.execute("SELECT 1 FROM bid_input WHERE rfp_id = ?", (rfp_id,)).fetchone()
            if exists:
                db.execute("UPDATE bid_input SET inputs_json = ?, updated_at = ?, updated_by = ? WHERE rfp_id = ?",
                           (json.dumps(inputs), now, actor, rfp_id))
            else:
                db.execute("INSERT INTO bid_input (rfp_id, inputs_json, updated_at, updated_by) VALUES (?, ?, ?, ?)",
                           (rfp_id, json.dumps(inputs), now, actor))
            for key, codes in INPUT_SECTIONS.items():
                if old.get(key) != inputs.get(key):
                    for code in codes:
                        self._reopen(db, rfp_id, code, actor, f"Input '{key}' changed")
        return self.decisions(rfp_id)

    def decide(self, rfp_id: str, code: str, action: str, role: str, name: str, note: str) -> dict[str, Any]:
        if role == "export_licence_officer":
            raise HTTPException(403, "The export-licence officer prepares the work; the decision owner signs it off.")
        if code not in BY_CODE:
            raise HTTPException(404, "Unknown decision")
        if role not in ROLES:
            raise HTTPException(422, "Unknown role")
        item, note, now = BY_CODE[code], (note or "").strip(), _now()
        actor = f"{ROLES[role]}" + (f" ({name.strip()})" if name and name.strip() else "")
        self.register(rfp_id)
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            tender, _, _ = self._tender(db, rfp_id)
            if tender["status"] != "active":
                raise HTTPException(409, "Tender is not active")
            row = db.execute("SELECT * FROM bid_decision WHERE rfp_id = ? AND code = ?", (rfp_id, code)).fetchone()
            if row is None:
                raise HTTPException(409, "Decisions open when the tender reaches Qualification")
            if action == "require":
                if row["applies"]:
                    raise HTTPException(409, "Decision already applies")
                if len(note) < MIN_NOTE:
                    raise HTTPException(422, f"Explain why this applies (at least {MIN_NOTE} characters)")
                db.execute("UPDATE bid_decision SET applies = 1, status = 'pending', updated_at = ? WHERE id = ?", (now, row["id"]))
                self._event(db, rfp_id, code, "required", "pending", actor, note)
            elif action == "reopen":
                if role != item["role"]:
                    raise HTTPException(403, f"Only the {ROLES[item['role']]} can re-open this decision")
                self._reopen(db, rfp_id, code, actor, note or "Re-opened")
            elif action in ("approve", "reject"):
                if role != item["role"]:
                    raise HTTPException(403, f"Only the {ROLES[item['role']]} can decide this")
                if row["status"] not in ("proposed", "held", "pending", "stale"):
                    raise HTTPException(409, f"Cannot {action} a decision that is {row['status']}")
                recommendation = json.loads(row["recommendation_json"] or "{}")
                # A person may always decide, including when the AI has no usable answer; the note then explains why.
                overridden = recommendation.get("outcome") != "recommend" or (
                    action == "reject")
                needs_note = row["status"] == "held" or overridden
                if needs_note and len(note) < MIN_NOTE:
                    raise HTTPException(422, f"A note of at least {MIN_NOTE} characters is required")
                status = "approved" if action == "approve" else "rejected"
                if overridden:
                    ai = recommendation.get("outcome") or "no assessment"
                    note = f"Manual decision against AI outcome '{ai}': {note}"
                db.execute("""UPDATE bid_decision SET status = ?, decided_by = ?, decided_at = ?, decision_note = ?,
                              updated_at = ? WHERE id = ?""", (status, actor, now, note or None, now, row["id"]))
                self._event(db, rfp_id, code, status, status, actor, note or None)
            else:
                raise HTTPException(422, "Unknown action")
        self.run_tender(rfp_id)
        return self.decisions(rfp_id)

    def advance(self, rfp_id: str, role: str, name: str) -> dict[str, Any]:
        if role == "export_licence_officer":
            raise HTTPException(403, "The export-licence officer prepares the work and cannot approve submission.")
        if role not in ROLES:
            raise HTTPException(422, "Unknown role")
        state = self.decisions(rfp_id)
        gate = state["gate"]
        if not gate:
            raise HTTPException(409, "This tender cannot be advanced")
        if not gate["canAdvance"]:
            raise HTTPException(409, "Approve these decisions first: " + ", ".join(gate["blocking"]))
        owner = OFFICER if gate["stage"] in ("compliance", "licensing") else DIRECTOR
        if role != owner:
            raise HTTPException(403, f"Only the {ROLES[owner]} can advance this stage.")
        actor = ROLES[role] + (f" ({name.strip()})" if name and name.strip() else "")
        from .supply import require_release

        check = (lambda db: require_release(self, rfp_id, db)) if gate["next"] == "submitted" else None
        self.store.advance(rfp_id, gate["stage"], gate["next"], actor, check=check)
        self.run_tender(rfp_id)
        return self.decisions(rfp_id)

    # agents
    def _context(self, db, rfp_id: str, rows: dict[str, Any]) -> dict[str, Any]:
        revision = layer_ai_state(db, rfp_id)["revision"]
        layer = active_tender_layer(db, rfp_id)
        tender, text, _ = self._tender(db, rfp_id)
        approved = {c: json.loads(r["recommendation_json"]) for c, r in rows.items()
                    if r["status"] == "approved" and r["recommendation_json"]}
        ask_fn = ((lambda instructions, payload, tokens: self.layer_ask(layer, rfp_id, instructions, payload, tokens))
                  if layer and self.layer_ask else self.ask)
        return {"tender": tender, "text": text, "inputs": self.inputs(rfp_id), "approved": approved,
                "statuses": {c: r["status"] for c, r in rows.items() if r["applies"]},
                "screening": self.screening.latest(rfp_id) if self.screening else None,
                "sanctions": self.sanctions() if callable(self.sanctions) else self.sanctions,
                "proposal": self.proposal_text(rfp_id),
                "ask": guarded_ask(self, rfp_id, revision, ask_fn), "layerAiRevision": revision, "today": datetime.now(UTC).date()}

    def run_tender(self, rfp_id: str, retry: bool = False) -> list[str]:
        """Assess every decision that is due: stage reached, dependencies approved, nothing recorded yet.
        retry also re-assesses decisions whose last attempt was insufficient (the loop does not, to save AI calls)."""
        self.register(rfp_id)
        if self.screening and not self.screening.latest(rfp_id):
            try:  # Qualification can be reached before the next screening cycle; assess now rather than wait
                self.screening.run()
            except Exception:
                pass  # bid-go then reports "insufficient" and can be retried
        assessed: list[str] = []
        started = datetime.now(UTC)
        errors: dict[str, str] = {}
        with self.store.connection() as db:
            tender, _, _ = self._tender(db, rfp_id)
            if tender["status"] != "active":
                return []
            rows = {r["code"]: r for r in db.execute("SELECT * FROM bid_decision WHERE rfp_id = ?", (rfp_id,))}
            ctx = self._context(db, rfp_id, rows)
        stage_index = STAGE_ORDER.index(tender["current_stage"])
        for item in CATALOGUE:
            row = rows[item["code"]]
            previous = json.loads(row["recommendation_json"]) if row["recommendation_json"] else None
            if previous and not (retry and previous["outcome"] == "insufficient"):
                continue
            if (not row["applies"] or row["status"] not in ("pending", "stale")
                    or STAGE_ORDER.index(ASSESS_FROM.get(item["code"], item["stage"])) > stage_index):
                continue
            if any(rows[d]["status"] != "approved" for d in item["depends_on"] if rows[d]["applies"]):
                continue
            if item["code"] == "submission-approval" and any(
                    r["applies"] and c != item["code"] and r["status"] != "approved" for c, r in rows.items()):
                continue
            try:
                with usage.scope(rfp_id=rfp_id, agent=item["agent"], stage=item["stage"], purpose=item["title"]):
                    result = ASSESSORS[item["code"]](ctx)
            except KeyError as error:  # a dependency was n/a or missing
                result, errors[item["code"]] = _result("insufficient", f"Missing input from {error}."), str(error)
            status = {"hold": "held", "insufficient": "pending"}.get(result["outcome"], "proposed")
            result["ai"] = item["code"] in AI_DECISIONS
            now = _now()
            with self.store.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                check_revision(db, rfp_id, ctx["layerAiRevision"])
                db.execute("""UPDATE bid_decision SET status = ?, recommendation_json = ?, agent_id = ?, assessed_at = ?,
                              updated_at = ? WHERE id = ?""", (status, json.dumps(result), item["agent"], now, now, row["id"]))
                self._event(db, rfp_id, item["code"], "assessed", status, item["agent"], result["rationale"][:300])
            assessed.append(item["code"])
            rows[item["code"]] = {**dict(row), "status": status, "recommendation_json": json.dumps(result)}
            ctx["statuses"][item["code"]] = status
        if assessed:
            self._audit(started, rfp_id, assessed, errors)
        return assessed

    def run(self) -> dict[str, Any]:
        """Run the agents for every active tender between Qualification and Approval."""
        with self.store.connection() as db:
            ids = [r["id"] for r in db.execute(
                "SELECT id FROM rfp WHERE status = 'active' AND current_stage NOT IN ('intake', 'submitted')")]
        done = {}
        for rfp_id in ids:
            try:
                done[rfp_id] = self.run_tender(rfp_id)
            except Exception as error:  # one bad tender must not stop the others
                done[rfp_id] = [f"error: {error}"]
        return {"tenders": len(ids), "assessed": sum(len(v) for v in done.values() if v and not str(v[0]).startswith("error"))}

    def _audit(self, started: datetime, rfp_id: str, codes: list[str], errors: dict[str, str]) -> None:
        completed = _now()
        by_agent: dict[str, list[str]] = {}
        for code in codes:
            by_agent.setdefault(BY_CODE[code]["agent"], []).append(code)
        with self.store.connection() as db:
            for agent, decisions in by_agent.items():
                version, digest = self.agents.get(agent, ("n/a", "n/a"))
                run = {"runId": f"run-{uuid4()}", "agentId": agent, "agentVersion": version, "agentSpecDigest": digest,
                       "status": "complete", "sourceUrl": "portal", "startedAt": started.isoformat(), "completedAt": completed,
                       "items": [{"rfpId": rfp_id, "decision": c} for c in decisions], "metrics": {"assessed": len(decisions)},
                       "error": None}
                db.execute(
                    """INSERT INTO agent_run (id, agent_id, agent_version, agent_spec_digest, status, source_url,
                       started_at, completed_at, output_json, created_at, created_by, updated_at, version)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                    (run["runId"], agent, version, digest, "complete", "portal", run["startedAt"], completed,
                     json.dumps(run), run["startedAt"], agent, completed))
