from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import lru_cache
from hmac import compare_digest
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field

from .bidflow import AGENT_IDS, CATALOGUE, ROLES, BidflowService
from .dossier import dossier, overview, rows, tracker
from .drafting import draft_proposal
from .evidence import KINDS as EVIDENCE_KINDS, add_evidence, remove_evidence
from .evals import get_run as get_eval, list_runs as list_evals, start as start_eval
from .layers import KINDS as LAYER_KINDS, add_layer_input, extract_annex, remove_layer_input
from .layer_ai import (LayerAIOptions, LayerModelEndpoints, global_layer_ai, global_layer_model_endpoints,
                       initialize_layer_model_endpoints, layer_ai_state, require_layer_ai,
                       save_layer_ai, save_layer_model_endpoints)
from .layer_model import LayerModelRouter
from .guard import reject_classified
from .pack import build_pack, to_markdown
from . import registry as agent_registry
from . import usage
from . import supply
from .operations import operations
from .remote import agent_url, host_kind
from .sanctions import SanctionsSet, load_sanctions
from .backtest import MAX_UPLOAD_BYTES, BacktestService, read_document
from .config import Settings
from .database import request_scope
from . import discovery_settings
from .discovery_settings import DiscoverySettings
from .model import AzureFoundryModel, DeterministicTestModel
from .portal import STAGES, CandidateConfirmation, Store, TenderInput, portal_store, router
from .portal_config import Sources, approved_source_url, default_sources, save_setting, setting, validate_sources
from .prompt_config import ADVISORY_POLICY, INPUT_POLICY, PROMPTS
from .repository import BlobRepository, LocalRepository, PortalRepository, Repository
from .runner import IngestionRunner
from .safe_fetch import SafeHttpFetcher
from .screening import ScreeningService
from .ted import TED_SEARCH_URL
from .specs import load_agent_spec


@lru_cache
def settings() -> Settings:
    return Settings.from_env()


def prompt_override(key: str) -> str | None:
    return setting(portal_store(), f"prompt:{key}")


discovery_settings.use_loader(lambda: setting(portal_store(), "discovery"))


def model_allowed_hosts(config: Settings) -> tuple[str, ...]:
    default_host = urlsplit(config.foundry_endpoint).hostname
    return tuple(dict.fromkeys((*config.layer_model_allowed_hosts, *((default_host,) if default_host else ()))))


@lru_cache
def provisioned_sanctions() -> SanctionsSet:
    return load_sanctions(os.environ.get("SANCTIONS_LISTS_FILE"), os.environ.get("SANCTIONS_LIST_URL")) or SanctionsSet([])


def source_defaults(config: Settings) -> Sources:
    return default_sources(config, [item.source["id"] for item in provisioned_sanctions().lists])


def active_sources(config: Settings) -> Sources:
    saved = setting(portal_store(), "sources")
    if saved is not None:
        selected = Sources.model_validate(saved)
        for key in ("notice_url", "ocds_url"):
            if not approved_source_url(getattr(selected, key), config.allowed_hosts):
                setattr(selected, key, "")
        return selected
    return source_defaults(config)


def active_sanctions() -> SanctionsSet | None:
    selected = active_sources(settings()).sanctions
    lists = [item for item in provisioned_sanctions().lists if item.source["id"] in selected]
    return SanctionsSet(lists) if lists else None


@lru_cache
def repository() -> Repository:
    config = settings()
    if config.storage_account_url:
        snapshots = BlobRepository(config.storage_account_url, config.storage_container)
    else:
        snapshots = LocalRepository(config.local_state_path)
    return PortalRepository(portal_store(), snapshots)


@lru_cache
def runner() -> IngestionRunner:
    config = settings()
    spec, digest = load_agent_spec(config.agent_spec_path, config.agent_spec_schema_path)
    if config.foundry_endpoint or any(item["endpoint"] for item in global_layer_model_endpoints(portal_store()).values()):
        model = AzureFoundryModel(
            config.foundry_endpoint or "https://unconfigured.invalid",
            config.foundry_deployment,
            config.foundry_api_version,
            config.model_timeout_seconds,
            prompt_override,
            LayerModelRouter(portal_store(), None, model_allowed_hosts(config),
                             config.model_timeout_seconds, prompt_override).chat,
        )
    elif config.allow_local_model:
        model = DeterministicTestModel()
    else:
        raise RuntimeError("FOUNDRY_ENDPOINT is required unless ALLOW_LOCAL_MODEL=true")
    return IngestionRunner(
        SafeHttpFetcher((*config.allowed_hosts, "api.ted.europa.eu"), config.max_source_bytes),
        model,
        repository(),
        spec["metadata"]["version"],
        digest,
    )


agent_status: dict[str, Any] = {"last_run_at": None, "last_error": None}
screening_status: dict[str, Any] = {"last_run_at": None, "last_error": None, "last_assessed": None}
bidflow_status: dict[str, Any] = {"last_run_at": None, "last_error": None, "last_assessed": None}
STAGE_LIST = Literal["intake", "qualification", "intake,qualification"]


class RuleInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=500)
    weight: int = Field(ge=0, le=100)
    hard: bool = False
    stages: STAGE_LIST = "qualification"


class RuleChanges(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    text: str | None = Field(default=None, min_length=1, max_length=500)
    weight: int | None = Field(default=None, ge=0, le=100)
    hard: bool | None = None
    stages: STAGE_LIST | None = None
    enabled: bool | None = None
    params: dict[str, Any] | None = None


@lru_cache
def screening_service() -> ScreeningService:
    config = settings()
    spec, digest = load_agent_spec(config.screening_spec_path, config.agent_spec_schema_path)
    try:
        judge = getattr(runner().model, "evaluate_rule", None)  # AI rules need a real model
    except RuntimeError:
        judge = None
    return ScreeningService(portal_store(), spec["metadata"]["version"], digest, judge)


@lru_cache
def bidflow_service() -> BidflowService:
    config = settings()
    agents = {}
    for agent_id in AGENT_IDS:
        spec, digest = load_agent_spec(config.screening_spec_path.parent / f"{agent_id}.agent.yaml", config.agent_spec_schema_path)
        agents[agent_id] = (spec["metadata"]["version"], digest)
    spec, digest = load_agent_spec(config.screening_spec_path, config.agent_spec_schema_path)
    agents["screening"] = (spec["metadata"]["version"], digest)
    try:
        ask = getattr(runner().model, "ask_json", None)  # decisions that need AI abstain without a real model
    except RuntimeError:
        ask = None
    return BidflowService(portal_store(), agents, ask, screening_service(), active_sanctions,
                          LayerModelRouter(portal_store(), ask, model_allowed_hosts(config),
                                           config.model_timeout_seconds, prompt_override).ask)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@lru_cache
def backtest_service() -> BacktestService:
    try:
        extract = getattr(runner().model, "extract_tender", None)
    except RuntimeError:
        extract = None
    return BacktestService(screening_service(), extract)


def run_screening() -> dict[str, Any]:
    try:
        result = screening_service().run()
    except Exception as error:
        screening_status.update(last_error=str(error), last_run_at=_now())
        raise HTTPException(status_code=502, detail=str(error)) from error
    screening_status.update(last_error=None, last_run_at=_now(), last_assessed=result["assessed"])
    return result


async def _screening_loop(interval: int) -> None:
    while True:
        try:
            await asyncio.to_thread(run_screening)
        except Exception:
            pass  # run_screening() already recorded the failure
        await asyncio.sleep(interval)


def run_bidflow() -> dict[str, Any]:
    try:
        result = bidflow_service().run()
    except Exception as error:
        bidflow_status.update(last_error=str(error), last_run_at=_now())
        raise HTTPException(status_code=502, detail=str(error)) from error
    bidflow_status.update(last_error=None, last_run_at=_now(), last_assessed=result["assessed"])
    return result


async def _bidflow_loop(interval: int) -> None:
    while True:
        try:
            await asyncio.to_thread(run_bidflow)
        except Exception:
            pass  # run_bidflow() already recorded the failure
        await asyncio.sleep(interval)


async def _ingestion_loop(interval: int) -> None:
    while True:
        try:
            if (await asyncio.to_thread(active_sources, settings())).has_live_feed:
                await asyncio.to_thread(ingest)
        except Exception:
            pass  # ingest() already recorded the failure; keep the agent alive
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_: FastAPI):
    config = settings()
    portal_store().initialize(config.seed_demo_tenders)
    save_layer_ai(portal_store(), LayerAIOptions(), "System: initialise layer AI policy", initialize=True)
    initialize_layer_model_endpoints(portal_store(), config.layer_model_allowed_hosts)
    if config.seed_demo_tenders:
        from .demo import seed

        seed(portal_store())
    if config.foundry_endpoint or config.allow_local_model:
        runner()
    task = None
    screening_task = None
    bidflow_task = None
    if config.ingest_interval_seconds > 0:
        task = asyncio.create_task(_ingestion_loop(config.ingest_interval_seconds))
    if config.screening_interval_seconds > 0:
        screening_task = asyncio.create_task(_screening_loop(config.screening_interval_seconds))
        bidflow_task = asyncio.create_task(_bidflow_loop(config.screening_interval_seconds))
    yield
    for running in (task, screening_task, bidflow_task):
        if running:
            running.cancel()


app = FastAPI(
    title="Agentic Bid Compliance Ingestion",
    version="0.1.0",
    lifespan=lifespan,
)


class OneDatabaseConnection:
    """Each API request reuses one database connection instead of opening one per lookup."""

    def __init__(self, inner) -> None:
        self.inner = inner

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.inner(scope, receive, send)
        with request_scope():
            await self.inner(scope, receive, send)


app.add_middleware(OneDatabaseConnection)
app.include_router(router)


def config_access(request: Request) -> bool:
    key = os.getenv("PORTAL_CONFIG_ADMIN_KEY", "")
    supplied = request.headers.get("X-Portal-Config-Key", "")
    return bool(key and compare_digest(key.encode(), supplied.encode()))


def require_config_access(request: Request) -> None:
    if not os.getenv("PORTAL_CONFIG_ADMIN_KEY", ""):
        raise HTTPException(403, "Editing is disabled. Set PORTAL_CONFIG_ADMIN_KEY on the server.")
    if not config_access(request):
        raise HTTPException(403, "A valid configuration key is required.")


@lru_cache
def standing_instructions() -> list[dict[str, Any]]:
    config = settings()
    paths = {"ingestion": config.agent_spec_path, "screening": config.screening_spec_path,
             **{name: config.screening_spec_path.parent / f"{name}.agent.yaml" for name in (*AGENT_IDS, "backtest")}}
    results = [{"label": "Model input policy", "instructions": [INPUT_POLICY, ADVISORY_POLICY]}]
    for path in paths.values():
        spec, _ = load_agent_spec(path, config.agent_spec_schema_path)
        body = spec["spec"]
        results.append({"label": spec["metadata"]["name"],
                        "instructions": [body["mission"]["purpose"],
                                         *(item["statement"] for item in body.get("tenets", [])),
                                         *(f"Never: {item}" for item in (*body["mission"].get("nonGoals", []),
                                                                         *body["autonomy"].get("prohibitedDecisions", []))),
                                         *body.get("instructions", [])]})
    return results


@app.get("/api/configuration")
def configuration(request: Request, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    config = settings()
    can_edit = config_access(request)
    sources = active_sources(config).model_dump()
    if not can_edit:
        for field in ("notice_url", "ocds_url"):
            if sources[field]:
                sources[field] = "(URL details hidden; unlock to view)"
    return {"editingEnabled": bool(os.getenv("PORTAL_CONFIG_ADMIN_KEY", "")), "canEdit": can_edit,
            "prompts": [{**prompt, "override": prompt_override(key)} for key, prompt in PROMPTS.items()],
            "standingInstructions": standing_instructions(),
            "sources": sources, "layerAi": global_layer_ai(portal_store()),
            "discovery": _fresh_discovery().model_dump(), "discoveryDefaults": DiscoverySettings().model_dump(),
            "layerModelEndpoints": global_layer_model_endpoints(portal_store(), reveal=can_edit),
            "modelDefaults": {"endpoint": config.foundry_endpoint if can_edit else ("(unlock to view)" if config.foundry_endpoint else ""),
                              "deployment": config.foundry_deployment, "api_version": config.foundry_api_version},
            "allowedModelHosts": model_allowed_hosts(config),
            "allowedHosts": config.allowed_hosts, "tedUrl": TED_SEARCH_URL,
            "sanctionsLists": [{"id": item.source["id"], "label": item.label}
                               for item in provisioned_sanctions().lists]}


class PromptChange(BaseModel):
    text: str | None = Field(max_length=8000)


@app.put("/api/configuration/prompts/{key}", status_code=204)
def configure_prompt(key: str, change: PromptChange, request: Request) -> None:
    require_config_access(request)
    if key not in PROMPTS:
        raise HTTPException(404, "Unknown prompt.")
    if change.text is not None and not change.text.strip():
        raise HTTPException(422, "Enter prompt text or restore the default.")
    save_setting(portal_store(), f"prompt:{key}", change.text)


@app.put("/api/configuration/sources", status_code=204)
async def configure_sources(request: Request) -> None:
    require_config_access(request)
    try:
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else None
        sources = Sources.model_validate(body) if body is not None else None
    except (json.JSONDecodeError, ValueError) as error:
        raise HTTPException(422, "Provide all source settings as a JSON object, or null to restore deployment defaults.") from error
    if sources is not None:
        try:
            validate_sources(sources, settings(), source_defaults(settings()).sanctions)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    save_setting(portal_store(), "sources", sources.model_dump() if sources is not None else None)


def _fresh_discovery() -> DiscoverySettings:
    discovery_settings.refresh()
    return discovery_settings.current()


@app.put("/api/configuration/discovery", status_code=204)
async def configure_discovery(request: Request) -> None:
    require_config_access(request)
    try:
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else None
        chosen = DiscoverySettings.model_validate(body) if body is not None else None
    except (json.JSONDecodeError, ValueError) as error:
        raise HTTPException(422, f"Check the discovery settings: {error}") from error
    save_setting(portal_store(), "discovery", chosen.model_dump() if chosen is not None else None)
    discovery_settings.refresh()


@app.put("/api/configuration/layer-ai", status_code=204)
async def configure_layer_ai(request: Request) -> None:
    require_config_access(request)
    try:
        options = LayerAIOptions.model_validate(await request.json())
    except ValueError as error:
        raise HTTPException(422, "Provide layer3 and layer4 as booleans.") from error
    await asyncio.to_thread(save_layer_ai, portal_store(), options, "Configuration administrator")


@app.put("/api/configuration/layer-model-endpoints", status_code=204)
async def configure_layer_model_endpoints(request: Request) -> None:
    require_config_access(request)
    try:
        endpoints = LayerModelEndpoints.model_validate(await request.json())
    except ValueError as error:
        raise HTTPException(422, "Provide valid default and Layer 1-4 model endpoint settings.") from error
    # Older clients saving only Layer 3/4 must not erase the other model settings.
    current = global_layer_model_endpoints(portal_store())
    merged = {key: {name: value for name, value in current[key].items() if name != "api_key_configured"}
              for key in current}
    for key in endpoints.model_fields_set:
        merged[key] = getattr(endpoints, key).model_dump()
    endpoints = LayerModelEndpoints.model_validate(merged)
    await asyncio.to_thread(save_layer_model_endpoints, portal_store(), endpoints, "Configuration administrator",
                            model_allowed_hosts(settings()))
    runner.cache_clear()
    screening_service.cache_clear()
    bidflow_service.cache_clear()
    backtest_service.cache_clear()


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok", "agent": "ingestion"}


@app.get("/api/opportunities")
def opportunities() -> dict[str, Any]:
    items = repository().list_opportunities()
    return {"count": len(items), "items": items}


@app.post("/api/opportunities/{identifier}/confirm", status_code=201)
def confirm_opportunity(identifier: str, confirmation: CandidateConfirmation, store: Store):
    candidate = next(
        (item for item in repository().list_opportunities() if item["id"] == identifier), None,
    )
    if candidate is None:
        raise HTTPException(404, "Candidate not found")
    try:
        tender = TenderInput(
            title=candidate["title"],
            external_reference=candidate["externalReference"],
            procurement_framework=confirmation.procurement_framework,
            region_codes=candidate["regions"],
            response_due_at=candidate["responseDueAt"],
            estimated_value=candidate.get("estimatedValue"),
            currency_code=candidate.get("currency") or "SEK",
            attachment_url=candidate["sourceUrl"],
        )
    except ValueError as error:
        raise HTTPException(422, f"Candidate metadata needs correction: {error}") from error
    return store.create(tender, candidate, confirmation.rationale)


@app.post("/api/ingest/nato-simulated")
def ingest_nato_simulated() -> dict[str, Any]:
    """Simulated NATO source: NATO portals publish no public feed."""
    if not active_sources(settings()).nato_simulated:
        raise HTTPException(403, "The simulated NATO source is disabled in Configuration.")
    return runner().run_simulated_nato()


@app.post("/api/ingest")
def ingest() -> dict[str, Any]:
    sources = active_sources(settings())
    if not sources.has_live_feed:
        raise HTTPException(status_code=503, detail="No live intake source is enabled in Configuration.")
    jobs = []
    if sources.ocds_url:
        jobs.append(("feed", lambda: runner().run_feed(sources.ocds_url)))
    if sources.ted:
        jobs.append(("ted", lambda: runner().run_feed(TED_SEARCH_URL)))
    if sources.notice_url:
        jobs.append(("notice", lambda: runner().run(sources.notice_url)))
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for name, job in jobs:
        try:
            result = job()
            results.append(result)
            if result.get("error"):
                errors.append(f"{name}: {result['error']['message']}")
        except Exception as error:
            errors.append(f"{name}: {error}")
    agent_status.update(last_error="; ".join(errors) or None, last_run_at=_now())
    if not results:
        raise HTTPException(status_code=502, detail="; ".join(errors))
    if len(results) == 1:
        return results[0]
    return {
        **results[0],
        "runs": [
            {"runId": r["runId"], "sourceUrl": r["sourceUrl"], "status": r["status"],
             "metrics": r.get("metrics")}
            for r in results
        ],
    }


@app.get("/api/audit")
def audit_runs(limit: int = 100) -> list[dict[str, Any]]:
    """Newest first: one row per agent run, without the per-item detail."""
    with portal_store().connection() as db:
        rows = db.execute(
            "SELECT output_json FROM agent_run ORDER BY started_at DESC LIMIT ?", (min(max(limit, 1), 500),),
        ).fetchall()
    summaries = []
    for row in rows:
        run = json.loads(row["output_json"])
        items = run.pop("items", [])
        summaries.append({**run, "itemCount": len(items)})
    return summaries


@app.get("/api/audit/{run_id}")
def audit_run(run_id: str) -> dict[str, Any]:
    with portal_store().connection() as db:
        row = db.execute("SELECT output_json FROM agent_run WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown run")
    return json.loads(row["output_json"])


@app.post("/api/screening/run")
def screening_run() -> dict[str, Any]:
    return run_screening()


class SettingsChanges(BaseModel):
    autoQualify: bool | None = None
    minScore: int | None = Field(default=None, ge=0, le=100)
    pursueAt: int | None = Field(default=None, ge=0, le=100)
    reviewAt: int | None = Field(default=None, ge=0, le=100)
    maxAiChecksPerRun: int | None = Field(default=None, ge=0, le=1000)


@app.get("/api/screening/settings")
def screening_settings() -> dict[str, Any]:
    return screening_service().settings()


@app.put("/api/screening/settings")
def screening_settings_update(changes: SettingsChanges) -> dict[str, Any]:
    try:
        return screening_service().update_settings(changes.model_dump(exclude_none=True))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/screening/rules")
def screening_rules() -> list[dict[str, Any]]:
    return screening_service().rules()


@app.post("/api/screening/rules", status_code=201)
def screening_rule_add(rule: RuleInput) -> dict[str, Any]:
    return screening_service().add_rule(rule.name, rule.text, rule.weight, rule.hard, rule.stages)


@app.put("/api/screening/rules/{rule_id}")
def screening_rule_update(rule_id: str, changes: RuleChanges) -> dict[str, Any]:
    try:
        return screening_service().update_rule(rule_id, changes.model_dump(exclude_none=True))
    except KeyError:
        raise HTTPException(404, "Unknown rule") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.delete("/api/screening/rules/{rule_id}", status_code=204)
def screening_rule_delete(rule_id: str) -> None:
    try:
        screening_service().delete_rule(rule_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/tenders/{identifier}/screening")
def tender_screening(identifier: str, store: Store) -> dict[str, Any]:
    store.detail(identifier)
    assessment = screening_service().latest(identifier)
    if assessment is None:
        raise HTTPException(404, "No screening assessment yet")
    return assessment


Outcome = Literal["won", "lost", "no-bid"]


class OutcomeChange(BaseModel):
    outcome: Outcome | None = None


@app.post("/api/backtests", status_code=201)
async def backtest_create(request: Request, name: str, outcome: Outcome | None = None,
                          asOf: str | None = None) -> dict[str, Any]:
    """The request body is the raw PDF or text file, so no multipart dependency is needed."""
    content = await request.body()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_BYTES // 1_000_000} MB")
    try:
        text = read_document(content)
        return await asyncio.to_thread(backtest_service().create, name[:200], text, outcome, asOf)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/backtests")
def backtest_list() -> list[dict[str, Any]]:
    return backtest_service().list()


@app.get("/api/backtests/{case_id}")
def backtest_get(case_id: str) -> dict[str, Any]:
    try:
        return backtest_service().get(case_id)
    except KeyError:
        raise HTTPException(404, "Unknown backtest") from None


@app.post("/api/backtests/{case_id}/run")
def backtest_rerun(case_id: str) -> dict[str, Any]:
    """Replay with the rules as they are now, keeping the original as-of date."""
    try:
        return backtest_service().rerun(case_id)
    except KeyError:
        raise HTTPException(404, "Unknown backtest") from None


@app.put("/api/backtests/{case_id}")
def backtest_outcome(case_id: str, change: OutcomeChange) -> dict[str, Any]:
    try:
        return backtest_service().set_outcome(case_id, change.outcome)
    except KeyError:
        raise HTTPException(404, "Unknown backtest") from None


@app.delete("/api/backtests/{case_id}", status_code=204)
def backtest_delete(case_id: str) -> None:
    backtest_service().delete(case_id)


class InputsBody(BaseModel):
    destinations: list[str] = Field(default_factory=list, max_length=20)
    endUser: str = Field(default="", max_length=200)
    firstDeliveryDate: str = Field(default="", max_length=10, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    products: list[dict[str, str]] = Field(default_factory=list, max_length=20)
    suppliers: list[dict[str, str]] = Field(default_factory=list, max_length=30)
    name: str = Field(default="", max_length=80)
    role: str = "bid_director"


class DecisionBody(BaseModel):
    action: Literal["approve", "reject", "require", "reopen"]
    role: Literal["export_control_officer", "bid_director"]
    name: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=1000)


class AdvanceBody(BaseModel):
    role: Literal["export_control_officer", "bid_director"]
    name: str = Field(default="", max_length=80)


@app.get("/api/decision-catalogue")
def decision_catalogue() -> dict[str, Any]:
    return {"roles": ROLES, "decisions": CATALOGUE}


@app.get("/api/journey")
def journey() -> dict[str, Any]:
    return bidflow_service().overview()


@app.get("/api/overview")
def portfolio_overview() -> dict[str, Any]:
    return overview(bidflow_service())


@app.get("/api/suppliers")
def suppliers_across_tenders() -> dict[str, Any]:
    return supply.supplier_portfolio(portal_store())


@app.get("/api/tenders/{identifier}/workspace")
def tender_workspace(identifier: str) -> dict[str, Any]:
    return supply.view(bidflow_service(), identifier)


@app.put("/api/tenders/{identifier}/workspace")
def tender_workspace_save(identifier: str, body: supply.SavePlan) -> dict[str, Any]:
    return supply.save(bidflow_service(), identifier, body)


@app.post("/api/tenders/{identifier}/workspace/prepare")
def tender_workspace_prepare(identifier: str, body: supply.Review) -> dict[str, Any]:
    return supply.prepare(bidflow_service(), identifier, body)


@app.post("/api/tenders/{identifier}/workspace/review")
def tender_workspace_review(identifier: str, body: supply.Review) -> dict[str, Any]:
    return supply.review(bidflow_service(), identifier, body)


@app.post("/api/tenders/{identifier}/workspace/release")
def tender_workspace_release(identifier: str, body: supply.Review) -> dict[str, Any]:
    return supply.release(bidflow_service(), identifier, body)


@app.post("/api/tenders/{identifier}/workspace/return")
def tender_workspace_return(identifier: str, body: supply.Review) -> dict[str, Any]:
    return supply.return_for_changes(bidflow_service(), identifier, body)


@app.post("/api/tenders/{identifier}/proof-files", status_code=201)
async def tender_proof_upload(identifier: str, request: Request, evidence_id: str, name: str, role: str, user: str) -> dict[str, Any]:
    content = await request.body()
    if len(content) > 2_000_000:
        raise HTTPException(413, "Proof uploads are limited to 2 MB. Keep classified proof outside this portal.")
    try:
        text = read_document(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return await asyncio.to_thread(supply.add_proof, bidflow_service(), identifier, evidence_id, name, content, text, role, user)


@app.get("/api/tenders/{identifier}/proof-files/{file_id}")
def tender_proof_download(identifier: str, file_id: str) -> Response:
    import base64

    with portal_store().connection() as db:
        row = db.execute("SELECT content_base64, media_type, file_name FROM bid_proof_file WHERE id = ? AND rfp_id = ?", (file_id, identifier)).fetchone()
    if not row:
        raise HTTPException(404, "Proof file not found")
    from urllib.parse import quote

    return Response(base64.b64decode(row["content_base64"]), media_type=row["media_type"],
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row['file_name'])}", "X-Content-Type-Options": "nosniff"})


@app.get("/api/stages/{stage}/rfps")
def stage_rfps(stage: str) -> dict[str, Any]:
    if stage not in dict(STAGES):
        raise HTTPException(404, "Unknown stage")
    return {"stage": stage, "items": [r for r in rows(bidflow_service()) if r["stage"] == stage]}


@app.get("/api/tenders/{identifier}/ai-usage")
def tender_ai_usage(identifier: str) -> dict[str, Any]:
    return usage.summary(portal_store(), identifier)


@app.get("/api/ai-usage")
def ai_usage() -> dict[str, Any]:
    return usage.summary(portal_store())


@app.get("/api/tracker")
def tender_tracker() -> dict[str, Any]:
    return tracker(bidflow_service())


@app.get("/api/tenders/{identifier}/dossier")
def tender_dossier(identifier: str) -> dict[str, Any]:
    return dossier(bidflow_service(), identifier)


@app.get("/api/tenders/{identifier}/pack")
def tender_pack(identifier: str) -> dict[str, Any]:
    return build_pack(bidflow_service(), identifier)


@app.get("/api/tenders/{identifier}/pack.md")
def tender_pack_markdown(identifier: str) -> Response:
    pack = build_pack(bidflow_service(), identifier)
    return Response(to_markdown(pack), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="proof-pack-{identifier[:8]}.md"'})


@app.post("/api/tenders/{identifier}/proposal-draft")
async def tender_proposal_draft(identifier: str, role: str = "bid_director", user: str = "") -> dict[str, Any]:
    actor = ROLES.get(role, "User") + (f" ({user.strip()})" if user.strip() else "")
    return await asyncio.to_thread(draft_proposal, bidflow_service(), identifier, actor)


class EvidenceBody(BaseModel):
    kind: str = Field(max_length=40)
    title: str = Field(max_length=200)
    reference: str = Field(max_length=300)
    supplier: str = Field(default="", max_length=200)
    valid_until: str = Field(default="", max_length=10, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    note: str = Field(default="", max_length=500)
    name: str = Field(default="", max_length=80)
    role: str = "bid_director"


@app.get("/api/evidence-kinds")
def evidence_kinds() -> dict[str, str]:
    return EVIDENCE_KINDS


@app.post("/api/tenders/{identifier}/evidence", status_code=201)
def tender_evidence_add(identifier: str, body: EvidenceBody) -> dict[str, Any]:
    actor = ROLES.get(body.role, "User") + (f" ({body.name.strip()})" if body.name.strip() else "")
    add_evidence(bidflow_service(), identifier, body.model_dump(exclude={"name", "role"}), actor)
    return build_pack(bidflow_service(), identifier)


@app.delete("/api/tenders/{identifier}/evidence/{evidence_id}")
def tender_evidence_remove(identifier: str, evidence_id: str, role: str = "bid_director", user: str = "") -> dict[str, Any]:
    actor = ROLES.get(role, "User") + (f" ({user.strip()})" if user.strip() else "")
    remove_evidence(bidflow_service(), identifier, evidence_id, actor)
    return build_pack(bidflow_service(), identifier)


@app.get("/api/layer-kinds")
def layer_kinds() -> dict[str, str]:
    return LAYER_KINDS


class LayerBody(BaseModel):
    kind: str = Field(max_length=40)
    title: str = Field(max_length=200)
    text: str = Field(max_length=8000)
    prepared_by: str = Field(max_length=120)
    declared: bool = False
    name: str = Field(default="", max_length=80)
    role: str = "bid_director"


class EvalBody(BaseModel):
    mode: str = "labelled"
    runs: int = 3
    ack: bool = False


class TenderLayerAIChange(LayerAIOptions):
    name: str = Field(default="", max_length=80)
    role: Literal["export_control_officer", "bid_director"] = "bid_director"


@app.put("/api/tenders/{identifier}/layer-ai")
def tender_layer_ai(identifier: str, body: TenderLayerAIChange) -> dict[str, Any]:
    actor = ROLES[body.role] + (f" ({body.name.strip()})" if body.name.strip() else "")
    options = LayerAIOptions(layer3=body.layer3, layer4=body.layer4)
    save_layer_ai(portal_store(), options, actor, identifier)
    with portal_store().connection() as db:
        return layer_ai_state(db, identifier)


@app.post("/api/evals", status_code=202)
def evals_start(body: EvalBody) -> dict[str, str]:
    """Runs in the background. Live tenders follow global and per-tender layer AI permissions."""
    if body.mode != "labelled" and not body.ack:
        raise HTTPException(422, "Confirm that each tender's permitted layers may go to the configured AI model.")
    return {"id": start_eval(bidflow_service(), settings().foundry_deployment, body.mode, body.runs)}


@app.get("/api/evals")
def evals_list() -> list[dict[str, Any]]:
    return list_evals(bidflow_service())


@app.get("/api/evals/{identifier}")
def evals_get(identifier: str) -> dict[str, Any]:
    return get_eval(bidflow_service(), identifier)


@app.post("/api/tenders/{identifier}/annex-extract")
async def tender_annex_extract(identifier: str, request: Request, ack: bool = False, layer: int = 3) -> dict[str, Any]:
    """Raw PDF or text. Nothing is stored until a person reviews and saves the extracted text."""
    if not ack:
        raise HTTPException(422, "Confirm that this document may go to the configured AI model and any remote agent host.")
    if layer not in (3, 4):
        raise HTTPException(422, "Choose layer 3 or 4.")
    with portal_store().connection() as db:
        require_layer_ai(db, identifier, layer)
    content = await request.body()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_BYTES // 1_000_000} MB")
    try:
        text = read_document(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return await asyncio.to_thread(extract_annex, bidflow_service(), identifier, text, layer)


@app.post("/api/tenders/{identifier}/layer-inputs", status_code=201)
async def tender_layer_add(identifier: str, body: LayerBody) -> dict[str, Any]:
    actor = ROLES.get(body.role, "User") + (f" ({body.name.strip()})" if body.name.strip() else "")
    service = bidflow_service()
    await asyncio.to_thread(add_layer_input, service, identifier, body.model_dump(exclude={"name", "role"}), actor)
    await asyncio.to_thread(service.run_tender, identifier)
    return build_pack(service, identifier)


@app.delete("/api/tenders/{identifier}/layer-inputs/{input_id}")
async def tender_layer_remove(identifier: str, input_id: str, role: str = "bid_director", user: str = "") -> dict[str, Any]:
    actor = ROLES.get(role, "User") + (f" ({user.strip()})" if user.strip() else "")
    service = bidflow_service()
    await asyncio.to_thread(remove_layer_input, service, identifier, input_id, actor)
    await asyncio.to_thread(service.run_tender, identifier)
    return build_pack(service, identifier)


@app.get("/api/tenders/{identifier}/decisions")
def tender_decisions(identifier: str) -> dict[str, Any]:
    return bidflow_service().decisions(identifier)


@app.put("/api/tenders/{identifier}/inputs")
def tender_inputs(identifier: str, body: InputsBody) -> dict[str, Any]:
    inputs = body.model_dump(exclude={"name", "role"})
    reject_classified(inputs)
    inputs["destinations"] = [d.strip().upper() for d in inputs["destinations"] if d.strip()]
    actor = ROLES.get(body.role, "User") + (f" ({body.name.strip()})" if body.name.strip() else "")
    bidflow_service().save_inputs(identifier, inputs, actor)
    bidflow_service().run_tender(identifier)
    return bidflow_service().decisions(identifier)


@app.post("/api/tenders/{identifier}/documents", status_code=201)
async def tender_document_add(identifier: str, request: Request, name: str, kind: Literal["buyer", "proposal"] = "buyer",
                              role: str = "bid_director", user: str = "") -> dict[str, Any]:
    """Raw PDF or text body: the buyer's ITT/specification, or our proposal draft to check against the requirements."""
    content = await request.body()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_BYTES // 1_000_000} MB")
    try:
        text = read_document(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    reject_classified(text, header_only=(kind == "buyer"))
    actor = ROLES.get(role, "User") + (f" ({user.strip()})" if user.strip() else "")
    service = bidflow_service()
    await asyncio.to_thread(service.add_document, identifier, kind, name[:200], text, actor)
    await asyncio.to_thread(service.run_tender, identifier)
    return service.decisions(identifier)


@app.delete("/api/tenders/{identifier}/documents/{doc_id}")
def tender_document_remove(identifier: str, doc_id: str, role: str = "bid_director", user: str = "") -> dict[str, Any]:
    actor = ROLES.get(role, "User") + (f" ({user.strip()})" if user.strip() else "")
    bidflow_service().remove_document(identifier, doc_id, actor)
    bidflow_service().run_tender(identifier)
    return bidflow_service().decisions(identifier)


@app.post("/api/tenders/{identifier}/decisions/{code}")
def tender_decide(identifier: str, code: str, body: DecisionBody) -> dict[str, Any]:
    return bidflow_service().decide(identifier, code, body.action, body.role, body.name, body.note)


@app.post("/api/tenders/{identifier}/advance")
def tender_advance(identifier: str, body: AdvanceBody) -> dict[str, Any]:
    return bidflow_service().advance(identifier, body.role, body.name)


@app.post("/api/tenders/{identifier}/agents/run")
def tender_agents_run(identifier: str) -> dict[str, Any]:
    bidflow_service().run_tender(identifier, retry=True)
    return bidflow_service().decisions(identifier)


@app.get("/api/agents/registry")
def agents_registry() -> dict[str, Any]:
    return {"agents": [{"agent": agent, **record, "host": host_kind(agent_url(agent))}
                       for agent, record in agent_registry.load().items()]}


@app.get("/api/operations")
def operations_view() -> dict[str, Any]:
    state = agents_state()
    schedules = {"ingestion": {"group": "intake feed", "enabled": state["ingestion"]["enabled"],
                               "intervalSeconds": state["ingestion"]["interval_seconds"]},
                 "screening": {"group": "screening", "enabled": state["screening"]["enabled"],
                               "intervalSeconds": state["screening"]["interval_seconds"]},
                 "backtest": {"group": "on demand"}}
    for agent_id in AGENT_IDS:
        schedules[agent_id] = {"group": "bid decisions", "enabled": state["bidflow"]["enabled"],
                               "intervalSeconds": state["bidflow"]["interval_seconds"]}
    return operations(portal_store(), schedules, settings().foundry_deployment)


@app.get("/api/agents/status")
def agents_state() -> dict[str, Any]:
    config = settings()
    return {
        "ingestion": agent_state(),
        "screening": {
            "enabled": config.screening_interval_seconds > 0,
            "interval_seconds": config.screening_interval_seconds,
            **screening_status,
        },
        "bidflow": {
            "enabled": config.screening_interval_seconds > 0,
            "interval_seconds": config.screening_interval_seconds,
            "agents": AGENT_IDS,
            **bidflow_status,
        },
    }


@app.get("/api/agent/status")
def agent_state() -> dict[str, Any]:
    config = settings()
    sources = active_sources(config)
    return {
        "enabled": config.ingest_interval_seconds > 0 and sources.has_live_feed,
        "sources": [
            u for u in (sources.ocds_url, TED_SEARCH_URL if sources.ted else "", sources.notice_url) if u
        ],
        "nato_simulated": sources.nato_simulated,
        "interval_seconds": config.ingest_interval_seconds,
        **agent_status,
    }


@app.get("/sample-rfp.json")
def sample_rfp_json() -> JSONResponse:
    sample_path = Path(__file__).parent / "sample_rfp.json"
    return JSONResponse(json.loads(sample_path.read_text(encoding="utf-8")))


@app.get("/sample-rfp", response_class=HTMLResponse)
def sample_rfp_page() -> str:
    sample_path = Path(__file__).parent / "sample_rfp.json"
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    tags = "".join(f"<li>{tag}</li>" for tag in sample["capabilityTags"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{sample["title"]}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;max-width:860px;margin:40px auto;padding:0 20px;line-height:1.5}}
.notice{{border:2px solid #b11f4b;padding:16px;background:#fff8fa}} dt{{font-weight:700}} dd{{margin:0 0 12px}}
</style></head><body>
<p><a href="/">Back to portal</a></p><div class="notice"><strong>Demonstration sample</strong>
<p>{sample["sampleNotice"]}</p></div><h1>{sample["title"]}</h1>
<dl><dt>Reference</dt><dd>{sample["externalReference"]}</dd>
<dt>Issuing authority</dt><dd>{sample["issuingAuthority"]}</dd>
<dt>Published</dt><dd>{sample["publishedAt"]}</dd>
<dt>Response deadline</dt><dd>{sample["responseDueAt"]}</dd>
<dt>Estimated value</dt><dd>{sample["estimatedValue"]:,} {sample["currency"]}</dd></dl>
<h2>Summary</h2><p>{sample["summary"]}</p><h2>Capability tags</h2><ul>{tags}</ul>
<p>Procurement context: <a href="{sample["provenanceUrl"]}">NATO Front Door procurement opportunities</a>.</p>
</body></html>"""


portal_dir = settings().portal_dir
if portal_dir.is_dir():
    app.mount("/simulation", StaticFiles(directory=portal_dir, html=True), name="simulation")
class SinglePageFiles(StaticFiles):
    """Serve index.html for client-side routes so deep links and refreshes work."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code == 404 and not scope["path"].startswith("/api/") and "." not in path.rsplit("/", 1)[-1]:
                return await super().get_response("index.html", scope)
            raise


web_dir = settings().web_dir
if web_dir.is_dir():
    app.mount("/", SinglePageFiles(directory=web_dir, html=True), name="portal")
