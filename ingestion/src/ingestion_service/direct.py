"""Plain HTTP chat backend: the rollback path (MODEL_BACKEND=direct) and the reference for the ChatBackend contract."""
from __future__ import annotations

from typing import Any

import httpx
from azure.identity import DefaultAzureCredential

from .model_options import temperature


class DirectChat:
    def __init__(self, endpoint: str, deployment: str, api_version: str, credential: DefaultAzureCredential,
                 timeout_seconds: float) -> None:
        self.url = f"{endpoint}/openai/deployments/{deployment}/chat/completions?api-version={api_version}"
        self.credential = credential
        self.timeout_seconds = timeout_seconds

    def run(self, system: str, user: str, max_tokens: int, name: str = "agent") -> tuple[str, dict[str, Any]]:
        token = self.credential.get_token("https://cognitiveservices.azure.com/.default").token
        payload = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": max_tokens,  # accepted by every model; max_tokens is rejected by newer ones
        }
        if temperature() is not None:
            payload["temperature"] = temperature()
        headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(self.url, headers=headers, json=payload)
            response.raise_for_status()
        body = response.json()
        used = body.get("usage") or {}
        return body["choices"][0]["message"]["content"], {
            "prompt_tokens": used.get("prompt_tokens") or 0, "completion_tokens": used.get("completion_tokens") or 0}
