"""Backtest: replay historic RFPs through the agents with today's rules and compare with what happened."""
from __future__ import annotations

import io
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from . import usage
from .ocds import NOTICE_TEXT_CHARS, capability_tags
from .screening import ScreeningService, assess, rules_digest

OUTCOMES = ("won", "lost", "no-bid")
MIN_TEXT_CHARS = 200
MAX_UPLOAD_BYTES = 5_000_000
# Stages that have no agent yet; shown so the replay reads as the whole cycle.
MANUAL_STAGES = ("Compliance", "Licensing", "Proposal", "Approval")


def read_document(content: bytes) -> str:
    """Text of an uploaded PDF or plain-text RFP."""
    if content.startswith(b"%PDF"):
        from pypdf import PdfReader

        try:
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)
        except Exception as error:
            raise ValueError(f"The PDF could not be read: {error}") from error
    else:
        text = content.decode("utf-8", errors="replace")
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()
    if len(text) < MIN_TEXT_CHARS:
        raise ValueError("The document has no readable text (scanned PDFs are not supported).")
    return text


def compare(recommendation: str, outcome: str | None) -> dict[str, Any] | None:
    """Would the agent's call have matched the historic decision to bid or not?"""
    if outcome is None:
        return None
    agent_bids = recommendation != "not-recommended"
    history_bids = outcome != "no-bid"
    if agent_bids == history_bids:
        return {"match": True, "note": "Agent and history agree."}
    if agent_bids:
        return {"match": False, "note": "Agent would have pursued; the team chose not to bid."}
    note = "Agent would have declined a bid the team won." if outcome == "won" else "Agent would have declined a bid the team lost."
    return {"match": False, "note": note}


def _number(value: Any) -> float | int | None:
    try:
        number = float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
    return int(number) if number is not None and number.is_integer() else number


def _date(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value)[:10]).replace(tzinfo=UTC)
    except ValueError:
        return None


class BacktestService:
    def __init__(self, screening: ScreeningService, extract=None) -> None:
        self.screening = screening
        self.extract = extract  # model.extract_tender, or None to use the document's first line as title

    def _metadata(self, text: str) -> tuple[dict[str, Any], str | None]:
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "Untitled RFP")
        basic = {"title": first_line[:120], "summary": text[:500]}
        if self.extract is None:
            return basic, "No AI model is configured; the first line is used as the title and no other details were extracted."
        try:
            with usage.scope(agent="backtest", stage="intake", layer=2, purpose="extract RFP metadata"):
                found = self.extract(text)
            if not isinstance(found, dict):
                raise ValueError("the model returned no object")
        except Exception as error:
            return basic, f"Metadata extraction failed ({error}); the first line is used as the title."
        return {**basic, **{key: value for key, value in found.items() if value not in (None, "", [])}}, None

    def replay(self, name: str, text: str, as_of: str | None = None) -> dict[str, Any]:
        """Run one document through extraction, Intake, auto-qualify and Qualification."""
        started = datetime.now(UTC)
        rules = self.screening.rules()
        settings = self.screening.settings()
        meta, extraction_note = self._metadata(text)
        assumptions = [extraction_note] if extraction_note else []

        deadline = _date(meta.get("deadline"))
        given = _date(as_of) if as_of else None
        if as_of and given is None:
            raise ValueError("The as-of date must look like YYYY-MM-DD.")
        as_of_date = given or (deadline - timedelta(days=30) if deadline else started)
        if not given:
            assumptions.append("No as-of date given; " + (
                "assumed 30 days before the response deadline." if deadline else "assumed today."))
        if deadline is None:
            deadline = as_of_date + timedelta(days=30)
            assumptions.append("No response deadline found; assumed 30 days after the as-of date.")

        regions = meta.get("regions") if isinstance(meta.get("regions"), list) else []
        authority = str(meta.get("issuingAuthority") or "")
        tender = {
            "title": str(meta["title"]), "region_codes": [str(r) for r in regions] or ["Unknown"],
            "response_due_at": deadline.isoformat(), "estimated_value": _number(meta.get("estimatedValue")),
            "currency_code": meta.get("currency"),
        }
        candidate = {
            "summary": str(meta.get("summary") or "")[:2000], "issuingAuthority": authority, "cpvCodes": [],
            "capabilityTags": capability_tags({"title": tender["title"], "description": text[:20000]}, authority),
            "noticeText": text[:NOTICE_TEXT_CHARS],
        }

        ai_failures = 0

        def judge(rule: str, facts: dict[str, Any]) -> dict[str, Any]:
            nonlocal ai_failures
            try:
                with usage.scope(layer=2, purpose="backtest screening rules"):
                    return self.screening.judge(rule, facts)
            except Exception:
                ai_failures += 1
                return {"verdict": "unknown", "fraction": 0.0, "reason": "The AI model call failed."}

        run_judge = judge if self.screening.judge else None
        cutoffs = (settings["pursueAt"], settings["reviewAt"])
        intake = assess(rules, {**tender, "current_stage": "intake"}, candidate, as_of_date, run_judge, *cutoffs)
        qualification = assess(rules, {**tender, "current_stage": "qualification"}, candidate, as_of_date, run_judge, *cutoffs)
        qualification["basis"] = "full document"

        if not settings["autoQualify"]:
            gate = {"action": "held", "reason": "Auto-qualify is switched off; a person would move it."}
        elif intake["eligible"] and intake["score"] >= settings["minScore"]:
            gate = {"action": "auto-qualified",
                    "reason": f"Score {intake['score']} meets the threshold of {settings['minScore']} with no hard rule failed."}
        elif not intake["eligible"]:
            gate = {"action": "stopped", "reason": "A hard rule failed at Intake: " + "; ".join(intake["eligibilityFailures"])}
        else:
            gate = {"action": "held", "reason": f"Score {intake['score']} is below the auto-qualify threshold of {settings['minScore']}; a person would decide."}

        return {
            "name": name, "ranAt": started.isoformat(), "asOf": as_of_date.date().isoformat(),
            "rulesDigest": rules_digest(rules, settings=settings), "settings": settings, "aiFailures": ai_failures,
            "assumptions": assumptions, "extracted": {**meta, "deadline": deadline.date().isoformat(),
                                                        "regions": tender["region_codes"]},
            "capabilityTags": candidate["capabilityTags"],
            "intake": intake, "gate": gate, "qualification": qualification,
            "manualStages": list(MANUAL_STAGES),
            "recommendation": qualification["recommendation"], "score": qualification["score"],
        }

    def _view(self, row, detail: bool = False) -> dict[str, Any]:
        result = json.loads(row["result_json"])
        view = {
            "id": row["id"], "name": row["name"], "outcome": row["outcome"], "createdAt": row["created_at"],
            "title": result["extracted"]["title"], "asOf": result["asOf"], "ranAt": result["ranAt"],
            "intakeScore": result["intake"]["score"], "intakeRecommendation": result["intake"]["recommendation"],
            "gate": result["gate"]["action"], "score": result["score"],
            "recommendation": result["recommendation"], "aiFailures": result["aiFailures"],
            "comparison": compare(result["recommendation"], row["outcome"]),
        }
        return {**view, "result": result} if detail else view

    def _save(self, case_id: str, name: str, outcome: str | None, text: str, as_of: str | None,
              created_at: str | None = None) -> dict[str, Any]:
        started = datetime.now(UTC)
        try:
            result = self.replay(name, text, as_of)
        except Exception as error:
            self.screening._audit(started, "", "failed", [{"id": case_id, "title": name}], {}, str(error),
                                  agent_id="backtest", source="backtest")
            raise
        now = datetime.now(UTC).isoformat()
        with self.screening.store.connection() as db:
            db.execute(
                """INSERT INTO backtest_case (id, name, outcome, document_text, result_json, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET result_json = excluded.result_json, updated_at = excluded.updated_at""",
                (case_id, name, outcome, text, json.dumps(result), created_at or now, now),
            )
            row = db.execute("SELECT * FROM backtest_case WHERE id = ?", (case_id,)).fetchone()
        view = self._view(row)
        verdict = view["comparison"]["note"] if view["comparison"] else "No historic outcome recorded."
        self.screening._audit(
            started, result["rulesDigest"], "complete",
            [{"id": case_id, "title": name, "status": result["recommendation"],
              "disposition": f"Intake {result['intake']['score']} ({result['gate']['action']}) → "
                             f"Qualification {result['score']}. {verdict}"}],
            {"intakeScore": result["intake"]["score"], "qualificationScore": result["score"],
             "aiFailures": result["aiFailures"]},
            agent_id="backtest", source="backtest",
        )
        return self._view(row, detail=True)

    def create(self, name: str, text: str, outcome: str | None, as_of: str | None) -> dict[str, Any]:
        return self._save(f"bt-{uuid4().hex[:12]}", name, outcome, text, as_of)

    def rerun(self, case_id: str, as_of: str | None = None) -> dict[str, Any]:
        with self.screening.store.connection() as db:
            row = db.execute("SELECT * FROM backtest_case WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise KeyError(case_id)
        previous = json.loads(row["result_json"])
        return self._save(case_id, row["name"], row["outcome"], row["document_text"],
                          as_of or previous["asOf"], row["created_at"])

    def list(self) -> list[dict[str, Any]]:
        with self.screening.store.connection() as db:
            return [self._view(row) for row in db.execute("SELECT * FROM backtest_case ORDER BY created_at DESC")]

    def get(self, case_id: str) -> dict[str, Any]:
        with self.screening.store.connection() as db:
            row = db.execute("SELECT * FROM backtest_case WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise KeyError(case_id)
        return self._view(row, detail=True)

    def set_outcome(self, case_id: str, outcome: str | None) -> dict[str, Any]:
        with self.screening.store.connection() as db:
            db.execute("UPDATE backtest_case SET outcome = ?, updated_at = ? WHERE id = ?",
                       (outcome, datetime.now(UTC).isoformat(), case_id))
        return self.get(case_id)

    def delete(self, case_id: str) -> None:
        with self.screening.store.connection() as db:
            db.execute("DELETE FROM backtest_case WHERE id = ?", (case_id,))
