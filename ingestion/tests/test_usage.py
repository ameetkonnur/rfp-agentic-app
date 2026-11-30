import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ingestion_service import usage
from ingestion_service.model import AzureFoundryModel


class UsageTests(unittest.TestCase):
    @patch.dict("os.environ", {"MODEL_BACKEND": "direct"})
    @patch("ingestion_service.model.usage.record")
    @patch("ingestion_service.direct.httpx.Client")
    @patch("ingestion_service.model.DefaultAzureCredential")
    def test_model_records_the_usage_of_each_call(self, credential_type, client_type, record):
        credential_type.return_value.get_token.return_value = SimpleNamespace(token="t")
        response = MagicMock()
        response.json.return_value = {"choices": [{"message": {"content": '{"a": 1}'}}],
                                      "usage": {"prompt_tokens": 120, "completion_tokens": 30}}
        client_type.return_value.__enter__.return_value.post.return_value = response
        model = AzureFoundryModel("https://foundry.example", "dep", "2024-10-21", 45)

        self.assertEqual(model.ask_json("x", {}), {"a": 1})
        record.assert_called_once_with("dep", {"prompt_tokens": 120, "completion_tokens": 30})

    @patch("ingestion_service.maf.FrameworkChat.run", return_value=('{"a": 2}', {"prompt_tokens": 7, "completion_tokens": 3}))
    @patch("ingestion_service.maf.FrameworkChat.__init__", return_value=None)
    @patch("ingestion_service.model.usage.record")
    @patch("ingestion_service.model.DefaultAzureCredential")
    def test_agent_framework_backend_records_usage(self, credential_type, record, init, run):
        model = AzureFoundryModel("https://foundry.example", "dep", "2024-10-21", 45)
        with usage.scope(agent="screening"):
            self.assertEqual(model.ask_json("x", {}), {"a": 2})
        self.assertEqual(run.call_args.kwargs["name"], "screening")
        record.assert_called_once_with("dep", {"prompt_tokens": 7, "completion_tokens": 3})

    @patch.dict("os.environ", {"AGENT_URL_EXPORT_CLASSIFICATION": "http://export-classification/responses"})
    @patch("ingestion_service.model.usage.record")
    @patch("ingestion_service.remote.httpx.Client")
    @patch("ingestion_service.model.DefaultAzureCredential")
    def test_agent_with_a_url_is_called_remotely_and_its_usage_recorded(self, credential_type, client_type, record):
        response = MagicMock()
        response.json.return_value = {
            "status": "completed", "usage": {"input_tokens": 40, "output_tokens": 9},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"a": 3}'}]}]}
        post = client_type.return_value.__enter__.return_value.post
        post.return_value = response
        model = AzureFoundryModel("https://foundry.example", "dep", "2024-10-21", 45)
        with usage.scope(agent="export-classification"):
            self.assertEqual(model.ask_json("task", {}), {"a": 3})
        self.assertEqual(post.call_args.args[0], "http://export-classification/responses")
        self.assertIn("task", post.call_args.kwargs["json"]["instructions"])
        self.assertNotIn("Authorization", post.call_args.kwargs["headers"])
        record.assert_called_once_with("dep", {"prompt_tokens": 40, "completion_tokens": 9})

    def test_cost_uses_per_million_prices(self):
        with patch.dict("os.environ", {"AI_PRICE_IN_PER_M": "1", "AI_PRICE_OUT_PER_M": "2"}):
            self.assertEqual(usage.cost_usd(1_000_000, 500_000), 2.0)

    def test_labelled_evaluation_workers_use_the_layer_two_model(self):
        from ingestion_service.evals import run_labelled
        layers = []

        def verify_layer(*args):
            layers.append(usage.current().get("layer"))
            raise RuntimeError("No actual model call in this test")

        with patch("ingestion_service.evals._one_run", side_effect=verify_layer) as one_run:
            run_labelled(None, 1)
        self.assertEqual(one_run.call_count, 4)
        self.assertEqual(layers, [2, 2, 2, 2])


if __name__ == "__main__":
    unittest.main()
