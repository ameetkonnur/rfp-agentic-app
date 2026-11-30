"""Token usage and estimated cost of every AI call, stored in the database and attributed to an RFP.

Callers wrap the work in `scope(...)`; the model adapter calls `record(...)` after each response.
Prices are per million tokens and come from AI_PRICE_IN_PER_M / AI_PRICE_OUT_PER_M (defaults are the
public list price of gpt-4.1-mini: replace them with your contract price). Costs are estimates in USD.
"""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

log = logging.getLogger("ai_usage")
_scope: ContextVar[dict[str, Any]] = ContextVar("ai_scope", default={})

def _store():
    from .portal import portal_store  # imported late: portal imports this module's siblings
    return portal_store()


@contextmanager
def scope(**fields: Any):
    """Attribute AI calls made inside the block: rfp_id, candidate_ref, agent, stage, purpose."""
    token = _scope.set({**_scope.get(), **fields})
    try:
        yield
    finally:
        _scope.reset(token)


def current() -> dict[str, Any]:
    return _scope.get()


def price() -> tuple[float, float]:
    return float(os.environ.get("AI_PRICE_IN_PER_M", "0.40")), float(os.environ.get("AI_PRICE_OUT_PER_M", "1.60"))


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    per_in, per_out = price()
    return round((prompt_tokens * per_in + completion_tokens * per_out) / 1_000_000, 6)


def record(model: str, usage: dict[str, Any] | None) -> None:
    """Store one call. A storage problem is logged and never breaks the AI call itself."""
    if not usage:
        return
    prompt, completion = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    ctx = _scope.get()
    try:
        with _store().connection() as db:
            db.execute(
                """INSERT INTO ai_usage (id, rfp_id, candidate_ref, agent, stage, purpose, model,
                       prompt_tokens, completion_tokens, cost_usd, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (f"ai-{uuid4()}", ctx.get("rfp_id"), ctx.get("candidate_ref"), ctx.get("agent", "unknown"), ctx.get("stage"),
                 ctx.get("purpose"), model, prompt, completion, cost_usd(prompt, completion), datetime.now(UTC).isoformat()))
    except Exception:
        log.warning("Could not record AI usage", exc_info=True)


def _totals(rows) -> dict[str, Any]:
    return {"calls": len(rows), "promptTokens": sum(r["prompt_tokens"] for r in rows),
            "completionTokens": sum(r["completion_tokens"] for r in rows),
            "costUsd": round(sum(r["cost_usd"] for r in rows), 4)}


def _group(rows, key: str) -> list[dict[str, Any]]:
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(r[key] or "other", []).append(r)
    return [{key: name, **_totals(items)} for name, items in sorted(groups.items())]


def summary(store, rfp_id: str | None = None) -> dict[str, Any]:
    """Totals with a breakdown by stage and by agent, for the whole portfolio or one RFP.
    An RFP also carries the intake classification of the notice it was confirmed from."""
    with store.connection() as db:
        if rfp_id:
            rows = db.execute(
                """SELECT u.* FROM ai_usage u WHERE u.rfp_id = ? OR u.candidate_ref IN (
                       SELECT external_reference FROM rfp WHERE id = ? AND external_reference IS NOT NULL)
                   ORDER BY u.created_at""", (rfp_id, rfp_id)).fetchall()
        else:
            rows = db.execute("SELECT * FROM ai_usage ORDER BY created_at").fetchall()
    rows = [dict(r) for r in rows]
    per_in, per_out = price()
    return {**_totals(rows), "byStage": _group(rows, "stage"), "byAgent": _group(rows, "agent"),
            "pricePerMillion": {"input": per_in, "output": per_out, "currency": "USD"},
            "recent": [{k: r[k] for k in ("created_at", "agent", "stage", "purpose", "model", "prompt_tokens",
                                          "completion_tokens", "cost_usd")} for r in rows[-15:][::-1]]}


def cost_by_rfp(store) -> dict[str, float]:
    """USD per RFP id, including intake calls linked through the notice reference."""
    with store.connection() as db:
        rows = db.execute(
            """SELECT COALESCE(u.rfp_id, r.id) AS rfp, SUM(u.cost_usd) AS cost
               FROM ai_usage u LEFT JOIN rfp r ON u.rfp_id IS NULL AND r.external_reference = u.candidate_ref
               GROUP BY COALESCE(u.rfp_id, r.id)""").fetchall()
    return {r["rfp"]: round(r["cost"], 4) for r in rows if r["rfp"]}
