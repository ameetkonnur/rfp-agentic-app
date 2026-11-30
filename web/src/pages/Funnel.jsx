import Grid from "@mui/material/Grid2";
import { Box, Button, Card, CardContent, Chip, Link, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";
import { alpha } from "@mui/material/styles";
import { Link as RouterLink } from "react-router-dom";

import { api } from "../api.js";
import { AiCostTable } from "../components/AiCost.jsx";
import { ComplianceRisk } from "../components/ComplianceRisk.jsx";
import { LoadState } from "../components/LoadState.jsx";
import { daysText } from "../components/RfpStatus.jsx";
import { formatUsd, STAGE_COLORS, valueText } from "../format.js";
import { nextStage, stageGuide, stagePath, tenderWorkPath } from "../stageGuide.js";
import { useLoad } from "../useLoad.js";

function Kpi({ label, value, caption, color }) {
  return (
    <Card sx={{ height: "100%", borderTop: `4px solid ${color}` }}>
      <CardContent>
        <Typography variant="overline" color="text.secondary">{label}</Typography>
        <Typography variant="h4" sx={{ overflowWrap: "anywhere" }}>{value}</Typography>
        {caption && <Typography variant="body2" color="text.secondary">{caption}</Typography>}
      </CardContent>
    </Card>
  );
}

function StageCard({ stage }) {
  const guide = stageGuide(stage.id);
  const next = nextStage(stage.id);
  const color = STAGE_COLORS[stage.id] || "#b11f4b";
  return (
    <Card sx={{ height: "100%", background: (theme) => `linear-gradient(180deg, ${alpha(color, theme.palette.mode === "dark" ? 0.18 : 0.08)} 0%, transparent 60%)` }}>
      <CardContent sx={{ display: "flex", flexDirection: "column", gap: 1, height: "100%", boxSizing: "border-box" }}>
          {guide && <Typography variant="overline" color="text.secondary">Stage {guide.number}</Typography>}
          <Typography component="h3" variant="h6">{stage.label}</Typography>
          {guide && (
            <Box>
              <Typography variant="body2">{guide.action}</Typography>
              <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                <strong>{next ? `To ${next.label}:` : "Outcome:"}</strong> {guide.gate}
              </Typography>
            </Box>
          )}
          <Box sx={{ mt: "auto", pt: 1 }}>
            <Typography variant="body2"><strong>{stage.count}</strong> {stage.count === 1 ? "RFP" : "RFPs"}</Typography>
            <Typography variant="body2">{valueText(stage.value)}</Typography>
          </Box>
          <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
            {stage.atRisk
              ? <Chip size="small" color={stage.red ? "error" : "warning"} label={`${stage.atRisk} at risk`} />
              : <Chip size="small" variant="outlined" color="success" label="No risks" />}
            <Chip size="small" variant="outlined" label={`AI ${formatUsd(stage.aiCostUsd)}`} />
          </Stack>
          <Link component={RouterLink} to={stagePath(stage.id)} sx={{ mt: 0.5, alignSelf: "flex-start" }}>
            Open {stage.label}
          </Link>
      </CardContent>
    </Card>
  );
}

export default function Funnel() {
  const { data, error, loading, reload } = useLoad(api.overview, []);
  const risky = data?.atRiskTenders || [];
  return (
    <Stack spacing={3}>
      <Box>
        <Typography component="h1" variant="h4">RFP funnel</Typography>
        <Typography color="text.secondary" sx={{ my: 1 }}>
          Follow tenders from Intake to Submitted. Open a stage to see its tenders, who needs to act and what must happen before moving on.
        </Typography>
        <Button component={RouterLink} to={stagePath("intake")} variant="contained">Start at Intake</Button>
        <Button component={RouterLink} to="/tracker?view=compliance" sx={{ ml: 1 }}>Open compliance tracker</Button>
        <Button component={RouterLink} to="/tracker?view=export" sx={{ ml: 1 }}>Open export control tracker</Button>
      </Box>
      <LoadState loading={loading} error={error} onRetry={reload}>
        {data && (
          <>
            <Grid container spacing={2}>
              <Grid size={{ xs: 6, md: 3 }}><Kpi label="RFPs in the system" value={data.total.count} caption="Active, all stages" color="#b11f4b" /></Grid>
              <Grid size={{ xs: 6, md: 3 }}><Kpi label="Total estimated value" value={valueText(data.total.value)} caption="Currencies are not converted" color="#107c10" /></Grid>
              <Grid size={{ xs: 6, md: 3 }}>
                <Kpi label="Compliance risk" value={data.total.complianceRisk} caption={`${data.total.complianceHigh} high risk; ${data.total.atRisk} with any risk`} color={data.total.complianceHigh ? "#d13438" : data.total.complianceRisk ? "#c19c00" : "#107c10"} />
              </Grid>
              <Grid size={{ xs: 6, md: 3 }}>
                <Kpi label="AI spend (estimate)" value={formatUsd(data.ai.costUsd)} caption={`${(data.ai.promptTokens + data.ai.completionTokens).toLocaleString()} tokens, ${data.ai.calls} calls`} color="#c239b3" />
              </Grid>
            </Grid>

            <Box component="section" aria-labelledby="funnel-stages">
              <Typography id="funnel-stages" component="h2" variant="h6" sx={{ mb: 1 }}>Stages in order</Typography>
              <Grid component="ol" role="list" container spacing={2} sx={{ listStyle: "none", m: 0, p: 0 }}>
                {data.stages.map((stage) => (
                  <Grid component="li" key={stage.id} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}><StageCard stage={stage} /></Grid>
                ))}
              </Grid>
            </Box>

            <Paper variant="outlined" sx={{ p: 2, overflowX: "auto" }}>
              <Typography component="h2" variant="h6" gutterBottom>RFPs at risk</Typography>
              <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                Missing or expired proof, supplier checks and unresolved decisions, highest risk first. No flagged gaps is not legal clearance.
                Open a tender's proof pack for the full checklist and evidence. [SIMULATED] tenders and their approvals are fictional.
              </Typography>
              {risky.length === 0 ? <Typography color="text.secondary">No RFP has a red or amber flag.</Typography> : (
                <Box role="region" aria-label="At-risk tender table" tabIndex={0} sx={{ overflowX: "auto", "&:focus-visible": { outline: "2px solid", outlineColor: "primary.main", outlineOffset: 2 } }}>
                <Table size="small" aria-label="RFPs at risk">
                  <TableHead>
                    <TableRow><TableCell>RFP</TableCell><TableCell>Stage</TableCell><TableCell>Compliance risk and proof</TableCell><TableCell>Action pending</TableCell><TableCell>Deadline</TableCell></TableRow>
                  </TableHead>
                  <TableBody>
                    {risky.map((r) => (
                      <TableRow key={r.id} hover>
                        <TableCell component="th" scope="row">
                          <Link component={RouterLink} to={tenderWorkPath(r.id)} sx={{ fontWeight: 600 }}>{r.title}</Link>
                          <Link component={RouterLink} to={`/tender/${r.id}/pack`} sx={{ display: "block", mt: 0.5 }}>Open proof pack</Link>
                        </TableCell>
                        <TableCell>{stageGuide(r.stage)?.label || r.stage}</TableCell>
                        <TableCell><ComplianceRisk value={r.compliance} />{r.compliance?.status === "not-assessed" && r.topFlag}</TableCell>
                        <TableCell>
                          {r.next.text}{r.next.owner ? ` (${r.next.owner})` : ""}
                          {tenderWorkPath(r.id, r.stage) !== tenderWorkPath(r.id) && (
                            <Link component={RouterLink} to={tenderWorkPath(r.id, r.stage)}
                              aria-label={`Open stage decisions for ${r.title}`} sx={{ display: "block" }}>
                              Open stage decisions
                            </Link>
                          )}
                        </TableCell>
                        <TableCell>{daysText(r.daysToDue)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                </Box>
              )}
            </Paper>

            <Paper variant="outlined" sx={{ p: 2, overflowX: "auto" }}>
              <Typography component="h2" variant="h6" gutterBottom>AI usage across all RFPs</Typography>
              <AiCostTable data={data.ai} />
            </Paper>
          </>
        )}
      </LoadState>
    </Stack>
  );
}
