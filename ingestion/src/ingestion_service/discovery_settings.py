"""Discovery values an administrator can change in Configuration. Defaults are the values used before."""
from __future__ import annotations

import time
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TED_QUERY = ("deadline-receipt-tender-date-lot>today() AND (buyer-country=SWE OR "
             "classification-cpv IN (351* 352* 353* 354* 355* 357* 322* 325*))")
# Keyword tags help order discovery work; they never decide whether AI sees a notice.
CAPABILITY_TERMS: dict[str, list[str]] = {
    "secure-communications": [
        "secure communication", "encrypt", "cryptograph", "tactical radio", "radio system",
        "satellite communication", "satcom", "military communication", "cyber security",
        "cybersecurity", "information assurance", "secure network",
    ],
    "sensors": [
        "sensor", "radar", "sonar", "surveillance", "reconnaissance", "detection system",
        "electro-optic", "thermal imag", "lidar",
    ],
    "unmanned-systems": [
        "unmanned", "drone", " uav", " uas", "remotely piloted", "autonomous vehicle",
        "autonomous system", "counter-uas",
    ],
    "command-and-control": [
        "command and control", "command & control", " c2 ", "c4isr", "battle management",
        "situational awareness", "mission system", "defence communications",
    ],
    "air-and-missile-defence": [
        "fighter", "combat aircraft", "airborne early warning", "air defence", "air-defence",
        "missile", "anti-tank", "ground-based air defence", "electronic warfare", "radar warning",
    ],
    "naval-and-underwater": [
        "submarine", "corvette", "naval", "combat management system", "mine countermeasure",
        "underwater", "torpedo",
    ],
    "training-and-simulation": ["live training", "simulation system", "tactical engagement", "synthetic training"],
    "civil-security": [
        "air traffic management", "airport security", "critical infrastructure protection",
        "border surveillance", "video analytics", "public safety", "crowd safety", "public spaces",
        "law enforcement", "police authority", "police service", "public surveillance",
    ],
}
# Telecom equipment/services and radar/navigation CPV divisions; the model still filters relevance.
COMMS_CPV_PREFIXES = ["322", "325", "642", "7231", "7241", "725", "7261"]
DEFENCE_CPV_PREFIXES = ["351", "352", "353", "354", "355", "3571", "3572", "3573"]
DEFENCE_TERMS = ["nato", "military", "ministry of defence", "armed forces", "defence equipment"]

Terms = list[str]


def _terms(values: list[str]) -> list[str]:
    # Spaces inside a term are kept: " uav" only matches a separate word.
    cleaned = [value.lower() for value in values if value.strip()]
    if not cleaned or len(cleaned) > 200 or any(len(value) > 100 for value in cleaned):
        raise ValueError("Give 1-200 terms of at most 100 characters.")
    return cleaned


class DiscoverySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intakeScore: float = Field(0.8, ge=0, le=1)
    frameworkIntakeScore: float = Field(0.7, ge=0, le=1)
    maxPagesPerRun: int = Field(6, ge=1, le=50)
    maxAiReviewsPerRun: int = Field(15, ge=0, le=500)
    maxNoticeAgeDays: int = Field(30, ge=1, le=365)
    tedQuery: str = Field(TED_QUERY, min_length=1, max_length=2000)
    capabilityTerms: dict[str, Terms] = Field(default_factory=lambda: {k: list(v) for k, v in CAPABILITY_TERMS.items()})
    commsCpvPrefixes: Terms = Field(default_factory=lambda: list(COMMS_CPV_PREFIXES))
    defenceCpvPrefixes: Terms = Field(default_factory=lambda: list(DEFENCE_CPV_PREFIXES))
    defenceTerms: Terms = Field(default_factory=lambda: list(DEFENCE_TERMS))

    @field_validator("capabilityTerms")
    @classmethod
    def _capability_terms(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        if not value or len(value) > 50 or any(not tag.strip() or len(tag) > 60 for tag in value):
            raise ValueError("Give 1-50 capability tags with names of at most 60 characters.")
        return {tag.strip(): _terms(terms) for tag, terms in value.items()}

    @field_validator("defenceTerms")
    @classmethod
    def _defence_terms(cls, value: list[str]) -> list[str]:
        return [term.strip() for term in _terms(value)]

    @field_validator("commsCpvPrefixes", "defenceCpvPrefixes")
    @classmethod
    def _prefixes(cls, value: list[str]) -> list[str]:
        cleaned = [code.strip() for code in value if code.strip()]
        if not cleaned or len(cleaned) > 100 or not all(code.isdigit() and len(code) <= 8 for code in cleaned):
            raise ValueError("Product code prefixes must be 1-100 groups of up to 8 digits.")
        return cleaned

    @model_validator(mode="after")
    def _routing_tags(self) -> "DiscoverySettings":
        # CPV-only communications matches are tagged with this name, so it must stay in the list.
        if "secure-communications" not in self.capabilityTerms:
            raise ValueError("Keep the secure-communications capability tag.")
        return self


_loader: Callable[[], dict[str, Any] | None] | None = None
_cache: tuple[float, DiscoverySettings] = (0.0, DiscoverySettings())
CACHE_SECONDS = 30


def use_loader(loader: Callable[[], dict[str, Any] | None]) -> None:
    global _loader
    _loader = loader
    refresh()


def refresh() -> None:
    global _cache
    _cache = (0.0, _cache[1])


def current() -> DiscoverySettings:
    """Saved settings, re-read at most every CACHE_SECONDS so every replica picks up changes."""
    global _cache
    if _loader is not None and (not _cache[0] or time.monotonic() - _cache[0] > CACHE_SECONDS):
        saved = _loader() or {}
        known = {key: value for key, value in saved.items() if key in DiscoverySettings.model_fields}
        _cache = (time.monotonic(), DiscoverySettings.model_validate(known))
    return _cache[1]
