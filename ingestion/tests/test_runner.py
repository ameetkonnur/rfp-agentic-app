import json
import tempfile
import unittest
from pathlib import Path

from ingestion_service.model import DeterministicTestModel
from ingestion_service.repository import LocalRepository
from ingestion_service.runner import IngestionRunner
from ingestion_service.safe_fetch import FetchResult


class FakeFetcher:
    def __init__(self, payload):
        self.payload = payload

    def fetch(self, url):
        return FetchResult(url, json.dumps(self.payload).encode(), "application/json", None)


class IngestionRunnerTests(unittest.TestCase):
    def test_ingests_evidence_backed_candidate(self):
        payload = {
            "externalReference": "TEST-001",
            "title": "Secure communications framework",
            "issuingAuthority": "Test authority",
            "publishedAt": "2026-10-12T08:00:00Z",
            "responseDueAt": "2027-01-29T16:00:00Z",
            "estimatedValue": 1000000,
            "currency": "EUR",
            "regions": ["NATO"],
            "procurementType": "RFI",
            "summary": "Secure communications and command and control.",
            "capabilityTags": ["secure communications"],
            "sample": True,
        }
        with tempfile.TemporaryDirectory() as directory:
            repository = LocalRepository(Path(directory) / "state.json")
            runner = IngestionRunner(
                FakeFetcher(payload),
                DeterministicTestModel(),
                repository,
                "0.1.0",
                "sha256:test",
            )

            result = runner.run("https://example.test/sample.json")

            self.assertEqual(result["status"], "complete")
            opportunities = repository.list_opportunities()
            self.assertEqual(len(opportunities), 1)
            self.assertEqual(opportunities[0]["externalReference"], "TEST-001")
            self.assertEqual(opportunities[0]["status"], "review")
            self.assertEqual(opportunities[0]["relevance"]["classification"], "likely_relevant")
            self.assertTrue(
                any(item["field"] == "responseDueAt" for item in opportunities[0]["evidence"])
            )

            repeated_result = runner.run("https://example.test/sample.json")

            self.assertEqual(repeated_result["items"][0]["disposition"], "update_rfp_candidate")
            self.assertEqual(repeated_result["metrics"]["created"], 0)
            self.assertEqual(repeated_result["metrics"]["updated"], 1)
            self.assertEqual(len(repository.list_opportunities()), 1)


if __name__ == "__main__":
    unittest.main()
