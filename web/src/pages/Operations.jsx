import { Alert, Card, CardContent, Chip, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { formatDateTime, formatUsd } from "../format.js";
import { useLoad } from "../useLoad.js";

const STATE = { healthy: "success", failed: "error", "never run": "default" };
const HOST = { foundry: "Foundry hosted agent", "container-app": "Container App", portal: "Portal process" };
const every = (seconds) => (seconds >= 3600 ? `${Math.round(seconds / 3600)} h` : `${Math.round(seconds / 60)} min`);

export default function Operations() {
  const load = useLoad(api.operations, []);
  const agents = load.data?.agents || [];
  const failing = agents.filter((a) => a.state === "failed").length;
  return (
    <Stack spacing={2}>
      <Typography variant="h4">Operations</Typography>
      <Typography color="text.secondary">
        Every agent, whether it runs on a schedule, how its last run went and what it has cost. Failures show the last error.
      </Typography>
      {load.data?.model && (
        <Typography variant="body2">AI model in use: <Chip size="small" color="primary" label={load.data.model} />{" "}
          (change it with the model setting; see docs/ai-data.md)</Typography>
      )}
      <LoadState loading={load.loading} error={load.error} onRetry={load.reload} rows={4}>
        {failing > 0 && <Alert severity="error">{failing} agent(s) failed on their last run.</Alert>}
        <Card>
          <CardContent sx={{ overflowX: "auto" }}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Agent</TableCell><TableCell>Agent ID</TableCell><TableCell>Hosted on</TableCell><TableCell>Group</TableCell><TableCell>Schedule</TableCell><TableCell>Status</TableCell>
                  <TableCell>Last run</TableCell><TableCell align="right">Duration</TableCell><TableCell align="right">Runs</TableCell>
                  <TableCell align="right">Failed</TableCell><TableCell>Model</TableCell><TableCell align="right">AI calls</TableCell>
                  <TableCell align="right">Tokens</TableCell><TableCell align="right">Cost</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {agents.map((a) => (
                  <TableRow key={a.agent} hover>
                    <TableCell sx={{ fontWeight: 600 }}>{a.agent}{a.version && <Typography variant="caption" color="text.secondary"> v{a.version}</Typography>}</TableCell>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontFamily: "monospace" }}>{a.agentId || "-"}</Typography>
                      <Typography variant="caption" color="text.secondary">{a.riskTier ? `${a.riskTier} risk` : ""}{a.identityType ? ` · ${a.identityType}` : ""}</Typography>
                    </TableCell>
                    <TableCell><Chip size="small" variant="outlined" label={HOST[a.host] || a.host} /></TableCell>
                    <TableCell>{a.group}</TableCell>
                    <TableCell>{a.scheduled && a.intervalSeconds ? `every ${every(a.intervalSeconds)}` : "on demand"}</TableCell>
                    <TableCell>
                      <Chip size="small" color={STATE[a.state]} label={a.state} />
                      {a.lastError && <Typography variant="caption" color="error" display="block" sx={{ maxWidth: 260 }}>{a.lastError}</Typography>}
                    </TableCell>
                    <TableCell>{a.lastRunAt ? formatDateTime(a.lastRunAt) : "-"}</TableCell>
                    <TableCell align="right">{a.lastDurationSeconds == null ? "-" : `${a.lastDurationSeconds} s`}</TableCell>
                    <TableCell align="right">{a.runs}</TableCell>
                    <TableCell align="right">{a.failedRuns}</TableCell>
                    <TableCell>{a.model || "-"}</TableCell>
                    <TableCell align="right">{a.aiCalls}</TableCell>
                    <TableCell align="right">{a.tokens.toLocaleString()}</TableCell>
                    <TableCell align="right">{formatUsd(a.costUsd)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </LoadState>
    </Stack>
  );
}
