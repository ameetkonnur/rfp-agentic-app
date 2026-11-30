"""Reviewed layer inputs and optional model extraction, subject to global and tender permissions."""
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from .bidflow import BidflowService, _now, _verified
from .guard import reject_classified
from .layer_ai import check_revision, guarded_ask, layer_ai_state, require_layer_ai
from .prompt_config import task

KINDS = {
    "annex-requirements": "Layer 3: hard requirements from restricted annexes",
    "unclassified-brief": "Layer 4: unclassified brief of the classified parts",
    "classified-requirements": "Layer 4: reviewed requirements (approved environment only)",
}
_LAYER_OF = {"annex-requirements": 3, "unclassified-brief": 4, "classified-requirements": 4}
_NONE_HINT = "If the tender has none, add a one-line entry saying so."


def list_layer_inputs(service: BidflowService, rfp_id: str) -> list[dict[str, Any]]:
    with service.store.connection() as db:
        rows = db.execute("""SELECT id, kind, title, text, prepared_by, added_at, added_by FROM bid_layer_input
                             WHERE rfp_id = ? ORDER BY added_at, id""", (rfp_id,)).fetchall()
    return [{**dict(r), "label": KINDS.get(r["kind"], r["kind"]), "layer": _LAYER_OF.get(r["kind"])} for r in rows]


def add_layer_input(service: BidflowService, rfp_id: str, body: dict[str, Any], actor: str) -> None:
    if body["kind"] not in KINDS:
        raise HTTPException(422, f"Unknown type. Use one of: {', '.join(KINDS)}.")
    if not body["title"].strip() or not body["text"].strip() or not body["prepared_by"].strip():
        raise HTTPException(422, "A title, the text, and the name of the person who prepared it are required.")
    if not body.get("declared"):
        raise HTTPException(422, "Confirm that the text is permitted in this installation and you are allowed to enter it.")
    service.register(rfp_id)
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        service._tender(db, rfp_id)
        allowed = layer_ai_state(db, rfp_id)["effective"]
        if body["kind"] == "classified-requirements":
            require_layer_ai(db, rfp_id, 4)
        else:
            reject_classified(body["title"], body["text"], header_only=True,
                              allow_restricted=body["kind"] == "annex-requirements" and allowed["layer3"])
        db.execute("""INSERT INTO bid_layer_input (id, rfp_id, kind, title, text, prepared_by, added_at, added_by)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                   (f"li-{uuid4()}", rfp_id, body["kind"], body["title"].strip(), body["text"].strip(),
                    body["prepared_by"].strip(), _now(), actor))
        service._event(db, rfp_id, "layers", "layer-input-added", body["kind"], actor, body["title"].strip())
        service._reopen_for_documents(db, rfp_id, "buyer", actor, f"Layer input added: {body['title'].strip()}")


def remove_layer_input(service: BidflowService, rfp_id: str, input_id: str, actor: str) -> None:
    with service.store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT title, kind FROM bid_layer_input WHERE id = ? AND rfp_id = ?", (input_id, rfp_id)).fetchone()
        if not row:
            raise HTTPException(404, "Entry not found")
        db.execute("DELETE FROM bid_layer_input WHERE id = ?", (input_id,))
        service._event(db, rfp_id, "layers", "layer-input-removed", row["kind"], actor, row["title"])
        service._reopen_for_documents(db, rfp_id, "buyer", actor, f"Layer input removed: {row['title']}")


def layer_summary(documents: list[dict[str, Any]], inputs: list[dict[str, Any]], policy: dict) -> list[dict[str, Any]]:
    """One row per layer: how open it is, what the demo does with it, and whether anything is on file."""
    buyer_docs = sum(1 for d in documents if d["kind"] == "buyer")
    annex = sum(1 for i in inputs if i["layer"] == 3)
    brief = sum(1 for i in inputs if i["layer"] == 4)
    return [
        {"layer": 1, "name": "Notice", "openness": "Public", "classified": False, "handling": "Read by the app and the AI.", "count": 1},
        {"layer": 2, "name": "Tender documents", "openness": "Confidential to the buyer, not classified", "classified": False,
         "handling": "Uploaded as text or PDF and read by the AI.", "count": buyer_docs},
        {"layer": 3, "name": "Technical annexes", "openness": "Restricted or export-controlled", "classified": True,
         "handling": ("AI enabled for this tender. Optional file reading uses the configured model. Only the reviewed list is stored."
                      if policy["effective"]["layer3"] else "AI off. Enter a reviewed, unclassified list for people to review; it is excluded from model input."), "count": annex},
        {"layer": 4, "name": "Classified parts", "openness": "Classified", "classified": True,
         "handling": ("AI enabled for this tender. Files can be read by the configured model in an approved environment. Only reviewed requirements or a brief are stored."
                      if policy["effective"]["layer4"] else "AI off. A cleared person enters an unclassified brief for people to review; it is excluded from model input."), "count": brief},
    ]


ANNEX_WARNING = ("This text was sent to the configured AI model, including any configured remote agent host. "
                 "Both must be approved for the information. The original file is not stored by the portal. "
                 "Review the extracted text before saving it. Model-provider retention rules still apply.")
_ANNEX_LIMIT = 30000
ANNEX_PROMPT = task("annex-requirements", "Layer 3", "Extract annex requirements", (
    "List the hard technical requirements in the annex (numbers, limits, standards, test methods a bidder must meet). "
    'Return JSON {"requirements": [{"requirement": str, "quote": verbatim text from the annex}]}. '
    "Use only the annex text. Do not invent values."
))
CLASSIFIED_PROMPT = task("classified-requirements", "Layer 4", "Extract Layer 4 requirements", (
    "List the mandatory requirements in the supplied Layer 4 document. "
    'Return JSON {"requirements": [{"requirement": str, "quote": verbatim text from the annex}]}. '
    "Use only the supplied text. Do not invent values. Summarising does not remove a security classification."
))


def extract_annex(service: BidflowService, rfp_id: str, text: str, layer: int = 3) -> dict[str, Any]:
    """Propose a hard-requirements list from an annex. Nothing is stored: a person edits and approves it, and only that list is kept."""
    with service.store.connection() as db:
        policy = require_layer_ai(db, rfp_id, layer)
    if layer == 3:
        reject_classified(text, header_only=True, allow_restricted=True)
    if service.ask is None and service.layer_ask is None:
        raise HTTPException(503, "No AI model is available.")
    ask_fn = ((lambda instructions, payload, tokens: service.layer_ask(layer, rfp_id, instructions, payload, tokens))
              if service.layer_ask else service.ask)
    try:
        answer = guarded_ask(service, rfp_id, policy["revision"], ask_fn)(
            ANNEX_PROMPT if layer == 3 else CLASSIFIED_PROMPT, {"annex": text[:_ANNEX_LIMIT]}, 2500)
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(502, "The AI model call failed.") from error
    lines, unverified = [], 0
    for item in (answer.get("requirements") if isinstance(answer, dict) else None) or []:
        if not isinstance(item, dict) or not item.get("requirement"):
            continue
        quote, _ = _verified([item.get("quote")], text)
        unverified += 0 if quote else 1
        lines.append(f"{str(item['requirement'])[:300]}" + ("" if quote else " [quote not found in the annex: check]"))
    if not lines:
        raise HTTPException(422, "No requirements could be read from the annex.")
    with service.store.connection() as db:
        check_revision(db, rfp_id, policy["revision"])
    return {"text": "\n".join(lines[:40]), "count": len(lines[:40]), "unverified": unverified,
            "layer": layer, "truncated": len(text) > _ANNEX_LIMIT, "warning": ANNEX_WARNING}


def layer_gaps(inputs: list[dict[str, Any]]) -> list[str]:
    gaps = []
    if not any(i["layer"] == 3 for i in inputs):
        gaps.append(f"Layer 3: no hard requirements list from restricted annexes. An authorised person should add one. {_NONE_HINT}")
    if not any(i["layer"] == 4 for i in inputs):
        gaps.append(f"Layer 4: no brief or reviewed requirements. A cleared person should add an entry. {_NONE_HINT}")
    return gaps
