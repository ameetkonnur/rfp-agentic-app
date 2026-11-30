"""AI draft of the proposal response, one answer per mandatory requirement.

The draft is saved as a proposal document, so the existing coverage check and approvals apply to it
unchanged. It only commits to what the bid facts support; anything else is marked [TO CONFIRM].
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from . import usage
from .bidflow import BidflowService
from .dossier import dossier
from .layer_ai import active_tender_layer, guarded_ask, layer_ai_state
from .pack import DRAFT_PREFIX, _export, _obligations
from .prompt_config import task

INSTRUCTIONS = task("proposal-draft", "Proposal", "Draft requirement answers", (
    "You write the response section of a bid for a defence supplier. For each numbered requirement write a short, plain "
    "answer of two to four sentences that commits only to what the facts support. If the facts do not support a "
    "commitment, start the answer with [TO CONFIRM] and say what a person must provide. Never invent certificates, "
    'names, numbers or dates. Answer JSON: {"responses": [{"n": int, "response": str}]}.'))


def _clause(export: dict[str, Any]) -> str:
    needed = [r for r in export["routes"] if r["licence"] not in ("None expected", "Unknown")]
    if not needed:
        return "No export or transfer licence is expected for the planned deliveries."
    where = ", ".join(sorted({r["destination"] for r in needed}))
    text = f"Delivery is conditional on the grant of the export and transfer licences needed for {where}."
    if export["submitBy"]:
        text += f" We plan to apply no later than {export['submitBy']}."
    return text


def draft_proposal(service: BidflowService, rfp_id: str, actor: str) -> dict[str, Any]:
    with service.store.connection() as db:
        revision = layer_ai_state(db, rfp_id)["revision"]
        layer = active_tender_layer(db, rfp_id)
    decisions = service.decisions(rfp_id)
    items = {d["code"]: d for d in decisions["decisions"]}
    reqs = (items["requirements-matrix"]["recommendation"] or {}).get("requirements") or []
    if not reqs:
        raise HTTPException(409, "No requirements have been extracted yet. Run the agents first.")
    ask_fn = ((lambda instructions, payload, tokens: service.layer_ask(layer, rfp_id, instructions, payload, tokens))
              if layer and service.layer_ask else service.ask)
    if ask_fn is None:
        raise HTTPException(503, "No AI model is available to write the draft.")
    d = dossier(service, rfp_id)
    export = _export(items, decisions["inputs"], d["licences"])
    facts = {"products": export["products"], "regime": export["regime"], "destinations": export["destinations"],
             "endUser": export["endUser"], "firstDelivery": export["firstDelivery"], "licenceRoutes": export["routes"],
             "suppliers": [{"name": s["name"], "country": s["country"]} for s in d["suppliers"]],
             "tenderDuties": [{"title": o["title"], "actions": o["actions"], "evidence": o["evidence"]} for o in _obligations(items)]}
    payload = {"facts": facts, "requirements": [{"n": i + 1, "requirement": r["requirement"]} for i, r in enumerate(reqs)]}
    with usage.scope(rfp_id=rfp_id, agent="proposal-compliance", stage="proposal", purpose="Proposal draft"):
        try:
            answer = guarded_ask(service, rfp_id, revision, ask_fn)(INSTRUCTIONS, payload, 3000)
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(502, "The AI model call failed. Try again.") from error
    given = {a.get("n"): str(a.get("response", "")).strip() for a in (answer or {}).get("responses", []) if isinstance(a, dict)}
    if not any(given.values()):
        raise HTTPException(502, "The AI model returned no usable answers. Try again.")
    today = datetime.now(UTC).date().isoformat()
    body = [f"AI draft of the proposal response ({today}). Not reviewed: a person must check every answer.", ""]
    for i, r in enumerate(reqs, 1):
        body += [f"### R{i}. {r['requirement']}", given.get(i) or "[TO CONFIRM] The model gave no answer for this requirement.", ""]
    body += ["## Licence-conditional delivery", _clause(export), ""]
    service.add_document(rfp_id, "proposal", f"{DRAFT_PREFIX} {today}", "\n".join(body), actor,
                         policy_revision=revision, replace_prefix=DRAFT_PREFIX)
    service.run_tender(rfp_id)
    return {"drafted": len(given), "requirements": len(reqs)}
