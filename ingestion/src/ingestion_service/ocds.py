from __future__ import annotations

import re
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from . import discovery_settings

NOTICE_URL = "https://www.find-tender.service.gov.uk/Notice/{notice_id}"
NOTICE_TEXT_CHARS = 12000

# Fallback only: TED and Find a Tender carry official framework fields, used first.
_FRAMEWORK_PATTERN = re.compile(
    r"\bframework\b|\b(dynamic purchasing system|standing offer|qualification system)\b",
    re.IGNORECASE,
)


def _first(*values: Any) -> Any:
    return next((value for value in values if value not in (None, "", [])), None)


def _cpv_codes(tender: dict[str, Any]) -> list[str]:
    codes = [str((tender.get("classification") or {}).get("id", ""))]
    for item in tender.get("items", []):
        codes.append(str((item.get("classification") or {}).get("id", "")))
        codes.extend(str(extra.get("id", "")) for extra in item.get("additionalClassifications", []))
    return [code for code in codes if code]


@lru_cache(maxsize=8)
def _defence_pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(r"\b(" + "|".join(re.escape(term) for term in terms) + r")\b")


def capability_tags(tender: dict[str, Any], buyer: str) -> list[str]:
    tuning = discovery_settings.current()
    text = f" {tender.get('title', '')} {tender.get('description', '')} ".lower()
    tags = [tag for tag, terms in tuning.capabilityTerms.items() if any(term in text for term in terms)]
    cpv = _cpv_codes(tender)
    if not tags and any(code.startswith(tuple(tuning.commsCpvPrefixes)) for code in cpv):
        tags.append("secure-communications")
    if any(code.startswith(tuple(tuning.defenceCpvPrefixes)) for code in cpv) or _defence_pattern(
        tuple(tuning.defenceTerms)
    ).search(f"{text} {buyer.lower()}"):
        tags.append("defence")
    return tags


def is_framework_opportunity(tender: dict[str, Any]) -> bool:
    """Framework notices can be relevant before the buyer lists specific parts."""
    techniques = tender.get("techniques") or {}
    if techniques.get("hasFrameworkAgreement") or techniques.get("hasDynamicPurchasingSystem"):
        return True
    text = " ".join(str(tender.get(field) or "") for field in ("title", "description", "procurementMethod"))
    return bool(_FRAMEWORK_PATTERN.search(text))


def _regions(release: dict[str, Any]) -> list[str]:
    tender = release.get("tender", {})
    regions = [
        str(address.get("region") or address.get("countryName") or "").strip()
        for item in tender.get("items", [])
        for address in item.get("deliveryAddresses", [])
    ]
    regions = [region for region in dict.fromkeys(regions) if region]
    return regions[:5] or ["UK"]


def notice_text(tender: dict[str, Any]) -> str:
    """All free text in the OCDS tender (description, lots, criteria, terms), for Qualification rules."""
    seen: dict[str, None] = {}

    def walk(value: Any) -> None:
        if isinstance(value, str):
            text = re.sub(r"\s+", " ", value).strip()
            if len(text) > 20:
                seen.setdefault(text)
        elif isinstance(value, dict):
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(tender)
    return " | ".join(seen)[:NOTICE_TEXT_CHARS]


def candidate_from_release(release: dict[str, Any]) -> dict[str, Any] | None:
    """Map an OCDS tender release to a candidate, or None when it is not usable."""
    tender = release.get("tender") or {}
    buyer = (release.get("buyer") or {}).get("name") or ""
    notice_id = release.get("id")
    deadline = (tender.get("tenderPeriod") or {}).get("endDate")
    if not (notice_id and tender.get("title") and buyer and deadline and release.get("date")):
        return None
    try:
        due = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    except ValueError:
        return None
    if due.tzinfo is None:
        due = due.replace(tzinfo=UTC)
    if due <= datetime.now(UTC):
        return None
    tags = capability_tags(tender, buyer)
    framework_opportunity = is_framework_opportunity(tender)
    if framework_opportunity:
        tags.append("framework-opportunity")

    value = tender.get("value") or {}
    amount = value.get("amount")
    currency = value.get("currency")
    description = re.sub(r"\s+", " ", str(tender.get("description") or tender["title"])).strip()
    url = NOTICE_URL.format(notice_id=notice_id)
    return {
        "externalReference": f"FTS-{notice_id}",
        "title": str(tender["title"]).strip()[:300],
        "issuingAuthority": buyer.strip(),
        "publishedAt": release["date"],
        "responseDueAt": due.isoformat(),
        "estimatedValue": int(amount) if isinstance(amount, (int, float)) and amount >= 0 else None,
        "currency": currency if isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency) else None,
        "regions": _regions(release),
        "summary": description[:2000],
        "capabilityTags": tags,
        "frameworkOpportunity": framework_opportunity,
        "procurementType": _first(tender.get("mainProcurementCategory"), tender.get("procurementMethod")),
        "cpvCodes": _cpv_codes(tender)[:10],
        "sourceUrl": url,
        "provenanceUrl": url,
        "noticeText": notice_text(tender),
    }
