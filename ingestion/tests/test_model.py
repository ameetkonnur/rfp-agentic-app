import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ingestion_service.model import AzureFoundryModel


class AzureFoundryModelTests(unittest.TestCase):
    @patch("ingestion_service.model.DefaultAzureCredential")
    @patch.object(AzureFoundryModel, "_chat")
    def test_relevance_uses_notice_facts_not_keyword_tags_or_previous_results(self, chat, _credential):
        chat.return_value = '{"classification":"uncertain","score":0.2,"reasons":["Scope is incomplete"]}'
        model = AzureFoundryModel("https://foundry.example", "test-deployment", "2024-10-21", 45)
        candidate = {
            "title": "Flygburen kartläggning", "noticeText": "Obemannade luftfarkoster för kustbevakning.",
            "cpvCodes": ["71356000"], "capabilityTags": ["sensors"], "status": "pending-ai",
            "relevance": {"classification": "likely_relevant", "score": 0.99},
            "triage": {"route": "intake"}, "snapshotRef": "private-storage-location",
        }

        result = model.classify(candidate)

        sent = json.loads(chat.call_args.args[1])["candidate"]
        self.assertEqual(sent["noticeText"], candidate["noticeText"])
        self.assertEqual(sent["cpvCodes"], candidate["cpvCodes"])
        for field in ("capabilityTags", "status", "relevance", "triage", "snapshotRef"):
            self.assertNotIn(field, sent)
        self.assertEqual(result.classification, "uncertain")

    @patch.dict("os.environ", {"MODEL_BACKEND": "direct"})
    @patch("ingestion_service.direct.httpx.Client")
    @patch("ingestion_service.model.DefaultAzureCredential")
    def test_uses_managed_identity_bearer_token(self, credential_type, client_type):
        credential_type.return_value.get_token.return_value = SimpleNamespace(token="managed-token")
        response = MagicMock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"classification":"likely_relevant","score":0.9,'
                            '"reasons":["Matches approved capability"]}'
                        )
                    }
                }
            ]
        }
        client = client_type.return_value.__enter__.return_value
        client.post.return_value = response
        model = AzureFoundryModel(
            "https://foundry.example",
            "test-deployment",
            "2024-10-21",
            45,
        )

        result = model.classify({"title": "Secure communications"})

        self.assertEqual(result.classification, "likely_relevant")
        self.assertEqual(result.score, 0.9)
        self.assertEqual(
            client.post.call_args.kwargs["headers"]["Authorization"],
            "Bearer managed-token",
        )


if __name__ == "__main__":
    unittest.main()
