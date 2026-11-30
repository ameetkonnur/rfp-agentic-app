import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from ingestion_service import main, supply
from ingestion_service.bidflow import BidflowService
from ingestion_service.demo import identifier, seed
from ingestion_service.evidence import add_evidence
from ingestion_service.portal import PortalStore


class SupplyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"PORTAL_DB_PATH": str(root / "portal.sqlite3"), "DATABASE_URL": "",
            "LOCAL_STATE_PATH": str(root / "state.json"), "SEED_DEMO_TENDERS": "false", "ALLOW_LOCAL_MODEL": "true",
            "FOUNDRY_ENDPOINT": "", "AZURE_STORAGE_ACCOUNT_URL": "", "INGEST_INTERVAL_SECONDS": "0", "SCREENING_INTERVAL_SECONDS": "0"})
        self.env.start()
        for fn in (main.settings, main.repository, main.runner, main.bidflow_service, main.screening_service):
            fn.cache_clear()
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.store = PortalStore(root / "portal.sqlite3")
        seed(self.store)
        self.model = Mock(return_value={"outcome": "clear", "findings": []})
        self.sanctions = SimpleNamespace(ensure=Mock(return_value=True), screen=Mock(return_value=None))
        self.service = BidflowService(self.store, {}, self.model, sanctions=self.sanctions)
        self.factory = patch.object(main, "bidflow_service", return_value=self.service)
        self.factory.start()
        self.rid = identifier("complete-proposal")
        self.path = f"/api/tenders/{self.rid}/workspace"

    def tearDown(self):
        self.factory.stop()
        self.client.__exit__(None, None, None)
        for fn in (main.settings, main.repository, main.runner, main.bidflow_service, main.screening_service):
            fn.cache_clear()
        self.env.stop()
        self.temp.cleanup()

    def view(self):
        response = self.client.get(self.path)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def action(self, action, role=supply.PREPARER, **extra):
        return self.client.post(f"{self.path}/{action}", json={"fingerprint": self.view()["fingerprint"],
            "role": role, "name": "Test officer", "note": "Reviewed test data only.", **extra})

    def test_selected_parts_link_to_named_suppliers_and_bad_alternatives_do_not_block(self):
        data = self.view()
        self.assertEqual(data["issues"], [])
        self.assertEqual(data["final_issues"], [])
        self.assertEqual(sum(p["purchased"] for p in data["plan"]["parts"]), 3)
        self.assertEqual(len(data["plan"]["options"]), 9)
        self.assertTrue(any(p["parent_id"] == "sensor-assembly" for p in data["plan"]["parts"]))
        selected = next(o for o in data["plan"]["options"] if o["part_id"] == "part-0" and o["supplier_id"] == "blocked")
        selected["selected"] = True
        response = self.client.put(self.path, json={"version": data["version"], "plan": data["plan"], "role": supply.PREPARER, "name": "Test"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(i["high"] and "Demo East" in i["message"] and "SIM-RAD" in i["message"] for i in response.json()["issues"]))
        self.assertEqual(self.action("prepare").status_code, 409)

    def test_plan_rejects_cycles_unknown_part_proof_from_other_bid_and_stale_writes(self):
        data = self.view()
        def save(plan, version=data["version"], role=supply.PREPARER):
            return self.client.put(self.path, json={"version": version, "plan": plan, "role": role, "name": "Test"})
        self.assertEqual(save(data["plan"], role="export_control_officer").status_code, 403)
        bad = json.loads(json.dumps(data["plan"]))
        bad["parts"][0]["parent_id"] = "part-0"
        self.assertEqual(save(bad).status_code, 422)
        bad = json.loads(json.dumps(data["plan"]))
        bad["options"][0]["part_id"] = "not-this-tender"
        self.assertEqual(save(bad).status_code, 422)
        bad = json.loads(json.dumps(data["plan"]))
        bad["options"][0]["licences"][0]["proof_ids"] = [identifier("submitted/proof/4")]
        self.assertEqual(save(bad).status_code, 422)
        saved = save(data["plan"])
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn("Demo East Components (fictional)", [s["name"] for s in saved.json()["inputs"]["suppliers"]])
        self.assertEqual(save(data["plan"]).status_code, 409)

    def test_handover_signoff_ai_recheck_and_human_release_are_separate_and_versioned(self):
        self.assertEqual(self.action("review", "export_control_officer").status_code, 409)
        self.assertEqual(self.action("prepare").status_code, 200)
        self.assertEqual(self.action("review").status_code, 403)
        self.assertEqual(self.action("release", "export_control_officer").status_code, 409)
        checked = self.action("review", "export_control_officer")
        self.assertEqual(checked.status_code, 200, checked.text)
        self.assertTrue(checked.json()["signed_off"])
        self.assertTrue(checked.json()["rechecked"])
        self.assertFalse(checked.json()["released"])
        self.assertEqual(self.action("release").status_code, 403)
        self.assertTrue(self.action("release", "export_control_officer").json()["released"])
        payload = self.model.call_args.args[1]
        self.assertNotIn("layers", payload)
        self.assertNotIn("SIMULATED unclassified review", json.dumps(payload))
        self.assertEqual(len(self.sanctions.screen.call_args_list), 6)  # three selected suppliers and their owners
        add_evidence(self.service, self.rid, {"kind": "other", "title": "New proof after review", "reference": "test/changed"}, "Test")
        self.assertTrue(self.view()["stale"])
        self.assertFalse(self.view()["released"])
        self.assertEqual(self.action("release", "export_control_officer").status_code, 409)

    def test_failed_or_incomplete_ai_and_unavailable_ban_lists_never_allow_release(self):
        self.action("prepare")
        for answer in ({"findings": []}, {"outcome": "clear", "findings": ["Part proof does not match"]}):
            self.model.return_value = answer
            data = self.action("review", "export_control_officer").json()
            self.assertFalse(data["rechecked"])
            self.assertEqual(self.action("release", "export_control_officer").status_code, 409)
        self.model.side_effect = RuntimeError("network unavailable")
        self.assertFalse(self.action("review", "export_control_officer").json()["rechecked"])
        self.model.reset_mock(side_effect=True)
        self.sanctions.ensure.return_value = False
        self.assertFalse(self.action("review", "export_control_officer").json()["rechecked"])
        self.model.assert_not_called()

    def test_partial_or_stale_ban_list_refresh_cannot_clear_final_review(self):
        self.action("prepare")
        self.sanctions.status = lambda: [{"loaded": True, "error": None}, {"loaded": True, "error": "Refresh failed; using cached list"}]
        data = self.action("review", "export_control_officer").json()
        self.assertFalse(data["rechecked"])
        self.assertTrue(any("could not be refreshed" in f for f in data["workflow"]["recheck"]["findings"]))
        self.model.assert_not_called()

    def test_edit_during_ai_check_cannot_release_an_outdated_record(self):
        self.action("prepare")
        def change_during_check(*_):
            add_evidence(self.service, self.rid, {"kind": "other", "title": "Concurrent edit", "reference": "test/concurrent"}, "Test")
            return {"outcome": "clear", "findings": []}
        self.model.side_effect = change_during_check
        self.assertEqual(self.action("review", "export_control_officer").status_code, 409)
        self.assertFalse(self.view()["released"])

    def test_supplier_followup_counts_dependencies_and_only_supplier_requests(self):
        data = self.client.get("/api/suppliers").json()["suppliers"]
        supplier = next(s for s in data if s["name"] == "Demo Fjord Power (fictional)")
        self.assertEqual(supplier["dependent_bids"], len({u["tender_id"] for u in supplier["uses"] if u["selected"] and u["stage"] != "submitted"}))
        self.assertTrue(any(r["tender_id"] == identifier("missing-licence") and "proof" in r["request"] for r in supplier["requests"]))
        self.assertFalse(any(r["tender_id"] == identifier("late-licence") for r in supplier["requests"]))  # our company's task, not theirs
        self.assertFalse(any(r["tender_id"] == identifier("submitted") for s in data for r in s["requests"]))
        blocked = next(s for s in data if s["name"] == "Demo East Components (fictional)")
        self.assertEqual(blocked["dependent_bids"], 1)
        self.assertGreater(blocked["alternative_bids"], 1)
        self.assertTrue(all(r["tender_id"] == identifier("banned-supplier") for r in blocked["requests"]))

    def test_unclassified_proof_upload_is_downloadable_scoped_and_invalidates_review(self):
        self.action("prepare")
        evidence = self.view()["proof"][0]["id"]
        content = b"SIMULATED unclassified proof for a named part and supplier. " * 10
        url = f"/api/tenders/{self.rid}/proof-files"
        params = {"evidence_id": evidence, "name": "proof.txt", "role": supply.PREPARER, "user": "Test"}
        response = self.client.post(url, params=params, content=content)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(response.json()["stale"])
        fid = response.json()["files"][0]["id"]
        file_url = f"/api/tenders/{self.rid}/proof-files/{fid}"
        self.assertEqual(self.client.get(file_url).content, content)
        self.assertEqual(self.client.get(file_url.replace(self.rid, identifier("submitted"))).status_code, 404)
        self.assertEqual(self.client.post(url, params={**params, "role": "export_control_officer"}, content=content).status_code, 403)
        self.assertEqual(self.client.post(url, params=params, content=b"NATO SECRET\n" + content).status_code, 422)
        self.assertEqual(self.client.post(url, params=params, content=b"x" * 2_000_001).status_code, 413)

    def test_compliance_can_return_work_and_submission_cannot_bypass_release(self):
        self.action("prepare")
        self.action("review", "export_control_officer")
        self.assertEqual(self.action("return", "export_control_officer").status_code, 200)
        self.assertFalse(self.view()["signed_off"])
        rid = identifier("approval")
        with self.store.connection() as db:
            db.execute("UPDATE bid_decision SET status = 'approved' WHERE rfp_id = ?", (rid,))
        result = self.client.post(f"/api/tenders/{rid}/advance", json={"role": "bid_director"})
        self.assertEqual(result.status_code, 409)
        self.assertIn("Compliance", result.json()["detail"])

    def test_supplier_permission_must_name_the_supplier_and_cover_delivery(self):
        data = self.view()
        option = next(o for o in data["plan"]["options"] if o["selected"] and o["supplier_id"] == "s1")
        permission = next(p for p in option["licences"] if p["holder"] == "supplier")
        permission["proof_ids"] = [identifier("complete-proposal/proof/5")]
        problems = supply.issues(data)
        self.assertTrue(any("attach current proof" in p["message"] and p["supplier_id"] == "s1" for p in problems))
        permission["proof_ids"] = [identifier("complete-proposal/proof/4")]
        permission["valid_until"] = (date.today() + timedelta(days=1)).isoformat()
        self.assertTrue(any(p["high"] and "before delivery" in p["message"] for p in supply.issues(data)))

    def test_possible_ban_match_blocks_final_check_without_sending_to_ai(self):
        self.action("prepare")
        self.sanctions.screen.return_value = "Possible company match"
        data = self.action("review", "export_control_officer").json()
        self.assertFalse(data["rechecked"])
        self.assertTrue(any("ban-list match" in f for f in data["workflow"]["recheck"]["findings"]))
        self.model.assert_not_called()

    def test_final_business_approval_then_stage_submission_preserve_compliance_release(self):
        self.rid = identifier("approval")
        self.path = f"/api/tenders/{self.rid}/workspace"
        with self.store.connection() as db:
            db.execute("UPDATE bid_decision SET status = 'approved' WHERE rfp_id = ? AND code != 'submission-approval'", (self.rid,))
        self.assertEqual(self.action("prepare").status_code, 200)
        self.assertTrue(self.action("review", "export_control_officer").json()["rechecked"])
        self.assertTrue(self.action("release", "export_control_officer").json()["released"])
        decision = self.client.post(f"/api/tenders/{self.rid}/decisions/submission-approval", json={"action": "approve", "role": "bid_director", "name": "Test", "note": "Business approval for simulated bid only."})
        self.assertEqual(decision.status_code, 200, decision.text)
        self.assertTrue(self.view()["released"])
        self.assertEqual(self.client.post(f"/api/tenders/{self.rid}/advance", json={"role": "export_control_officer"}).status_code, 403)
        result = self.client.post(f"/api/tenders/{self.rid}/advance", json={"role": "bid_director"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["stage"], "submitted")
        self.assertTrue(self.view()["released"])
        self.assertFalse(self.view()["stale"])

    def test_removed_proof_does_not_leave_uneditable_permission_links(self):
        evidence = identifier("complete-proposal/proof/4")
        before = self.view()
        result = self.client.delete(f"/api/tenders/{self.rid}/evidence/{evidence}", params={"role": supply.PREPARER, "user": "Test"})
        self.assertEqual(result.status_code, 200, result.text)
        data = self.view()
        self.assertEqual(data["version"], before["version"] + 1)
        self.assertFalse(any(evidence in lic["proof_ids"] for o in data["plan"]["options"] for lic in o["licences"]))
        saved = self.client.put(self.path, json={"version": data["version"], "plan": data["plan"], "role": supply.PREPARER, "name": "Test"})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertTrue(any("attach current proof" in i["message"] for i in saved.json()["issues"]))
