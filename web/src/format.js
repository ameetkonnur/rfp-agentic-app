export const STAGE_COLORS = {
  intake: "#0078d4",
  qualification: "#038387",
  compliance: "#6b69d6",
  licensing: "#c239b3",
  proposal: "#d83b01",
  approval: "#ca5010",
  submitted: "#107c10"
};

export function formatDateTime(value) {
  return value ? new Date(value).toLocaleString() : "No updates";
}

export function formatDate(value) {
  return value ? new Date(value).toLocaleDateString(undefined, { dateStyle: "medium" }) : "Not set";
}

export function formatMoney(value, currency) {
  if (value === null || value === undefined) return "Not provided";
  return `${new Intl.NumberFormat("en-GB").format(value)} ${currency}`;
}

export const formatUsd = (value) => `$${Number(value || 0).toFixed(value && value < 0.01 ? 4 : 2)}`;
export const valueText = (value) => {
  const parts = Object.entries(value || {}).map(([currency, amount]) => `${formatCompact(amount)} ${currency}`);
  return parts.length ? parts.join(" + ") : "No value";
};

export function formatCompact(value) {
  return new Intl.NumberFormat("en-GB", { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

export function revenueEntries(revenue) {
  return Object.entries(revenue || {}).map(([currency, value]) => ({ currency, value }));
}

export function totalsByCurrency(stages) {
  const totals = {};
  for (const stage of stages) {
    for (const [currency, value] of Object.entries(stage.potential_revenue || {})) {
      totals[currency] = (totals[currency] || 0) + value;
    }
  }
  return totals;
}

export function safeHttpUrl(value, base = "http://localhost") {
  try {
    const url = new URL(value, base);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

export function errorMessage(status, body) {
  const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
  if (typeof detail === "string") return `${status}: ${detail}`;
  if (Array.isArray(detail)) {
    return `${status}: ${detail.map((item) => `${(item.loc || []).slice(1).join(".")} ${item.msg}`.trim()).join("; ")}`;
  }
  return `${status}: Request failed`;
}
