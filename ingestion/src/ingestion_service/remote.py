"""Calls an agent hosted elsewhere (a Foundry hosted agent or its own Container App) over the Responses protocol.

Same ChatBackend contract as the in-process adapters, so the callers do not change. The AI usage the agent
reports is returned to the portal, which records it against the RFP.
"""
from __future__ import annotations

import os
from typing import Any

import httpx
from azure.identity import DefaultAzureCredential

from . import registry

FOUNDRY_SCOPE = "https://ai.azure.com/.default"


def agent_url(agent_id: str) -> str | None:
    """AGENT_URL_<ID> names where an agent is hosted; unset means it runs in the portal process."""
    return os.getenv("AGENT_URL_" + agent_id.upper().replace("-", "_")) or None


def host_kind(url: str | None) -> str:
    if not url:
        return "portal"
    return "foundry" if ".services.ai.azure.com" in url else "container-app"


class RemoteAgentChat:
    def __init__(self, url: str, credential: DefaultAzureCredential, timeout_seconds: float) -> None:
        self.url = url
        self.credential = credential
        self.timeout_seconds = timeout_seconds

    def run(self, system: str, user: str, max_tokens: int, name: str = "agent") -> tuple[str, dict[str, Any]]:
        headers = {"Content-Type": "application/json", "x-agent-id": registry.agent_id(name) or name}
        if host_kind(self.url) == "foundry":
            headers["Authorization"] = "Bearer " + self.credential.get_token(FOUNDRY_SCOPE).token
        payload = {"input": user, "instructions": system, "store": False, "max_output_tokens": max_tokens}
        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(self.url, headers=headers, json=payload)
            response.raise_for_status()
        body = response.json()
        if body.get("status") not in (None, "completed"):
            raise RuntimeError(f"Agent {name} returned status {body.get('status')}")
        text = "".join(part.get("text", "") for item in body.get("output", []) if item.get("type") == "message"
                       for part in item.get("content", []))
        used = body.get("usage") or {}
        return text, {"prompt_tokens": used.get("input_tokens") or 0, "completion_tokens": used.get("output_tokens") or 0}
