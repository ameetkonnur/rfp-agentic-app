from __future__ import annotations

import hashlib
import json
import threading
import uuid
from pathlib import Path
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from . import discovery_settings, usage
from .intake_triage import triage_candidate
from .model import LanguageModel
from .ocds import candidate_from_release
from .ted import TED_SEARCH_URL, candidate_from_notice, search_body

TED_LOCATORS = {
    "externalReference": "/publication-number",
    "title": "/notice-title",
    "issuingAuthority": "/buyer-name",
    "publishedAt": "/publication-date",
    "responseDueAt": "/deadline-receipt-tender-date-lot",
    "summary": "/description-lot",
    "estimatedValue": "/estimated-value-lot",
}
from .repository import Repository
from .safe_fetch import SafeHttpFetcher

FEED_LOCATORS = {
    "externalReference": "/id",
    "title": "/tender/title",
    "issuingAuthority": "/buyer/name",
    "publishedAt": "/date",
    "responseDueAt": "/tender/tenderPeriod/endDate",
    "summary": "/tender/description",
    "estimatedValue": "/tender/value/amount",
}


REQUIRED_FIELDS = (
    "externalReference",
    "title",
    "issuingAuthority",
    "publishedAt",
    "responseDueAt",
    "summary",
    "capabilityTags",
)

class IngestionRunner:
    def __init__(
        self,
        fetcher: SafeHttpFetcher,
        model: LanguageModel,
        repository: Repository,
        agent_version: str,
        agent_spec_digest: str,
    ) -> None:
        self.fetcher = fetcher
        self.model = model
        self.repository = repository
        self.agent_version = agent_version
        self.agent_spec_digest = agent_spec_digest
        self._feed_lock = threading.Lock()

    def run_feed(
        self, feed_url: str, *, source_id: str | None = None,
        max_pages: int | None = None, max_model_calls: int | None = None, max_age_days: int | None = None,
    ) -> dict[str, Any]:
        """Ingest an OCDS feed or the TED search API from an allow-listed official source."""
        tuning = discovery_settings.current()
        max_pages = tuning.maxPagesPerRun if max_pages is None else max_pages
        max_model_calls = tuning.maxAiReviewsPerRun if max_model_calls is None else max_model_calls
        max_age_days = tuning.maxNoticeAgeDays if max_age_days is None else max_age_days
        with self._feed_lock:
            return self._run_feed(feed_url, source_id, max_pages, max_model_calls, max_age_days)

    def _run_feed(
        self, feed_url: str, source_id: str | None, max_pages: int,
        max_model_calls: int, max_age_days: int,
    ) -> dict[str, Any]:
        source_host = (urlparse(feed_url).hostname or "").lower()
        if source_id is None:
            source_id = (
                "eu-ted" if feed_url == TED_SEARCH_URL else
                "uk-find-a-tender" if source_host == "www.find-tender.service.gov.uk" else
                "configured-ocds"
            )
        run_id = str(uuid.uuid4())
        started = datetime.now(UTC)
        run: dict[str, Any] = {
            "runId": run_id, "agentId": "ingestion", "agentVersion": self.agent_version,
            "agentSpecDigest": self.agent_spec_digest, "sourceId": source_id,
            "sourceUrl": feed_url, "status": "running", "startedAt": started.isoformat(),
        }
        metrics = {
            "discovered": 0, "created": 0, "updated": 0, "duplicates": 0,
            "reviewRequired": 0, "autoIntakeRecommended": 0, "excludedIrrelevant": 0,
            "aiReviewed": 0, "pendingAi": 0, "failed": 0,
        }
        items: list[dict[str, Any]] = []
        known: dict[str, dict[str, Any]] = {}
        try:
            known = {item["externalReference"]: item for item in self.repository.list_opportunities()}
            cutoff = started - timedelta(days=max_age_days)
            newly_queued: set[str] = set()
            url: str | None = feed_url
            ted = feed_url == TED_SEARCH_URL
            authoritative_source = ted or source_host == "www.find-tender.service.gov.uk"
            locators = TED_LOCATORS if ted else FEED_LOCATORS
            for page_number in range(1, max_pages + 1):
                if not url:
                    break
                if ted:
                    page = self.fetcher.fetch(url, json_body=search_body(page_number))
                    package = json.loads(page.content)
                    releases = package.get("notices", [])
                else:
                    page = self.fetcher.fetch(url)
                    package = json.loads(page.content)
                    releases = package.get("releases", [])
                for release in releases:
                    candidate = candidate_from_notice(release) if ted else candidate_from_release(release)
                    if candidate is None:
                        continue
                    metrics["discovered"] += 1
                    reference = candidate["externalReference"]
                    if reference in known:
                        metrics["duplicates"] += 1
                        stored = known.get(reference)
                        if stored is not None and "frameworkOpportunity" not in stored:
                            known[reference] = self._add_framework_flag(stored, candidate)
                        continue
                    content = json.dumps(release, sort_keys=True).encode()
                    snapshot_id = hashlib.sha256(content).hexdigest()
                    snapshot_ref = self.repository.save_snapshot(snapshot_id, content, "application/json")
                    evidence = [
                        {"field": field, "sourceVersionId": snapshot_id, "locator": locator,
                         "value": candidate.get(field)}
                        for field, locator in locators.items()
                    ]
                    opportunity = {
                        **candidate,
                        "id": f"rfp-{hashlib.sha256(reference.encode()).hexdigest()[:12]}",
                        "status": "pending-ai", "disposition": "create_rfp_candidate",
                        "trustTier": "authoritative" if authoritative_source else "unverified",
                        "sample": False, "sampleNotice": None,
                        "sourceVersionId": snapshot_id, "snapshotRef": snapshot_ref,
                        "relevance": {},
                        "evidence": evidence, "ingestedAt": started.isoformat(), "feedUrl": feed_url,
                        "agentRunId": run_id, "agentVersion": self.agent_version,
                        "agentSpecDigest": self.agent_spec_digest, "sourceId": source_id,
                    }
                    opportunity["triage"] = triage_candidate({}, opportunity, authoritative=authoritative_source)
                    created = self.repository.upsert_opportunity(opportunity)
                    metrics["created" if created else "updated"] += 1
                    known[reference] = opportunity
                    newly_queued.add(reference)
                if ted:
                    url = feed_url if len(releases) >= 25 else None
                    continue
                oldest = releases[-1].get("date") if releases else None
                if oldest and datetime.fromisoformat(oldest) < cutoff:
                    break
                next_url = (package.get("links") or {}).get("next")
                url = next_url if next_url != url else None

            # Age takes precedence over keyword priority, including after a failed call.
            pending = sorted(
                (item for item in known.values()
                 if item.get("status") == "pending-ai" and item.get("feedUrl") == feed_url),
                key=lambda item: (
                    item.get("lastAiAttemptAt") or item["ingestedAt"],
                    not bool(item.get("capabilityTags")), item["externalReference"],
                ),
            )
            model_calls = 0
            for opportunity in pending:
                reference = opportunity["externalReference"]
                authoritative = opportunity.get("trustTier") == "authoritative"
                route = triage_candidate({}, opportunity, authoritative=authoritative)
                if route["route"] == "excluded":
                    opportunity.update(status="review", triage=route)
                    metrics["excludedIrrelevant"] += 1
                elif model_calls >= max_model_calls:
                    continue
                else:
                    model_calls += 1
                    opportunity["lastAiAttemptAt"] = datetime.now(UTC).isoformat()
                    try:
                        with usage.scope(agent="ingestion", stage="intake", purpose="relevance", candidate_ref=reference):
                            relevance = self.model.classify(opportunity)
                    except Exception as error:
                        metrics["failed"] += 1
                        run["error"] = {"code": type(error).__name__, "message": f"AI review failed for {reference}."}
                        opportunity["triage"] = {
                            "route": "pending-ai",
                            "reason": "AI review failed. Saved for another attempt; no relevance decision was made.",
                        }
                    else:
                        opportunity["status"] = "review"
                        opportunity["relevance"] = {
                            "classification": relevance.classification, "score": relevance.score,
                            "reasons": relevance.reasons, "model": relevance.model,
                        }
                        opportunity["triage"] = triage_candidate(
                            opportunity["relevance"], opportunity, authoritative=authoritative,
                        )
                        metrics["aiReviewed"] += 1
                        route = opportunity["triage"]["route"]
                        metrics["reviewRequired"] += int(route == "needs-review")
                        metrics["autoIntakeRecommended"] += int(route == "intake")
                        metrics["excludedIrrelevant"] += int(route == "excluded")
                opportunity.pop("confirmedTenderId", None)
                opportunity.update(agentRunId=run_id, agentVersion=self.agent_version, agentSpecDigest=self.agent_spec_digest)
                self.repository.upsert_opportunity(opportunity)
                metrics["updated"] += int(reference not in newly_queued)
                if opportunity.get("relevance"):
                    items.append({
                        "sourceVersionId": opportunity["sourceVersionId"], "disposition": opportunity["disposition"],
                        "triage": opportunity["triage"], "recordId": opportunity["id"], "candidate": opportunity,
                        "confidence": opportunity["relevance"]["score"], "evidence": opportunity["evidence"],
                    })
            metrics["pendingAi"] = sum(item.get("status") == "pending-ai" for item in pending)
            run.update(
                {"status": "failed" if metrics["failed"] else "complete", "completedAt": datetime.now(UTC).isoformat(),
                 "items": items, "metrics": metrics}
            )
            self.repository.save_run(run)
            return run
        except Exception as error:
            metrics["failed"] += 1
            metrics["pendingAi"] = sum(
                item.get("status") == "pending-ai" and item.get("feedUrl") == feed_url for item in known.values()
            )
            run.update(
                {"status": "failed", "completedAt": datetime.now(UTC).isoformat(),
                 "error": {"code": type(error).__name__, "message": str(error)},
                 "items": items, "metrics": metrics}
            )
            self.repository.save_run(run)
            raise

    def _add_framework_flag(self, stored: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
        """Notices saved before framework detection get the flag and a fresh route, without a new model call."""
        updated = {key: value for key, value in stored.items() if key != "confirmedTenderId"}
        updated["frameworkOpportunity"] = candidate["frameworkOpportunity"]
        updated["capabilityTags"] = candidate["capabilityTags"]
        updated["triage"] = triage_candidate(
            updated.get("relevance", {}), updated, authoritative=updated.get("trustTier") == "authoritative",
        )
        self.repository.upsert_opportunity(updated)
        return updated

    def run_simulated_nato(self) -> dict[str, Any]:
        """Ingest invented NATO notices. NATO portals have no public feed, so this stands in for one and is labelled SIMULATED."""
        notices = json.loads((Path(__file__).parent / "simulated_nato.json").read_text(encoding="utf-8"))
        run_id, started = str(uuid.uuid4()), datetime.now(UTC)
        source_url = "https://www.nato.int/en/work-with-us/business-and-project-opportunities/procurement-opportunities"
        metrics = {"discovered": len(notices), "created": 0, "updated": 0, "reviewRequired": 0,
                   "autoIntakeRecommended": 0, "excludedIrrelevant": 0, "failed": 0}
        items: list[dict[str, Any]] = []
        for source in notices:
            candidate = {field: source.get(field) for field in (
                "externalReference", "title", "issuingAuthority", "publishedAt", "responseDueAt", "estimatedValue",
                "currency", "regions", "summary", "capabilityTags", "procurementType")}
            with usage.scope(agent="ingestion", stage="intake", purpose="relevance", candidate_ref=candidate["externalReference"]):
                relevance = self.model.classify(candidate)
            content = json.dumps(source, sort_keys=True).encode()
            snapshot_id = hashlib.sha256(content).hexdigest()
            snapshot_ref = self.repository.save_snapshot(snapshot_id, content, "application/json")
            evidence = [{"field": f, "sourceVersionId": snapshot_id, "locator": f"/{f}", "value": candidate.get(f)}
                        for f in REQUIRED_FIELDS]
            opportunity = {
                **candidate, "id": f"rfp-{hashlib.sha256(candidate['externalReference'].encode()).hexdigest()[:12]}",
                "status": "review", "disposition": "create_rfp_candidate", "trustTier": "simulated",
                "sample": True, "sampleNotice": source["sampleNotice"], "sourceUrl": source_url,
                "provenanceUrl": source["provenanceUrl"], "sourceVersionId": snapshot_id, "snapshotRef": snapshot_ref,
                "relevance": {"classification": relevance.classification, "score": relevance.score,
                              "reasons": relevance.reasons, "model": relevance.model},
                "triage": triage_candidate(
                    {"classification": relevance.classification, "score": relevance.score},
                    {**candidate, "trustTier": "simulated", "sample": True}, authoritative=False,
                ),
                "evidence": evidence, "ingestedAt": datetime.now(UTC).isoformat(), "agentRunId": run_id,
                "agentVersion": self.agent_version, "agentSpecDigest": self.agent_spec_digest,
                "sourceId": "nato-simulated",
            }
            created = self.repository.upsert_opportunity(opportunity)
            metrics["created" if created else "updated"] += 1
            route = opportunity["triage"]["route"]
            metrics["reviewRequired"] += int(route == "needs-review")
            metrics["autoIntakeRecommended"] += int(route == "intake")
            metrics["excludedIrrelevant"] += int(route == "excluded")
            items.append({"sourceVersionId": snapshot_id, "disposition": opportunity["disposition"], "recordId": opportunity["id"],
                          "candidate": candidate, "confidence": relevance.score, "triage": opportunity["triage"], "evidence": evidence})
        run = {"runId": run_id, "agentId": "ingestion", "agentVersion": self.agent_version,
               "agentSpecDigest": self.agent_spec_digest, "sourceId": "nato-simulated", "sourceUrl": source_url,
               "status": "complete", "startedAt": started.isoformat(), "completedAt": datetime.now(UTC).isoformat(),
               "items": items, "metrics": metrics}
        self.repository.save_run(run)
        return run

    def run(self, source_url: str) -> dict[str, Any]:
        run_id = str(uuid.uuid4())
        started_at = datetime.now(UTC)
        run: dict[str, Any] = {
            "runId": run_id,
            "agentId": "ingestion",
            "agentVersion": self.agent_version,
            "agentSpecDigest": self.agent_spec_digest,
            "sourceId": "nato-sample-rfp",
            "sourceUrl": source_url,
            "status": "running",
            "startedAt": started_at.isoformat(),
        }
        try:
            fetched = self.fetcher.fetch(source_url)
            snapshot_id = hashlib.sha256(fetched.content).hexdigest()
            snapshot_ref = self.repository.save_snapshot(
                snapshot_id,
                fetched.content,
                fetched.content_type,
            )
            source = json.loads(fetched.content)
            missing = [field for field in REQUIRED_FIELDS if source.get(field) in (None, "", [])]
            if missing:
                raise ValueError(f"Source is missing required fields: {', '.join(missing)}")

            candidate = {
                field: source.get(field)
                for field in (
                    "externalReference",
                    "title",
                    "issuingAuthority",
                    "publishedAt",
                    "responseDueAt",
                    "estimatedValue",
                    "currency",
                    "regions",
                    "summary",
                    "capabilityTags",
                    "procurementType",
                )
            }
            with usage.scope(agent="ingestion", stage="intake", purpose="relevance", candidate_ref=candidate["externalReference"]):
                relevance = self.model.classify(candidate)
            evidence = [
                {
                    "field": field,
                    "sourceVersionId": snapshot_id,
                    "locator": f"/{field}",
                    "value": candidate.get(field),
                }
                for field in REQUIRED_FIELDS
            ]
            opportunity = {
                **candidate,
                "id": f"rfp-{hashlib.sha256(source['externalReference'].encode()).hexdigest()[:12]}",
                "status": "review",
                "disposition": "create_rfp_candidate",
                "trustTier": "authoritative-sample",
                "sample": bool(source.get("sample", False)),
                "sampleNotice": source.get("sampleNotice"),
                "sourceUrl": fetched.final_url,
                "provenanceUrl": source.get("provenanceUrl"),
                "sourceVersionId": snapshot_id,
                "snapshotRef": snapshot_ref,
                "relevance": {
                    "classification": relevance.classification,
                    "score": relevance.score,
                    "reasons": relevance.reasons,
                    "model": relevance.model,
                },
                "triage": triage_candidate(
                    {"classification": relevance.classification, "score": relevance.score},
                    {**candidate, "trustTier": "authoritative-sample"}, authoritative=False,
                ),
                "evidence": evidence,
                "ingestedAt": datetime.now(UTC).isoformat(),
                "agentRunId": run_id,
                "agentVersion": self.agent_version,
                "agentSpecDigest": self.agent_spec_digest,
            }
            created = self.repository.upsert_opportunity(opportunity)
            disposition = "create_rfp_candidate" if created else "update_rfp_candidate"
            opportunity["disposition"] = disposition
            run.update(
                {
                    "status": "complete",
                    "completedAt": datetime.now(UTC).isoformat(),
                    "items": [
                        {
                            "sourceVersionId": snapshot_id,
                            "disposition": disposition,
                            "recordId": opportunity["id"],
                            "candidate": candidate,
                            "confidence": relevance.score,
                            "triage": opportunity["triage"],
                            "evidence": evidence,
                        }
                    ],
                    "metrics": {
                        "discovered": 1,
                        "created": int(created),
                        "updated": int(not created),
                        "duplicates": 0,
                        "reviewRequired": int(opportunity["triage"]["route"] == "needs-review"),
                        "autoIntakeRecommended": int(opportunity["triage"]["route"] == "intake"),
                        "excludedIrrelevant": int(opportunity["triage"]["route"] == "excluded"),
                        "failed": 0,
                    },
                }
            )
            self.repository.save_run(run)
            return run
        except Exception as error:
            run.update(
                {
                    "status": "failed",
                    "completedAt": datetime.now(UTC).isoformat(),
                    "error": {"code": type(error).__name__, "message": str(error)},
                    "items": [],
                    "metrics": {
                        "discovered": 0,
                        "created": 0,
                        "updated": 0,
                        "duplicates": 0,
                        "reviewRequired": 0,
                        "autoIntakeRecommended": 0,
                        "excludedIrrelevant": 0,
                        "failed": 1,
                    },
                }
            )
            self.repository.save_run(run)
            raise
