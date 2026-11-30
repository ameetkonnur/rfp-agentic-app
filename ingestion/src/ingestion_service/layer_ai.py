"""Global permission and per-tender consent for Layer 3 and Layer 4 model input."""
from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from ipaddress import ip_address
from uuid import uuid4
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator


class LayerAIOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layer3: StrictBool = False
    layer4: StrictBool = False


class LayerModelEndpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(default="", max_length=2048)
    deployment: str = Field(default="", max_length=200)
    protocol: str = "azure-openai"
    api_version: str = Field(default="2024-10-21", max_length=40)
    authentication: str = "managed-identity"
    api_key_env: str = Field(default="", max_length=100)
    token_scope: str = Field(default="https://cognitiveservices.azure.com/.default", max_length=300)

    @field_validator("protocol")
    @classmethod
    def valid_protocol(cls, value: str) -> str:
        if value not in ("azure-openai", "openai-compatible"):
            raise ValueError("Protocol must be azure-openai or openai-compatible.")
        return value

    @field_validator("authentication")
    @classmethod
    def valid_authentication(cls, value: str) -> str:
        if value not in ("managed-identity", "api-key", "none"):
            raise ValueError("Authentication must be managed-identity, api-key or none.")
        return value

    @field_validator("api_key_env")
    @classmethod
    def valid_api_key_env(cls, value: str) -> str:
        if value and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError("API key must name a server environment variable.")
        return value

    @model_validator(mode="after")
    def valid_endpoint_pair(self):
        if not self.endpoint:
            if self.deployment:
                raise ValueError("A deployment requires an endpoint.")
            return self
        if not self.deployment:
            raise ValueError("Enter the model deployment name.")
        if any(c.isspace() or ord(c) < 32 or c == "\\\\" for c in self.endpoint):
            raise ValueError("Endpoint URL contains invalid characters.")
        try:
            parsed = urlsplit(self.endpoint)
            valid = (parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
                     and not parsed.query and not parsed.fragment)
            port = parsed.port
            if not valid or (port is not None and not 1 <= port <= 65535):
                raise ValueError
        except ValueError as error:
            raise ValueError("Endpoint must be an HTTPS URL without credentials, query or fragment.") from error
        try:
            ip_address(parsed.hostname)
        except ValueError:
            return self
        raise ValueError("Use an approved DNS hostname for the model endpoint.")


class LayerModelEndpoints(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default: LayerModelEndpoint = Field(default_factory=LayerModelEndpoint)
    layer1: LayerModelEndpoint = Field(default_factory=LayerModelEndpoint)
    layer2: LayerModelEndpoint = Field(default_factory=LayerModelEndpoint)
    layer3: LayerModelEndpoint = Field(default_factory=LayerModelEndpoint)
    layer4: LayerModelEndpoint = Field(default_factory=LayerModelEndpoint)


def _saved(db, key: str) -> dict:
    row = db.execute("SELECT value FROM portal_setting WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else {}


def _options(value: dict) -> dict[str, bool]:
    return {key: value.get(key) is True for key in ("layer3", "layer4")}


def layer_ai_state(db, rfp_id: str) -> dict:
    global_value = _saved(db, "layer-ai")
    tender_value = _saved(db, f"layer-ai:{rfp_id}")
    endpoint_value = _saved(db, "layer-model-endpoints")
    allowed, consent = _options(global_value), _options(tender_value)
    return {"global": allowed, "tender": consent,
            "effective": {key: allowed[key] and consent[key] for key in allowed},
            "revision": (global_value.get("revision"), tender_value.get("revision"), endpoint_value.get("revision"))}


def global_layer_ai(store) -> dict[str, bool]:
    with store.connection() as db:
        return _options(_saved(db, "layer-ai"))


def global_layer_model_endpoints(store, reveal: bool = True) -> dict:
    with store.connection() as db:
        value = _saved(db, "layer-model-endpoints")
    result = LayerModelEndpoints.model_validate({key: value.get(key, {}) for key in LayerModelEndpoints.model_fields}).model_dump()
    for endpoint in result.values():
        endpoint["api_key_configured"] = bool(endpoint["api_key_env"] and os.getenv(endpoint["api_key_env"]))
        if not reveal:
            endpoint["endpoint"] = "(unlock to view)" if endpoint["endpoint"] else ""
            endpoint.pop("api_key_env")
    return result


def active_tender_layer(db, rfp_id: str) -> int:
    effective = layer_ai_state(db, rfp_id)["effective"]
    found = {row["kind"] for row in db.execute("SELECT kind FROM bid_layer_input WHERE rfp_id = ?", (rfp_id,))}
    if effective["layer4"] and found.intersection(("unclassified-brief", "classified-requirements")):
        return 4
    if effective["layer3"] and "annex-requirements" in found:
        return 3
    if db.execute("""SELECT 1 FROM bid_document WHERE rfp_id = ? AND
                     (kind = 'buyer' OR (kind = 'proposal' AND id NOT IN (SELECT document_id FROM bid_document_ai_hold)))""",
                  (rfp_id,)).fetchone():
        return 2
    return 1


def _invalidate_tenders(db, identifiers: list[str], actor: str, note: str) -> None:
    now = datetime.now(UTC).isoformat()
    for identifier in identifiers:
        db.execute("""UPDATE bid_decision SET status = CASE WHEN applies = 1 THEN 'pending' ELSE 'na' END,
                      recommendation_json = NULL, trigger_text = NULL, assessed_at = NULL,
                      decided_by = NULL, decided_at = NULL, decision_note = NULL, updated_at = ? WHERE rfp_id = ?""",
                   (now, identifier))
        db.execute("""INSERT INTO bid_document_ai_hold (document_id)
                      SELECT id FROM bid_document WHERE rfp_id = ? AND kind = 'proposal'
                      ON CONFLICT(document_id) DO NOTHING""", (identifier,))
        db.execute("""INSERT INTO bid_decision_event (id, rfp_id, code, event, status, actor, note, created_at)
                      VALUES (?, ?, 'layers', 'layer-ai-policy-changed', 'pending', ?, ?, ?)""",
                   (f"be-{uuid4()}", identifier, actor, note, now))


def save_layer_model_endpoints(store, endpoints: LayerModelEndpoints, actor: str,
                               allowed_hosts: tuple[str, ...], initialize: bool = False) -> None:
    approved_hosts = {host.lower() for host in allowed_hosts}
    for name in LayerModelEndpoints.model_fields:
        endpoint = getattr(endpoints, name)
        host = urlsplit(endpoint.endpoint).hostname if endpoint.endpoint else None
        if host and host.lower() not in approved_hosts:
            raise HTTPException(422, f"The {name} model host must be approved in MODEL_ALLOWED_HOSTS on the server first.")
        if endpoint.authentication == "api-key" and not endpoint.api_key_env:
            raise HTTPException(422, f"Set the server environment variable name for the {name} API key.")
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        old = _saved(db, "layer-model-endpoints")
        value = endpoints.model_dump()
        previous = LayerModelEndpoints.model_validate({key: old.get(key, {}) for key in LayerModelEndpoints.model_fields}).model_dump()
        if (initialize and old) or (old and previous == value):
            return
        value["revision"] = str(uuid4())
        db.execute("INSERT INTO portal_setting (key, value) VALUES (?, ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value", ("layer-model-endpoints", json.dumps(value)))
        if not initialize:
            identifiers = [row["id"] for row in db.execute("SELECT id FROM rfp")]
            _invalidate_tenders(db, identifiers, actor,
                                "AI model configuration changed. Assessments reopened and proposals excluded from AI.")


def initialize_layer_model_endpoints(store, allowed_hosts: tuple[str, ...]) -> None:
    save_layer_model_endpoints(store, LayerModelEndpoints(), "System: initialise layer model endpoints",
                               allowed_hosts, initialize=True)


def check_revision(db, rfp_id: str, revision) -> None:
    if layer_ai_state(db, rfp_id)["revision"] != revision:
        raise HTTPException(409, "Layer AI permissions changed. Reload and run the task again.")


def guarded_ask(service, rfp_id: str, revision, ask_fn=None):
    def ask(instructions, payload, tokens):
        with service.store.connection() as db:
            check_revision(db, rfp_id, revision)
        answer = (ask_fn or service.ask)(instructions, payload, tokens)
        with service.store.connection() as db:
            check_revision(db, rfp_id, revision)
        return answer
    return ask if ask_fn or service.ask else None


def require_layer_ai(db, rfp_id: str, layer: int) -> dict:
    if layer not in (1, 2, 3, 4):
        raise HTTPException(422, "Choose an RFP information layer from 1 to 4.")
    if not db.execute("SELECT 1 FROM rfp WHERE id = ?", (rfp_id,)).fetchone():
        raise HTTPException(404, "Tender not found")
    state = layer_ai_state(db, rfp_id)
    if layer in (3, 4) and not state["effective"][f"layer{layer}"]:
        raise HTTPException(403, f"Layer {layer} AI needs global permission and this tender's opt-in.")
    return state


def save_layer_ai(store, options: LayerAIOptions, actor: str, rfp_id: str | None = None,
                  initialize: bool = False) -> None:
    key = f"layer-ai:{rfp_id}" if rfp_id else "layer-ai"
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if rfp_id and not db.execute("SELECT 1 FROM rfp WHERE id = ?", (rfp_id,)).fetchone():
            raise HTTPException(404, "Tender not found")
        old = _saved(db, key)
        if (initialize and old) or (old and _options(old) == options.model_dump()):
            return
        value = {**options.model_dump(), "revision": str(uuid4())}
        db.execute("INSERT INTO portal_setting (key, value) VALUES (?, ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))
        ids = [rfp_id] if rfp_id else [r["id"] for r in db.execute("SELECT id FROM rfp")]
        now = datetime.now(UTC).isoformat()
        note = ("Tender" if rfp_id else "Global") + f" layer AI permissions: {json.dumps(options.model_dump())}. " \
               "Assessments reopened; existing proposals kept for review but excluded from AI."
        for identifier in ids:
            # Old recommendations and proposals may contain information from a now-disabled layer.
            db.execute("""UPDATE bid_decision SET status = CASE WHEN applies = 1 THEN 'pending' ELSE 'na' END,
                          recommendation_json = NULL, trigger_text = NULL, assessed_at = NULL,
                          decided_by = NULL, decided_at = NULL, decision_note = NULL, updated_at = ? WHERE rfp_id = ?""",
                       (now, identifier))
            db.execute("""INSERT INTO bid_document_ai_hold (document_id)
                          SELECT id FROM bid_document WHERE rfp_id = ? AND kind = 'proposal'
                          ON CONFLICT(document_id) DO NOTHING""", (identifier,))
            db.execute("""INSERT INTO bid_decision_event (id, rfp_id, code, event, status, actor, note, created_at)
                          VALUES (?, ?, 'layers', 'layer-ai-policy-changed', 'pending', ?, ?, ?)""",
                       (f"be-{uuid4()}", identifier, actor, note, now))
