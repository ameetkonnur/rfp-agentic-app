from __future__ import annotations

import json
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from .config import Settings
from .portal import PortalStore


class Sources(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notice_url: str = Field(max_length=2048)
    ocds_url: str = Field(max_length=2048)
    ted: bool
    nato_simulated: bool
    sanctions: list[str] = Field(max_length=100)

    @property
    def has_live_feed(self) -> bool:
        return bool(self.notice_url or self.ocds_url or self.ted)


def setting(store: PortalStore, key: str):
    with store.connection() as db:
        row = db.execute("SELECT value FROM portal_setting WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else None


def save_setting(store: PortalStore, key: str, value) -> None:
    with store.connection() as db:
        if value is None:
            db.execute("DELETE FROM portal_setting WHERE key = ?", (key,))
        else:
            db.execute("""INSERT INTO portal_setting (key, value) VALUES (?, ?)
                          ON CONFLICT (key) DO UPDATE SET value = excluded.value""", (key, json.dumps(value)))


def default_sources(config: Settings, sanctions_ids: list[str]) -> Sources:
    return Sources(notice_url=config.source_url, ocds_url=config.ocds_feed_url, ted=config.ted_enabled,
                   nato_simulated=True, sanctions=sanctions_ids)


def validate_sources(sources: Sources, config: Settings, sanctions_ids: list[str]) -> None:
    if not set(sources.sanctions).issubset(sanctions_ids):
        raise ValueError("Select only sanctions lists provisioned by the deployment.")
    for label, url in (("Notice", sources.notice_url), ("OCDS", sources.ocds_url)):
        if not approved_source_url(url, config.allowed_hosts):
            raise ValueError(f"{label} URL must use HTTPS on a host approved by the deployment, without credentials or fragments.")


def approved_source_url(url: str, hosts: tuple[str, ...]) -> bool:
    if not url:
        return True
    if any(c.isspace() or ord(c) < 32 or c == "\\" for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and parsed.hostname in hosts and parsed.port in (None, 443)
                and parsed.username is None and parsed.password is None and not parsed.fragment)
    except ValueError:
        return False
