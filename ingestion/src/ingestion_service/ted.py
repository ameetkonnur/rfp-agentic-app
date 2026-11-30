from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from . import discovery_settings
from .ocds import capability_tags, is_framework_opportunity

TED_SEARCH_URL = "https://api.ted.europa.eu/v3/notices/search"
NOTICE_URL = "https://ted.europa.eu/en/notice/{number}/html"
TEXT_FIELDS = [
    "description-proc", "additional-info-proc", "procedure-justification", "selection-criterion-name-lot",
    "selection-criterion-description-lot", "award-criterion-name-lot", "award-criterion-description-lot",
    "security-clearance-lot", "subcontracting-description", "guarantee-required-description-lot",
    "additional-information-lot", "duration-additional-information-lot", "reserved-execution-justification-lot",
]
FIELDS = [
    "notice-title", "buyer-name", "deadline-receipt-tender-date-lot", "classification-cpv",
    "publication-date", "description-lot", "estimated-value-lot", "estimated-value-cur-lot",
    "place-of-performance-country-lot", "framework-agreement-lot", "dps-usage-lot",
] + TEXT_FIELDS
NOTICE_TEXT_CHARS = 12000
LANGUAGE_PREFERENCE = ("eng", "swe")


def search_body(page: int, limit: int = 25) -> dict[str, Any]:
    return {
        "query": discovery_settings.current().tedQuery, "fields": FIELDS, "limit": limit, "page": page, "scope": "ACTIVE",
        "sort": [{"field": "publication-date", "order": "DESC"}],
    }


def _text(value: Any) -> str:
    """Pick one language from TED's {lang: text-or-list} multilingual fields."""
    if isinstance(value, dict):
        for language in (*LANGUAGE_PREFERENCE, *value):
            if value.get(language):
                return _text(value[language])
        return ""
    if isinstance(value, list):
        return _text(value[0]) if value else ""
    return str(value or "")


def _all_text(value: Any) -> list[str]:
    """Every string of one language from a multilingual field, in order."""
    if isinstance(value, dict):
        language = next((lang for lang in (*LANGUAGE_PREFERENCE, *value) if value.get(lang)), None)
        return _all_text(value[language]) if language else []
    if isinstance(value, list):
        return [text for item in value for text in _all_text(item)]
    return [str(value)] if value else []


def _notice_text(notice: dict[str, Any]) -> str:
    """Free-text notice fields (scope, criteria, clearances, subcontracting) for Qualification rules."""
    parts: dict[str, None] = {}
    for field in TEXT_FIELDS:
        for text in _all_text(notice.get(field)):
            clean = re.sub(r"\s+", " ", text).strip()
            if clean:
                parts.setdefault(f"{field}: {clean}")
    return " | ".join(parts)[:NOTICE_TEXT_CHARS]


def _date(value: Any) -> datetime | None:
    raw = _text(value)[:10]
    try:
        return datetime.fromisoformat(raw).replace(tzinfo=UTC)
    except ValueError:
        return None


def candidate_from_notice(notice: dict[str, Any]) -> dict[str, Any] | None:
    number = notice.get("publication-number")
    title = re.sub(r"\s+", " ", _text(notice.get("notice-title"))).strip()
    buyer = _text(notice.get("buyer-name")).strip()
    due = _date(notice.get("deadline-receipt-tender-date-lot"))
    published = _date(notice.get("publication-date"))
    if not (number and title and buyer and due and published) or due <= datetime.now(UTC):
        return None
    description = re.sub(r"\s+", " ", _text(notice.get("description-lot"))).strip() or title
    cpv = list(dict.fromkeys(str(code) for code in notice.get("classification-cpv") or []))
    tags = capability_tags({"title": title, "description": description, "classification": {}, "items": [
        {"classification": {"id": code}} for code in cpv]}, buyer)
    official_framework = any(
        value not in (None, "", "none")
        for field in ("framework-agreement-lot", "dps-usage-lot")
        for value in ([notice[field]] if isinstance(notice.get(field), str) else notice.get(field) or [])
    )
    framework_opportunity = official_framework or is_framework_opportunity({"title": title, "description": description})
    if framework_opportunity:
        tags.append("framework-opportunity")
    amount = _text(notice.get("estimated-value-lot"))
    currency = _text(notice.get("estimated-value-cur-lot"))
    try:
        value = int(float(amount)) if amount else None
    except ValueError:
        value = None
    countries = list(dict.fromkeys(notice.get("place-of-performance-country-lot") or []))
    url = NOTICE_URL.format(number=number)
    return {
        "externalReference": f"TED-{number}",
        "title": title[:300],
        "issuingAuthority": buyer,
        "publishedAt": published.isoformat(),
        "responseDueAt": due.isoformat(),
        "estimatedValue": value if value is not None and value >= 0 else None,
        "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else None,
        "regions": [c for c in countries if isinstance(c, str)][:5] or ["EU"],
        "summary": description[:2000],
        "capabilityTags": tags,
        "frameworkOpportunity": framework_opportunity,
        "procurementType": None,
        "cpvCodes": cpv[:10],
        "sourceUrl": url,
        "provenanceUrl": url,
        "noticeText": _notice_text(notice),
    }
