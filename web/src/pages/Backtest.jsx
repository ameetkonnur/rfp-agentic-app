import DeleteRounded from "@mui/icons-material/DeleteRounded";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import ReplayRounded from "@mui/icons-material/ReplayRounded";
import UploadFileRounded from "@mui/icons-material/UploadFileRounded";
import {
  Alert, Box, Button, Chip, Collapse, IconButton, MenuItem, Paper, Stack, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TextField, Tooltip, Typography
} from "@mui/material";
import { useState } from "react";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { useNotify } from "../components/Notifications.jsx";
import { Assessment, RECOMMENDATION, ScreeningChip } from "../components/Screening.jsx";
import { formatDateTime } from "../format.js";
import { useLoad } from "../useLoad.js";

const OUTCOMES = [
  { value: "", label: "Unknown" },
  { value: "won", label: "Bid – won" },
  { value: "lost", label: "Bid – lost" },
  { value: "no-bid", label: "No bid" }
];
const GATE = {
  "auto-qualified": { severity: "success", label: "Would be auto-qualified" },
  held: { severity: "warning", label: "Held at Intake for a person" },
  stopped: { severity: "error", label: "Stopped at Intake" }
};

function Section({ number, title, children }) {
  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Typography variant="subtitle1" fontWeight={700} gutterBottom>{number}. {title}</Typography>
      <Stack spacing={2}>{children}</Stack>
    </Paper>
  );
}

function CaseDetail({ id, ranAt }) {
  const { data, loading, error, reload } = useLoad(() => api.backtest(id), [id, ranAt]);
  return (
    <LoadState loading={loading} error={error} onRetry={reload} rows={1}>
      {data && <Detail run={data.result} comparison={data.comparison} />}
    </LoadState>
  );
}

function Detail({ run, comparison }) {
  const { extracted: found, gate, intake, qualification } = run;
  const verdict = RECOMMENDATION[run.recommendation];
  return (
    <Stack spacing={2} sx={{ py: 2 }}>
      {run.assumptions.map((item) => <Alert key={item} severity="info">{item}</Alert>)}
      {run.aiFailures > 0 && (
        <Alert severity="warning">{run.aiFailures} AI rule call(s) failed and are excluded from the scores.</Alert>
      )}
      <Section number={1} title="Extraction">
        <Typography variant="body2">
          <strong>{found.title}</strong><br />
          {found.issuingAuthority || "Authority not found"} · deadline {found.deadline} · as of {run.asOf}<br />
          {found.estimatedValue ? `${Number(found.estimatedValue).toLocaleString()} ${found.currency || ""}` : "No value stated"}
          {" · "}{found.regions.join(", ")}
        </Typography>
        <Typography variant="body2" color="text.secondary">{found.summary}</Typography>
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          {run.capabilityTags.length
            ? run.capabilityTags.map((tag) => <Chip key={tag} size="small" label={tag} />)
            : <Typography variant="body2" color="text.secondary">No capability tags matched.</Typography>}
        </Stack>
      </Section>
      <Section number={2} title="Intake triage (title and summary only)">
        <Box><ScreeningChip score={intake.score} recommendation={intake.recommendation} /></Box>
        <Assessment data={intake} />
      </Section>
      <Section number={3} title="Auto-qualify decision">
        <Alert severity={GATE[gate.action].severity}>{GATE[gate.action].label}. {gate.reason}</Alert>
      </Section>
      <Section number={4} title="Qualification (reads the full document)">
        <Box><ScreeningChip score={qualification.score} recommendation={qualification.recommendation} /></Box>
        <Assessment data={qualification} />
      </Section>
      <Section number={5} title="Compliance, Licensing, Proposal, Approval">
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          {run.manualStages.map((stage) => <Chip key={stage} variant="outlined" label={`${stage}: no agent yet`} />)}
        </Stack>
      </Section>
      <Alert severity={comparison ? (comparison.match ? "success" : "warning") : "info"}>
        Agent verdict: <strong>{verdict?.label}</strong> ({run.score}/100).{" "}
        {comparison?.note || "Record the historic outcome to compare."}
      </Alert>
      <Typography variant="caption" color="text.secondary">
        Replayed with today's rules (digest {run.rulesDigest}) on {formatDateTime(run.ranAt)}. Advisory only.
      </Typography>
    </Stack>
  );
}

function CaseRow({ item, onChanged, busy, setBusy }) {
  const notify = useNotify();
  const [open, setOpen] = useState(false);
  const act = (job, done) => {
    setBusy(true);
    return job().then(done).then(onChanged).catch((error) => notify(error.message, "error")).finally(() => setBusy(false));
  };
  const agreement = item.comparison;
  return (
    <>
      <TableRow hover>
        <TableCell>
          <Typography variant="body2" fontWeight={600}>{item.title}</Typography>
          <Typography variant="caption" color="text.secondary">{item.name} · as of {item.asOf}</Typography>
        </TableCell>
        <TableCell><ScreeningChip score={item.intakeScore} recommendation={item.intakeRecommendation} /></TableCell>
        <TableCell>{GATE[item.gate].label}</TableCell>
        <TableCell><ScreeningChip score={item.score} recommendation={item.recommendation} /></TableCell>
        <TableCell>
          <TextField
            select size="small" value={item.outcome || ""} disabled={busy} sx={{ minWidth: 120 }}
            onChange={(event) => act(() => api.setBacktestOutcome(item.id, event.target.value || null))}
            inputProps={{ "aria-label": "Historic outcome" }}
          >
            {OUTCOMES.map((option) => <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>)}
          </TextField>
        </TableCell>
        <TableCell>
          {agreement
            ? <Chip size="small" color={agreement.match ? "success" : "warning"} label={agreement.match ? "Agrees" : "Differs"} />
            : "–"}
        </TableCell>
        <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
          <Tooltip title="Replay with the current rules">
            <span>
              <IconButton size="small" disabled={busy} aria-label="Replay" onClick={() => act(() => api.rerunBacktest(item.id), () => notify("Replayed"))}>
                <ReplayRounded />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="Delete">
            <span>
              <IconButton size="small" disabled={busy} aria-label="Delete" onClick={() => act(() => api.deleteBacktest(item.id))}>
                <DeleteRounded />
              </IconButton>
            </span>
          </Tooltip>
          <IconButton size="small" aria-label="Show replay detail" onClick={() => setOpen(!open)}>
            <ExpandMoreRounded sx={{ transform: open ? "rotate(180deg)" : "none" }} />
          </IconButton>
        </TableCell>
      </TableRow>
      <TableRow>
        <TableCell colSpan={7} sx={{ py: 0, borderBottom: open ? undefined : "none" }}>
          <Collapse in={open} unmountOnExit><CaseDetail id={item.id} ranAt={item.ranAt} /></Collapse>
        </TableCell>
      </TableRow>
    </>
  );
}

function Upload({ onDone, busy, setBusy }) {
  const notify = useNotify();
  const [outcome, setOutcome] = useState("");
  const [asOf, setAsOf] = useState("");
  const [progress, setProgress] = useState("");

  const upload = async (files) => {
    setBusy(true);
    let failed = 0;
    for (const [index, file] of files.entries()) {
      setProgress(`Replaying ${index + 1} of ${files.length}: ${file.name}`);
      try {
        await api.uploadBacktest(file, { outcome, asOf });
      } catch (error) {
        failed += 1;
        notify(`${file.name}: ${error.message}`, "error");
      }
    }
    setProgress("");
    setBusy(false);
    if (failed < files.length) notify(`${files.length - failed} RFP(s) replayed`);
    onDone();
  };

  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2} alignItems={{ md: "center" }}>
        <TextField
          select size="small" label="Historic outcome (for this upload)" value={outcome} sx={{ minWidth: 220 }}
          onChange={(event) => setOutcome(event.target.value)}
        >
          {OUTCOMES.map((option) => <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>)}
        </TextField>
        <TextField
          size="small" type="date" label="As-of date (optional)" value={asOf} InputLabelProps={{ shrink: true }}
          helperText="Defaults to 30 days before the deadline" onChange={(event) => setAsOf(event.target.value)}
        />
        <Button component="label" variant="contained" startIcon={<UploadFileRounded />} disabled={busy}>
          Upload RFPs
          <input
            hidden multiple type="file" accept=".pdf,.txt,.md"
            onChange={(event) => { const files = [...event.target.files]; event.target.value = ""; upload(files); }}
          />
        </Button>
        <Typography variant="body2" color="text.secondary">{progress || "PDF or text. Each file is one RFP."}</Typography>
      </Stack>
    </Paper>
  );
}

export default function Backtest() {
  const notify = useNotify();
  const list = useLoad(() => api.backtests(), []);
  const [busy, setBusy] = useState(false);
  const items = list.data || [];
  const known = items.filter((item) => item.comparison);
  const agreed = known.filter((item) => item.comparison.match).length;

  const replayAll = async () => {
    setBusy(true);
    for (const item of items) {
      try {
        await api.rerunBacktest(item.id);
      } catch (error) {
        notify(`${item.name}: ${error.message}`, "error");
      }
    }
    setBusy(false);
    list.reload();
  };

  return (
    <Stack spacing={3}>
      <Typography variant="h4">Backtest</Typography>
      <Typography color="text.secondary">
        Upload past RFPs to replay them through extraction, Intake triage, the auto-qualify decision and Qualification,
        using today's rules. Record what the team actually did to see where the agent agrees. Replays never touch live
        tenders. Compliance, Licensing, Proposal and Approval have no agent yet.
      </Typography>
      <Upload onDone={list.reload} busy={busy} setBusy={setBusy} />
      <LoadState loading={list.loading} error={list.error} onRetry={list.reload}>
        <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" useFlexGap spacing={1}>
          <Typography>
            {items.length} replayed
            {known.length > 0 && ` · agent agrees with history on ${agreed} of ${known.length} with a recorded outcome`}
          </Typography>
          <Button size="small" startIcon={<ReplayRounded />} disabled={busy || !items.length} onClick={replayAll}>
            Replay all with current rules
          </Button>
        </Stack>
        <TableContainer component={Paper} variant="outlined" sx={{ mt: 1 }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>RFP</TableCell><TableCell>Intake</TableCell><TableCell>Auto-qualify</TableCell>
                <TableCell>Qualification</TableCell><TableCell>Historic outcome</TableCell><TableCell>Agreement</TableCell>
                <TableCell />
              </TableRow>
            </TableHead>
            <TableBody>
              {items.map((item) => (
                <CaseRow key={item.id} item={item} onChanged={list.reload} busy={busy} setBusy={setBusy} />
              ))}
              {!items.length && (
                <TableRow><TableCell colSpan={7} align="center" sx={{ py: 5, color: "text.secondary" }}>
                  No RFPs replayed yet. Upload one to start.
                </TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </LoadState>
    </Stack>
  );
}
