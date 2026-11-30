"""Routes each permitted information layer to its configured model endpoint."""
from __future__ import annotations

import json
import os
from typing import Any, Callable
from urllib.parse import quote, urlencode, urlsplit

import httpx
from azure.identity import DefaultAzureCredential
from fastapi import HTTPException

from . import usage
from .layer_ai import LayerModelEndpoint, _saved, require_layer_ai
from .model import _json_object
from .prompt_config import ADVISORY_POLICY, build_instructions


class LayerModelRouter:
    def __init__(self, store, fallback_ask, allowed_hosts: tuple[str, ...], timeout_seconds: float,
                 prompt_lookup: Callable[[str], str | None] = lambda _: None) -> None:
        self.store = store
        self.fallback_ask = fallback_ask
        self.allowed_hosts = tuple(host.lower() for host in allowed_hosts)
        self.timeout_seconds = timeout_seconds
        self.prompt_lookup = prompt_lookup
        self._credentials: dict[str, DefaultAzureCredential] = {}

    def ask(self, layer: int, rfp_id: str, instructions: str, payload: dict[str, Any],
            max_tokens: int = 900) -> dict[str, Any]:
        with self.store.connection() as db:
            require_layer_ai(db, rfp_id, layer)
            config = _saved(db, "layer-model-endpoints")
            raw = config.get(f"layer{layer}", {})
            if not raw.get("endpoint"):
                raw = config.get("default", {})
        endpoint = LayerModelEndpoint.model_validate(raw)
        if not endpoint.endpoint:
            if self.fallback_ask is None:
                raise HTTPException(503, "No AI model is available for this layer.")
            with usage.scope(layer=layer, rfp_id=rfp_id):
                return self.fallback_ask(instructions, payload, max_tokens)
        return self._request(endpoint, instructions, payload, max_tokens)

    def chat(self, system: str, user: str, max_tokens: int) -> str | None:
        context = usage.current()
        layer = context.get("layer", 1)
        with self.store.connection() as db:
            if layer in (3, 4):
                if not context.get("rfp_id"):
                    raise HTTPException(403, "Layer 3/4 AI requires a tender and its permissions.")
                require_layer_ai(db, context["rfp_id"], layer)
            config = _saved(db, "layer-model-endpoints")
            raw = config.get(f"layer{layer}", {})
            if not raw.get("endpoint"):
                raw = config.get("default", {})
        endpoint = LayerModelEndpoint.model_validate(raw)
        if not endpoint.endpoint:
            return None
        return self._chat_request(endpoint, system, user, max_tokens)

    def _request(self, endpoint: LayerModelEndpoint, instructions: str,
                 payload: dict[str, Any], max_tokens: int) -> dict[str, Any]:
        system = build_instructions(instructions, ADVISORY_POLICY, self.prompt_lookup)
        user = json.dumps({key: value for key, value in payload.items() if key != "_rfp_id"},
                          ensure_ascii=True, default=str)
        return _json_object(self._chat_request(endpoint, system, user, max_tokens))

    def _chat_request(self, endpoint: LayerModelEndpoint, system: str, user: str, max_tokens: int) -> str:
        host = urlsplit(endpoint.endpoint).hostname
        if not host or host.lower() not in self.allowed_hosts:
            raise HTTPException(503, "The configured model host is not allowed by this deployment.")
        if endpoint.protocol == "azure-openai":
            deployment = quote(endpoint.deployment, safe="")
            url = (f"{endpoint.endpoint.rstrip('/')}/openai/deployments/{deployment}/chat/completions?"
                   + urlencode({"api-version": endpoint.api_version}))
            body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "response_format": {"type": "json_object"}, "max_completion_tokens": max_tokens}
        else:
            base = endpoint.endpoint.rstrip("/")
            url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
            body = {"model": endpoint.deployment,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "response_format": {"type": "json_object"}, "max_tokens": max_tokens}
        headers = {"Content-Type": "application/json"}
        if endpoint.authentication == "managed-identity":
            if endpoint.token_scope not in self._credentials:
                self._credentials[endpoint.token_scope] = DefaultAzureCredential()
            credential = self._credentials[endpoint.token_scope]
            token = credential.get_token(endpoint.token_scope).token
            headers["Authorization"] = f"Bearer {token}"
        elif endpoint.authentication == "api-key":
            secret = os.getenv(endpoint.api_key_env, "")
            if not secret:
                raise HTTPException(503, f"The server API key named by {endpoint.api_key_env} is not configured.")
            headers["api-key" if endpoint.protocol == "azure-openai" else "Authorization"] = (
                secret if endpoint.protocol == "azure-openai" else f"Bearer {secret}")
        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        used = result.get("usage") or {}
        usage.record(endpoint.deployment, {
            "prompt_tokens": used.get("prompt_tokens") or used.get("input_tokens") or 0,
            "completion_tokens": used.get("completion_tokens") or used.get("output_tokens") or 0,
        })
        return content
