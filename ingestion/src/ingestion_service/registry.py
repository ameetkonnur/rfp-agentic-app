"""Agent registry: the identity and governance record of each agent (specs/agent-registry.yaml)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


def _path() -> Path:
    if os.getenv("AGENT_REGISTRY_PATH"):
        return Path(os.environ["AGENT_REGISTRY_PATH"])
    return Path(__file__).resolve().parents[3] / "specs" / "agent-registry.yaml"


@lru_cache(maxsize=1)
def load() -> dict[str, dict[str, Any]]:
    """Agent id -> record, with the registry defaults applied under each agent."""
    try:
        data = yaml.safe_load(_path().read_text(encoding="utf-8")) or {}
    except OSError:
        return {}
    defaults = data.get("defaults", {})
    return {agent: {**defaults, **record} for agent, record in (data.get("agents") or {}).items()}


def agent_id(agent: str) -> str | None:
    return load().get(agent, {}).get("agentId")
