from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from . import discovery_settings


def triage_candidate(
    relevance: dict[str, Any], candidate: dict[str, Any], *, authoritative: bool,
) -> dict[str, str]:
    raw_deadline = candidate.get("responseDueAt")
    try:
        deadline = datetime.fromisoformat(str(raw_deadline).replace("Z", "+00:00"))
        if deadline.tzinfo is None or deadline <= datetime.now(UTC):
            raise ValueError
    except (TypeError, ValueError):
        return {"route": "excluded", "reason": "The response deadline is missing, invalid or has passed. Kept searchable."}

    if candidate.get("status") == "pending-ai":
        return {"route": "pending-ai", "reason": "Saved and waiting for AI review. No keyword match is required."}

    classification = relevance.get("classification")
    score = relevance.get("score")
    tuning = discovery_settings.current()
    minimum_score = tuning.frameworkIntakeScore if candidate.get("frameworkOpportunity") else tuning.intakeScore
    if classification == "irrelevant":
        return {
            "route": "excluded",
            "reason": "The notice does not match the approved areas. It remains searchable, outside the work queue.",
        }
    if classification == "uncertain":
        return {
            "route": "needs-review",
            "reason": "AI could not decide from the notice. Check the scope or missing details before adding it to Intake.",
        }
    if (authoritative and candidate.get("trustTier") == "authoritative" and not candidate.get("sample")
            and classification == "likely_relevant" and isinstance(score, (int, float))
            and score >= minimum_score):
        match_type = "framework " if candidate.get("frameworkOpportunity") else ""
        return {
            "route": "intake",
            "reason": f"Strong {match_type}match from an official source ({score:.0%}). Intake means review, not a bid decision.",
        }
    if (classification == "likely_relevant"
            or isinstance(score, (int, float)) and score >= minimum_score):
        return {
            "route": "needs-review",
            "reason": "The match or source needs a person to check it before it enters Intake.",
        }
    return {
        "route": "excluded",
        "reason": "There is not enough evidence of a strong match yet. Kept searchable, outside the work queue.",
    }
