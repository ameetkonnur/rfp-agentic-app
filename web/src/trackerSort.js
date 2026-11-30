const priority = { high: 0, attention: 1, "not-assessed": 2, clear: 3 };

export function sortTrackerRows(rows, riskKey, order) {
  const deadline = (r) => r.dueAt ? Date.parse(r.dueAt) : Infinity;
  return [...rows].sort((a, b) => {
    let delta = 0;
    if (order === "risk") {
      delta = (priority[a[riskKey]?.status] ?? 2) - (priority[b[riskKey]?.status] ?? 2);
    } else if (order === "value") {
      // Without exchange rates, amounts can only be ranked within their currency.
      delta = Number(a.estimatedValue == null) - Number(b.estimatedValue == null);
      if (!delta && a.estimatedValue != null) {
        delta = a.currency.localeCompare(b.currency) || b.estimatedValue - a.estimatedValue;
      }
    } else if (order === "licence") {
      const by = (r) => r.exportRisk?.submitBy || "9999-12-31";
      delta = by(a).localeCompare(by(b));
    }
    return delta || deadline(a) - deadline(b) || a.id.localeCompare(b.id);
  });
}
