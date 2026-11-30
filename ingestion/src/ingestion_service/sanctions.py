"""EU consolidated financial sanctions list: download, cache in memory and screen names against it.

The list is published by the European Commission (Financial Sanctions Files). A hit is a prompt for
the export-control officer, not a legal finding; an absent hit is not clearance for other lists
(UK, US, UN, national lists).
"""
from __future__ import annotations

import csv
import difflib
import io
import json
import os
import re
import threading
import unicodedata
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_URL = "https://webgate.ec.europa.eu/fsd/fsf/public/files/csvFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw"
REFRESH = timedelta(hours=24)
POSSIBLE_RATIO = 0.88
MAX_CANDIDATES = 400
# Legal-form words that make company names look different without changing who they are.
LEGAL_FORMS = {"ltd", "limited", "llc", "inc", "corp", "corporation", "co", "company", "gmbh", "ag", "ab", "as", "asa",
               "oy", "oyj", "sa", "sas", "srl", "spa", "bv", "nv", "plc", "jsc", "ooo", "zao", "pjsc", "ojsc", "kg", "the"}


def normalise(name: str) -> str:
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().casefold()
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", text).split() if w not in LEGAL_FORMS]
    return " ".join(words)


def _pick(row: dict[str, Any], key: str | None) -> str:
    return str(row.get(key, "") or "") if key else ""


def _rows(data: bytes, source: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn a downloaded list into rows. Formats: 'eu-csv' and 'csv' (delimited text), 'json' (array, or object with 'path')."""
    text = data.decode("utf-8-sig", errors="replace")
    if source.get("format", "eu-csv") == "json":
        body = json.loads(text)
        for part in filter(None, (source.get("path") or "").split(".")):
            body = body[part]
        return [{"name": item} if isinstance(item, str) else item for item in body]
    return list(csv.DictReader(io.StringIO(text), delimiter=source.get("delimiter", ";" if source.get("format", "eu-csv") == "eu-csv" else ",")))


# Column or field names per source; the EU file layout is the default.
EU_FIELDS = {"nameField": "NameAlias_WholeName", "referenceField": "Entity_EU_ReferenceNumber",
             "programmeField": "Entity_Regulation_Programme", "typeField": "Entity_SubjectType_ClassificationCode",
             "dateField": "fileGenerationDate"}


class SanctionsList:
    """One list. `source` comes from sanctions_lists.json: id, label, url, format, field names, optional apiKeyEnv/apiKeyHeader."""

    def __init__(self, url: str = DEFAULT_URL, fetch=None, source: dict[str, Any] | None = None) -> None:
        self.source = {"id": "eu", "label": "EU consolidated financial sanctions list", "format": "eu-csv", **(source or {})}
        self.url = self.source.get("url") or url
        self.label = self.source["label"]
        fields = EU_FIELDS if self.source["format"] == "eu-csv" else {}
        self.fields = {**fields, **{k: v for k, v in self.source.items() if k.endswith("Field")}}
        self._fetch = fetch or self._download
        self._lock = threading.Lock()
        self._loaded_at: datetime | None = None
        self.generated: str | None = None
        self._names: dict[str, list[dict[str, str]]] = {}
        self._tokens: dict[str, set[str]] = {}
        self.error: str | None = None

    def _download(self) -> bytes:
        if not self.url.startswith("https://"):
            raise ValueError("sanctions list URL must be https")
        headers = {"User-Agent": "bid-compliance-portal"}
        key_env = self.source.get("apiKeyEnv")  # the key lives in an environment variable, never in the config file
        if key_env:
            headers[self.source.get("apiKeyHeader", "Authorization")] = os.environ.get(key_env, "")
        request = urllib.request.Request(self.url, headers=headers)
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - https only, URL from config
            return response.read()

    def load(self, data: bytes) -> None:
        names: dict[str, list[dict[str, str]]] = {}
        tokens: dict[str, set[str]] = {}
        generated = None
        f = self.fields
        name_field = f.get("nameField", "name")
        for row in _rows(data, self.source):
            generated = generated or _pick(row, f.get("dateField")) or None
            whole = _pick(row, name_field)
            key = normalise(whole)
            if not key:
                continue
            entry = {"name": whole.strip(), "reference": _pick(row, f.get("referenceField")),
                     "programme": _pick(row, f.get("programmeField")), "type": _pick(row, f.get("typeField")), "list": self.label}
            bucket = names.setdefault(key, [])
            if all(e["reference"] != entry["reference"] for e in bucket):
                bucket.append(entry)
            for token in key.split():
                if len(token) >= 4:
                    tokens.setdefault(token, set()).add(key)
        self._names, self._tokens, self.generated = names, tokens, generated

    def ensure(self) -> bool:
        """Load or refresh the list when stale. False when no list is available at all."""
        with self._lock:
            now = datetime.now(UTC)
            if self._loaded_at and now - self._loaded_at < REFRESH:
                return True
            try:
                self.load(self._fetch())
                self._loaded_at, self.error = now, None
            except Exception as error:
                self.error = str(error)
                if not self._names:
                    self._loaded_at = None
                    return False
                self._loaded_at = now - REFRESH + timedelta(minutes=30)  # keep the old list, retry soon
            return True

    def screen(self, name: str) -> dict[str, Any] | None:
        """None when the name is clear; otherwise {"level": "match"|"possible", "entries": [...]}."""
        key = normalise(name)
        if not key:
            return None
        if key in self._names:
            return {"level": "match", "entries": self._names[key][:3]}
        candidates: set[str] = set()
        for token in key.split():
            candidates |= self._tokens.get(token, set())
            if len(candidates) > MAX_CANDIDATES:
                break
        best = sorted(((difflib.SequenceMatcher(None, key, c).ratio(), c) for c in list(candidates)[:MAX_CANDIDATES]), reverse=True)[:3]
        hits = [self._names[c][0] for ratio, c in best if ratio >= POSSIBLE_RATIO]
        return {"level": "possible", "entries": hits} if hits else None

    def status(self) -> dict[str, Any]:
        return {"id": self.source["id"], "label": self.label, "date": self.generated, "loaded": bool(self._names), "error": self.error}


class SanctionsSet:
    """Several lists screened together. Same interface as one list, so the decision code does not change."""

    def __init__(self, lists: list[SanctionsList]) -> None:
        self.lists = lists

    def ensure(self) -> bool:
        return any([item.ensure() for item in self.lists])  # load every list; one failure must not hide the others

    @property
    def generated(self) -> str | None:
        dates = [f"{item.label}: {item.generated or 'undated'}" for item in self.lists if item._names]
        return "; ".join(dates) or None

    def screen(self, name: str) -> dict[str, Any] | None:
        hits = [hit for hit in (item.screen(name) for item in self.lists if item._names) if hit]
        if not hits:
            return None
        hits.sort(key=lambda hit: hit["level"] != "match")
        return {"level": hits[0]["level"], "entries": [e for hit in hits for e in hit["entries"]][:6]}

    def status(self) -> list[dict[str, Any]]:
        return [item.status() for item in self.lists]


def load_sanctions(path: str | Path | None = None, url_override: str | None = None) -> SanctionsSet | None:
    """Build the set from sanctions_lists.json. `url_override` (SANCTIONS_LIST_URL) replaces the EU list URL; '' drops the EU list."""
    config = json.loads(Path(path or Path(__file__).parent / "sanctions_lists.json").read_text(encoding="utf-8"))
    lists = []
    for source in config["lists"]:
        if source.get("enabled", True) is False:
            continue
        if source["id"] == "eu" and url_override is not None:
            if not url_override:
                continue
            source = {**source, "url": url_override}
        lists.append(SanctionsList(source=source))
    return SanctionsSet(lists) if lists else None
