from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from azure.identity import DefaultAzureCredential
from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContentSettings

from .portal import PortalStore, TenderInput
from .intake_triage import triage_candidate


class Repository(Protocol):
    def save_snapshot(self, snapshot_id: str, content: bytes, content_type: str) -> str: ...

    def save_run(self, run: dict[str, Any]) -> None: ...

    def upsert_opportunity(self, opportunity: dict[str, Any]) -> bool: ...

    def list_opportunities(self) -> list[dict[str, Any]]: ...


class LocalRepository:
    def __init__(self, state_path: Path) -> None:
        self.state_path = state_path
        self.snapshot_dir = state_path.parent / "snapshots"
        self._lock = threading.Lock()
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def _read(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {"opportunities": [], "runs": []}
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def _write(self, state: dict[str, Any]) -> None:
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temporary.replace(self.state_path)

    def save_snapshot(self, snapshot_id: str, content: bytes, content_type: str) -> str:
        path = self.snapshot_dir / f"{snapshot_id}.bin"
        path.write_bytes(content)
        return str(path)

    def save_run(self, run: dict[str, Any]) -> None:
        with self._lock:
            state = self._read()
            state["runs"].append(run)
            state["runs"] = state["runs"][-100:]
            self._write(state)

    def upsert_opportunity(self, opportunity: dict[str, Any]) -> bool:
        with self._lock:
            state = self._read()
            existing = {
                item["externalReference"]: item
                for item in state["opportunities"]
                if item.get("externalReference")
            }
            created = opportunity["externalReference"] not in existing
            opportunity["disposition"] = (
                "create_rfp_candidate" if created else "update_rfp_candidate"
            )
            existing[opportunity["externalReference"]] = opportunity
            state["opportunities"] = sorted(
                existing.values(),
                key=lambda item: item.get("ingestedAt", ""),
                reverse=True,
            )
            self._write(state)
            return created

    def list_opportunities(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()["opportunities"]


class PortalRepository:
    def __init__(self, store: PortalStore, snapshot_repository: Repository) -> None:
        self.store = store
        self.snapshot_repository = snapshot_repository
        store.initialize(seed_demo=False)
        legacy_candidates = snapshot_repository.list_opportunities()
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for candidate in legacy_candidates:
                if not db.execute(
                    "SELECT 1 FROM rfp_candidate WHERE external_reference = ?",
                    (candidate["externalReference"],),
                ).fetchone():
                    self._insert_candidate(db, candidate)
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT id, candidate_json FROM rfp_candidate").fetchall()
            for row in rows:
                candidate = json.loads(row["candidate_json"])
                if ("triage" not in candidate
                        or candidate.get("relevance", {}).get("classification") == "uncertain"
                        and candidate["triage"].get("route") == "excluded"):
                    candidate["triage"] = triage_candidate(
                        candidate.get("relevance", {}), candidate,
                        authoritative=candidate.get("trustTier") == "authoritative",
                    )
                    db.execute(
                        "UPDATE rfp_candidate SET candidate_json = ?, version = version + 1 WHERE id = ?",
                        (json.dumps(candidate), row["id"]),
                    )
                self._create_recommended_intake(db, candidate)

    @staticmethod
    def _insert_candidate(db, candidate: dict[str, Any]) -> None:
        now = datetime.now(UTC).isoformat()
        db.execute(
            """INSERT INTO rfp_candidate (
                id, external_reference, agent_run_id, agent_version, source_version_ids,
                candidate_json, created_at, created_by, updated_at, version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ingestion', ?, 1)""",
            (
                candidate["id"], candidate["externalReference"],
                candidate.get("agentRunId"), candidate.get("agentVersion"),
                json.dumps([candidate["sourceVersionId"]] if candidate.get("sourceVersionId") else []),
                json.dumps(candidate), candidate.get("ingestedAt", now),
                candidate.get("ingestedAt", now),
            ),
        )

    def save_snapshot(self, snapshot_id: str, content: bytes, content_type: str) -> str:
        return self.snapshot_repository.save_snapshot(snapshot_id, content, content_type)

    def save_run(self, run: dict[str, Any]) -> None:
        with self.store.connection() as db:
            db.execute(
                """INSERT INTO agent_run (
                    id, agent_id, agent_version, agent_spec_digest, status, source_url,
                    started_at, completed_at, output_json, created_at, created_by,
                    updated_at, version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ingestion', ?, 1)""",
                (
                    run["runId"], run["agentId"], run["agentVersion"],
                    run["agentSpecDigest"], run["status"], run["sourceUrl"],
                    run["startedAt"], run["completedAt"], json.dumps(run),
                    run["startedAt"], run["completedAt"],
                ),
            )

    def upsert_opportunity(self, opportunity: dict[str, Any]) -> bool:
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id FROM rfp_candidate WHERE external_reference = ?",
                (opportunity["externalReference"],),
            ).fetchone()
            created = existing is None
            opportunity["disposition"] = (
                "create_rfp_candidate" if created else "update_rfp_candidate"
            )
            if created:
                self._insert_candidate(db, opportunity)
            else:
                opportunity["id"] = existing["id"]
                db.execute(
                    """UPDATE rfp_candidate SET agent_run_id = ?, agent_version = ?,
                        source_version_ids = ?, candidate_json = ?, updated_at = ?,
                        version = version + 1 WHERE id = ?""",
                    (
                        opportunity.get("agentRunId"), opportunity.get("agentVersion"),
                        json.dumps([opportunity["sourceVersionId"]]),
                        json.dumps(opportunity), opportunity["ingestedAt"], existing["id"],
                    ),
                )
            self._create_recommended_intake(db, opportunity)
        return created

    def _create_recommended_intake(self, db, candidate: dict[str, Any]) -> None:
        """Apply a high-confidence, official-source recommendation as an Intake record."""
        if (candidate.get("triage", {}).get("route") != "intake"
                or candidate.get("trustTier") != "authoritative" or candidate.get("sample")):
            return
        if db.execute("SELECT 1 FROM rfp WHERE origin_candidate_id = ?", (candidate["id"],)).fetchone():
            return
        tender = TenderInput(
            title=candidate["title"],
            external_reference=candidate["externalReference"],
            procurement_framework=candidate.get("procurementType") or "Not stated",
            region_codes=candidate["regions"],
            response_due_at=candidate["responseDueAt"],
            estimated_value=candidate.get("estimatedValue"),
            currency_code=candidate.get("currency") or "SEK",
            attachment_url=candidate.get("sourceUrl"),
        )
        score = candidate["relevance"]["score"]
        framework_note = " The notice is a framework; parts may not be listed yet." if candidate.get("frameworkOpportunity") else ""
        rationale = (
            f"Discovery triage: strong official-source match ({score:.0%})."
            f"{framework_note} Added to Intake for human review; no bid decision was made."
        )
        now = datetime.now(UTC).isoformat()
        identifier = str(uuid4())
        self.store._create(
            db, tender, identifier, "intake", now,
            "discovery_auto_intake", rationale, candidate["id"], actor="Discovery triage",
        )
        if tender.attachment_url:
            self.store._source(db, identifier, tender.attachment_url, now, candidate, actor="Discovery triage")

    def list_opportunities(self) -> list[dict[str, Any]]:
        with self.store.connection() as db:
            rows = db.execute(
                """SELECT c.candidate_json, r.id AS confirmed_tender_id
                    FROM rfp_candidate c LEFT JOIN rfp r ON r.origin_candidate_id = c.id
                    ORDER BY c.updated_at DESC, c.id"""
            ).fetchall()
        return [
            {**json.loads(row["candidate_json"]), "confirmedTenderId": row["confirmed_tender_id"]}
            for row in rows
        ]


class BlobRepository:
    def __init__(self, account_url: str, container_name: str) -> None:
        service = BlobServiceClient(account_url, credential=DefaultAzureCredential())
        self.container = service.get_container_client(container_name)
        try:
            self.container.create_container()
        except ResourceExistsError:
            pass

    def _load_json(self, name: str, default: Any) -> Any:
        blob = self.container.get_blob_client(name)
        if not blob.exists():
            return default
        return json.loads(blob.download_blob().readall())

    def _save_json(self, name: str, value: Any) -> None:
        self.container.upload_blob(
            name,
            json.dumps(value, indent=2),
            overwrite=True,
            content_settings=ContentSettings(content_type="application/json"),
        )

    def save_snapshot(self, snapshot_id: str, content: bytes, content_type: str) -> str:
        name = f"snapshots/{snapshot_id}.bin"
        try:
            self.container.upload_blob(
                name,
                content,
                overwrite=False,
                content_settings=ContentSettings(content_type=content_type or "application/octet-stream"),
            )
        except ResourceExistsError:
            pass
        return name

    def save_run(self, run: dict[str, Any]) -> None:
        name = f"runs/{run['runId']}.json"
        self._save_json(name, run)

    def upsert_opportunity(self, opportunity: dict[str, Any]) -> bool:
        name = f"opportunities/{opportunity['externalReference']}.json"
        created = not self.container.get_blob_client(name).exists()
        opportunity["disposition"] = "create_rfp_candidate" if created else "update_rfp_candidate"
        self._save_json(name, opportunity)
        self._save_json(
            "state/last-update.json",
            {"updatedAt": datetime.now(UTC).isoformat()},
        )
        return created

    def list_opportunities(self) -> list[dict[str, Any]]:
        opportunities = []
        for blob in self.container.list_blobs(name_starts_with="opportunities/"):
            opportunities.append(self._load_json(blob.name, {}))
        return sorted(
            opportunities,
            key=lambda item: item.get("ingestedAt", ""),
            reverse=True,
        )
