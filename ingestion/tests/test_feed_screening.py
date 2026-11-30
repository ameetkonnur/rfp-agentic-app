import json
import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from ingestion_service.main import app, backtest_service, repository, runner, screening_service, settings
from ingestion_service.intake_triage import triage_candidate
from ingestion_service.model import DeterministicTestModel, RelevanceResult
from ingestion_service.ocds import candidate_from_release, capability_tags
from ingestion_service.portal import PortalStore
from ingestion_service.repository import LocalRepository, PortalRepository
from ingestion_service.runner import IngestionRunner
from ingestion_service.safe_fetch import FetchResult
from ingestion_service.screening import DEFAULT_RULES, assess, check_region
from ingestion_service.ted import TED_SEARCH_URL, candidate_from_notice


def release(identifier="000001-2026", title="Tactical radio and secure communications", days=45):
    due = datetime.now(UTC) + timedelta(days=days)
    return {
        "id": identifier,
        "date": datetime.now(UTC).isoformat(),
        "buyer": {"name": "Ministry of Defence"},
        "tender": {
            "title": title,
            "description": "Supply of encrypted tactical radio systems and sensors.",
            "tenderPeriod": {"endDate": due.isoformat()},
            "value": {"amount": 1500000, "currency": "GBP"},
        },
    }


class FakeFetcher:
    def __init__(self, packages):
        self.packages = packages

    def fetch(self, url, json_body=None):
        return FetchResult(url, json.dumps(self.packages[url]).encode(), "application/json", None)


class RecordingModel:
    def __init__(self, classification="likely_relevant", score=0.9, fail_once=()):
        self.classification = classification
        self.score = score
        self.fail_once = set(fail_once)
        self.calls = []

    def classify(self, candidate):
        reference = candidate["externalReference"]
        self.calls.append(reference)
        if reference in self.fail_once:
            self.fail_once.remove(reference)
            raise RuntimeError("Temporary model failure")
        return RelevanceResult(self.classification, self.score, ["Test assessment of the supplied scope"], "test")


def untagged_release(identifier="untagged"):
    notice = release(identifier, "Equipment for remote inspection")
    notice["buyer"] = {"name": "Coastal agency"}
    notice["tender"]["description"] = "Self-guided aircraft mapping coastlines."
    return notice


def ted_notice(number="100-2026", title="Radio and communications equipment"):
    return {
        "publication-number": number,
        "notice-title": {"swe": "Sverige: Radioutrustning", "eng": title},
        "buyer-name": {"swe": ["Försvarets materielverk"]},
        "publication-date": "2026-10-01+02:00",
        "deadline-receipt-tender-date-lot": [(datetime.now(UTC) + timedelta(days=40)).strftime("%Y-%m-%d+02:00")],
        "classification-cpv": ["32500000", "35120000"],
        "description-lot": {"eng": ["Tactical radio systems."]},
        "estimated-value-lot": ["5000000"], "estimated-value-cur-lot": ["SEK"],
        "place-of-performance-country-lot": ["SWE"],
    }


class TedTests(unittest.TestCase):
    def test_maps_notice_and_picks_english(self):
        candidate = candidate_from_notice(ted_notice())
        self.assertEqual(candidate["externalReference"], "TED-100-2026")
        self.assertEqual(candidate["title"], "Radio and communications equipment")
        self.assertEqual(candidate["currency"], "SEK")
        self.assertEqual(candidate["regions"], ["SWE"])
        self.assertIn("defence", candidate["capabilityTags"])

    def test_notice_text_collects_criteria_and_clearance(self):
        notice = {**ted_notice(), "security-clearance-lot": {"swe": ["Säkerhetsklass  krävs"]},
                  "selection-criterion-description-lot": {"eng": ["Turnover > 2M", "Turnover > 2M"]}}
        text = candidate_from_notice(notice)["noticeText"]
        self.assertIn("security-clearance-lot: Säkerhetsklass krävs", text)
        self.assertEqual(text.count("Turnover"), 1)

    def test_official_framework_field_is_used_in_any_language(self):
        notice = ted_notice()
        notice["notice-title"] = {"swe": "Ramavtal för radioutrustning"}
        notice["description-lot"] = {"swe": ["Projektdokumentation (DPS) och framtida avrop."]}
        notice["framework-agreement-lot"] = ["fa-wo-rc"]
        notice["dps-usage-lot"] = ["none"]
        self.assertTrue(candidate_from_notice(notice)["frameworkOpportunity"])
        notice["framework-agreement-lot"] = ["none"]
        candidate = candidate_from_notice(notice)
        self.assertFalse(candidate["frameworkOpportunity"])
        self.assertNotIn("framework-opportunity", candidate["capabilityTags"])

    def test_run_feed_ted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = PortalRepository(PortalStore(root / "p.sqlite3"), LocalRepository(root / "s.json"))
            agent = IngestionRunner(
                FakeFetcher({TED_SEARCH_URL: {"notices": [ted_notice()]}}),
                DeterministicTestModel(), repo, "0.1.0", "sha256:x",
            )
            run = agent.run_feed(TED_SEARCH_URL)
            self.assertEqual(run["sourceId"], "eu-ted")
            self.assertEqual(run["metrics"]["created"], 1)


class OcdsTests(unittest.TestCase):
    def test_maps_relevant_release(self):
        candidate = candidate_from_release(release())
        self.assertEqual(candidate["externalReference"], "FTS-000001-2026")
        self.assertIn("secure-communications", candidate["capabilityTags"])
        self.assertEqual(candidate["currency"], "GBP")
        self.assertTrue(candidate["sourceUrl"].startswith("https://www.find-tender.service.gov.uk/Notice/"))

    def test_keeps_untagged_notices_but_drops_expired_and_incomplete(self):
        grass = release()
        grass["tender"] = {**grass["tender"], "title": "Grass cutting", "description": "Mowing."}
        grass["buyer"] = {"name": "Parish Council"}
        self.assertEqual(candidate_from_release(grass)["capabilityTags"], [])
        self.assertIsNone(candidate_from_release(release(days=-3)))
        self.assertIsNone(candidate_from_release({"id": "x"}))

    def test_framework_without_parts_or_matching_words_still_reaches_ai(self):
        notice = release("framework-001", "Multi-year supplier agreement")
        notice["tender"]["description"] = "Future supply orders."
        notice["tender"]["techniques"] = {"hasFrameworkAgreement": True}
        candidate = candidate_from_release(notice)
        self.assertTrue(candidate["frameworkOpportunity"])
        self.assertIn("framework-opportunity", candidate["capabilityTags"])
        notice["buyer"] = {"name": "City procurement office"}
        candidate = candidate_from_release(notice)
        self.assertTrue(candidate["frameworkOpportunity"])
        self.assertEqual(candidate["capabilityTags"], ["framework-opportunity"])

    def test_detects_civil_security_video_analytics(self):
        tags = capability_tags({"title": "Video Analytics Pilot for Public Spaces",
                                "description": "Crowd safety at public squares."}, "Swedish Police Authority")
        self.assertIn("civil-security", tags)


class FeedRunTests(unittest.TestCase):
    def test_expired_candidate_stays_out_of_intake_and_review_queue(self):
        candidate = {"responseDueAt": (datetime.now(UTC) - timedelta(days=1)).isoformat()}
        result = triage_candidate(
            {"classification": "likely_relevant", "score": 0.99},
            {**candidate, "trustTier": "authoritative"}, authoritative=True,
        )
        self.assertEqual(result["route"], "excluded")
        self.assertIn("has passed", result["reason"])

    def test_strong_official_match_is_added_to_intake_with_discovery_score(self):
        class StrongModel(DeterministicTestModel):
            def classify(self, candidate):
                return RelevanceResult("likely_relevant", 0.9, ["Matches secure communications"], "test")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
            framework = release("framework-001", "Multi-year supplier framework")
            framework["tender"]["description"] = "Framework for future supply orders."
            agent = IngestionRunner(FakeFetcher({url: {"releases": [framework], "links": {}}}), StrongModel(), repo, "0.1.0", "sha256:x")

            result = agent.run_feed(url)

            self.assertEqual(result["metrics"]["autoIntakeRecommended"], 1)
            self.assertEqual(len(repo.list_opportunities()), 1)
            intake = store.list_tenders("intake")["items"]
            self.assertEqual(len(intake), 1)
            self.assertEqual(intake[0]["discovery_score"], 0.9)
            self.assertEqual(intake[0]["discovery_reasons"], ["Matches secure communications"])
            self.assertTrue(intake[0]["framework_opportunity"])

    def test_relevant_framework_without_parts_reaches_intake(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
            framework = release("framework-002", "Secure communications and sensor supply framework")
            framework["buyer"] = {"name": "Ministry of Defence"}
            framework["tender"]["description"] = "Future orders for tactical radio and sensors."
            agent = IngestionRunner(FakeFetcher({url: {"releases": [framework], "links": {}}}), DeterministicTestModel(), repo, "0.1.0", "sha256:x")

            agent.run_feed(url)

            candidate = repo.list_opportunities()[0]
            self.assertTrue(candidate["frameworkOpportunity"])
            self.assertEqual(candidate["relevance"]["classification"], "likely_relevant")
            self.assertEqual(candidate["relevance"]["score"], 0.75)
            self.assertEqual(candidate["triage"]["route"], "intake")
            intake = store.list_tenders("intake")["items"]
            self.assertEqual(len(intake), 1)
            self.assertTrue(intake[0]["framework_opportunity"])
            self.assertEqual(intake[0]["discovery_score"], 0.75)

    def test_uncertain_matches_are_not_auto_added(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
            agent = IngestionRunner(FakeFetcher({url: {"releases": [release()], "links": {}}}), RecordingModel("uncertain", 0.1), repo, "0.1.0", "sha256:x")

            agent.run_feed(url)

            candidate = repo.list_opportunities()[0]
            self.assertEqual(candidate["triage"]["route"], "needs-review")
            self.assertEqual(store.list_tenders("intake")["items"], [])

    def test_ai_can_send_untagged_notices_from_either_feed_to_intake(self):
        ted = ted_notice()
        ted.update({
            "notice-title": {"swe": "Flygburen kartläggning"},
            "description-lot": {"swe": ["Mätningar från obemannade luftfarkoster för kustbevakning."]},
            "buyer-name": {"swe": ["Statlig myndighet"]},
            "classification-cpv": ["71356000"],
        })
        cases = (
            ("https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages", {"releases": [untagged_release()]}),
            (TED_SEARCH_URL, {"notices": [ted]}),
        )
        for url, package in cases:
            with self.subTest(source=url), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                store = PortalStore(root / "p.sqlite3")
                repo = PortalRepository(store, LocalRepository(root / "state.json"))
                model = RecordingModel()

                result = IngestionRunner(FakeFetcher({url: package}), model, repo, "0.1.0", "sha256:x").run_feed(url)

                candidate = repo.list_opportunities()[0]
                self.assertEqual(candidate["capabilityTags"], [])
                self.assertEqual(model.calls, [candidate["externalReference"]])
                self.assertEqual(result["metrics"]["aiReviewed"], 1)
                self.assertEqual(candidate["triage"]["route"], "intake")
                self.assertEqual(len(store.list_tenders("intake")["items"]), 1)

    def test_ai_not_the_word_list_rejects_an_untagged_notice(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = LocalRepository(Path(directory) / "state.json")
            model = RecordingModel("irrelevant", 0.05)
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
            notice = untagged_release()
            notice["tender"].update(title="Grass cutting", description="Mowing parks.")

            result = IngestionRunner(FakeFetcher({url: {"releases": [notice]}}), model, repo, "0.1.0", "sha256:x").run_feed(url)

            self.assertEqual(model.calls, ["FTS-untagged"])
            self.assertEqual(result["metrics"]["excludedIrrelevant"], 1)
            self.assertEqual(repo.list_opportunities()[0]["relevance"]["reasons"], ["Test assessment of the supplied scope"])

    def test_pending_notices_survive_restart_feed_changes_and_new_keyword_matches(self):
        for storage in ("local", "portal"):
            with self.subTest(storage=storage), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)

                def open_repository():
                    local = LocalRepository(root / "state.json")
                    return PortalRepository(PortalStore(root / "p.sqlite3"), local) if storage == "portal" else local

                url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
                notices = [untagged_release(), release("match-1"), release("match-2"), untagged_release()]
                model = RecordingModel()
                repo = open_repository()
                first = IngestionRunner(FakeFetcher({url: {"releases": notices}}), model, repo, "0.1.0", "sha256:x").run_feed(url, max_model_calls=1)
                self.assertEqual(model.calls, ["FTS-match-1"])
                self.assertEqual(first["metrics"]["created"], 3)
                self.assertEqual(first["metrics"]["duplicates"], 1)
                self.assertEqual(first["metrics"]["pendingAi"], 2)
                queued = [item for item in repo.list_opportunities() if item["status"] == "pending-ai"]
                self.assertTrue(all(item["relevance"] == {} and item["triage"]["route"] == "pending-ai" for item in queued))
                self.assertTrue(all(Path(item["snapshotRef"]).is_file() for item in queued))

                for page, expected in (([release("new-match")], "FTS-match-2"), ([], "FTS-untagged"), ([], "FTS-new-match")):
                    repo = open_repository()
                    result = IngestionRunner(FakeFetcher({url: {"releases": page}}), model, repo, "0.1.0", "sha256:x").run_feed(url, max_model_calls=1)
                    self.assertEqual(model.calls[-1], expected)
                    self.assertEqual(result["metrics"]["aiReviewed"], 1)
                self.assertEqual(len(model.calls), 4)
                self.assertEqual(result["metrics"]["pendingAi"], 0)

    def test_model_failure_keeps_notice_pending_and_does_not_block_other_notices(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
            model = RecordingModel(fail_once=["FTS-broken"])
            agent = IngestionRunner(FakeFetcher({url: {"releases": [release("broken"), release("good")]}}), model, repo, "0.1.0", "sha256:x")

            first = agent.run_feed(url, max_model_calls=2)

            self.assertEqual(model.calls, ["FTS-broken", "FTS-good"])
            self.assertEqual(first["status"], "failed")
            self.assertEqual(first["metrics"]["failed"], 1)
            self.assertEqual(first["metrics"]["pendingAi"], 1)
            pending = next(item for item in repo.list_opportunities() if item["status"] == "pending-ai")
            self.assertEqual(pending["relevance"], {})
            self.assertIn("another attempt", pending["triage"]["reason"])
            self.assertEqual(len(store.list_tenders("intake")["items"]), 1)

            restarted = IngestionRunner(FakeFetcher({url: {"releases": []}}), model, PortalRepository(store, LocalRepository(root / "state.json")), "0.1.0", "sha256:x")
            second = restarted.run_feed(url)
            self.assertEqual(second["metrics"]["pendingAi"], 0)
            self.assertEqual(len(store.list_tenders("intake")["items"]), 2)

    def test_failed_call_does_not_jump_ahead_of_an_older_unreviewed_notice(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = LocalRepository(Path(directory) / "state.json")
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
            model = RecordingModel(fail_once=["FTS-broken"])
            IngestionRunner(FakeFetcher({url: {"releases": [release("broken"), untagged_release()]}}), model, repo, "0.1.0", "sha256:x").run_feed(url, max_model_calls=1)

            result = IngestionRunner(FakeFetcher({url: {"releases": []}}), model, repo, "0.1.0", "sha256:x").run_feed(url, max_model_calls=1)

            self.assertEqual(model.calls, ["FTS-broken", "FTS-untagged"])
            self.assertEqual(result["metrics"]["pendingAi"], 1)

    def test_fetch_failure_does_not_lose_notices_saved_from_an_earlier_page(self):
        class FailingFetcher(FakeFetcher):
            def fetch(self, url, json_body=None):
                if url.endswith("page=2"):
                    raise ConnectionError("Source unavailable")
                return super().fetch(url, json_body)

        with tempfile.TemporaryDirectory() as directory:
            repo = LocalRepository(Path(directory) / "state.json")
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
            model = RecordingModel()
            fetcher = FailingFetcher({url: {"releases": [untagged_release()], "links": {"next": url + "?page=2"}}})
            with self.assertRaises(ConnectionError):
                IngestionRunner(fetcher, model, repo, "0.1.0", "sha256:x").run_feed(url)
            self.assertEqual(model.calls, [])
            self.assertEqual(repo.list_opportunities()[0]["status"], "pending-ai")

            result = IngestionRunner(FakeFetcher({url: {"releases": []}}), model, repo, "0.1.0", "sha256:x").run_feed(url)

            self.assertEqual(result["metrics"]["aiReviewed"], 1)
            self.assertEqual(result["metrics"]["pendingAi"], 0)

    def test_pending_queue_is_source_scoped_and_expired_notices_do_not_use_ai(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = LocalRepository(Path(directory) / "state.json")
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
            model = RecordingModel()
            IngestionRunner(FakeFetcher({url: {"releases": [untagged_release()]}}), model, repo, "0.1.0", "sha256:x").run_feed(url, max_model_calls=0)
            IngestionRunner(FakeFetcher({TED_SEARCH_URL: {"notices": []}}), model, repo, "0.1.0", "sha256:x").run_feed(TED_SEARCH_URL)
            self.assertEqual(model.calls, [])
            candidate = repo.list_opportunities()[0]
            candidate["responseDueAt"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
            repo.upsert_opportunity(candidate)

            result = IngestionRunner(FakeFetcher({url: {"releases": []}}), model, repo, "0.1.0", "sha256:x").run_feed(url)

            self.assertEqual(result["metrics"]["pendingAi"], 0)
            self.assertEqual(model.calls, [])
            self.assertEqual(repo.list_opportunities()[0]["triage"]["route"], "excluded")

    def test_saved_uncertain_result_is_restored_to_review_without_rescoring(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            local = LocalRepository(root / "state.json")
            candidate = candidate_from_release(untagged_release())
            candidate.update({
                "id": "rfp-unsure", "sourceVersionId": "snapshot-unsure", "trustTier": "authoritative",
                "relevance": {"classification": "uncertain", "score": 0.1, "reasons": ["Scope missing"]},
                "triage": {"route": "excluded", "reason": "Low score"},
            })
            local.upsert_opportunity(candidate)

            repo = PortalRepository(store, local)

            self.assertEqual(repo.list_opportunities()[0]["triage"]["route"], "needs-review")
            self.assertEqual(repo.list_opportunities()[0]["relevance"]["reasons"], ["Scope missing"])
            self.assertEqual(store.list_tenders("intake")["items"], [])

    def test_simulated_strong_match_is_not_auto_added(self):
        class StrongModel(DeterministicTestModel):
            def classify(self, candidate):
                return RelevanceResult("likely_relevant", 0.99, ["Strong test match"], "test")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            agent = IngestionRunner(FakeFetcher({}), StrongModel(), repo, "0.1.0", "sha256:x")

            result = agent.run_simulated_nato()

            self.assertEqual(result["metrics"]["autoIntakeRecommended"], 0)
            self.assertTrue(all(item["triage"]["route"] == "needs-review" for item in result["items"]))
            self.assertEqual(store.list_tenders("intake")["items"], [])

    def test_strong_match_from_unverified_feed_stays_in_review(self):
        class StrongModel(DeterministicTestModel):
            def classify(self, candidate):
                return RelevanceResult("likely_relevant", 0.95, ["Strong test match"], "test")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://procurement.example.org/releases"
            agent = IngestionRunner(FakeFetcher({url: {"releases": [release()], "links": {}}}), StrongModel(), repo, "0.1.0", "sha256:x")

            result = agent.run_feed(url)

            self.assertEqual(result["sourceId"], "configured-ocds")
            self.assertEqual(repo.list_opportunities()[0]["trustTier"], "unverified")
            self.assertEqual(repo.list_opportunities()[0]["triage"]["route"], "needs-review")
            self.assertEqual(store.list_tenders("intake")["items"], [])

    def test_existing_strong_official_candidates_are_routed_on_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            legacy = LocalRepository(root / "state.json")
            candidate = candidate_from_release(release())
            candidate.update({
                "id": "rfp-existing", "sourceVersionId": "snapshot-existing",
                "sourceUrl": "https://www.find-tender.service.gov.uk/Notice/000001-2026",
                "trustTier": "authoritative", "sample": False,
                "relevance": {"classification": "likely_relevant", "score": 0.9, "reasons": ["Strong fit"]},
                "ingestedAt": datetime.now(UTC).isoformat(), "agentVersion": "0.1.0",
            })
            legacy.upsert_opportunity(candidate)

            repo = PortalRepository(store, legacy)

            self.assertEqual(repo.list_opportunities()[0]["triage"]["route"], "intake")
            intake = store.list_tenders("intake")["items"]
            self.assertEqual(len(intake), 1)
            self.assertEqual(intake[0]["discovery_score"], 0.9)

    def test_saved_notice_gets_framework_flag_from_feed_without_new_model_call(self):
        class NoCallModel(DeterministicTestModel):
            def classify(self, candidate):
                raise AssertionError("saved notices must not be scored again")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            legacy = LocalRepository(root / "state.json")
            candidate = candidate_from_release(release())
            candidate.pop("frameworkOpportunity")
            candidate.update({
                "id": "rfp-saved", "sourceVersionId": "snapshot-saved",
                "trustTier": "authoritative", "sample": False,
                "relevance": {"classification": "likely_relevant", "score": 0.75, "reasons": ["Fit"]},
                "ingestedAt": datetime.now(UTC).isoformat(), "agentVersion": "0.1.0",
            })
            legacy.upsert_opportunity(candidate)
            repo = PortalRepository(store, legacy)
            self.assertEqual(repo.list_opportunities()[0]["triage"]["route"], "needs-review")
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
            notice = release()
            notice["tender"]["techniques"] = {"hasFrameworkAgreement": True}

            IngestionRunner(FakeFetcher({url: {"releases": [notice], "links": {}}}), NoCallModel(), repo, "0.1.0", "sha256:x").run_feed(url)

            saved = repo.list_opportunities()[0]
            self.assertTrue(saved["frameworkOpportunity"])
            self.assertEqual(saved["triage"]["route"], "intake")
            intake = store.list_tenders("intake")["items"]
            self.assertEqual(len(intake), 1)
            self.assertTrue(intake[0]["framework_opportunity"])
        class IrrelevantModel(DeterministicTestModel):
            def classify(self, candidate):
                return RelevanceResult("irrelevant", 0.1, ["No portfolio match"], "test")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
            agent = IngestionRunner(FakeFetcher({url: {"releases": [release()], "links": {}}}), IrrelevantModel(), repo, "0.1.0", "sha256:x")

            agent.run_feed(url)

            self.assertEqual(repo.list_opportunities()[0]["triage"]["route"], "excluded")
            self.assertEqual(store.list_tenders("intake")["items"], [])

    def test_run_feed_creates_candidates_and_dedupes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = PortalStore(root / "p.sqlite3")
            repo = PortalRepository(store, LocalRepository(root / "state.json"))
            url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
            fetcher = FakeFetcher({url: {"releases": [release(), release("000002-2026")], "links": {}}})
            agent = IngestionRunner(fetcher, DeterministicTestModel(), repo, "0.1.0", "sha256:x")
            first = agent.run_feed(url)
            self.assertEqual(first["status"], "complete")
            self.assertEqual(first["metrics"]["created"], 2)
            second = agent.run_feed(url)
            self.assertEqual(second["metrics"]["created"], 0)
            self.assertEqual(second["metrics"]["duplicates"], 2)
            stored = repo.list_opportunities()
            self.assertEqual(len(stored), 2)
            self.assertEqual(stored[0]["trustTier"], "authoritative")
            self.assertFalse(stored[0]["sample"])


RULES = [{**rule, "params": rule.get("params", {}), "enabled": True} for rule in DEFAULT_RULES]


class AssessTests(unittest.TestCase):
    def tender(self, **overrides):
        base = {
            "title": "Secure radio", "region_codes": ["UK"], "estimated_value": 1000000,
            "currency_code": "GBP", "current_stage": "intake",
            "response_due_at": (datetime.now(UTC) + timedelta(days=60)).isoformat(),
        }
        return {**base, **overrides}

    strong = {"capabilityTags": ["secure-communications", "sensors"]}

    def test_strong_fit_recommends_review(self):
        result = assess(RULES, self.tender(), self.strong, datetime.now(UTC))
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["recommendation"], "pursue-review")
        self.assertEqual(result["confidence"], "medium")  # AI rules unjudged without a model

    def test_eligibility_failure_gates_overall_score_but_preserves_weighted_fit(self):
        soon = (datetime.now(UTC) + timedelta(days=2)).isoformat()
        result = assess(RULES, self.tender(response_due_at=soon), self.strong, datetime.now(UTC))
        self.assertGreaterEqual(result["fitScore"], 65)
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["recommendation"], "not-recommended")
        self.assertTrue(result["eligibilityFailures"])

    def test_full_country_names_and_eu_nato_members_are_preferred(self):
        now = datetime.now(UTC)
        preferred = RULES[3]["params"]
        for region in ("Norway", "NO", "United Kingdom", "UK", "Poland", "Germany", "Canada"):
            with self.subTest(region=region):
                self.assertEqual(check_region(preferred, self.tender(region_codes=[region]), self.strong, now)[1], 1.0)
        self.assertEqual(check_region(preferred, self.tender(region_codes=["Belarus"]), self.strong, now)[1], 0.25)

    def test_classified_requirement_lowers_score_but_is_not_ineligible(self):
        clean = assess(RULES, self.tender(), self.strong, datetime.now(UTC))
        result = assess(RULES, self.tender(title="Radar, NATO SECRET handling required"), self.strong,
                        datetime.now(UTC))
        self.assertLess(result["score"], clean["score"])
        self.assertTrue(result["eligible"])

    def test_ai_rules_judge_every_screened_stage(self):
        calls = []

        def judge(text, facts):
            calls.append(text)
            return {"verdict": "fail", "fraction": 0.0, "reason": "Needs a licence."}

        now = datetime.now(UTC)
        result = assess(RULES, self.tender(), self.strong, now, judge)
        self.assertEqual(len(calls), 4)
        assess(RULES, self.tender(current_stage="qualification"), self.strong, now, judge)
        self.assertEqual(len(calls), 12)  # the four shared AI rules plus four Qualification-only rules
        self.assertFalse(result["eligible"])  # the export-control rule is a hard rule
        self.assertEqual(result["recommendation"], "not-recommended")

    def test_qualification_judge_sees_full_notice_text_but_intake_does_not(self):
        seen = {}

        def judge(text, facts):
            seen[facts["noticeText"] is not None] = True
            return {"verdict": "pass", "fraction": 1.0, "reason": "ok"}

        candidate = {**self.strong, "noticeText": "Selection criteria: security clearance required"}
        now = datetime.now(UTC)
        assess(RULES, self.tender(), candidate, now, judge)
        self.assertEqual(seen, {False: True})
        seen.clear()
        assess(RULES, self.tender(current_stage="qualification"), candidate, now, judge)
        self.assertIn(True, seen)

    def test_soft_ai_failure_lowers_score_without_blocking(self):
        def judge(text, facts):
            soft = "offset" in text.lower() or "competitor" in text.lower()
            # Models sometimes report fraction 1.0 with a fail (as confidence); it must still score zero.
            return ({"verdict": "fail", "fraction": 1.0, "reason": "Weak."} if soft
                    else {"verdict": "pass", "fraction": 1.0, "reason": "Fine."})

        result = assess(RULES, self.tender(), self.strong, datetime.now(UTC), judge)
        self.assertTrue(result["eligible"])
        self.assertLess(result["score"], 100)
        self.assertTrue(all(f["score"] == 0 for f in result["factors"] if f["verdict"] == "fail"))

    def test_unjudged_ai_rules_are_excluded_not_zeroed(self):
        result = assess(RULES, self.tender(), self.strong, datetime.now(UTC))
        self.assertEqual(result["score"], 100)
        self.assertEqual(len(result["assumptions"]), 4)
        self.assertEqual(result["confidence"], "medium")


class ScreeningApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.environment = patch.dict(os.environ, {
            "PORTAL_DB_PATH": str(root / "portal.sqlite3"),
            "LOCAL_STATE_PATH": str(root / "state.json"),
            "SEED_DEMO_TENDERS": "false", "ALLOW_LOCAL_MODEL": "true", "FOUNDRY_ENDPOINT": "",
            "AZURE_STORAGE_ACCOUNT_URL": "", "SOURCE_URL": "", "OCDS_FEED_URL": "",
        })
        self.environment.start()
        for cached in (settings, repository, runner, screening_service, backtest_service):
            cached.cache_clear()
        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        for cached in (settings, repository, runner, screening_service, backtest_service):
            cached.cache_clear()
        self.environment.stop()
        self.directory.cleanup()

    def create(self, title, **overrides):
        body = {"title": title, "procurement_framework": "NATO", "region_codes": ["NATO"],
                "response_due_at": "2030-06-01T12:00:00+02:00", "estimated_value": 1000000, **overrides}
        return self.client.post("/api/tenders", json=body).json()

    def test_run_assesses_tenders_once_and_ranks_them(self):
        weak = self.create("Office furniture supply", response_due_at="2030-01-01T12:00:00+02:00")
        strong = self.create("Secure communications radio network with sensors")
        self.assertEqual(self.client.get(f"/api/tenders/{strong['id']}/screening").status_code, 404)
        self.assertEqual(self.client.post("/api/screening/run").json()["assessed"], 2)
        self.assertEqual(self.client.post("/api/screening/run").json()["assessed"], 0)
        assessment = self.client.get(f"/api/tenders/{strong['id']}/screening").json()
        self.assertTrue(assessment["advisoryOnly"])
        items = self.client.get("/api/tenders", params={"stage": "intake"}).json()["items"]
        self.assertEqual([item["id"] for item in items], [strong["id"], weak["id"]])
        self.assertEqual([item["screening_rank"] for item in items], [1, 2])
        self.assertEqual(items[0]["current_stage"], "intake")

    def test_editing_rules_triggers_reassessment(self):
        self.create("Secure communications radio network")
        self.client.post("/api/screening/run")
        self.client.put("/api/screening/rules/value", json={"enabled": False})
        self.assertEqual(self.client.post("/api/screening/run").json()["assessed"], 1)

    def test_built_in_rule_values_and_score_cutoffs_can_be_changed(self):
        due = (datetime.now(UTC) + timedelta(days=30)).isoformat()
        tender = self.create("Secure communications radio network with sensors", response_due_at=due)
        self.client.post("/api/screening/run")
        self.assertTrue(self.client.get(f"/api/tenders/{tender['id']}/screening").json()["eligible"])

        timing = "/api/screening/rules/timing"
        self.assertEqual(self.client.put(timing, json={"params": {"min_days": 90}}).status_code, 422)
        self.assertEqual(self.client.put(timing, json={"params": {"days": 1}}).status_code, 422)
        rule = self.client.put(timing, json={"params": {"min_days": 40, "comfortable_days": 60}}).json()
        self.assertEqual(rule["params"], {"min_days": 40, "comfortable_days": 60})
        self.assertEqual(self.client.post("/api/screening/run").json()["assessed"], 1)
        self.assertFalse(self.client.get(f"/api/tenders/{tender['id']}/screening").json()["eligible"])

        self.assertEqual(self.client.put("/api/screening/settings", json={"reviewAt": 70}).status_code, 422)
        changed = self.client.put("/api/screening/settings", json={"pursueAt": 90, "reviewAt": 10}).json()
        self.assertEqual((changed["pursueAt"], changed["reviewAt"], changed["maxAiChecksPerRun"]), (90, 10, 60))
        self.assertEqual(self.client.post("/api/screening/run").json()["assessed"], 1)

    def test_screening_runs_are_audited(self):
        self.create("Secure communications radio network")
        self.assertEqual(self.client.get("/api/audit").json(), [])
        self.client.post("/api/screening/run")
        self.client.post("/api/screening/run")  # idle run: not audited
        runs = self.client.get("/api/audit").json()
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["agentId"], "screening")
        self.assertEqual(runs[0]["itemCount"], 1)
        self.assertNotIn("items", runs[0])
        detail = self.client.get(f"/api/audit/{runs[0]['runId']}").json()
        self.assertEqual(detail["items"][0]["stage"], "intake")
        self.assertEqual(self.client.get("/api/audit/nope").status_code, 404)

    def test_high_score_auto_qualifies_and_qualification_rules_run(self):
        url = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5"
        fetcher = FakeFetcher({url: {"releases": [release()], "links": {}}})
        IngestionRunner(fetcher, DeterministicTestModel(), repository(), "0.1.0", "sha256:x").run_feed(url)
        candidate = self.client.get("/api/opportunities").json()["items"][0]
        tender = self.client.post(f"/api/opportunities/{candidate['id']}/confirm", json={
            "procurement_framework": "UK", "rationale": "Looks relevant"}).json()
        manual = self.create("Secure communications radio network with sensors")  # human-entered: never auto-moved

        self.client.put("/api/screening/settings", json={"autoQualify": False})
        self.client.post("/api/screening/run")
        self.assertEqual(self.client.get(f"/api/tenders/{tender['id']}").json()["current_stage"], "intake")

        self.client.put("/api/screening/settings", json={"autoQualify": True, "minScore": 60})
        self.client.put("/api/screening/rules/value", json={"enabled": False})  # forces a re-screen
        self.client.post("/api/screening/run")
        moved = self.client.get(f"/api/tenders/{tender['id']}").json()
        self.assertEqual(moved["current_stage"], "qualification")
        self.assertEqual(moved["transitions"][-1]["reason_code"], "auto_qualify")
        self.assertEqual(moved["transitions"][-1]["created_by"], "Screening agent")
        self.assertEqual(self.client.get(f"/api/tenders/{manual['id']}").json()["current_stage"], "intake")
        stages = [item["stage"] for item in self.client.get(
            f"/api/audit/{self.client.get('/api/audit').json()[0]['runId']}").json()["items"]
            if item["rfpId"] == tender["id"]]
        self.assertEqual(stages, ["intake", "qualification"])  # qualification rules ran in the same run

        self.client.post(f"/api/tenders/{tender['id']}/actions", json={
            "action": "withdraw", "version": moved["version"], "rationale": "Not for us"})
        discarded = self.client.get(f"/api/tenders/{tender['id']}").json()
        self.assertEqual((discarded["current_stage"], discarded["status"]), ("qualification", "withdrawn"))

    def test_rule_crud(self):
        rules = self.client.get("/api/screening/rules").json()
        self.assertEqual(len(rules), 13)
        added = self.client.post("/api/screening/rules", json={
            "name": "No consortium lock-in", "text": "The tender must not require an exclusive consortium.",
            "weight": 10}).json()
        self.assertTrue(added["id"].startswith("custom-"))
        self.assertEqual(self.client.delete(f"/api/screening/rules/{added['id']}").status_code, 204)
        self.assertEqual(self.client.delete("/api/screening/rules/capability").status_code, 400)
        self.assertEqual(self.client.put("/api/screening/rules/nope", json={"weight": 5}).status_code, 404)
        self.assertEqual(self.client.put("/api/screening/rules/value", json={"weight": 500}).status_code, 422)

    RFP = (b"Request for Proposal: Secure communications radio network for the Swedish Armed Forces.\n"
           b"The Authority requires tactical radio systems and command and control software delivered in Sweden. "
           b"Bidders must hold a facility security clearance and may subcontract installation. " * 2)

    def upload(self, **params):
        return self.client.post("/api/backtests", params={"name": "Radio RFP 2023.txt", **params}, content=self.RFP)

    def test_backtest_replays_every_stage_and_compares_with_history(self):
        created = self.upload(outcome="no-bid", asOf="2023-03-01")
        self.assertEqual(created.status_code, 201)
        case = created.json()
        result = case["result"]
        self.assertEqual(result["asOf"], "2023-03-01")
        self.assertEqual(result["intake"]["stage"], "intake")
        self.assertEqual(result["qualification"]["basis"], "full document")
        self.assertIn(result["gate"]["action"], {"auto-qualified", "held", "stopped"})
        self.assertEqual(result["manualStages"], ["Compliance", "Licensing", "Proposal", "Approval"])
        self.assertIn("secure-communications", result["capabilityTags"])
        self.assertFalse(case["comparison"]["match"])  # agent pursues what the team declined

        self.assertEqual(self.client.put(f"/api/backtests/{case['id']}", json={"outcome": "won"}).json()["comparison"],
                         {"match": True, "note": "Agent and history agree."})
        self.assertEqual(self.client.post(f"/api/backtests/{case['id']}/run").json()["asOf"], "2023-03-01")
        self.assertEqual(len(self.client.get("/api/backtests").json()), 1)

        audit = self.client.get("/api/audit").json()
        self.assertEqual([run["agentId"] for run in audit], ["backtest", "backtest"])
        # Live tenders are untouched.
        self.assertEqual(self.client.get("/api/tenders", params={"stage": "intake"}).json()["items"], [])

        self.assertEqual(self.client.delete(f"/api/backtests/{case['id']}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/backtests/{case['id']}").status_code, 404)

    def test_backtest_rejects_unreadable_files_and_bad_dates(self):
        empty = self.client.post("/api/backtests", params={"name": "x"}, content=b"too short")
        self.assertEqual(empty.status_code, 422)
        self.assertEqual(self.upload(asOf="last week").status_code, 422)
        self.assertEqual(self.upload(outcome="maybe").status_code, 422)

    def test_backtest_qualification_judge_reads_the_whole_document(self):
        seen = []

        def judge(rule, facts):
            seen.append(facts["noticeText"])
            return {"verdict": "pass", "fraction": 1.0, "reason": "ok"}

        screening_service().judge = judge
        self.upload()
        self.assertIn(None, seen)  # Intake rules see no document text
        self.assertTrue(any(text and "facility security clearance" in text for text in seen))


if __name__ == "__main__":
    unittest.main()


