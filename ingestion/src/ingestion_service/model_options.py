"""Model settings that differ between model families, read from the environment so a model swap is a config change."""
from __future__ import annotations

import os


def temperature() -> float | None:
    """MODEL_TEMPERATURE: a number (default 0). Empty means leave it out; newer reasoning models only accept their default."""
    value = os.getenv("MODEL_TEMPERATURE", "0").strip()
    return float(value) if value else None
