"""Measure how good and how dependable the AI is.

Two kinds of run; live tenders use the same global and per-tender layer AI permissions as normal processing:
- labelled: simulated test tenders with known right answers, scored for accuracy;
- tenders: every tender in the portal, scored without answers (grounding, repeat-run consistency, speed, cost).
Live signals (how often people reject or hold AI proposals) are added to every run.
Results are stored in eval_run so runs on different models can be compared.
"""
from __future__ import annotations

import json
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from . import usage
from .bidflow import AI_DECISIONS, BidflowService, assess_classification, assess_requirements
from .drafting import INSTRUCTIONS
from .layer_ai import active_tender_layer, guarded_ask, layer_ai_state

CASES = json.loads((Path(__file__).with_name("eval_cases.json")).read_text(encoding="utf-8"))
MAX_TENDERS, MIN_TEXT = 20, 200
# Proposed pass marks for the demo. They are a starting point, not an industry standard.
TARGETS = {"recall": 0.9, "grounded": 0.95, "regime": 0.9, "falseCovered": 0.0, "invented": 0.0, "consistency": 0.9}
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _rate(part: float, whole: float) -> float | None:
    return round(part / whole, 3) if whole else None


def _ctx(ask, text: str, proposal: str = "") -> dict[str, Any]:
    return {"ask": ask, "text": text, "inputs": {"products": []}, "proposal": proposal}


def _find(found: list[dict[str, Any]], keys: list[str]) -> dict[str, Any] | None:
    for item in found:
        haystack = f"{item['requirement']} {item.get('quote') or ''}".lower()
        if all(k.lower() in haystack for k in keys):
            return item
    return None


def _same(runs: list[tuple]) -> float:
    return round(Counter(runs).most_common(1)[0][1] / len(runs), 3)


def _one_run(ask, case: dict[str, Any]) -> dict[str, Any]:
    started = time.time()
    cls = assess_classification(_ctx(ask, case["text"]))
    req = assess_requirements(_ctx(ask, case["text"], case.get("proposal", "")))
    found = req.get("requirements") or []
    expected = case["requirements"]
    matched = [(e, _find(found, e["keys"])) for e in expected]
    run = {"regime": cls.get("regime", "unknown"), "classOutcome": cls["outcome"], "found": len(found),
           "grounded": sum(1 for f in found if f["quote"]), "recallHits": sum(1 for _, m in matched if m),
           "recallTotal": len(expected), "notCoveredTotal": 0, "falseCovered": 0, "coveredTotal": 0, "missedCovered": 0,
           "factFree": 0, "invented": 0}
    if case.get("proposal"):
        for e, m in matched:
            if not m:
                continue
            if e["covered"]:
                run["coveredTotal"] += 1
                run["missedCovered"] += m["coverage"] != "covered"
            else:
                run["notCoveredTotal"] += 1
                run["falseCovered"] += m["coverage"] == "covered"
    if case.get("facts") is not None and expected:
        answer = ask(INSTRUCTIONS, {"facts": case["facts"], "requirements": [{"n": i + 1, "requirement": e["text"]} for i, e in enumerate(expected)]}, 3000)
        given = {a.get("n"): str(a.get("response", "")).strip() for a in (answer or {}).get("responses", []) if isinstance(a, dict)}
        for i, e in enumerate(expected, 1):
            if not e.get("fact") and i in given:
                run["factFree"] += 1
                run["invented"] += not given[i].startswith("[TO CONFIRM]")
    run["signature"] = (run["regime"], run["classOutcome"], run["recallHits"], run["falseCovered"])
    run["seconds"] = round(time.time() - started, 1)
    return run


def run_labelled(ask, runs: int) -> dict[str, Any]:
    jobs = [(case, n) for case in CASES["cases"] for n in range(runs)]

    def run(job):
        # Context variables do not propagate into the worker threads.
        with usage.scope(layer=2):
            return _safe(lambda: _one_run(ask, job[0]))

    with ThreadPoolExecutor(4) as pool:
        outcomes = list(pool.map(run, jobs))
    per_case, totals = [], Counter()
    for case in CASES["cases"]:
        got = [o for (c, _), o in zip(jobs, outcomes) if c is case and o]
        if not got:
            per_case.append({"id": case["id"], "title": case["title"], "error": "All runs failed."})
            continue
        for key in ("recallHits", "recallTotal", "found", "grounded", "notCoveredTotal", "falseCovered", "coveredTotal",
                    "missedCovered", "factFree", "invented"):
            totals[key] += sum(r[key] for r in got)
        totals["regimeOk"] += sum(r["regime"] == case["regime"] for r in got)
        totals["runs"] += len(got)
        totals["overconfident"] += sum(case["regime"] == "unknown" and r["classOutcome"] == "recommend" for r in got)
        consistent = _same([r["signature"] for r in got])
        totals["consistencySum"] += consistent
        totals["cases"] += 1
        per_case.append({"id": case["id"], "title": case["title"], "expectedRegime": case["regime"],
                         "regimes": dict(Counter(r["regime"] for r in got)), "recall": _rate(sum(r["recallHits"] for r in got), sum(r["recallTotal"] for r in got)),
                         "grounded": _rate(sum(r["grounded"] for r in got), sum(r["found"] for r in got)),
                         "falseCovered": sum(r["falseCovered"] for r in got), "invented": sum(r["invented"] for r in got),
                         "consistency": consistent, "seconds": round(sum(r["seconds"] for r in got) / len(got), 1), "runs": len(got),
                         "failedRuns": runs - len(got)})
    return {"cases": per_case, "measures": {
        "recall": _rate(totals["recallHits"], totals["recallTotal"]),
        "grounded": _rate(totals["grounded"], totals["found"]),
        "regime": _rate(totals["regimeOk"], totals["runs"]),
        "falseCovered": _rate(totals["falseCovered"], totals["notCoveredTotal"]),
        "missedCovered": _rate(totals["missedCovered"], totals["coveredTotal"]),
        "invented": _rate(totals["invented"], totals["factFree"]),
        "overconfident": totals["overconfident"],
        "consistency": _rate(totals["consistencySum"], totals["cases"]),
    }}


def _safe(call):
    try:
        return call()
    except Exception:
        return None


def run_tenders(service: BidflowService, runs: int) -> list[dict[str, Any]]:
    with service.store.connection() as db:
        ids = [r["id"] for r in db.execute("SELECT id FROM rfp ORDER BY created_at DESC LIMIT ?", (MAX_TENDERS,)).fetchall()]

    def one(rfp_id: str) -> dict[str, Any]:
        with service.store.connection() as db:
            revision = layer_ai_state(db, rfp_id)["revision"]
            layer = active_tender_layer(db, rfp_id)
            tender, text, _ = service._tender(db, rfp_id)
        row = {"id": rfp_id, "title": tender["title"]}
        if len(text) < MIN_TEXT:
            return {**row, "skipped": "Not enough tender text to test."}
        ask_fn = ((lambda instructions, payload, tokens: service.layer_ask(layer, rfp_id, instructions, payload, tokens))
                  if layer and service.layer_ask else service.ask)
        if ask_fn is None:
            return {**row, "skipped": "No AI model is configured for this tender."}
        ask = guarded_ask(service, rfp_id, revision, ask_fn)
        got = [o for o in (_safe(lambda: _tender_run(ask, text)) for _ in range(runs)) if o]
        if not got:
            return {**row, "error": "All runs failed."}
        return {**row, "runs": len(got), "grounded": _rate(sum(g["grounded"] for g in got), sum(g["found"] for g in got)),
                "requirements": [g["found"] for g in got], "regimes": dict(Counter(g["regime"] for g in got)),
                "consistency": _same([(g["regime"], g["found"]) for g in got]),
                "seconds": round(sum(g["seconds"] for g in got) / len(got), 1)}

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(one, ids))


def _tender_run(ask, text: str) -> dict[str, Any]:
    started = time.time()
    cls, req = assess_classification(_ctx(ask, text)), assess_requirements(_ctx(ask, text))
    found = req.get("requirements") or []
    return {"regime": cls.get("regime", "unknown"), "found": len(found), "grounded": sum(1 for f in found if f["quote"]),
            "seconds": round(time.time() - started, 1)}


def live_signals(service: BidflowService) -> list[dict[str, Any]]:
    """How people treated AI proposals: a rejection or hold is a sign the AI was wrong or unhelpful."""
    marks = ",".join("?" for _ in AI_DECISIONS)
    with service.store.connection() as db:
        rows = db.execute(f"""SELECT code, status, COUNT(*) AS n FROM bid_decision
                              WHERE applies = 1 AND code IN ({marks}) AND status IN ('approved', 'rejected', 'held')
                              GROUP BY code, status""", tuple(sorted(AI_DECISIONS))).fetchall()
    by_code: dict[str, Counter] = {}
    for r in rows:
        by_code.setdefault(r["code"], Counter())[r["status"]] = r["n"]
    return [{"code": c, "approved": n["approved"], "rejected": n["rejected"], "held": n["held"],
             "pushedBack": _rate(n["rejected"] + n["held"], sum(n.values()))} for c, n in sorted(by_code.items())]


def scorecard(measures: dict[str, Any]) -> list[dict[str, Any]]:
    labels = {"recall": "Requirements found (of the known ones)", "grounded": "Requirements with a quote found in the tender",
              "regime": "Export class matches the expert answer", "falseCovered": "Said 'covered' when the proposal does not cover it",
              "invented": "Committed to something with no supporting fact", "consistency": "Same answer on every repeat run"}
    out = []
    for key, target in TARGETS.items():
        value = measures.get(key)
        lower_is_better = key in ("falseCovered", "invented")
        ok = None if value is None else (value <= target if lower_is_better else value >= target)
        out.append({"key": key, "label": labels[key], "value": value, "target": target, "lowerIsBetter": lower_is_better, "pass": ok})
    return out


def _work(service: BidflowService, run_id: str, mode: str, runs: int) -> None:
    started = _now()
    result: dict[str, Any] = {}
    error = None
    try:
        if mode in ("labelled", "both"):
            result["labelled"] = run_labelled(service.ask, runs)
            result["scorecard"] = scorecard(result["labelled"]["measures"])
        if mode in ("tenders", "both"):
            result["tenders"] = run_tenders(service, runs)
        result["liveSignals"] = live_signals(service)
        with service.store.connection() as db:
            use = db.execute("SELECT COUNT(*) AS calls, COALESCE(SUM(prompt_tokens + completion_tokens), 0) AS tokens, COALESCE(SUM(cost_usd), 0) AS cost "
                             "FROM ai_usage WHERE created_at >= ?", (started,)).fetchone()
        result["usage"] = {"calls": use["calls"], "tokens": use["tokens"], "costUsd": round(use["cost"], 4)}
        result["note"] = CASES["note"]
    except Exception as failure:
        error = str(failure)[:300]
    with service.store.connection() as db:
        db.execute("UPDATE eval_run SET status = ?, finished_at = ?, result_json = ?, error = ? WHERE id = ?",
                   ("failed" if error else "done", _now(), json.dumps(result), error, run_id))


def start(service: BidflowService, model: str, mode: str, runs: int) -> str:
    if service.ask is None:
        raise HTTPException(503, "No AI model is available.")
    if mode not in ("labelled", "tenders", "both") or not 1 <= runs <= 5:
        raise HTTPException(422, "Mode must be labelled, tenders or both; runs 1 to 5.")
    run_id = f"ev-{uuid4()}"
    with _lock, service.store.connection() as db:
        db.execute("UPDATE eval_run SET status = 'failed', error = 'Stopped before it finished.' WHERE status = 'running' AND created_at < ?",
                   (datetime.fromtimestamp(time.time() - 3600, UTC).isoformat(),))
        if db.execute("SELECT 1 FROM eval_run WHERE status = 'running'").fetchone():
            raise HTTPException(409, "An evaluation is already running.")
        db.execute("INSERT INTO eval_run (id, created_at, model, mode, runs, status) VALUES (?, ?, ?, ?, ?, 'running')",
                   (run_id, _now(), model, mode, runs))
    threading.Thread(target=_work, args=(service, run_id, mode, runs), daemon=True).start()
    return run_id


def _row(r, full: bool) -> dict[str, Any]:
    out = {"id": r["id"], "createdAt": r["created_at"], "finishedAt": r["finished_at"], "model": r["model"], "mode": r["mode"],
           "runs": r["runs"], "status": r["status"], "error": r["error"]}
    result = json.loads(r["result_json"]) if r["result_json"] else {}
    if full:
        out["result"] = result
    else:
        out["scorecard"] = result.get("scorecard")
    return out


def list_runs(service: BidflowService) -> list[dict[str, Any]]:
    with service.store.connection() as db:
        return [_row(r, False) for r in db.execute("SELECT * FROM eval_run ORDER BY created_at DESC LIMIT 15").fetchall()]


def get_run(service: BidflowService, run_id: str) -> dict[str, Any]:
    with service.store.connection() as db:
        row = db.execute("SELECT * FROM eval_run WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Evaluation not found")
    return _row(row, True)
