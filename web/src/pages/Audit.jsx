import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import {
  Chip, Collapse, IconButton, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead,
  TableRow, Typography
} from "@mui/material";
import { useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { formatDateTime } from "../format.js";
import { useLoad } from "../useLoad.js";

function metricsText(metrics = {}) {
  return Object.entries(metrics).map(([key, value]) => `${key}: ${value}`).join(" · ");
}

function errorText(error) {
  if (!error || typeof error === "string") return error;
  return [error.code, error.message].filter(Boolean).join(": ") || JSON.stringify(error);
}

function ItemList({ run }) {
  const { data, loading, error } = useLoad(() => api.auditRun(run.runId), [run.runId]);
  if (loading) return <Typography variant="body2">Loading…</Typography>;
  if (error) return <Typography color="error" variant="body2">{error}</Typography>;
  const items = data.items || [];
  const screening = items.some((item) => item.rfpId);
  return (
    <Stack spacing={1} sx={{ py: 1 }}>
      {data.error && <Typography color="error" variant="body2">Error: {errorText(data.error)}</Typography>}
      {!items.length && <Typography variant="body2" color="text.secondary">No item detail recorded.</Typography>}
      {items.length > 0 && (
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Tender</TableCell>
              {screening
                ? <><TableCell>Stage</TableCell><TableCell>Score</TableCell><TableCell>Recommendation</TableCell><TableCell>Outcome</TableCell></>
                : <><TableCell>Status</TableCell><TableCell>Disposition</TableCell></>}
            </TableRow>
          </TableHead>
          <TableBody>
            {items.map((item, index) => (
              <TableRow key={`${item.rfpId || item.id || index}-${item.stage || ""}`}>
                {item.rfpId
                  ? <>
                      <TableCell><RouterLink to={`/tender/${item.rfpId}`}>{item.title}</RouterLink></TableCell>
                      <TableCell>{item.stage}</TableCell>
                      <TableCell>{item.score}</TableCell>
                      <TableCell>{item.recommendation}</TableCell>
                      <TableCell>
                        {item.action === "auto-qualified" && <Chip size="small" color="primary" label="Auto-qualified" sx={{ mr: 0.5 }} />}
                        {item.eligibilityFailures?.join("; ")}
                      </TableCell>
                    </>
                  : <>
                      <TableCell>{item.title || item.externalReference || item.id}</TableCell>
                      <TableCell>{item.status}</TableCell>
                      <TableCell>{item.disposition}</TableCell>
                    </>}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Stack>
  );
}

function RunRow({ run }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <TableRow hover>
        <TableCell>{formatDateTime(run.startedAt)}</TableCell>
        <TableCell><Chip size="small" variant="outlined" label={`${run.agentId} v${run.agentVersion}`} /></TableCell>
        <TableCell>
          <Chip size="small" color={run.status === "complete" ? "success" : "error"} label={run.status} />
        </TableCell>
        <TableCell>{metricsText(run.metrics)}</TableCell>
        <TableCell sx={{ maxWidth: 320, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {run.sourceUrl}
        </TableCell>
        <TableCell>
          <IconButton size="small" aria-label="Show run detail" onClick={() => setOpen(!open)}>
            <ExpandMoreRounded sx={{ transform: open ? "rotate(180deg)" : "none" }} />
          </IconButton>
        </TableCell>
      </TableRow>
      <TableRow>
        <TableCell colSpan={6} sx={{ py: 0, borderBottom: open ? undefined : "none" }}>
          <Collapse in={open} unmountOnExit><ItemList run={run} /></Collapse>
        </TableCell>
      </TableRow>
    </>
  );
}

export default function Audit() {
  const list = useLoad(() => api.audit(), []);
  return (
    <Stack spacing={3}>
      <Typography variant="h4">Agent audit log</Typography>
      <Typography color="text.secondary">
        Every Intake, Screening and Backtest run, newest first, with what it did. Idle Screening runs (nothing to assess) are not logged.
      </Typography>
      <LoadState loading={list.loading} error={list.error} onRetry={list.reload}>
        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Started</TableCell><TableCell>Agent</TableCell><TableCell>Status</TableCell>
                <TableCell>Result</TableCell><TableCell>Source</TableCell><TableCell />
              </TableRow>
            </TableHead>
            <TableBody>
              {list.data?.map((run) => <RunRow key={run.runId} run={run} />)}
              {!list.data?.length && (
                <TableRow><TableCell colSpan={6} align="center" sx={{ py: 5, color: "text.secondary" }}>No agent runs recorded yet.</TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </LoadState>
    </Stack>
  );
}
