from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


def _split_csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip().lower() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    source_url: str
    ocds_feed_url: str
    ted_enabled: bool
    allowed_hosts: tuple[str, ...]
    foundry_endpoint: str
    foundry_deployment: str
    foundry_api_version: str
    layer_model_allowed_hosts: tuple[str, ...]
    storage_account_url: str
    storage_container: str
    local_state_path: Path
    agent_spec_path: Path
    agent_spec_schema_path: Path
    portal_dir: Path
    max_source_bytes: int
    model_timeout_seconds: float
    allow_local_model: bool
    portal_db_path: Path
    database_url: str
    seed_demo_tenders: bool
    web_dir: Path
    ingest_interval_seconds: int
    screening_interval_seconds: int
    screening_spec_path: Path

    @classmethod
    def from_env(cls) -> "Settings":
        root = Path(__file__).resolve().parents[3]
        data_dir = Path("/app/data") if root == Path("/app") else root / "ingestion/data"
        source_url = os.getenv("SOURCE_URL", "").strip()
        configured_hosts = _split_csv(os.getenv("ALLOWED_HOSTS", ""))
        ocds_feed_url = os.getenv("OCDS_FEED_URL", "").strip()
        ted_enabled = os.getenv("TED_ENABLED", "false").lower() == "true"
        derived = tuple(
            host
            for host in ((urlparse(url).hostname or "").lower() for url in (source_url, ocds_feed_url))
            if host
        ) + (("api.ted.europa.eu",) if ted_enabled else ())
        allowed_hosts = configured_hosts or derived

        return cls(
            source_url=source_url,
            ocds_feed_url=ocds_feed_url,
            ted_enabled=ted_enabled,
            allowed_hosts=allowed_hosts,
            foundry_endpoint=os.getenv("FOUNDRY_ENDPOINT", "").rstrip("/"),
            foundry_deployment=os.getenv("FOUNDRY_DEPLOYMENT", "gpt-4.1-mini"),
            foundry_api_version=os.getenv("FOUNDRY_API_VERSION", "2024-10-21"),
            layer_model_allowed_hosts=_split_csv(os.getenv("MODEL_ALLOWED_HOSTS", "") + "," + os.getenv("LAYER_MODEL_ALLOWED_HOSTS", "")),
            storage_account_url=os.getenv("AZURE_STORAGE_ACCOUNT_URL", "").rstrip("/"),
            storage_container=os.getenv("AZURE_STORAGE_CONTAINER", "ingestion-data"),
            local_state_path=Path(os.getenv("LOCAL_STATE_PATH", str(data_dir / "state.json"))),
            agent_spec_path=Path(
                os.getenv(
                    "AGENT_SPEC_PATH",
                    str(root / "specs/agent-definitions/ingestion.agent.yaml"),
                )
            ),
            agent_spec_schema_path=Path(
                os.getenv(
                    "AGENT_SPEC_SCHEMA_PATH",
                    str(root / "specs/agent-spec/agent-spec.schema.json"),
                )
            ),
            portal_dir=Path(os.getenv("PORTAL_DIR", str(root / "mockup"))),
            web_dir=Path(os.getenv("WEB_DIR", str(root / "web/dist"))),
            ingest_interval_seconds=int(os.getenv("INGEST_INTERVAL_SECONDS", "0")),
            screening_interval_seconds=int(os.getenv("SCREENING_INTERVAL_SECONDS", "0")),
            screening_spec_path=Path(
                os.getenv(
                    "SCREENING_SPEC_PATH",
                    str(root / "specs/agent-definitions/screening.agent.yaml"),
                )
            ),
            max_source_bytes=int(os.getenv("MAX_SOURCE_BYTES", "1048576")),
            model_timeout_seconds=float(os.getenv("MODEL_TIMEOUT_SECONDS", "45")),
            allow_local_model=os.getenv("ALLOW_LOCAL_MODEL", "false").lower() == "true",
            portal_db_path=Path(os.getenv("PORTAL_DB_PATH", str(data_dir / "portal.sqlite3"))),
            database_url=os.getenv("DATABASE_URL", ""),
            seed_demo_tenders=os.getenv("SEED_DEMO_TENDERS", "true").lower() == "true",
        )
