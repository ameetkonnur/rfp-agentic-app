from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator


class AgentSpecError(ValueError):
    pass


def load_agent_spec(spec_path: Path, schema_path: Path) -> tuple[dict[str, Any], str]:
    if not spec_path.is_file():
        raise AgentSpecError(f"Agent Spec not found: {spec_path}")
    if not schema_path.is_file():
        raise AgentSpecError(f"Agent Spec schema not found: {schema_path}")

    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = sorted(
        Draft202012Validator(schema).iter_errors(spec),
        key=lambda item: list(item.absolute_path),
    )
    if errors:
        details = "; ".join(error.message for error in errors[:5])
        raise AgentSpecError(f"Invalid Agent Spec: {details}")

    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = f"sha256:{hashlib.sha256(canonical).hexdigest()}"
    return spec, digest
