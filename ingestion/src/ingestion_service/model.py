from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from azure.identity import DefaultAzureCredential

from . import usage
from .prompt_config import ADVISORY_POLICY, INPUT_POLICY, build_instructions, task
from .remote import RemoteAgentChat, agent_url

INTAKE_PROMPT = task("intake-relevance", "Intake", "Opportunity relevance", (
    "You classify public procurement opportunities for a defence technology company. "
    "Assess the buyer, scope, capability fit, geography, and future access to work. "
    "Notices have not been filtered for relevance. Judge the meaning of the supplied text in any language, "
    "not whether it uses particular English words or product codes. A product code or buyer alone is not proof of fit. "
    "Use uncertain when the scope is too vague or important details are missing; explain what needs checking. "
    "For each reason, point to what the notice actually says. "
    "A framework agreement, dynamic purchasing system, or standing offer can be strategically important "
    "even when it does not list parts or a first order yet; do not lower relevance just because parts are absent. "
    "Do not treat the word framework alone as proof of fit: use the described scope and buyer. "
    "Return JSON only with classification (likely_relevant, irrelevant, or uncertain), "
    "score from 0 to 1, and reasons as an array."
))
SCREENING_PROMPT = task("screening-verdict", "Intake and qualification", "Screening rule assessment", (
    "You assess a public tender against ONE screening rule written by the bid team. "
    "Use only the supplied tender data; if it does not contain enough information return verdict unknown. "
    "When noticeText is present it is the full published notice (scope, criteria, conditions): "
    "base the verdict on it and name the section or clause you relied on in the reason. "
    "Return fail only when the data clearly and explicitly shows the rule is breached; for "
    "doubtful or partial cases return pass with a lower fraction. Return JSON only: "
    "verdict (pass, fail, or unknown), fraction (0 to 1), reason (one short sentence)."
))
BACKTEST_PROMPT = task("backtest-metadata", "Backtest", "Uploaded tender metadata", (
    "Extract tender metadata from the RFP document. Return JSON only with: title, issuingAuthority, "
    "deadline (ISO date YYYY-MM-DD of the response deadline), estimatedValue (number, no currency), "
    "currency (ISO code), regions (array of country names or codes where the work is delivered), "
    "summary (at most 500 characters on what is being bought). Use null for anything the document does not state."
))


@dataclass(frozen=True)
class RelevanceResult:
    classification: str
    score: float
    reasons: list[str]
    model: str


class ChatBackend(Protocol):
    """Contract between the agents and a model runtime. Returns (reply text, {prompt_tokens, completion_tokens})."""

    def run(self, system: str, user: str, max_tokens: int, name: str = "agent") -> tuple[str, dict[str, Any]]: ...


class LanguageModel(Protocol):
    def classify(self, candidate: dict[str, Any]) -> RelevanceResult: ...


def _json_object(content: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", content, flags=re.DOTALL)
    if not match:
        raise ValueError("Foundry model did not return a JSON object")
    return json.loads(match.group(0))


class AzureFoundryModel:
    def __init__(
        self,
        endpoint: str,
        deployment: str,
        api_version: str,
        timeout_seconds: float,
        prompt_lookup: Callable[[str], str | None] = lambda _: None,
        chat_override: Callable[[str, str, int], str | None] | None = None,
    ) -> None:
        if not endpoint:
            raise ValueError("FOUNDRY_ENDPOINT is required")
        self.endpoint = endpoint.rstrip("/")
        self.deployment = deployment
        self.api_version = api_version
        self.timeout_seconds = timeout_seconds
        self.prompt_lookup = prompt_lookup
        self.chat_override = chat_override
        self.credential = DefaultAzureCredential()
        self._chat_backend: ChatBackend | None = None
        self._remotes: dict[str, ChatBackend] = {}
        self._backend_name = ""

    def _backend(self) -> ChatBackend:
        """Chat backend named by MODEL_BACKEND: agent-framework (default) or direct (plain HTTP rollback)."""
        name = os.getenv("MODEL_BACKEND", "agent-framework")
        if self._chat_backend is None or self._backend_name != name:
            if name == "direct":
                from .direct import DirectChat

                self._chat_backend = DirectChat(self.endpoint, self.deployment, self.api_version, self.credential,
                                                self.timeout_seconds)
            else:
                from .maf import FrameworkChat

                self._chat_backend = FrameworkChat(self.endpoint, self.deployment, self.api_version, self.credential)
            self._backend_name = name
        return self._chat_backend

    def _chat(self, system: str, user: str, max_tokens: int) -> str:
        """The single place that calls the model: backend call, usage recorded, reply text returned."""
        if self.chat_override is not None:
            answer = self.chat_override(system, user, max_tokens)
            if answer is not None:
                return answer
        agent = usage.current().get("agent") or "agent"
        url = agent_url(agent)
        backend = self._remote(url) if url else self._backend()
        text, used = backend.run(system, user, max_tokens, name=agent)
        usage.record(self.deployment, used)
        return text

    def _remote(self, url: str) -> ChatBackend:
        """The agent runs in its own host (Foundry hosted agent or Container App); call it over HTTP."""
        if url not in self._remotes:
            self._remotes[url] = RemoteAgentChat(url, self.credential, self.timeout_seconds)
        return self._remotes[url]

    def classify(self, candidate: dict[str, Any]) -> RelevanceResult:
        system = self._instructions(INTAKE_PROMPT, INPUT_POLICY)
        user = json.dumps(
            {
                "approvedCapabilities": [
                    "secure communications",
                    "sensors",
                    "radar and surveillance",
                    "unmanned systems",
                    "command and control",
                    "air and missile defence",
                    "naval and underwater systems",
                    "training and simulation",
                    "civil security",
                    "strategic frameworks that enable future work in these areas",
                ],
                "candidate": {key: candidate.get(key) for key in (
                    "externalReference", "title", "issuingAuthority", "publishedAt", "responseDueAt",
                    "estimatedValue", "currency", "regions", "summary", "frameworkOpportunity",
                    "procurementType", "cpvCodes", "sourceUrl", "noticeText",
                )},
            },
            ensure_ascii=True,
        )
        data = _json_object(self._chat(system, user, 300))
        classification = data.get("classification")
        if classification not in {"likely_relevant", "irrelevant", "uncertain"}:
            raise ValueError("Foundry model returned an invalid classification")
        score = float(data.get("score"))
        if not 0 <= score <= 1:
            raise ValueError("Foundry model returned a score outside 0..1")
        reasons = [str(item) for item in data.get("reasons", [])][:5]
        return RelevanceResult(classification, score, reasons, self.deployment)

    def evaluate_rule(self, rule: str, tender: dict[str, Any]) -> dict[str, Any]:
        """Judge one natural-language screening rule against a tender. Advisory only."""
        system = self._instructions(SCREENING_PROMPT, INPUT_POLICY)
        data = _json_object(self._chat(system, json.dumps({"rule": rule, "tender": tender}, ensure_ascii=True), 200))
        verdict = data.get("verdict")
        if verdict not in {"pass", "fail", "unknown"}:
            raise ValueError("Foundry model returned an invalid verdict")
        fraction = min(1.0, max(0.0, float(data.get("fraction", 1.0 if verdict == "pass" else 0.0))))
        return {"verdict": verdict, "fraction": fraction, "reason": str(data.get("reason", ""))[:300]}

    def extract_tender(self, text: str) -> dict[str, Any]:
        """Pull the tender metadata out of an uploaded RFP document."""
        system = self._instructions(BACKTEST_PROMPT, INPUT_POLICY)
        return _json_object(self._chat(system, text[:30000], 500))

    def _instructions(self, prompt: str, policy: str) -> str:
        return build_instructions(prompt, policy, self.prompt_lookup)

    def ask_json(self, instructions: str, payload: dict[str, Any], max_tokens: int = 900) -> dict[str, Any]:
        """Advisory JSON answer for a bid-compliance decision. The caller validates the shape."""
        system = self._instructions(instructions, ADVISORY_POLICY)
        return _json_object(self._chat(system, json.dumps(payload, ensure_ascii=True, default=str), max_tokens))


class DeterministicTestModel:
    def classify(self, candidate: dict[str, Any]) -> RelevanceResult:
        haystack = " ".join(
            [
                str(candidate.get("title", "")),
                str(candidate.get("summary", "")),
                " ".join(candidate.get("capabilityTags", [])),
            ]
        ).lower()
        matches = [
            term
            for term in ("secure communications", "sensor", "unmanned", "command and control")
            if term in haystack
        ]
        score = min(0.95, 0.55 + 0.1 * len(matches))
        classification = "likely_relevant" if matches else "uncertain"
        return RelevanceResult(
            classification,
            score,
            [f"Matched approved capability: {term}" for term in matches]
            or ["No approved capability match was found"],
            "deterministic-test-model",
        )
