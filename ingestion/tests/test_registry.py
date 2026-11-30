import unittest

from ingestion_service import registry
from ingestion_service.main import agents_registry
from ingestion_service.bidflow import AGENT_IDS


class RegistryTests(unittest.TestCase):
    def test_every_agent_has_a_unique_id_identity_and_governance_defaults(self):
        records = registry.load()
        expected = {"ingestion", "screening", "backtest", *AGENT_IDS}
        self.assertEqual(set(records), expected)
        ids = [r["agentId"] for r in records.values()]
        self.assertEqual(len(ids), len(set(ids)))
        for record in records.values():
            self.assertTrue(record["identity"]["objectId"])
            self.assertIn("riskTier", record)
            self.assertEqual(record["governance"]["status"], "not-assessed")

    def test_foundry_agents_use_foundry_identity_and_the_api_lists_all(self):
        records = registry.load()
        self.assertEqual(records["ingestion"]["identity"]["type"], "foundry-agent-id")
        self.assertEqual(len(agents_registry()["agents"]), len(records))


if __name__ == "__main__":
    unittest.main()
