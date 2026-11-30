import { Chip, Stack, Typography } from "@mui/material";

const STATES = {
  high: { color: "error", label: "High compliance risk" },
  attention: { color: "warning", label: "Compliance gaps" },
  clear: { color: "success", label: "No flagged gaps" },
  "not-assessed": { color: "default", label: "Not yet assessed" }
};

const EXPORT_LABELS = { high: "High export risk", attention: "Export gaps", clear: "No flagged export gaps", "not-assessed": "Not yet assessed" };

export function ComplianceRisk({ value, exportView = false }) {
  const status = value?.status || "not-assessed";
  const state = STATES[status] || STATES["not-assessed"];
  const issues = value?.issues || [];
  return (
    <Stack spacing={0.75} alignItems="flex-start" sx={{ minWidth: 200, maxWidth: 380 }}>
      <Chip size="small" color={state.color} label={exportView ? EXPORT_LABELS[status] : state.label} />
      {!exportView && status !== "not-assessed" && value && (
        <Typography variant="caption" color="text.secondary">
          {value.parts} parts | {value.suppliers} suppliers | {value.proofOnFile} proofs on file
          {value.proofGaps > 0 ? ` | ${value.proofGaps} proof gaps` : ""}
        </Typography>
      )}
      {issues.slice(0, 3).map((issue, index) => (
        <Typography key={`${index}-${issue.message}`} variant="body2">{issue.message}</Typography>
      ))}
      {issues.length > 3 && <details><summary>{issues.length - 3} more flags</summary>
        {issues.slice(3).map((issue, index) => <Typography key={index} variant="body2">{issue.message}</Typography>)}
      </details>}
    </Stack>
  );
}
