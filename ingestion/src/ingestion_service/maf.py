"""Model calls through Microsoft Agent Framework. Selected with MODEL_BACKEND=agent-framework."""
from __future__ import annotations

import asyncio
import threading
from typing import Any

from azure.identity import DefaultAzureCredential, get_bearer_token_provider

from .model_options import temperature

_loop: asyncio.AbstractEventLoop | None = None
_lock = threading.Lock()


def _background_loop() -> asyncio.AbstractEventLoop:
    """One long-lived event loop: async clients stay bound to it, and sync callers can use it from any thread."""
    global _loop
    with _lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, daemon=True, name="agent-framework-loop").start()
        return _loop


class FrameworkChat:
    """One Agent Framework agent per call: the spec supplies the instructions, the framework runs the call."""

    def __init__(self, endpoint: str, deployment: str, api_version: str, credential: DefaultAzureCredential) -> None:
        from agent_framework.openai import OpenAIChatCompletionClient

        self.client = OpenAIChatCompletionClient(
            model=deployment, azure_endpoint=endpoint, api_version=api_version,
            credential=get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default"),
        )

    def run(self, system: str, user: str, max_tokens: int, name: str = "agent") -> tuple[str, dict[str, Any]]:
        """Returns the reply text and usage as {prompt_tokens, completion_tokens}."""
        from agent_framework import Agent

        options: dict[str, Any] = {"max_tokens": max_tokens}
        if temperature() is not None:
            options["temperature"] = temperature()
        agent = Agent(self.client, instructions=system, name=name, default_options=options)
        response = asyncio.run_coroutine_threadsafe(agent.run(user), _background_loop()).result()
        used = response.usage_details or {}
        return response.text, {"prompt_tokens": used.get("input_token_count") or 0,
                               "completion_tokens": used.get("output_token_count") or 0}
