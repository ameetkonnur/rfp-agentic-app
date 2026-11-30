import { errorMessage } from "./format.js";

export async function request(path, payload, method = payload === undefined ? "GET" : "POST", json = true, headers = {}) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: { ...(json ? { "Content-Type": "application/json" } : {}), ...headers },
      body: payload === undefined ? undefined : json ? JSON.stringify(payload) : payload
    });
  } catch {
    throw new Error("Cannot reach the portal service. Check that it is running.");
  }
  if (!response.ok) {
    let body = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    throw new Error(errorMessage(response.status, body));
  }
  return response.status === 204 ? null : response.json();
}

export const api = {
  workspace: (id) => request(`/api/tenders/${encodeURIComponent(id)}/workspace`),
  saveWorkspace: (id, payload) => request(`/api/tenders/${encodeURIComponent(id)}/workspace`, payload, "PUT"),
  workspaceAction: (id, action, payload) => request(`/api/tenders/${encodeURIComponent(id)}/workspace/${action}`, payload),
  suppliers: () => request("/api/suppliers"),
  uploadProof: (id, evidenceId, file, actor) => request(`/api/tenders/${encodeURIComponent(id)}/proof-files?${new URLSearchParams({
    evidence_id: evidenceId, name: file.name, role: actor.role, user: actor.name })}`, file, "POST", false),
  configuration: (key = "") => request("/api/configuration", undefined, "GET", true, { "X-Portal-Config-Key": key }),
  savePrompt: (id, text, key) =>
    request(`/api/configuration/prompts/${encodeURIComponent(id)}`, { text }, "PUT", true, { "X-Portal-Config-Key": key }),
  saveSources: (sources, key) =>
    request("/api/configuration/sources", sources, "PUT", true, { "X-Portal-Config-Key": key }),
  saveDiscovery: (discovery, key) =>
    request("/api/configuration/discovery", discovery, "PUT", true, { "X-Portal-Config-Key": key }),
  saveLayerAi: (options, key) =>
    request("/api/configuration/layer-ai", options, "PUT", true, { "X-Portal-Config-Key": key }),
  saveLayerModelEndpoints: (endpoints, key) =>
    request("/api/configuration/layer-model-endpoints", endpoints, "PUT", true, { "X-Portal-Config-Key": key }),
  funnel: () => request("/api/funnel"),
  overview: () => request("/api/overview"),
  stageRfps: (stage) => request(`/api/stages/${encodeURIComponent(stage)}/rfps`),
  aiUsage: (id) => request(`/api/tenders/${encodeURIComponent(id)}/ai-usage`),
  operations: () => request("/api/operations"),
  evals: () => request("/api/evals"),
  evalRun: (id) => request(`/api/evals/${encodeURIComponent(id)}`),
  startEval: (payload) => request("/api/evals", payload),
  tenders: (stage) => request(`/api/tenders?stage=${encodeURIComponent(stage)}`),
  tender: (id) => request(`/api/tenders/${encodeURIComponent(id)}`),
  createTender: (payload) => request("/api/tenders", payload),
  act: (id, payload) => request(`/api/tenders/${encodeURIComponent(id)}/actions`, payload),
  candidates: () => request("/api/opportunities"),
  confirmCandidate: (id, payload) => request(`/api/opportunities/${encodeURIComponent(id)}/confirm`, payload),
  ingest: () => request("/api/ingest", {}),
  ingestNatoSimulated: () => request("/api/ingest/nato-simulated", {}),
  evidenceKinds: () => request("/api/evidence-kinds"),
  addEvidence: (id, payload) => request(`/api/tenders/${encodeURIComponent(id)}/evidence`, payload),
  removeEvidence: (id, evidenceId, role, user) =>
    request(`/api/tenders/${encodeURIComponent(id)}/evidence/${encodeURIComponent(evidenceId)}?role=${encodeURIComponent(role)}&user=${encodeURIComponent(user)}`, undefined, "DELETE"),
  extractAnnex: (id, file, layer = 3) =>
    request(`/api/tenders/${encodeURIComponent(id)}/annex-extract?ack=true&layer=${layer}`, file, "POST", false),
  saveTenderLayerAi: (id, options) => request(`/api/tenders/${encodeURIComponent(id)}/layer-ai`, options, "PUT"),
  layerKinds: () => request("/api/layer-kinds"),
  addLayerInput: (id, payload) => request(`/api/tenders/${encodeURIComponent(id)}/layer-inputs`, payload),
  removeLayerInput: (id, inputId, role, user) =>
    request(`/api/tenders/${encodeURIComponent(id)}/layer-inputs/${encodeURIComponent(inputId)}?role=${encodeURIComponent(role)}&user=${encodeURIComponent(user)}`, undefined, "DELETE"),
  agentStatus: () => request("/api/agent/status"),
  agentsStatus: () => request("/api/agents/status"),
  screening: (id) => request(`/api/tenders/${encodeURIComponent(id)}/screening`).catch(() => null),
  rules: () => request("/api/screening/rules"),
  settings: () => request("/api/screening/settings"),
  updateSettings: (payload) => request("/api/screening/settings", payload, "PUT"),
  audit: () => request("/api/audit"),
  auditRun: (id) => request(`/api/audit/${encodeURIComponent(id)}`),
  addRule: (payload) => request("/api/screening/rules", payload),
  updateRule: (id, payload) => request(`/api/screening/rules/${encodeURIComponent(id)}`, payload, "PUT"),
  deleteRule: (id) => request(`/api/screening/rules/${encodeURIComponent(id)}`, undefined, "DELETE"),
  backtests: () => request("/api/backtests"),
  backtest: (id) => request(`/api/backtests/${encodeURIComponent(id)}`),
  rerunBacktest: (id) => request(`/api/backtests/${encodeURIComponent(id)}/run`, {}),
  setBacktestOutcome: (id, outcome) => request(`/api/backtests/${encodeURIComponent(id)}`, { outcome }, "PUT"),
  deleteBacktest: (id) => request(`/api/backtests/${encodeURIComponent(id)}`, undefined, "DELETE"),
  uploadDocument: (id, file, { kind, role, user }) => {
    const params = new URLSearchParams({ name: file.name, kind, role, user });
    return request(`/api/tenders/${encodeURIComponent(id)}/documents?${params}`, file, "POST", false);
  },
  removeDocument: (id, docId, { role, user }) => {
    const params = new URLSearchParams({ role, user });
    return request(`/api/tenders/${encodeURIComponent(id)}/documents/${encodeURIComponent(docId)}?${params}`, undefined, "DELETE");
  },
  journey: () => request("/api/journey"),
  tracker: () => request("/api/tracker"),
  dossier: (id) => request(`/api/tenders/${encodeURIComponent(id)}/dossier`),
  catalogue: () => request("/api/decision-catalogue"),
  pack: (id) => request(`/api/tenders/${encodeURIComponent(id)}/pack`),
  packUrl: (id) => `/api/tenders/${encodeURIComponent(id)}/pack.md`,
  proposalDraft: (id, role, user) =>
    request(`/api/tenders/${encodeURIComponent(id)}/proposal-draft?role=${encodeURIComponent(role)}&user=${encodeURIComponent(user)}`, {}),
  decisions: (id) => request(`/api/tenders/${encodeURIComponent(id)}/decisions`),
  saveInputs: (id, payload) => request(`/api/tenders/${encodeURIComponent(id)}/inputs`, payload, "PUT"),
  decide: (id, code, payload) => request(`/api/tenders/${encodeURIComponent(id)}/decisions/${encodeURIComponent(code)}`, payload),
  advance: (id, payload) => request(`/api/tenders/${encodeURIComponent(id)}/advance`, payload),
  runAgents: (id) => request(`/api/tenders/${encodeURIComponent(id)}/agents/run`, {}),
  uploadBacktest: (file, { outcome, asOf }) => {
    const params = new URLSearchParams({ name: file.name });
    if (outcome) params.set("outcome", outcome);
    if (asOf) params.set("asOf", asOf);
    return request(`/api/backtests?${params}`, file, "POST", false);
  }
};
