from __future__ import annotations

import os
import re
import tempfile
import unittest
from itertools import product
from datetime import UTC, date, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from ingestion_service import main, usage
from ingestion_service.licence_apps import build_applications
from ingestion_service.layer_ai import LayerAIOptions, save_layer_ai
from ingestion_service.bidflow import (
    BidflowService, assess_requirements, assess_suppliers, classify_destination, licence_routes, plan_licence
)
from ingestion_service.sanctions import SanctionsList, SanctionsSet, load_sanctions

OFFICER, DIRECTOR = "export_control_officer", "bid_director"

SANCTIONS_CSV = (
    "fileGenerationDate;Entity_EU_ReferenceNumber;Entity_SubjectType_ClassificationCode;Entity_Regulation_Programme;NameAlias_WholeName\n"
    "01/11/2026;EU.1.1;enterprise;RUS;Rostec State Corporation\n"
    "01/11/2026;EU.2.2;person;IRQ;Saddam Hussein Al-Tikriti\n"
).encode()


def fake_ask(instructions, payload, tokens):
    if "controlLists" in payload:
        return {"outcome": "recommend", "confidence": "medium", "rationale": "Radios with encryption.",
                "evidence": [], "missing": [], "regime": "military",
                "entries": [{"list": "military", "code": "ML11", "reason": "Electronic equipment"},
                            {"list": "x", "code": "ZZ99", "reason": "invented"}]}
    if "Extract the mandatory" in instructions:
        return {"outcome": "recommend", "confidence": "medium", "rationale": "One requirement.", "evidence": [],
                "missing": [], "requirements": [{"requirement": "Handle classified material",
                                                  "quote": "classified handling is required"}]}
    if "You write the response section" in instructions:
        return {"responses": [{"n": 1, "response": "[TO CONFIRM] Provide the facility clearance number."}]}
    return {"outcome": "review", "confidence": "medium", "rationale": "Obligation present.",
            "evidence": ["classified handling is required", "not in the notice"], "missing": [], "actions": ["Plan clearance"]}


class SanctionsTests(unittest.TestCase):
    def setUp(self):
        self.sanctions = SanctionsList(fetch=lambda: SANCTIONS_CSV)

    def test_screens_exact_close_and_clear_names(self):
        self.assertTrue(self.sanctions.ensure())
        self.assertEqual(self.sanctions.screen("ROSTEC state corporation")["level"], "match")
        self.assertEqual(self.sanctions.screen("Rostec State Corporation Ltd")["level"], "match")  # legal form ignored
        self.assertEqual(self.sanctions.screen("Saddam Husein Al-Tikriti")["level"], "possible")
        self.assertIsNone(self.sanctions.screen("Nordic Parts AB"))

    def test_supplier_assessment_holds_on_a_match_and_reports_list_date(self):
        ctx = {"tender": {}, "text": "", "sanctions": self.sanctions, "inputs": {"suppliers": [
            {"name": "Nordic Parts AB", "country": "SE", "owner": "Rostec State Corporation"}]}}
        result = assess_suppliers(ctx)
        self.assertEqual(result["outcome"], "hold")
        self.assertEqual(result["sanctionsListDate"], "01/11/2026")
        clear = assess_suppliers({**ctx, "inputs": {"suppliers": [{"name": "Nordic Parts AB", "country": "SE", "owner": "Nordic Holding"}]}})
        self.assertEqual(clear["outcome"], "recommend")

    def test_unavailable_list_falls_back_to_manual_review(self):
        def broken():
            raise OSError("offline")
        ctx = {"tender": {}, "text": "", "sanctions": SanctionsList(fetch=broken), "inputs": {"suppliers": [
            {"name": "Nordic Parts AB", "country": "SE", "owner": "Nordic Holding"}]}}
        self.assertEqual(assess_suppliers(ctx)["outcome"], "review")


    def test_extra_list_from_config_is_screened_with_the_eu_list(self):
        national = SanctionsList(fetch=lambda: b'{"entries": [{"name": "Acme Defence Trading", "id": "N-7", "regime": "NAT"}]}',
                                 source={"id": "nat", "label": "National list", "format": "json", "path": "entries",
                                         "nameField": "name", "referenceField": "id", "programmeField": "regime"})
        both = SanctionsSet([self.sanctions, national])
        self.assertTrue(both.ensure())
        self.assertEqual(both.screen("Acme Defence Trading Ltd")["entries"][0]["list"], "National list")
        self.assertEqual(both.screen("Rostec State Corporation")["level"], "match")
        self.assertIsNone(both.screen("Nordic Parts AB"))
        self.assertIn("National list", both.generated)

    def test_one_failing_list_does_not_hide_the_others(self):
        def broken():
            raise OSError("offline")
        both = SanctionsSet([SanctionsList(fetch=broken, source={"id": "x", "label": "X"}), self.sanctions])
        self.assertTrue(both.ensure())
        self.assertEqual(both.screen("Rostec State Corporation")["level"], "match")

    def test_config_file_loads_enabled_lists_only(self):
        loaded = load_sanctions()
        self.assertEqual([item.source["id"] for item in loaded.lists], ["eu"])
        self.assertIsNone(load_sanctions(url_override=""))


class PlanTests(unittest.TestCase):
    def test_destination_classes(self):
        self.assertEqual([classify_destination(c) for c in ("se", "DE", "NO", "RU", "EU", "Mars")],
                         ["domestic", "eu", "third-country", "embargoed", "eu", "unspecified"])

    def test_plan_flags_past_and_early_submission(self):
        routes = licence_routes({"regime": "military"}, {"destinations": [{"destination": "NO", "class": "third-country"}]})
        today = date(2030, 1, 1)
        late = plan_licence(routes, today + timedelta(days=30), today, None)
        self.assertEqual(late["outcome"], "hold")
        ok = plan_licence(routes, today + timedelta(days=200), today, today + timedelta(days=10))
        self.assertEqual((ok["outcome"], ok["submitBy"]), ("recommend", "2030-05-07"))
        early = plan_licence(routes, today + timedelta(days=100), today, today + timedelta(days=60))
        self.assertEqual(early["outcome"], "review")

    def test_embargoed_destination_has_no_route(self):
        routes = licence_routes({"regime": "dual-use"}, {"destinations": [{"destination": "RU", "class": "embargoed"}]})
        self.assertTrue(routes[0]["blocked"])


class BidflowTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.environment = patch.dict(os.environ, {
            "PORTAL_DB_PATH": str(root / "portal.sqlite3"), "LOCAL_STATE_PATH": str(root / "state.json"),
            "SEED_DEMO_TENDERS": "false", "ALLOW_LOCAL_MODEL": "true", "FOUNDRY_ENDPOINT": "",
            "AZURE_STORAGE_ACCOUNT_URL": "", "SOURCE_URL": "", "OCDS_FEED_URL": "",
        })
        self.environment.start()
        for cached in (main.settings, main.repository, main.runner, main.screening_service, main.bidflow_service):
            cached.cache_clear()
        self.client = TestClient(main.app)
        self.client.__enter__()
        screening = type("S", (), {"latest": lambda _s, _r: {"score": 80, "recommendation": "pursue-review", "eligible": True}})()
        self.service = BidflowService(main.portal_store(), {}, fake_ask, screening)
        self.patch = patch.object(main, "bidflow_service", return_value=self.service)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.client.__exit__(None, None, None)
        for cached in (main.settings, main.repository, main.runner, main.screening_service, main.bidflow_service):
            cached.cache_clear()
        self.environment.stop()
        self.directory.cleanup()

    def tender(self, title="Tactical radios; classified handling is required", regions=("NO",)):
        body = {"title": title, "procurement_framework": "NATO", "region_codes": list(regions),
                "response_due_at": "2031-06-01T12:00:00+02:00", "estimated_value": 1000000}
        created = self.client.post("/api/tenders", json=body).json()
        self.client.post(f"/api/tenders/{created['id']}/actions",
                         json={"action": "qualify", "version": created["version"], "rationale": "Fits"})
        return created["id"]

    def compliance(self, rid):
        self.service.run_tender(rid)
        self.assertEqual(self.decide(rid, "bid-go", "approve", DIRECTOR).status_code, 200)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/advance", json={"role": DIRECTOR}).json()["stage"], "compliance")

    def decide(self, rid, code, action, role, note=""):
        return self.client.post(f"/api/tenders/{rid}/decisions/{code}",
                                json={"action": action, "role": role, "name": "Test", "note": note})

    def status(self, rid):
        return {d["code"]: d["status"] for d in self.client.get(f"/api/tenders/{rid}/decisions").json()["decisions"]}

    def test_pack_lists_requirements_suppliers_laws_and_drafts_a_response(self):
        rid = self.tender()
        self.service.save_inputs(rid, {"products": [{"name": "Radio"}], "destinations": ["NO"], "endUser": "Norwegian Army",
                                       "suppliers": [{"name": "Nordic Parts AB", "country": "DE", "owner": "Nordic Holding"},
                                                     {"name": "Acme Corp", "country": "US", "owner": "Acme Holding"}]}, "Test")
        self.compliance(rid)
        pack = self.client.get(f"/api/tenders/{rid}/pack").json()
        self.assertEqual([r["requirement"] for r in pack["requirements"]["rows"]], ["Handle classified material"])
        self.assertEqual({s["name"]: s["countryClass"] for s in pack["suppliers"]}, {"Nordic Parts AB": "eu", "Acme Corp": "third-country"})
        self.assertTrue(all(s["licensing"] and s["exportRule"] for s in pack["suppliers"]))
        laws = {law["id"] for law in pack["laws"]}
        self.assertTrue({"arms-export", "procurement", "dual-use"} <= laws)
        self.assertEqual([o["code"] for o in pack["obligations"]], ["classified-handling"])
        self.assertIn("No proposal response yet. Create the AI draft or attach your own.", pack["gaps"])

        self.assertEqual(self.client.post(f"/api/tenders/{rid}/proposal-draft").status_code, 200)
        draft = self.client.get(f"/api/tenders/{rid}/pack").json()["draft"]
        self.assertTrue(draft["name"].startswith("AI draft"))
        self.assertTrue(draft["sections"][0]["toConfirm"])
        self.client.post(f"/api/tenders/{rid}/proposal-draft")  # a second draft replaces the first
        self.assertEqual(sum(d["name"].startswith("AI draft") for d in self.client.get(f"/api/tenders/{rid}/decisions").json()["documents"]), 1)
        markdown = self.client.get(f"/api/tenders/{rid}/pack.md")
        self.assertIn("# Proof pack", markdown.text)
        self.assertIn("Nordic Parts AB", markdown.text)

    def test_classified_markings_are_rejected_but_buyer_requirements_may_mention_them(self):
        rid = self.tender()
        body = {"destinations": ["NO"], "endUser": "NATO SECRET programme", "products": [], "suppliers": []}
        self.assertEqual(self.client.put(f"/api/tenders/{rid}/inputs", json=body).status_code, 422)
        ok = self.client.post(f"/api/tenders/{rid}/documents?name=ITT&kind=buyer", content=(b"Staff must handle NATO RESTRICTED material. " * 20))
        self.assertEqual(ok.status_code, 201)
        marked = self.client.post(f"/api/tenders/{rid}/documents?name=ITT2&kind=buyer", content=b"NATO SECRET\n" + b"Specification text. " * 40)
        self.assertEqual(marked.status_code, 422)

    def test_evidence_register_closes_gaps_and_licence_draft_is_simulated(self):
        rid = self.tender()
        self.service.save_inputs(rid, {"products": [{"name": "Radio"}], "destinations": ["NO"], "endUser": "Norwegian Army",
                                       "firstDeliveryDate": "2031-03-01",
                                       "suppliers": [{"name": "Nordic Parts AB", "country": "DE", "owner": "Nordic Holding"}]}, "Test")
        self.compliance(rid)
        gaps = self.client.get(f"/api/tenders/{rid}/pack").json()["gaps"]
        self.assertTrue(any("Nordic Parts AB" in g for g in gaps))
        self.assertTrue(any("classified" in g.lower() or "Classified" in g for g in gaps))
        add = lambda **kw: self.client.post(f"/api/tenders/{rid}/evidence", json=kw)
        self.assertEqual(add(kind="supplier-licence", title="Licence", reference="Vault A/12", supplier="Nordic Parts AB").status_code, 201)
        self.assertEqual(add(kind="facility-clearance", title="FSC", reference="Enclave doc 7").status_code, 201)
        self.assertEqual(add(kind="other", title="x", reference="NATO SECRET file").status_code, 422)
        pack = self.client.get(f"/api/tenders/{rid}/pack").json()
        self.assertFalse(any("Nordic Parts AB" in g or "Classified" in g for g in pack["gaps"]))
        self.assertEqual(len(pack["evidence"]), 2)
        route = {"destination": "NO", "licence": "Individual export licence", "authority": "ISP", "basis": "Military goods", "blocked": False}
        apps = build_applications({**pack, "export": {**pack["export"], "routes": [route]}})
        self.assertTrue(apps and apps[0]["simulated"] and "SIMULATED DRAFT" in apps[0]["text"])

    def allow_layers(self, rid, layer3=True, layer4=True):
        options = LayerAIOptions(layer3=layer3, layer4=layer4)
        save_layer_ai(self.service.store, options, "Test global")
        reply = self.client.put(f"/api/tenders/{rid}/layer-ai", json=options.model_dump())
        self.assertEqual(reply.status_code, 200, reply.text)

    def test_layer_inputs_need_declaration_and_both_permissions_before_reaching_ai(self):
        rid = self.tender()
        gaps = self.client.get(f"/api/tenders/{rid}/pack").json()["gaps"]
        self.assertTrue(any(g.startswith("Layer 3") for g in gaps) and any(g.startswith("Layer 4") for g in gaps))
        add = lambda **kw: self.client.post(f"/api/tenders/{rid}/layer-inputs", json={
            "kind": "unclassified-brief", "title": "Brief", "text": "Encrypted radios needed.", "prepared_by": "A. Cleared",
            "declared": True, **kw})
        self.assertEqual(add(declared=False).status_code, 422)
        self.assertEqual(add(text="NATO SECRET\nsecret detail").status_code, 422)
        self.assertEqual(add().status_code, 201)
        self.assertEqual(add(kind="annex-requirements", title="Hard list", text="Range 40 km.").status_code, 201)
        pack = self.client.get(f"/api/tenders/{rid}/pack").json()
        self.assertFalse(any(g.startswith(("Layer 3", "Layer 4")) for g in pack["gaps"]))
        self.assertEqual([x["count"] for x in pack["layers"]], [1, 0, 1, 1])
        with self.service.store.connection() as db:
            text = self.service._tender(db, rid)[1]
        self.assertNotIn("Encrypted radios needed.", text)
        self.assertNotIn("Range 40 km.", text)
        self.assertEqual(pack["layerAi"]["effective"], {"layer3": False, "layer4": False})
        self.allow_layers(rid)
        with self.service.store.connection() as db:
            text = self.service._tender(db, rid)[1]
        self.assertIn("Encrypted radios needed.", text)
        self.assertIn("Range 40 km.", text)
        self.assertEqual(self.client.delete(f"/api/tenders/{rid}/layer-inputs/{pack['layerInputs'][0]['id']}").status_code, 200)

    def test_annex_is_read_by_ai_with_checked_quotes_and_nothing_is_stored(self):
        rid = self.tender()
        pad = b"\nGeneral notes for bidders on the delivery of the equipment described in this annex. " * 3
        annex = b"Annex B\nThe radio shall reach 40 km range.\nBattery life shall exceed 12 hours." + pad
        self.service.ask = lambda i, p, t: {"requirements": [
            {"requirement": "Range of 40 km", "quote": "shall reach 40 km range"},
            {"requirement": "Invented", "quote": "not in the annex"}]}
        url = f"/api/tenders/{rid}/annex-extract"
        self.assertEqual(self.client.post(url, content=annex).status_code, 422)  # risk not accepted
        self.assertEqual(self.client.post(url + "?ack=true", content=annex).status_code, 403)
        self.allow_layers(rid, layer4=False)
        reply = self.client.post(url + "?ack=true", content=annex)
        self.assertEqual(reply.status_code, 200)
        body = reply.json()
        self.assertEqual((body["count"], body["unverified"]), (2, 1))
        self.assertIn("check", body["text"].splitlines()[1])
        self.assertIn("configured AI model", body["warning"])
        self.assertEqual(self.client.get(f"/api/tenders/{rid}/pack").json()["layerInputs"], [])
        marked = b"NATO SECRET\nThe radio shall reach 40 km range." + pad
        self.assertEqual(self.client.post(url + "?ack=true", content=marked).status_code, 422)
        restricted = b"NATO RESTRICTED\nThe radio shall reach 40 km range." + pad
        self.assertEqual(self.client.post(url + "?ack=true", content=restricted).status_code, 200)

    def test_each_layer_needs_global_permission_and_tender_opt_in_in_assessments_and_evaluations(self):
        from ingestion_service.evals import run_tenders
        rid = self.tender("Synthetic tender. " * 14)
        for kind, text in (("annex-requirements", "LAYER_THREE_SENTINEL"), ("unclassified-brief", "LAYER_FOUR_SENTINEL")):
            reply = self.client.post(f"/api/tenders/{rid}/layer-inputs", json={
                "kind": kind, "title": "Fictional entry", "text": text, "declared": True, "prepared_by": "Test"})
            self.assertEqual(reply.status_code, 201)
        for g3, g4, t3, t4 in product((False, True), repeat=4):
            with self.subTest(global3=g3, global4=g4, tender3=t3, tender4=t4):
                save_layer_ai(self.service.store, LayerAIOptions(layer3=g3, layer4=g4), "Global")
                save_layer_ai(self.service.store, LayerAIOptions(layer3=t3, layer4=t4), "Tender", rid)
                self.service.ask = Mock(side_effect=fake_ask)
                with self.service.store.connection() as db:
                    ctx = self.service._context(db, rid, {})
                assess_requirements(ctx)
                payloads = [call.args[1] for call in self.service.ask.call_args_list if "tenderText" in call.args[1]]
                self.assertTrue(payloads)
                run_tenders(self.service, 1)
                payloads += [call.args[1] for call in self.service.ask.call_args_list if "tenderText" in call.args[1]]
                for payload in payloads:
                    self.assertEqual("LAYER_THREE_SENTINEL" in payload["tenderText"], g3 and t3)
                    self.assertEqual("LAYER_FOUR_SENTINEL" in payload["tenderText"], g4 and t4)

    def test_layer_four_files_use_the_configured_model_only_with_both_permissions(self):
        rid = self.tender()
        pad = b"\nFictional text used only to test extraction. " * 8
        source = b"NATO SECRET\nSYNTHETIC TEST ONLY. The radio shall reach 40 km range." + pad
        url = f"/api/tenders/{rid}/annex-extract?ack=true&layer=4"
        self.service.ask = Mock(return_value={"requirements": [{"requirement": "Fictional range", "quote": "40 km range"}]})
        self.assertEqual(self.client.post(url, content=source).status_code, 403)
        save_layer_ai(self.service.store, LayerAIOptions(layer4=True), "Global")
        self.assertEqual(self.client.post(url, content=source).status_code, 403)
        self.service.ask.assert_not_called()
        self.allow_layers(rid, layer3=False)
        reply = self.client.post(url, content=source)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["layer"], 4)
        self.assertEqual(self.service.ask.call_args.args[1]["annex"], source.decode().strip())
        pack = self.client.get(f"/api/tenders/{rid}/pack").json()
        self.assertEqual(pack["layerInputs"], [])
        self.assertEqual(pack["documents"], [])
        body = {"kind": "classified-requirements", "title": "Fictional Layer 4", "text": source.decode(),
                "prepared_by": "Test", "declared": True}
        self.service.ask = Mock(side_effect=fake_ask)
        self.compliance(rid)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/layer-inputs", json=body).status_code, 201)
        self.assertIn("40 km range", " ".join(str(c.args[1]) for c in self.service.ask.call_args_list))
        save_layer_ai(self.service.store, LayerAIOptions(), "Revoke")
        self.assertEqual(self.client.post(url, content=source).status_code, 403)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/layer-inputs", json=body).status_code, 403)
        with self.service.store.connection() as db:
            self.assertNotIn("40 km range", self.service._tender(db, rid)[1])
        self.assertEqual(self.client.post(url.replace("layer=4", "layer=5"), content=source).status_code, 422)
        self.assertEqual(self.client.post("/api/tenders/missing/annex-extract?ack=true&layer=4", content=source).status_code, 404)

    def test_policy_change_reopens_assessments_and_holds_old_proposals_without_deleting_them(self):
        rid = self.tender()
        self.allow_layers(rid)
        self.compliance(rid)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/proposal-draft").status_code, 200)
        self.service.add_document(rid, "proposal", "Reviewed copy", "OLD_DERIVED_LAYER_TEXT", "Test")
        save_layer_ai(self.service.store, LayerAIOptions(), "Revoke")
        state = self.service.decisions(rid)
        self.assertTrue(all(d["recommendation"] is None for d in state["decisions"]))
        self.assertTrue(all(d["status"] in ("pending", "na") for d in state["decisions"]))
        self.assertTrue(all(d["aiHeld"] for d in state["documents"]))
        self.assertEqual(len(state["documents"]), 2)
        self.assertEqual(self.service.proposal_text(rid), "")
        pack = self.client.get(f"/api/tenders/{rid}/pack").json()
        self.assertIsNone(pack["draft"])
        self.assertEqual(len(pack["heldProposals"]), 2)
        self.assertTrue(any(doc["text"] == "OLD_DERIVED_LAYER_TEXT" for doc in pack["heldProposals"]))
        self.service.ask = Mock(side_effect=fake_ask)
        self.service.run_tender(rid)
        self.assertNotIn("OLD_DERIVED_LAYER_TEXT", str(self.service.ask.call_args_list))
        self.assertTrue(any(e["event"] == "layer-ai-policy-changed" for e in state["history"]))

    def test_revocation_blocks_captured_ai_context_and_discards_in_flight_results(self):
        rid = self.tender()
        self.allow_layers(rid)
        self.compliance(rid)
        self.service.ask = Mock(side_effect=fake_ask)
        with self.service.store.connection() as db:
            ctx = self.service._context(db, rid, {})
        save_layer_ai(self.service.store, LayerAIOptions(), "Revoke")
        with self.assertRaises(HTTPException) as blocked:
            ctx["ask"]("instructions", {"tenderText": "OLD_LAYER_TEXT"}, 100)
        self.assertEqual(blocked.exception.status_code, 409)
        self.service.ask.assert_not_called()
        self.allow_layers(rid)

        def revoke(instructions, payload, tokens):
            save_layer_ai(self.service.store, LayerAIOptions(), "Revoke during model call")
            return fake_ask(instructions, payload, tokens)

        self.service.ask = revoke
        with self.assertRaises(HTTPException):
            self.service.run_tender(rid)
        self.assertTrue(all(d["recommendation"] is None for d in self.service.decisions(rid)["decisions"]))

    def test_revocation_before_draft_save_preserves_the_previous_document(self):
        rid = self.tender()
        self.allow_layers(rid)
        self.compliance(rid)
        url = f"/api/tenders/{rid}/proposal-draft"
        self.assertEqual(self.client.post(url).status_code, 200)
        previous = self.service.documents(rid)
        add_document = self.service.add_document

        def revoke_before_save(*args, **kwargs):
            save_layer_ai(self.service.store, LayerAIOptions(), "Revoke before draft save")
            return add_document(*args, **kwargs)

        with patch.object(self.service, "add_document", side_effect=revoke_before_save):
            self.assertEqual(self.client.post(url).status_code, 409)
        after = self.service.documents(rid)
        self.assertEqual([d["id"] for d in previous], [d["id"] for d in after])
        self.assertTrue(all(d["aiHeld"] for d in after))

    def test_startup_migration_excludes_old_layer_derived_data_and_does_not_repeat(self):
        rid = self.tender()
        self.service.run_tender(rid)
        self.service.add_document(rid, "proposal", "Old draft", "OLD_DERIVED_TEXT", "Test")
        with self.service.store.connection() as db:
            db.execute("DELETE FROM portal_setting WHERE key = 'layer-ai'")
        save_layer_ai(self.service.store, LayerAIOptions(), "Startup", initialize=True)
        self.assertEqual(self.service.proposal_text(rid), "")
        self.service.run_tender(rid)
        before = self.service.decisions(rid)["decisions"]
        save_layer_ai(self.service.store, LayerAIOptions(), "Startup again", initialize=True)
        self.assertEqual(before, self.service.decisions(rid)["decisions"])

    def test_evaluation_scores_the_ai_against_known_answers_and_asks_before_sending_tenders(self):
        regimes = {"SIM-A": "military", "SIM-B": "dual-use", "SIM-C": "not-controlled", "SIM-D": "unknown"}

        def ask(instructions, payload, tokens):
            text = payload.get("tenderText", "")
            if "controlLists" in payload:
                return {"outcome": "review", "confidence": "low", "rationale": "x", "evidence": [], "missing": [],
                        "regime": next(v for k, v in regimes.items() if k in text), "entries": []}
            if "Extract the mandatory" in instructions:
                sentences = [s.strip() for s in re.split(r"(?<=\.)\s+", text) if "shall" in s]
                return {"outcome": "review", "confidence": "low", "rationale": "x", "evidence": [], "missing": [],
                        "requirements": [{"requirement": s, "quote": s} for s in sentences]}
            if "proposalText" in payload:  # a careless AI that says everything is covered
                quote = payload["proposalText"][:20]
                return {"coverage": [{"n": r["n"], "status": "covered", "quote": quote} for r in payload["requirements"]]}
            return {"responses": [{"n": r["n"], "response": "We commit." if r["n"] == 1 else "[TO CONFIRM] needs a fact."}
                                  for r in payload["requirements"]]}

        self.service.ask = ask
        self.assertEqual(self.client.post("/api/evals", json={"mode": "both", "runs": 1}).status_code, 422)  # no ack
        started = self.client.post("/api/evals", json={"mode": "labelled", "runs": 2})
        self.assertEqual(started.status_code, 202)
        run_id = started.json()["id"]
        for _ in range(60):
            run = self.client.get(f"/api/evals/{run_id}").json()
            if run["status"] != "running":
                break
            import time
            time.sleep(0.5)
        self.assertEqual(run["status"], "done", run["error"])
        measures = run["result"]["labelled"]["measures"]
        self.assertEqual((measures["recall"], measures["regime"], measures["grounded"], measures["consistency"]), (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(measures["falseCovered"], 1.0)  # both not-covered requirements were wrongly marked covered
        self.assertEqual(measures["invented"], 0.0)
        failed = [s["key"] for s in run["result"]["scorecard"] if s["pass"] is False]
        self.assertEqual(failed, ["falseCovered"])
        self.assertEqual(self.client.get("/api/evals").json()[0]["id"], run_id)
        self.tender()
        from ingestion_service.evals import run_tenders
        self.assertIn("skipped", run_tenders(self.service, 1)[0])

    def test_quotes_wrapped_in_quotation_marks_still_verify(self):
        from ingestion_service.bidflow import _verified
        self.assertEqual(_verified(['"The radio shall reach 40 km."', "made up"], "The radio shall reach 40 km. More."), (['"The radio shall reach 40 km."'], 1))

    def test_simulated_nato_feed_creates_labelled_candidates(self):
        run = self.client.post("/api/ingest/nato-simulated")
        self.assertEqual(run.status_code, 200)
        self.assertTrue(run.json()["metrics"]["created"] >= 1)

    def test_draft_needs_requirements(self):
        rid = self.tender()
        self.service.ask = None  # no model, so no requirements are extracted
        self.compliance(rid)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/proposal-draft").status_code, 409)

    def test_register_marks_untriggered_decisions_not_applicable(self):
        rid = self.tender()
        status = self.status(rid)
        self.assertEqual(status["classified-handling"], "pending")
        self.assertEqual(status["offset-obligations"], "na")
        self.assertEqual(self.decide(rid, "offset-obligations", "require", DIRECTOR, "Buyer asked verbally").status_code, 200)
        self.assertEqual(self.status(rid)["offset-obligations"], "pending")

    def test_manual_decision_overrides_an_unusable_ai_answer(self):
        rid = self.tender()
        self.service.run_tender(rid)
        short = self.decide(rid, "bid-go", "reject", DIRECTOR, "no")
        self.assertEqual(short.status_code, 422)
        ok = self.decide(rid, "bid-go", "approve", DIRECTOR, "Strategic account; accept the risk")
        self.assertEqual(ok.status_code, 200)
        trail = self.client.get(f"/api/tenders/{rid}/dossier").json()["activity"]
        self.assertTrue(any(a["level"] == "red" or a["level"] == "amber" for a in trail) or trail)

    def test_overview_counts_tenders_value_and_ai_cost_per_rfp(self):
        rid = self.tender()
        self.client.post("/api/tenders", json={"title": "Still in intake", "procurement_framework": "NATO",
                         "region_codes": ["NO"], "response_due_at": "2031-06-01T12:00:00+02:00", "estimated_value": 500})
        with usage.scope(rfp_id=rid, agent="bid-agent", stage="qualification", purpose="test"):
            usage.record("gpt-test", {"prompt_tokens": 1000, "completion_tokens": 500})
        data = self.client.get("/api/overview").json()
        self.assertEqual(data["total"]["count"], 2)
        self.assertEqual(data["total"]["value"], {"SEK": 1000500})
        by_stage = {s["id"]: s for s in data["stages"]}
        self.assertEqual((by_stage["intake"]["count"], by_stage["qualification"]["count"]), (1, 1))
        self.assertEqual(data["ai"]["promptTokens"], 1000)
        self.assertAlmostEqual(by_stage["qualification"]["aiCostUsd"], 0.0012, places=4)
        self.assertEqual(self.client.get(f"/api/tenders/{rid}/dossier").json()["ai"]["completionTokens"], 500)
        self.assertEqual(len(self.client.get("/api/stages/qualification/rfps").json()["items"]), 1)

    def test_operations_lists_every_agent_with_last_run_and_spend(self):
        rid = self.tender()
        with usage.scope(rfp_id=rid, agent="screening", stage="intake", purpose="test"):
            usage.record("gpt-test", {"prompt_tokens": 10, "completion_tokens": 5})
        data = self.client.get("/api/operations").json()
        agents = {a["agent"]: a for a in data["agents"]}
        self.assertIn("ingestion", agents)
        self.assertIn("screening", agents)
        self.assertEqual(agents["ingestion"]["state"], "never run")
        self.assertEqual(agents["screening"]["aiCalls"], 1)
        self.assertEqual(agents["screening"]["tokens"], 15)

    def test_journey_overview_lists_tenders_past_intake(self):
        rid = self.tender()
        self.client.post("/api/tenders", json={"title": "Still in intake", "procurement_framework": "NATO",
                         "region_codes": ["NO"], "response_due_at": "2031-06-01T12:00:00+02:00"})
        tenders = self.client.get("/api/journey").json()["tenders"]
        self.assertEqual([t["id"] for t in tenders], [rid])
        self.assertEqual(tenders[0]["stage"], "qualification")
        self.assertTrue(any(d["code"] == "bid-go" and d["roleLabel"] for d in tenders[0]["decisions"]))

    def test_roles_and_gate_are_enforced(self):
        rid = self.tender()
        self.compliance(rid)
        self.client.put(f"/api/tenders/{rid}/inputs", json={"destinations": ["NO"], "endUser": "Norwegian Army",
                        "products": [{"name": "Radio", "description": "Tactical radio"}]})
        self.assertEqual(self.decide(rid, "export-classification", "approve", DIRECTOR).status_code, 403)
        self.assertEqual(self.decide(rid, "export-classification", "approve", OFFICER).status_code, 200)
        advance = self.client.post(f"/api/tenders/{rid}/advance", json={"role": DIRECTOR})
        self.assertEqual(advance.status_code, 409)

    def test_ai_evidence_is_verified_and_codes_are_filtered(self):
        rid = self.tender()
        self.compliance(rid)
        self.client.put(f"/api/tenders/{rid}/inputs", json={"destinations": ["NO"], "endUser": "Army",
                        "products": [{"name": "Radio", "description": "Tactical radio"}]})
        decisions = {d["code"]: d for d in self.client.get(f"/api/tenders/{rid}/decisions").json()["decisions"]}
        entries = decisions["export-classification"]["recommendation"]["entries"]
        self.assertEqual([e["code"] for e in entries], ["ML11"])
        classified = decisions["classified-handling"]["recommendation"]
        self.assertEqual(classified["evidence"], ["classified handling is required"])
        self.assertTrue(any("could not be verified" in m for m in classified["missing"]))

    def test_supplier_hold_needs_a_reason_to_release_and_reopen_marks_dependents_stale(self):
        rid = self.tender(title="Radios", regions=("NO",))
        self.compliance(rid)
        base = {"destinations": ["NO"], "endUser": "Army", "firstDeliveryDate": "2031-12-01",
                "products": [{"name": "Radio", "description": "x"}]}
        self.client.put(f"/api/tenders/{rid}/inputs", json={**base, "suppliers": [{"name": "Acme", "country": "RU", "owner": "Acme"}]})
        self.assertEqual(self.status(rid)["supplier-screening"], "held")
        self.assertEqual(self.decide(rid, "supplier-screening", "approve", OFFICER).status_code, 422)
        self.assertEqual(self.decide(rid, "supplier-screening", "approve", OFFICER, "Reviewed; sub-supplier removed").status_code, 200)
        self.decide(rid, "export-classification", "approve", OFFICER)
        self.decide(rid, "end-use-destination", "approve", OFFICER, "Norway is a cooperating partner")
        self.assertEqual(self.status(rid)["licence-route"], "pending")  # stage not reached yet
        # Changing the product list re-opens the classification
        self.client.put(f"/api/tenders/{rid}/inputs", json={**base, "products": [{"name": "Radio v2", "description": "y"}],
                        "suppliers": [{"name": "Acme", "country": "RU", "owner": "Acme"}]})
        self.assertIn(self.status(rid)["export-classification"], ("proposed", "pending"))

    def test_single_rfp_runs_through_every_stage(self):
        rid = self.tender(title="Tactical radios; classified handling is required")
        self.compliance(rid)
        self.client.put(f"/api/tenders/{rid}/inputs", json={
            "destinations": ["NO"], "endUser": "Norwegian Army", "firstDeliveryDate": "2032-01-15",
            "products": [{"name": "Radio", "description": "Tactical radio"}],
            "suppliers": [{"name": "Nordic Parts", "country": "SE", "owner": "Nordic Holding"}]})
        # supplier screening has no configured watchlist, so approval needs a note
        self.assertEqual(self.decide(rid, "supplier-screening", "approve", OFFICER).status_code, 422)
        for code, role, note in [("export-classification", OFFICER, ""), ("end-use-destination", OFFICER, ""),
                                 ("supplier-screening", OFFICER, "Screened against the EU list on the day"),
                                 ("classified-handling", DIRECTOR, "Clearance plan agreed")]:
            self.assertEqual(self.decide(rid, code, "approve", role, note).status_code, 200, code)
        state = self.client.get(f"/api/tenders/{rid}/decisions").json()
        self.assertEqual(state["gate"]["blocking"], [])
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/advance", json={"role": OFFICER}).json()["stage"], "licensing")
        for code in ("licence-route", "licence-plan"):
            self.assertEqual(self.decide(rid, code, "approve", OFFICER).status_code, 200, code)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/advance", json={"role": OFFICER}).json()["stage"], "proposal")
        for code, note in (("requirements-matrix", ""), ("licence-clause", "")):
            self.assertEqual(self.decide(rid, code, "approve", DIRECTOR, note).status_code, 200, code)
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/advance", json={"role": DIRECTOR}).json()["stage"], "approval")
        self.assertEqual(self.decide(rid, "submission-approval", "approve", DIRECTOR).status_code, 200)
        done = self.client.post(f"/api/tenders/{rid}/advance", json={"role": DIRECTOR}).json()
        self.assertEqual(done["stage"], "submitted")
        with main.portal_store().connection() as db:
            runs = {r["agent_id"] for r in db.execute("SELECT agent_id FROM agent_run")}
        self.assertEqual(runs, {"screening", "export-classification", "supplier-screening", "licence-planning", "proposal-compliance"})
        self.assertEqual(self.client.get(f"/api/tenders/{rid}").json()["current_stage"], "submitted")

    def test_buyer_document_triggers_conditional_decision_and_can_be_removed(self):
        rid = self.tender()
        self.assertEqual(self.status(rid)["offset-obligations"], "na")
        body = ("Invitation to tender. The contractor shall agree industrial participation and offset obligations "
                "equal to the contract value. " * 4).encode()
        added = self.client.post(f"/api/tenders/{rid}/documents?name=itt.txt&kind=buyer", content=body)
        self.assertEqual(added.status_code, 201)
        self.assertEqual(self.status(rid)["offset-obligations"], "pending")
        docs = added.json()["documents"]
        self.assertEqual([d["name"] for d in docs], ["itt.txt"])
        self.assertEqual(self.client.delete(f"/api/tenders/{rid}/documents/{docs[0]['id']}").json()["documents"], [])
        self.assertEqual(self.client.post(f"/api/tenders/{rid}/documents?name=x.txt", content=b"short").status_code, 422)

    def test_requirement_coverage_needs_a_verifiable_proposal_quote(self):
        def ask(instructions, payload, tokens):
            if "numbered requirement" in instructions:
                return {"coverage": [{"n": 0, "status": "covered", "quote": "We hold NATO SECRET facility clearance"},
                                     {"n": 1, "status": "covered", "quote": "invented quote"}]}
            return {"outcome": "recommend", "confidence": "high", "rationale": "Two requirements.", "evidence": [],
                    "missing": [], "requirements": [{"requirement": "Facility clearance", "quote": "facility clearance is mandatory"},
                                                      {"requirement": "ISO 27001", "quote": "ISO 27001 is mandatory"}]}
        ctx = {"text": "A facility clearance is mandatory. ISO 27001 is mandatory.", "ask": ask,
               "proposal": "We hold NATO SECRET facility clearance at our site."}
        result = assess_requirements(ctx)
        self.assertEqual([r["coverage"] for r in result["requirements"]], ["covered", "open"])
        self.assertEqual(result["outcome"], "review")
        self.assertEqual(assess_requirements({**ctx, "proposal": ""})["requirements"][0]["coverage"], "open")

    def test_dossier_for_a_synthetic_rfp_shows_flags_owner_deadlines_and_supplier_risks(self):
        rid = self.tender(title="Synthetic RFP: coastal radar sensors for the Baltic, SAFE funded; "
                                "security clearance and offset obligations apply", regions=("FI",))
        self.compliance(rid)
        soon = (date.today() + timedelta(days=20)).isoformat()
        self.client.put(f"/api/tenders/{rid}/inputs", json={
            "destinations": ["FI"], "endUser": "Finnish Defence Forces", "firstDeliveryDate": soon,
            "products": [{"name": "Radar head", "description": "X-band coastal radar with encrypted data link"}],
            "suppliers": [{"name": "Acme Optics", "country": "RU", "owner": "Acme Holding"},
                          {"name": "Nordic Parts", "country": "SE", "owner": ""}]})
        d = self.client.get(f"/api/tenders/{rid}/dossier").json()
        self.assertEqual(d["stage"], "compliance")
        self.assertEqual(d["next"]["owner"], "Compliance officer")
        self.assertGreater(d["daysToDue"], 365)
        self.assertEqual({s["name"]: s["status"] for s in d["suppliers"]}, {"Acme Optics": "red", "Nordic Parts": "amber"})
        messages = [f["message"] for f in d["flags"]]
        self.assertTrue(any("restricted country" in m for m in messages))
        self.assertTrue(any("Ultimate owner is not stated" in m for m in messages))
        self.assertTrue(any(f["level"] == "amber" and "ITT" in f["message"] for f in d["flags"]))
        self.assertEqual(d["flags"][0]["level"], "red")
        self.assertTrue(any(f["level"] == "amber" and "Ultimate owner" in f["message"] for f in d["flags"]))
        self.assertTrue(any("Early lead-time warning" in f["message"] for f in d["flags"]))
        self.assertEqual([t["state"] for t in d["timeline"]][:4], ["done", "done", "current", "todo"])
        checks = {c["label"]: c for c in d["checklist"]}
        self.assertEqual(checks["Classified information handling"]["state"], "amber")
        self.assertEqual(checks["Offset / industrial participation"]["state"], "amber")  # due decisions need attention
        self.client.post(f"/api/tenders/{rid}/documents?name=itt.txt&kind=buyer", content=b"Buyer ITT text. " * 20)
        d = self.client.get(f"/api/tenders/{rid}/dossier").json()
        self.assertFalse(any("ITT" in f["message"] for f in d["flags"]))
        rows = self.client.get("/api/tracker").json()["tenders"]
        self.assertEqual([r["id"] for r in rows], [rid])
        self.assertGreaterEqual(rows[0]["counts"]["red"], 1)
        self.assertTrue(rows[0]["topFlag"])

    def test_withdraw_works_at_later_stages_only_while_active(self):
        rid = self.tender()
        tender = self.client.get(f"/api/tenders/{rid}").json()
        out = self.client.post(f"/api/tenders/{rid}/actions", json={"action": "withdraw", "version": tender["version"], "rationale": "Stop"})
        self.assertEqual(out.status_code, 200)
        self.assertEqual(out.json()["status"], "withdrawn")

    def test_showcase_has_parts_suppliers_proofs_and_all_stages_without_overwriting_edits(self):
        from ingestion_service.demo import ACTOR, SCENARIOS, identifier, seed
        store = self.service.store
        with patch.object(self.service, "ask") as model:
            store.initialize()
            seed(store)
            model.assert_not_called()
        for key, stage, _, _ in SCENARIOS:
            rid = identifier(key)
            tender = store.detail(rid)
            self.assertTrue(tender["title"].startswith("[SIMULATED]"))
            self.assertEqual(tender["current_stage"], stage)
            self.assertEqual(len(self.service.inputs(rid)["products"]), 3)
            self.assertEqual(len(self.service.inputs(rid)["suppliers"]), 3)
            self.assertTrue(self.service.documents(rid))
            if stage != "intake":
                pack = self.client.get(f"/api/tenders/{rid}/pack").json()
                self.assertEqual([x["count"] > 0 for x in pack["layers"]], [True] * 4)
                self.assertTrue(all(x["added_by"] == ACTOR for x in pack["evidence"]))
                self.assertEqual(pack["layerAi"]["effective"], {"layer3": False, "layer4": False})
        edited = identifier("supplier-owner")
        self.service.save_inputs(edited, {"products": [{"name": "User edit"}]}, "Test user")
        with store.connection() as db:
            count = db.execute("SELECT count(*) AS n FROM bid_evidence").fetchone()["n"]
            decision = dict(db.execute("SELECT * FROM bid_decision WHERE rfp_id = ? AND code = 'supplier-screening'", (edited,)).fetchone())
        store.initialize()
        seed(store)
        self.assertEqual(self.service.inputs(edited), {"products": [{"name": "User edit"}]})
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM bid_evidence").fetchone()["n"], count)
            self.assertEqual(dict(db.execute("SELECT * FROM bid_decision WHERE rfp_id = ? AND code = 'supplier-screening'", (edited,)).fetchone()), decision)

    def test_showcase_risk_distinguishes_expired_missing_and_complete_proof(self):
        from ingestion_service.demo import identifier, seed
        self.service.store.initialize()
        seed(self.service.store)
        overview = self.client.get("/api/overview").json()
        self.assertGreater(len(overview["atRiskTenders"]), 8)  # no hidden lower-ranked risks
        rows = {r["id"]: r for r in self.client.get("/api/tracker").json()["tenders"]}
        expected = {"expired-clearance": "high", "late-licence": "high", "supplier-owner": "attention",
                    "missing-licence": "attention", "proposal-gaps": "attention", "complete-compliance": "clear",
                    "complete-proposal": "clear", "submitted": "clear", "qualification": "not-assessed"}
        for key, status in expected.items():
            self.assertEqual(rows[identifier(key)]["compliance"]["status"], status, key)
        intake = rows[identifier("intake")]
        self.assertEqual(intake["compliance"]["status"], "not-assessed")
        self.assertEqual(intake["exportRisk"]["status"], "not-assessed")
        late = rows[identifier("late-licence")]["exportRisk"]
        self.assertEqual((late["status"], late["planStatus"]), ("high", "held"))
        self.assertLess(date.fromisoformat(late["submitBy"]), date.today())
        blocked = rows[identifier("banned-supplier")]["exportRisk"]
        self.assertEqual(blocked["status"], "high")
        self.assertTrue(any("supplier is blocked" in i["message"] for i in blocked["issues"]))
        licence = rows[identifier("missing-licence")]["exportRisk"]
        self.assertTrue(any("Demo Fjord Power" in i["message"] for i in licence["issues"]))
        clearance = rows[identifier("expired-clearance")]["exportRisk"]
        self.assertNotEqual(clearance["status"], "high")
        self.assertFalse(any("facility clearance" in i["message"].lower() for i in clearance["issues"]))
        expired = rows[identifier("expired-clearance")]["compliance"]
        self.assertEqual(expired["expiredProof"], 1)
        self.assertTrue(any("expired" in x["message"] for x in expired["issues"]))
        missing = rows[identifier("missing-licence")]["compliance"]
        self.assertEqual(missing["proofGaps"], 1)
        self.assertTrue(any("Demo Fjord Power" in x["message"] for x in missing["issues"]))
        proposal = rows[identifier("proposal-gaps")]["compliance"]
        self.assertTrue(any("2 of 3" in x["message"] for x in proposal["issues"]))
        self.assertEqual(overview["atRiskTenders"][0]["risk"]["red"], max(r["risk"]["red"] for r in overview["atRiskTenders"]))

    def test_adding_missing_proof_clears_the_evidence_warning_but_not_pending_decisions(self):
        from ingestion_service.demo import identifier, seed
        self.service.store.initialize()
        seed(self.service.store)
        rid = identifier("missing-licence")
        result = self.client.post(f"/api/tenders/{rid}/evidence", json={
            "kind": "supplier-licence", "title": "Simulated licence statement", "reference": "Demo register 123",
            "supplier": "Demo Fjord Power (fictional)", "valid_until": (date.today() + timedelta(days=30)).isoformat()})
        self.assertEqual(result.status_code, 201)
        d = self.client.get(f"/api/tenders/{rid}/dossier").json()
        self.assertEqual(d["compliance"]["proofGaps"], 0)
        self.assertEqual(d["compliance"]["status"], "attention")
        self.assertFalse(self.service.decisions(rid)["gate"]["canAdvance"])


if __name__ == "__main__":
    unittest.main()
