import { useState } from "react";
import { Alert, Card, CardContent, Checkbox, Chip, FormControlLabel, Link, MenuItem, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { Link as RouterLink, useSearchParams } from "react-router-dom";

import { api } from "../api.js";
import { daysText, deadlineColor } from "../components/RfpStatus.jsx";
import { LoadState } from "../components/LoadState.jsx";
import { ComplianceRisk } from "../components/ComplianceRisk.jsx";
import { formatDate, formatMoney, STAGE_COLORS } from "../format.js";
import { useDemoRole } from "../demoRoles.jsx";
import { sortTrackerRows } from "../trackerSort.js";
import { useLoad } from "../useLoad.js";

export default function Tracker() {
  const load = useLoad(api.tracker, []);
  const { can } = useDemoRole();
  const [params, setParams] = useSearchParams();
  const view = params.get("view") || (can("supplyPrepare") ? "export" : "compliance");
  const exportView = view === "export";
  const riskKey = exportView ? "exportRisk" : "compliance";
  const [sort, setSort] = useState("risk");
  const [filter, setFilter] = useState("all");
  const [demoOnly, setDemoOnly] = useState(false);
  const tenders = load.data?.tenders || [];
  const order = !exportView && sort === "licence" ? "deadline" : sort;
  const rows = sortTrackerRows(tenders.filter((r) => (!demoOnly || r.title.startsWith("[SIMULATED]")) && (filter === "all" || (filter === "risk"
    ? ["high", "attention"].includes(r[riskKey]?.status) : r[riskKey]?.status === filter))), riskKey, order);
  return (
    <Stack spacing={2}>
      <Typography variant="h4">RFP risk tracker</Typography>
      <Typography color="text.secondary">
        All active RFPs, including Intake. {exportView
          ? "Review export classifications, supplier permissions and licence deadlines. The planned application date is not the bid submission deadline."
          : "Review compliance risks and missing proof. See who owns the next step on each bid."}
        {" "}No flagged gaps is not legal clearance. [SIMULATED] tenders and approvals are fictional.
      </Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <TextField select size="small" label="View" value={exportView ? "export" : "compliance"}
          onChange={(event) => setParams({ view: event.target.value })}>
          <MenuItem value="compliance">Compliance review</MenuItem><MenuItem value="export">Export control</MenuItem>
        </TextField>
        <TextField select size="small" label="Risk filter" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <MenuItem value="all">All tenders</MenuItem><MenuItem value="risk">Flagged risks only</MenuItem>
          <MenuItem value="high">High risk only</MenuItem><MenuItem value="clear">No flagged gaps</MenuItem>
          <MenuItem value="not-assessed">Not yet assessed</MenuItem>
        </TextField>
        <TextField select size="small" label="Sort by" value={order} onChange={(event) => setSort(event.target.value)}>
          <MenuItem value="risk">Highest risk first</MenuItem><MenuItem value="deadline">Earliest bid submission first</MenuItem>
          <MenuItem value="value">Highest value within each currency</MenuItem>
          {exportView && <MenuItem value="licence">Earliest licence application first</MenuItem>}
        </TextField>
      </Stack>
      <FormControlLabel control={<Checkbox checked={demoOnly} onChange={(event) => setDemoOnly(event.target.checked)} />} label="Show simulated tenders only" />
      <LoadState loading={load.loading} error={load.error} onRetry={load.reload} rows={4}>
        {rows.length === 0 && <Alert severity="info">{tenders.length ? "No tenders match this filter." : "No active RFPs."}</Alert>}
        {rows.length > 0 && (
          <Card>
            <CardContent sx={{ overflowX: "auto" }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>RFP</TableCell><TableCell>Stage</TableCell><TableCell>Bid submission deadline</TableCell>
                    <TableCell align="right">Estimated RFP value</TableCell>
                    {!exportView && <TableCell>All flags</TableCell>}
                    <TableCell>{exportView ? "Export risks" : "Compliance risk and proof"}</TableCell>
                    {exportView && <TableCell>Licence plan</TableCell>}
                    <TableCell>Next step on bid</TableCell><TableCell>Owner</TableCell><TableCell>In stage</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {rows.map((r) => (
                    <TableRow key={r.id} hover>
                      <TableCell sx={{ maxWidth: 260 }}>
                        <Link component={RouterLink} to={`/tender/${r.id}${r.stage === "intake" ? "/history" : ""}`} underline="hover">{r.title}</Link>
                        {r.stage !== "intake" && <Link component={RouterLink} to={`/tender/${r.id}/${exportView ? "licensing" : "pack"}`} sx={{ display: "block", mt: 0.5 }}>
                          {exportView ? "Open licence plan" : "Open proof pack"}
                        </Link>}
                      </TableCell>
                      <TableCell><Chip size="small" label={r.stageLabel} sx={{ bgcolor: STAGE_COLORS[r.stage], color: "#fff" }} /></TableCell>
                      <TableCell><Chip size="small" color={deadlineColor(r.daysToDue)} variant="outlined" label={`${formatDate(r.dueAt)} | ${daysText(r.daysToDue)}`} /></TableCell>
                      <TableCell align="right">{formatMoney(r.estimatedValue, r.currency)}</TableCell>
                      {!exportView && <TableCell>
                        <Stack direction="row" spacing={0.5}>
                          <Chip size="small" color={r.counts.red ? "error" : "default"} label={`${r.counts.red} red`} />
                          <Chip size="small" color={r.counts.amber ? "warning" : "default"} label={`${r.counts.amber} amber`} />
                        </Stack>
                      </TableCell>}
                      <TableCell><ComplianceRisk value={r[riskKey]} exportView={exportView} /></TableCell>
                      {exportView && <TableCell>
                        <Typography variant="body2">Apply by: {r.exportRisk?.submitBy || "Not set"}</Typography>
                        {r.exportRisk?.planStatus && <Typography variant="caption">Route: {r.exportRisk.routeStatus} | Plan: {r.exportRisk.planStatus}</Typography>}
                      </TableCell>}
                      <TableCell sx={{ maxWidth: 240 }}>{r.next.text}</TableCell>
                      <TableCell>{r.next.owner || "-"}</TableCell>
                      <TableCell>{r.daysInStage} d</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        )}
      </LoadState>
    </Stack>
  );
}
