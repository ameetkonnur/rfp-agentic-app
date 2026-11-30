"""Operations view: one row per agent with its schedule, last run, failures and AI spend."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from . import registry
from .remote import agent_url, host_kind


def _seconds(start: str | None, end: str | None) -> float | None:
    try:
        return round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds(), 1)
    except (TypeError, ValueError):
        return None


def operations(store, schedules: dict[str, dict[str, Any]], model: str = "") -> dict[str, Any]:
    """schedules maps agent id -> {enabled, intervalSeconds, group}; agents that never ran still appear."""
    with store.connection() as db:
        runs = [dict(r) for r in db.execute(
            """SELECT agent_id, agent_version, status, started_at, completed_at, output_json
               FROM agent_run ORDER BY started_at""").fetchall()]
        spend = {r["agent"]: dict(r) for r in db.execute(
            """SELECT agent, COUNT(*) AS calls, SUM(prompt_tokens) AS prompt, SUM(completion_tokens) AS completion,
                      SUM(cost_usd) AS cost FROM ai_usage GROUP BY agent""").fetchall()}
        used_model = {r["agent"]: r["model"] for r in db.execute(
            "SELECT agent, model FROM ai_usage ORDER BY created_at, id").fetchall()}  # last row per agent wins
    by_agent: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        by_agent.setdefault(run["agent_id"], []).append(run)

    agents = []
    for agent_id in sorted(set(by_agent) | set(schedules)):
        history = by_agent.get(agent_id, [])
        last = history[-1] if history else None
        schedule = schedules.get(agent_id, {})
        record = registry.load().get(agent_id, {})
        failed = [r for r in history if r["status"] == "failed"]
        error = None
        if last and last["status"] == "failed":
            try:
                error = json.loads(last["output_json"]).get("error")
            except (TypeError, ValueError):
                error = "failed"
        used = spend.get(agent_id, {})
        agents.append({
            "agent": agent_id,
            "group": schedule.get("group", "on demand"),
            "host": host_kind(agent_url(agent_id)),
            "agentId": record.get("agentId"),
            "riskTier": record.get("riskTier"),
            "identityType": (record.get("identity") or {}).get("type"),
            "scheduled": bool(schedule.get("enabled")),
            "intervalSeconds": schedule.get("intervalSeconds") or None,
            "version": last["agent_version"] if last else None,
            "state": "never run" if not last else ("failed" if last["status"] == "failed" else "healthy"),
            "lastRunAt": last["started_at"] if last else None,
            "lastDurationSeconds": _seconds(last["started_at"], last["completed_at"]) if last else None,
            "lastError": error,
            "runs": len(history),
            "failedRuns": len(failed),
            "aiCalls": used.get("calls") or 0,
            "model": used_model.get(agent_id),
            "tokens": (used.get("prompt") or 0) + (used.get("completion") or 0),
            "costUsd": round(used.get("cost") or 0, 4),
        })
    return {"asOf": datetime.now(UTC).isoformat(), "model": model, "agents": agents}
