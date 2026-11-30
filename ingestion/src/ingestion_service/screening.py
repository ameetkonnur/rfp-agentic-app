from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any, Callable
from uuid import uuid4

from . import usage
from .ocds import capability_tags
from .portal import PortalStore
from .layer_ai import _saved

AGENT_ID = "screening"
PURSUE_AT, REVIEW_AT = 65, 40
MAX_AI_CALLS_PER_RUN = 60
EDITABLE = ("name", "text", "weight", "hard", "stages", "enabled", "params")
STRATEGIC_TAGS = (
    "secure-communications", "sensors", "unmanned-systems", "command-and-control",
    "air-and-missile-defence", "naval-and-underwater", "training-and-simulation", "civil-security",
)
# Assumed home markets for an example Swedish contractor (Sweden, Nordics, EU/NATO allies); replace with the real policy in the rules.
PREFERRED_REGIONS = ["SE", "SWE", "SWEDEN", "NORDIC", "DK", "NO", "FI", "EU", "NATO", "UK", "ENGLAND", "SCOTLAND", "WALES"]
EU_COUNTRIES = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())
NATO_COUNTRIES = frozenset("AL BE BG CA HR CZ DK EE FI FR DE GR HU IS IT LV LT LU ME NL MK NO PL PT RO SK SI ES SE TR GB US".split())
NORDIC_COUNTRIES = frozenset("DK FI IS NO SE".split())
_COUNTRY_ALIASES: dict[str, str] = {}
for _code, _aliases in {
    "AL": ("ALB", "ALBANIA"), "AT": ("AUT", "AUSTRIA"), "BE": ("BEL", "BELGIUM"),
    "BG": ("BGR", "BULGARIA"), "CA": ("CAN", "CANADA"), "HR": ("HRV", "CROATIA"),
    "CY": ("CYP", "CYPRUS"), "CZ": ("CZE", "CZECHIA", "CZECH REPUBLIC"),
    "DK": ("DNK", "DENMARK"), "EE": ("EST", "ESTONIA"), "FI": ("FIN", "FINLAND"),
    "FR": ("FRA", "FRANCE"), "DE": ("DEU", "GERMANY"), "GR": ("GRC", "GREECE"),
    "HU": ("HUN", "HUNGARY"), "IS": ("ISL", "ICELAND"), "IE": ("IRL", "IRELAND"),
    "IT": ("ITA", "ITALY"), "LV": ("LVA", "LATVIA"), "LT": ("LTU", "LITHUANIA"),
    "LU": ("LUX", "LUXEMBOURG"), "MT": ("MLT", "MALTA"), "ME": ("MNE", "MONTENEGRO"),
    "NL": ("NLD", "NETHERLANDS", "THE NETHERLANDS"),
    "MK": ("MKD", "NORTH MACEDONIA"),
    "NO": ("NOR", "NORWAY"), "PL": ("POL", "POLAND"), "PT": ("PRT", "PORTUGAL"),
    "RO": ("ROU", "ROMANIA"), "SK": ("SVK", "SLOVAKIA"), "SI": ("SVN", "SLOVENIA"),
    "ES": ("ESP", "SPAIN"), "SE": ("SWE", "SWEDEN"),
    "TR": ("TUR", "TURKEY", "TÜRKIYE", "TURKIYE"),
    "GB": ("GBR", "UK", "UNITED KINGDOM", "GREAT BRITAIN", "BRITAIN", "ENGLAND", "SCOTLAND", "WALES", "NORTHERN IRELAND"),
    "US": ("USA", "UNITED STATES", "UNITED STATES OF AMERICA"),
}.items():
    _COUNTRY_ALIASES[_code] = _code
    _COUNTRY_ALIASES.update({alias: _code for alias in _aliases})
del _code, _aliases

# A verdict is (pass | fail | unknown, fraction 0..1 of the rule met, one-line reason).
Verdict = tuple[str, float, str]
Judge = Callable[[str, dict[str, Any]], dict[str, Any]]

# Default rules, written from the perspective of an example Swedish defence and security company
# that sells sensors, air/naval/land systems, C2, training and civil security, and needs Swedish
# export licences. Replace the wording and weights with the real bid policy. check_name selects a
# deterministic check below; None means an AI model judges the plain-language text.
DEFAULT_RULES: list[dict[str, Any]] = [
    {"id": "capability", "name": "Portfolio match", "check_name": "capability", "weight": 30, "hard": 1,
     "stages": "intake,qualification", "params": {"strategic": list(STRATEGIC_TAGS)},
     "text": "The tender should match our portfolio: sensors and radar, air and missile defence, naval and "
             "underwater systems, command and control, secure communications, unmanned systems, training "
             "and simulation, or civil security. No match at all is ineligible."},
    {"id": "timing", "name": "Time to respond", "check_name": "timing", "weight": 15, "hard": 1,
     "stages": "intake,qualification", "params": {"min_days": 14, "comfortable_days": 45},
     "text": "Complex defence bids need at least 14 days to respond; 45 days or more is comfortable."},
    {"id": "value", "name": "Value published", "check_name": "value", "weight": 10, "hard": 0,
     "stages": "intake,qualification",
     "text": "The estimated contract value should be published so bid effort can be weighed against it."},
    {"id": "region", "name": "Preferred market", "check_name": "region", "weight": 15, "hard": 0,
     "stages": "intake,qualification", "params": {"preferred": PREFERRED_REGIONS},
     "text": "The tender should be in a home or allied market: Sweden, the Nordics, EU, NATO or the UK."},
    {"id": "classified", "name": "Classified handling", "check_name": "keyword_block", "weight": 5,
     "hard": 0, "stages": "intake,qualification",
     "params": {"terms": ["top secret", "nato secret", "cosmic top secret", "secret clearance",
                          "security clearance required"]},
     "text": "Classified requirements are normal for us but cannot be handled in this portal, which "
             "holds unclassified data only. They lower the score and must be worked in a secure environment."},
    {"id": "export-control", "name": "Export licence and policy", "check_name": None,
     "weight": 15, "hard": 1, "stages": "intake,qualification",
     "text": "The buyer country must be one we can export to under Swedish export-control policy, with no "
             "arms embargo or sanctions, and the supply must not depend on controlled third-country "
             "technology (for example US ITAR content) we cannot re-export."},
    {"id": "industrial-participation", "name": "Offset and local content", "check_name": None,
     "weight": 10, "hard": 0, "stages": "intake,qualification",
     "text": "Any offset, industrial participation, local-content, nationality or consortium "
             "requirements must be satisfiable by us and our partners."},
    {"id": "competitive-position", "name": "Competitive position", "check_name": None,
     "weight": 10, "hard": 0, "stages": "intake,qualification",
     "text": "We should have a credible chance of winning: no sign that the specification favours a "
             "named competitor or incumbent, and a customer relationship or reference we can build on."},
    {"id": "capacity", "name": "Delivery capacity", "check_name": None,
     "weight": 10, "hard": 0, "stages": "intake,qualification",
     "text": "The scope, duration and volume must be deliverable with our current engineering and "
             "production capacity."},
    # Qualification-only rules run automatically when a tender enters Qualification.
    {"id": "bid-economics", "name": "Bid economics", "check_name": None,
     "weight": 15, "hard": 0, "stages": "qualification",
     "text": "The expected contract value must justify the cost of bidding. A large bid effort for a small "
             "or unclear contract value is a poor investment."},
    {"id": "contract-risk", "name": "Commercial and contract risk", "check_name": None,
     "weight": 15, "hard": 0, "stages": "qualification",
     "text": "Look for commercial terms we should avoid: unlimited liability, heavy penalties, full "
             "intellectual-property transfer, or fixed-price delivery of immature technology."},
    {"id": "clearance", "name": "Security clearances", "check_name": None,
     "weight": 10, "hard": 0, "stages": "qualification",
     "text": "Any facility or personnel security clearance (national or NATO) must be one we already hold "
             "or can obtain before the contract starts."},
    {"id": "teaming", "name": "Role and partners", "check_name": None,
     "weight": 10, "hard": 0, "stages": "qualification",
     "text": "Our role (prime or subcontractor) and any required partners, consortium or local "
             "subcontractors must be clear and acceptable."},
]

DEFAULT_PARAMS = {rule["id"]: rule.get("params", {}) for rule in DEFAULT_RULES}

# Auto-qualify moves high-scoring, agent-sourced Intake tenders to Qualification; a person can discard them there.
DEFAULT_SETTINGS: dict[str, Any] = {"autoQualify": True, "minScore": 75, "pursueAt": PURSUE_AT,
                                    "reviewAt": REVIEW_AT, "maxAiChecksPerRun": MAX_AI_CALLS_PER_RUN}


def check_capability(params, tender, candidate, now) -> Verdict:
    if candidate:
        tags = list(candidate.get("capabilityTags") or [])
    else:
        tags = capability_tags({"title": tender["title"], "description": ""}, "")
    strategic = [tag for tag in tags if tag in params.get("strategic", STRATEGIC_TAGS)]
    if len(strategic) >= 2:
        return "pass", 1.0, f"Matches {', '.join(strategic)}."
    if strategic:
        return "pass", 0.6, f"Matches {strategic[0]} only."
    if tags:
        return "pass", 0.25, f"Only general tags: {', '.join(tags)}."
    return "fail", 0.0, "No capability match."


def check_timing(params, tender, candidate, now) -> Verdict:
    days = (datetime.fromisoformat(tender["response_due_at"]) - now).total_seconds() / 86400
    if days < 0:
        return "fail", 0.0, "The response deadline has passed."
    if days < params["min_days"]:
        return "fail", 0.0, f"{days:.0f} days left; under the {params['min_days']}-day minimum."
    if days >= params["comfortable_days"]:
        return "pass", 1.0, f"{days:.0f} days left."
    return "pass", 0.4 if days < 14 else 0.6, f"{days:.0f} days left; tight."


def check_value(params, tender, candidate, now) -> Verdict:
    if tender.get("estimated_value"):
        return "pass", 1.0, f"Estimated value {tender['estimated_value']:,} {tender.get('currency_code') or ''}".strip()
    return "pass", 0.3, "Estimated value is not published."


def check_region(params, tender, candidate, now) -> Verdict:
    regions = {re.sub(r"[\s._-]+", " ", region.strip()).upper() for region in tender["region_codes"]}
    normalized = {_COUNTRY_ALIASES.get(region, region) for region in regions}
    preferred = {re.sub(r"[\s._-]+", " ", region.strip()).upper() for region in params["preferred"]}
    preferred_codes = {_COUNTRY_ALIASES.get(region, region) for region in preferred}
    if "EU" in preferred_codes:
        preferred_codes.update(EU_COUNTRIES)
    if "NATO" in preferred_codes:
        preferred_codes.update(NATO_COUNTRIES)
    if "NORDIC" in preferred_codes:
        preferred_codes.update(NORDIC_COUNTRIES)
    label = ", ".join(sorted(regions))
    if normalized & preferred_codes:
        return "pass", 1.0, f"In a preferred region ({label})."
    return "pass", 0.25, f"Outside preferred regions ({label})."


def check_keyword_block(params, tender, candidate, now) -> Verdict:
    text = f"{tender['title']} {(candidate or {}).get('summary', '')}".lower()
    hits = [term for term in params["terms"] if re.search(rf"\b{re.escape(term)}\b", text)]
    if hits:
        return "fail", 0.0, f"Mentions '{hits[0]}'."
    return "pass", 1.0, "No classified-handling terms found."


CHECKS = {
    "capability": check_capability, "timing": check_timing, "value": check_value,
    "region": check_region, "keyword_block": check_keyword_block,
}


def _facts(tender: dict[str, Any], candidate: dict[str, Any] | None) -> dict[str, Any]:
    """Tender data an AI rule may see: only what the portal already holds."""
    candidate = candidate or {}
    return {
        "title": tender["title"], "regions": tender["region_codes"],
        "responseDueAt": tender["response_due_at"], "estimatedValue": tender.get("estimated_value"),
        "currency": tender.get("currency_code"), "summary": candidate.get("summary"),
        "issuingAuthority": candidate.get("issuingAuthority"), "cpvCodes": candidate.get("cpvCodes"),
        "noticeText": candidate.get("noticeText") if tender["current_stage"] == "qualification" else None,
    }


def _verdict(rule, tender, candidate, now, judge) -> Verdict:
    if rule["check_name"]:
        return CHECKS[rule["check_name"]](rule["params"], tender, candidate, now)
    if judge is None:
        return "unknown", 0.0, "No AI model is available to assess this rule."
    answer = judge(rule["text"], _facts(tender, candidate))
    # A failed rule earns no points, even if the model reports a high fraction (e.g. as confidence).
    fraction = 0.0 if answer["verdict"] == "fail" else answer["fraction"]
    return answer["verdict"], fraction, answer["reason"]


def assess(rules, tender, candidate, now, judge: Judge | None = None,
           pursue_at: int = PURSUE_AT, review_at: int = REVIEW_AT) -> dict[str, Any]:
    """Advisory fit assessment using the rules for the tender's stage. Never changes tender state."""
    stage = tender["current_stage"]
    results = [
        (rule, _verdict(rule, tender, candidate, now, judge))
        for rule in rules if rule["enabled"] and stage in rule["stages"].split(",")
    ]
    # Rules that could not be judged are left out of the score instead of counting as zero.
    scored = [(rule, verdict) for rule, verdict in results if verdict[0] != "unknown"]
    total = sum(rule["weight"] for rule, _ in scored) or 1
    fit_score = round(100 * sum(rule["weight"] * verdict[1] for rule, verdict in scored) / total)

    failures = [f"{rule['name']}: {verdict[2]}" for rule, verdict in results
                if verdict[0] == "fail" and rule["hard"]]
    score = 0 if failures else fit_score
    factors, assumptions = [], []
    for rule, (verdict, fraction, reason) in results:
        counted = verdict != "unknown"
        factors.append({
            "name": rule["name"], "verdict": verdict, "reason": reason, "ai": rule["check_name"] is None,
            "score": round(100 * rule["weight"] * fraction / total) if counted else 0,
            "max": round(100 * rule["weight"] / total) if counted else 0,
        })
        if verdict == "unknown":
            assumptions.append(f"{rule['name']} could not be assessed and is excluded from the score.")

    if failures or score < review_at:
        recommendation = "not-recommended"
    elif score >= pursue_at:
        recommendation = "pursue-review"
    else:
        recommendation = "needs-review"
    return {
        "stage": stage, "score": score, "recommendation": recommendation,
        "fitScore": fit_score,
        "confidence": "low" if candidate is None else "medium" if assumptions else "high",
        "eligible": not failures, "factors": factors, "eligibilityFailures": failures,
        "risks": [f"{f['name']}: {f['reason']}" for f in factors
                  if f["verdict"] == "pass" and f["score"] < f["max"] / 2],
        "assumptions": assumptions, "advisoryOnly": True,
    }


def rules_digest(rules: list[dict[str, Any]], model_revision: str | None = None,
                 settings: dict[str, Any] | None = None) -> str:
    # Values still at their defaults are left out, so existing results stay valid until something changes.
    payload = ["screening-v2", model_revision,
               [[r["id"], r["text"], r["weight"], r["hard"], r["stages"], r["enabled"]]
                + ([r["params"]] if r["params"] != DEFAULT_PARAMS.get(r["id"], {}) else []) for r in rules]]
    cutoffs = {key: (settings or DEFAULT_SETTINGS)[key] for key in ("pursueAt", "reviewAt")
               if (settings or DEFAULT_SETTINGS)[key] != DEFAULT_SETTINGS[key]}
    return hashlib.sha256(json.dumps(payload + ([cutoffs] if cutoffs else [])).encode()).hexdigest()[:16]


def _rule(row) -> dict[str, Any]:
    params = {**DEFAULT_PARAMS.get(row["id"], {}), **json.loads(row["params"])}
    return {**dict(row), "params": params, "hard": bool(row["hard"]), "enabled": bool(row["enabled"])}


def _checked_params(current: dict[str, Any], changes: Any) -> dict[str, Any]:
    """Built-in check values keep their names and types: numbers stay numbers, lists stay lists of text."""
    if not isinstance(changes, dict) or set(changes) - set(current):
        raise ValueError(f"This rule accepts only these values: {', '.join(current) or 'none'}.")
    merged = dict(current)
    for key, value in changes.items():
        if isinstance(current[key], list):
            items = [str(item).strip() for item in value if str(item).strip()] if isinstance(value, list) else []
            if not items or len(items) > 200 or any(len(item) > 100 for item in items):
                raise ValueError(f"{key} needs 1-200 entries of at most 100 characters.")
            merged[key] = items
        elif isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 365:
            merged[key] = value
        else:
            raise ValueError(f"{key} must be a whole number from 0 to 365.")
    if "min_days" in merged and merged["min_days"] > merged["comfortable_days"]:
        raise ValueError("The minimum days cannot be more than the comfortable days.")
    return merged


class ScreeningService:
    def __init__(self, store: PortalStore, agent_version: str, agent_spec_digest: str, judge: Judge | None = None):
        self.store = store
        self.agent_version = agent_version
        self.agent_spec_digest = agent_spec_digest
        self.judge = judge

    def rules(self) -> list[dict[str, Any]]:
        """Return the rules, seeding the defaults the first time."""
        with self.store.connection() as db:
            if not db.execute("SELECT 1 FROM screening_rule").fetchone():
                for position, rule in enumerate(DEFAULT_RULES):
                    db.execute(
                        """INSERT INTO screening_rule (id, name, text, check_name, params, stages,
                            weight, hard, enabled, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                        (rule["id"], rule["name"], rule["text"], rule["check_name"],
                         json.dumps(rule.get("params", {})), rule["stages"], rule["weight"],
                         rule["hard"], position),
                    )
            return [_rule(row) for row in db.execute("SELECT * FROM screening_rule ORDER BY position")]

    def update_rule(self, rule_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        current = {rule["id"]: rule for rule in self.rules()}.get(rule_id)
        if current is None:
            raise KeyError(rule_id)
        if "params" in changes:
            changes = {**changes, "params": json.dumps(_checked_params(current["params"], changes["params"]))}
        with self.store.connection() as db:
            for column in EDITABLE:
                if column in changes:
                    db.execute(f"UPDATE screening_rule SET {column} = ? WHERE id = ?", (changes[column], rule_id))
            row = db.execute("SELECT * FROM screening_rule WHERE id = ?", (rule_id,)).fetchone()
        if row is None:
            raise KeyError(rule_id)
        return _rule(row)

    def add_rule(self, name: str, text: str, weight: int, hard: bool, stages: str) -> dict[str, Any]:
        self.rules()
        rule_id = f"custom-{uuid4().hex[:8]}"
        with self.store.connection() as db:
            position = db.execute("SELECT MAX(position) + 1 FROM screening_rule").fetchone()[0]
            db.execute(
                """INSERT INTO screening_rule (id, name, text, check_name, params, stages, weight,
                    hard, enabled, position) VALUES (?, ?, ?, NULL, '{}', ?, ?, ?, 1, ?)""",
                (rule_id, name, text, stages, weight, int(hard), position),
            )
            return _rule(db.execute("SELECT * FROM screening_rule WHERE id = ?", (rule_id,)).fetchone())

    def delete_rule(self, rule_id: str) -> None:
        if not rule_id.startswith("custom-"):
            raise ValueError("Built-in rules can be disabled but not deleted")
        with self.store.connection() as db:
            db.execute("DELETE FROM screening_rule WHERE id = ?", (rule_id,))

    def settings(self) -> dict[str, Any]:
        with self.store.connection() as db:
            stored = {row["key"]: json.loads(row["value"]) for row in db.execute("SELECT * FROM screening_setting")}
        return {**DEFAULT_SETTINGS, **stored}

    def update_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        merged = {**self.settings(), **changes}
        if merged["reviewAt"] > merged["pursueAt"]:
            raise ValueError("The 'needs review' score cannot be higher than the 'pursue' score.")
        with self.store.connection() as db:
            for key, value in changes.items():
                db.execute(
                    """INSERT INTO screening_setting (key, value) VALUES (?, ?)
                       ON CONFLICT(key) DO UPDATE SET value = excluded.value""", (key, json.dumps(value)))
        return self.settings()

    def run(self) -> dict[str, Any]:
        """Assess every active Intake and Qualification tender that has no result for the current rules."""
        started = datetime.now(UTC)
        rules = self.rules()
        with self.store.connection() as db:
            model_revision = _saved(db, "layer-model-endpoints").get("revision")
        settings = self.settings()
        digest = rules_digest(rules, model_revision, settings)

        ai_calls = 0
        incomplete = False

        def judge(text: str, facts: dict[str, Any]) -> dict[str, Any]:
            nonlocal ai_calls, incomplete
            if ai_calls >= settings["maxAiChecksPerRun"]:
                incomplete = True
                return {"verdict": "unknown", "fraction": 0.0, "reason": "AI call limit reached."}
            ai_calls += 1
            try:
                return self.judge(text, facts)
            except Exception:
                incomplete = True
                return {"verdict": "unknown", "fraction": 0.0, "reason": "The AI model call failed."}

        select = """SELECT r.*, c.candidate_json FROM rfp r
                    LEFT JOIN rfp_candidate c ON c.id = r.origin_candidate_id"""
        with self.store.connection() as db:
            pending = db.execute(
                f"""{select}
                    WHERE r.current_stage IN ('intake', 'qualification') AND r.status = 'active'
                    AND NOT EXISTS (SELECT 1 FROM screening_result s WHERE s.rfp_id = r.id
                        AND s.rfp_version = r.version AND s.stage = r.current_stage
                        AND s.rules_digest = ? AND s.agent_version = ?)""",
                (digest, self.agent_version),
            ).fetchall()

        assessed = skipped = promoted = 0
        items: list[dict[str, Any]] = []

        def screen(row) -> dict[str, Any] | None:
            """Assess one tender at its current stage and store the result; None if the AI could not finish."""
            nonlocal incomplete, assessed, skipped
            incomplete = False
            candidate = json.loads(row["candidate_json"]) if row["candidate_json"] else None
            with usage.scope(rfp_id=row["id"], agent="screening", stage=row["current_stage"], purpose="screening rules"):
                result = assess(rules, self.store._record(row), candidate, started, judge if self.judge else None,
                                settings["pursueAt"], settings["reviewAt"])
            result["basis"] = "full notice" if (
                row["current_stage"] == "qualification" and candidate and candidate.get("noticeText")
            ) else "metadata only"
            if incomplete:
                skipped += 1  # AI limit or failure: assessed again on the next run
                return None
            with self.store.connection() as db:
                db.execute(
                    """INSERT INTO screening_result (id, rfp_id, rfp_version, stage, rules_digest,
                        agent_version, agent_spec_digest, score, eligible, recommendation,
                        result_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (f"scr-{uuid4()}", row["id"], row["version"], row["current_stage"], digest,
                     self.agent_version, self.agent_spec_digest, result["score"], int(result["eligible"]),
                     result["recommendation"], json.dumps(result), started.isoformat()),
                )
            assessed += 1
            item = {
                "rfpId": row["id"], "title": row["title"], "stage": row["current_stage"],
                "score": result["score"], "recommendation": result["recommendation"],
                "eligible": result["eligible"], "eligibilityFailures": result["eligibilityFailures"],
                "action": None, "basis": result["basis"],
            }
            items.append(item)
            return item

        try:
            for row in pending:
                item = screen(row)
                # Only agent-sourced tenders are auto-qualified; manually entered ones stay a human decision.
                if (item and settings["autoQualify"] and row["current_stage"] == "intake"
                        and row["candidate_json"] and item["eligible"] and item["score"] >= settings["minScore"]):
                    reason = (f"Score {item['score']} meets the auto-qualify threshold of "
                              f"{settings['minScore']} with no hard rule failed.")
                    if self.store.auto_qualify(row["id"], reason, "Screening agent"):
                        item["action"] = "auto-qualified"
                        promoted += 1
                        with self.store.connection() as db:  # entering Qualification triggers its rules at once
                            screen(db.execute(f"{select} WHERE r.id = ?", (row["id"],)).fetchone())
        except Exception as error:
            self._audit(started, digest, "failed", items,
                        {"assessed": assessed, "skipped": skipped, "autoQualified": promoted, "aiCalls": ai_calls}, str(error))
            raise
        metrics = {"assessed": assessed, "skipped": skipped, "autoQualified": promoted, "aiCalls": ai_calls}
        if pending:  # idle runs are not audited, to keep the log readable
            self._audit(started, digest, "complete", items, metrics)
        return {
            "agentId": AGENT_ID, "agentVersion": self.agent_version, "startedAt": started.isoformat(),
            "completedAt": datetime.now(UTC).isoformat(), "assessed": assessed, "status": "complete",
        }

    def _audit(self, started, digest, status, items, metrics, error=None, agent_id=AGENT_ID, source="portal") -> None:
        """Record the run in agent_run, the same audit table the Intake agent uses."""
        completed = datetime.now(UTC).isoformat()
        run = {
            "runId": f"run-{uuid4()}", "agentId": agent_id, "agentVersion": self.agent_version,
            "agentSpecDigest": self.agent_spec_digest, "status": status, "sourceUrl": source,
            "startedAt": started.isoformat(), "completedAt": completed, "rulesDigest": digest,
            "items": items, "metrics": metrics, "error": error,
        }
        with self.store.connection() as db:
            db.execute(
                """INSERT INTO agent_run (id, agent_id, agent_version, agent_spec_digest, status,
                    source_url, started_at, completed_at, output_json, created_at, created_by,
                    updated_at, version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (run["runId"], agent_id, self.agent_version, self.agent_spec_digest, status, source,
                 run["startedAt"], completed, json.dumps(run), run["startedAt"], agent_id, completed),
            )

    def latest(self, rfp_id: str) -> dict[str, Any] | None:
        with self.store.connection() as db:
            row = db.execute(
                "SELECT * FROM screening_result WHERE rfp_id = ? ORDER BY created_at DESC LIMIT 1", (rfp_id,),
            ).fetchone()
        if row is None:
            return None
        return {"id": row["id"], "agent_version": row["agent_version"],
                "created_at": row["created_at"], **json.loads(row["result_json"])}
