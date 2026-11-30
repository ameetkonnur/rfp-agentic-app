from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from .config import Settings
from .database import connect


STAGES = (
    ("intake", "Intake"),
    ("qualification", "Fit & eligibility"),
    ("compliance", "Compliance review"),
    ("licensing", "Licence plan"),
    ("proposal", "Proposal"),
    ("approval", "Approval"),
    ("submitted", "Submitted"),
)


class TenderInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    external_reference: str | None = Field(default=None, max_length=100)
    procurement_framework: str = Field(min_length=1, max_length=100)
    region_codes: list[str] = Field(min_length=1, max_length=20)
    response_due_at: datetime
    estimated_value: int | None = Field(default=None, ge=0)
    currency_code: str = Field(default="SEK", pattern=r"^[A-Z]{3}$")
    attachment_url: HttpUrl | None = None

    @field_validator("region_codes")
    @classmethod
    def valid_regions(cls, regions: list[str]) -> list[str]:
        if any(not region.strip() or len(region) > 100 for region in regions):
            raise ValueError("Regions must contain non-empty codes of at most 100 characters")
        return [region.strip() for region in regions]

    @field_validator("response_due_at")
    @classmethod
    def utc_deadline(cls, deadline: datetime) -> datetime:
        if deadline.tzinfo is None:
            raise ValueError("Deadline must include a time zone")
        return deadline.astimezone(UTC)


class IntakeAction(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    action: Literal["qualify", "withdraw"]
    version: int = Field(ge=1)
    rationale: str = Field(min_length=1, max_length=2000)


class CandidateConfirmation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    procurement_framework: str = Field(min_length=1, max_length=100)
    rationale: str = Field(min_length=1, max_length=2000)


class PortalStore:
    def __init__(self, path: Path, database_url: str = ''):
        self.path = path  # SQLite file, used when database_url (PostgreSQL) is empty
        self.database_url = database_url

    @contextmanager
    def connection(self):
        with connect(self.path, self.database_url) as db:
            yield db

    def initialize(self, seed_demo: bool = True) -> None:
        with self.connection() as db:
            db.executescript(Path(__file__).with_name("portal_schema.sql").read_text())
            if seed_demo:
                # One transaction prevents concurrent startup from duplicating demo records.
                db.execute("BEGIN IMMEDIATE")
                for index, (stage, label) in enumerate(STAGES):
                    identifier = str(uuid5(NAMESPACE_URL, f"bid-portal-demo/{stage}"))
                    if db.execute("SELECT 1 FROM rfp WHERE id = ?", (identifier,)).fetchone():
                        continue
                    entered = (datetime.now(UTC) - timedelta(days=index + 2)).isoformat()
                    tender = TenderInput(
                        title=f"Demo {label}: Secure communications framework",
                        external_reference=f"DEMO-{index + 1:03}",
                        procurement_framework="NATO" if index % 2 else "EU EDIP",
                        region_codes=["NATO" if index % 2 else "EU"],
                        response_due_at=datetime.now(UTC) + timedelta(days=90 + index * 30),
                        estimated_value=(index + 1) * 150_000_000,
                    )
                    self._create(db, tender, identifier, stage, entered, "demo_seed", "Demo seed")
                    self._source(db, identifier, "/sample-rfp", entered)
                    self._source(db, identifier, "/sample-rfp.json", entered)

    def _create(
        self, db, tender: TenderInput, identifier: str, stage: str, now: str,
        reason: str, rationale: str, candidate_id: str | None = None, actor: str | None = None,
    ) -> None:
        actor = actor or ("Demo portal user" if reason != "demo_seed" else "Demo seed")
        db.execute(
            """INSERT INTO rfp (
                id, external_reference, origin_candidate_id, title, status, current_stage,
                source_type, procurement_framework, region_codes, response_due_at,
                estimated_value, currency_code, security_classification,
                created_at, created_by, updated_at, version
            ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, 'unclassified', ?, ?, ?, 1)""",
            (
                identifier, tender.external_reference, candidate_id, tender.title, stage,
                "autonomous" if candidate_id else "manual", tender.procurement_framework,
                json.dumps(tender.region_codes), tender.response_due_at.isoformat(),
                str(tender.estimated_value) if tender.estimated_value is not None else None,
                tender.currency_code, now, actor, now,
            ),
        )
        workflow_id = str(uuid4())
        db.execute(
            "INSERT INTO workflow_instance VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
            (workflow_id, identifier, stage, now, now, actor, now),
        )
        self._transition(db, workflow_id, None, stage, reason, rationale, now, actor)

    def _transition(self, db, workflow_id, previous, following, reason, rationale, now, actor):
        db.execute(
            """INSERT INTO workflow_transition VALUES (
                ?, ?, ?, ?, ?, ?, 'portal-intake-v1', ?, ?, ?, ?, 1
            )""",
            (str(uuid4()), workflow_id, previous, following, reason, rationale,
             str(uuid4()), now, actor, now),
        )

    def _source(
        self, db, tender_id, url, now, candidate: dict[str, Any] | None = None,
        actor: str = "Demo portal user",
    ):
        document_id = str(uuid4())
        db.execute(
            """INSERT INTO source_document VALUES (
                ?, ?, 'Tender source attachment', 'attachment', 'unclassified', ?, ?, ?, 1
            )""",
            (document_id, tender_id, now, actor, now),
        )
        candidate = candidate or {}
        db.execute(
            """INSERT INTO source_version VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
            (
                str(uuid4()), document_id, str(url), candidate.get("sourceVersionId"),
                candidate.get("agentRunId"), candidate.get("agentVersion"),
                json.dumps([candidate["sourceVersionId"]] if candidate else []),
                candidate.get("ingestedAt"), now, "Demo portal user", now,
            ),
        )

    def create(
        self, tender: TenderInput, candidate: dict[str, Any] | None = None,
        rationale: str = "Manual tender intake",
    ) -> dict[str, Any]:
        identifier = str(uuid4())
        now = datetime.now(UTC).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if candidate and db.execute(
                "SELECT 1 FROM rfp WHERE origin_candidate_id = ?", (candidate["id"],)
            ).fetchone():
                raise HTTPException(409, "Candidate has already been confirmed")
            self._create(
                db, tender, identifier, "intake", now,
                "candidate_confirmed" if candidate else "manual_intake", rationale,
                candidate["id"] if candidate else None,
            )
            if tender.attachment_url:
                self._source(db, identifier, tender.attachment_url, now, candidate)
        return self.detail(identifier)

    @staticmethod
    def _record(row) -> dict[str, Any]:
        result = dict(row)
        result["region_codes"] = json.loads(result["region_codes"])
        if result["estimated_value"] is not None:
            result["estimated_value"] = int(result["estimated_value"])
        return result

    def funnel(self) -> dict[str, Any]:
        now = datetime.now(UTC)
        stages = []
        with self.connection() as db:
            for code, label in STAGES:
                rows = db.execute(
                    """SELECT stage_entered_at, updated_at, estimated_value, currency_code
                        FROM portfolio_dashboard_v WHERE current_stage = ? AND status = 'active'""",
                    (code,),
                ).fetchall()
                # Aggregated here rather than in SQL so SQLite and PostgreSQL give identical results.
                days = [max(0.0, (now - datetime.fromisoformat(row["stage_entered_at"])).total_seconds() / 86400)
                        for row in rows]
                revenue: dict[str, int] = {}
                for row in rows:
                    if row["estimated_value"] is not None:
                        revenue[row["currency_code"]] = revenue.get(row["currency_code"], 0) + int(row["estimated_value"])
                stages.append({
                    "id": code, "label": label, "tender_count": len(rows),
                    "avg_days_in_stage": round(sum(days) / len(days), 1) if days else None,
                    "last_update": max((row["updated_at"] for row in rows), default=None),
                    "potential_revenue": revenue,
                })
        return {"stages": stages}
    def list_tenders(self, stage: str) -> dict[str, Any]:
        if stage not in dict(STAGES):
            raise HTTPException(404, "Unknown stage")
        # Best next-stage potential first: eligible, then highest score, then soonest deadline.
        with self.connection() as db:
            rows = db.execute(
                """SELECT d.*, s.score AS screening_score, s.recommendation AS screening_recommendation,
                        s.eligible AS screening_eligible, c.candidate_json AS origin_candidate_json
                    FROM portfolio_dashboard_v d
                    LEFT JOIN rfp_candidate c ON c.id = d.origin_candidate_id
                    LEFT JOIN screening_result s ON s.id = (
                        SELECT id FROM screening_result WHERE rfp_id = d.id AND stage = d.current_stage
                        ORDER BY created_at DESC LIMIT 1)
                    WHERE d.current_stage = ? AND d.status = 'active'
                    ORDER BY s.id IS NULL, COALESCE(s.eligible, 0) DESC, s.score DESC,
                        d.response_due_at, d.id""", (stage,),
            ).fetchall()
        items = []
        for row in rows:
            item = self._record(row)
            item.pop("origin_candidate_json", None)
            if row["origin_candidate_json"]:
                candidate = json.loads(row["origin_candidate_json"])
                item["discovery_score"] = candidate.get("relevance", {}).get("score")
                item["discovery_reasons"] = candidate.get("relevance", {}).get("reasons", [])
                item["framework_opportunity"] = candidate.get("frameworkOpportunity", False)
            items.append(item)
        for rank, item in enumerate(items, start=1):
            item["screening_rank"] = rank if item["screening_score"] is not None else None
        return {"stage": stage, "items": items}

    def active(self) -> list[dict[str, Any]]:
        """Every active tender's summary record, read in one query."""
        with self.connection() as db:
            rows = db.execute("SELECT * FROM portfolio_dashboard_v WHERE status = 'active' "
                              "ORDER BY response_due_at, id").fetchall()
        return [self._record(row) for row in rows]

    def detail(self, identifier: str) -> dict[str, Any]:
        with self.connection() as db:
            row = db.execute(
                "SELECT * FROM portfolio_dashboard_v WHERE id = ?", (identifier,),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Tender not found")
            result = self._record(row)
            result["attachments"] = [
                dict(item) for item in db.execute(
                    """SELECT v.id, d.title, v.source_url, v.content_hash, v.created_at
                        FROM source_document d JOIN source_version v ON v.source_document_id = d.id
                        WHERE d.rfp_id = ? ORDER BY v.created_at, v.id""", (identifier,),
                )
            ]
            result["transitions"] = [
                dict(item) for item in db.execute(
                    """SELECT * FROM workflow_transition WHERE workflow_id = ?
                        ORDER BY created_at, id""", (row["workflow_id"],),
                )
            ]
        return result

    def act(self, identifier: str, command: IntakeAction) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM portfolio_dashboard_v WHERE id = ?", (identifier,),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Tender not found")
            if row["version"] != command.version:
                raise HTTPException(409, "Tender changed; reload before taking action")
            stage = row["current_stage"]
            allowed = ("qualify", "withdraw") if stage == "intake" else ("withdraw",)
            if row["status"] != "active" or stage == "submitted" or command.action not in allowed:
                raise HTTPException(409, f"'{command.action}' is not available for this {stage} tender")
            self._move(db, row, command.action, command.rationale, now, "Demo portal user")
        return self.detail(identifier)

    def auto_qualify(self, identifier: str, rationale: str, actor: str) -> bool:
        """Move an active Intake tender to Qualification on behalf of an agent. False if it changed meanwhile."""
        now = datetime.now(UTC).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM portfolio_dashboard_v WHERE id = ?", (identifier,)).fetchone()
            if not row or row["current_stage"] != "intake" or row["status"] != "active":
                return False
            self._move(db, row, "qualify", rationale, now, actor, reason="auto_qualify")
        return True

    def advance(self, identifier: str, expected_stage: str, next_stage: str, actor: str, check=None) -> None:
        """Move an active tender one stage on after its gate decisions were approved."""
        now = datetime.now(UTC).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM portfolio_dashboard_v WHERE id = ?", (identifier,)).fetchone()
            if not row or row["status"] != "active" or row["current_stage"] != expected_stage:
                raise HTTPException(409, "Tender changed; reload before advancing")
            if check:
                check(db)
            self._move(db, row, "advance", f"All {expected_stage} decisions approved.", now, actor,
                       reason="gate_approved", next_stage=next_stage)

    def _move(self, db, row, action: str, rationale: str, now: str, actor: str, reason: str | None = None,
              next_stage: str | None = None) -> None:
        """Qualify and advance move to a later stage; withdraw keeps the stage and ends the tender (discard)."""
        stage = row["current_stage"]
        next_stage = next_stage or ("qualification" if action == "qualify" else stage)
        status = "withdrawn" if action == "withdraw" else "active"
        db.execute(
            """UPDATE rfp SET current_stage = ?, status = ?, updated_at = ?,
                version = version + 1 WHERE id = ?""", (next_stage, status, now, row["id"]),
        )
        db.execute(
            """UPDATE workflow_instance SET current_stage = ?, stage_entered_at = ?,
                updated_at = ?, version = version + 1 WHERE id = ?""",
            (next_stage, now if next_stage != stage else row["stage_entered_at"], now, row["workflow_id"]),
        )
        self._transition(db, row["workflow_id"], stage, next_stage, reason or action, rationale, now, actor)


def portal_store() -> PortalStore:
    config = Settings.from_env()
    return PortalStore(config.portal_db_path, config.database_url)


Store = Annotated[PortalStore, Depends(portal_store)]
router = APIRouter(prefix="/api")


@router.get("/funnel")
def funnel(store: Store):
    return store.funnel()


@router.get("/tenders")
def tenders(stage: str, store: Store):
    return store.list_tenders(stage)


@router.post("/tenders", status_code=201)
def create_tender(tender: TenderInput, store: Store):
    return store.create(tender)


@router.get("/tenders/{identifier}")
def tender_detail(identifier: str, store: Store):
    return store.detail(identifier)


@router.post("/tenders/{identifier}/actions")
def tender_action(identifier: str, command: IntakeAction, store: Store):
    return store.act(identifier, command)
