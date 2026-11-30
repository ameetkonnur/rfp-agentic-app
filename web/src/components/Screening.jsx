import { Alert, Box, Card, CardContent, Chip, LinearProgress, Stack, Typography } from "@mui/material";

import { api } from "../api.js";
import { formatDateTime } from "../format.js";
import { useLoad } from "../useLoad.js";

export const RECOMMENDATION = {
  "pursue-review": { label: "Worth pursuing", color: "success" },
  "needs-review": { label: "Needs review", color: "warning" },
  "not-recommended": { label: "Not recommended", color: "error" }
};

export function ScreeningChip({ recommendation, score }) {
  if (!recommendation) return <Chip size="small" variant="outlined" label="Pending" />;
  const meta = RECOMMENDATION[recommendation] || { label: recommendation, color: "default" };
  return <Chip size="small" color={meta.color} label={`${score} · ${meta.label}`} />;
}

export function Assessment({ data }) {
  return (
    <>
    {data.eligibilityFailures.map((failure) => (
      <Alert key={failure} severity="error">Eligibility: {failure}</Alert>
    ))}
    {data.fitScore > data.score && (
      <Alert severity="info">
        Overall score is 0 because a hard eligibility check failed. Weighted fit before that gate: {data.fitScore}/100.
      </Alert>
    )}
    {data.factors.map((factor) => (
      <Box key={factor.name}>
        <Stack direction="row" justifyContent="space-between">
          <Typography fontWeight={600}>
            {factor.name} {factor.ai && <Chip size="small" variant="outlined" label="AI" sx={{ ml: 0.5 }} />}
          </Typography>
          <Typography color="text.secondary">
            {factor.verdict === "unknown" ? "not assessed" : `${factor.score}/${factor.max}`}
          </Typography>
        </Stack>
        <LinearProgress
          variant="determinate" value={factor.max ? (factor.score / factor.max) * 100 : 0}
          color={factor.verdict === "fail" ? "error" : "primary"} sx={{ my: 0.5, height: 6, borderRadius: 3 }}
        />
        <Typography variant="body2" color="text.secondary">{factor.reason}</Typography>
      </Box>
    ))}
    {[...data.risks, ...data.assumptions].length > 0 && (
      <Box>
        <Typography fontWeight={600}>Risks and assumptions</Typography>
        {data.risks.map((risk) => <Typography key={risk} variant="body2">Risk: {risk}</Typography>)}
        {data.assumptions.map((item) => <Typography key={item} variant="body2">Assumption: {item}</Typography>)}
      </Box>
    )}
    </>
  );
}

export function ScreeningCard({ tenderId }) {
  const { data, loading } = useLoad(() => api.screening(tenderId), [tenderId]);
  if (loading) return null;
  const meta = data && (RECOMMENDATION[data.recommendation] || { label: data.recommendation, color: "default" });
  return (
    <Card>
      <CardContent>
        <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" useFlexGap spacing={1}>
          <Typography variant="h6">
            {data?.stage === "qualification" ? "Fit & eligibility assessment" : "Intake triage"}
          </Typography>
          {data && <Chip color={meta.color} label={`${data.score}/100 · ${meta.label} · ${data.confidence} confidence`} />}
        </Stack>
        {!data ? (
          <Typography color="text.secondary" sx={{ mt: 1 }}>
            The Screening agent has not assessed this tender yet. It runs on a schedule over Intake and Qualification tenders.
          </Typography>
        ) : (
          <Stack spacing={2} sx={{ mt: 2 }}>
            <Assessment data={data} />
            <Typography variant="caption" color="text.secondary">
              Advisory only. Screening agent v{data.agent_version} · {formatDateTime(data.created_at)} · based on {data.basis || "metadata only"}. A person decides whether to qualify.
            </Typography>
          </Stack>
        )}
      </CardContent>
    </Card>
  );
}