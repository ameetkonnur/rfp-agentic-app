import { useEffect, useState } from "react";
import {
  Alert, Button, Card, CardContent, Checkbox, Chip, FormControlLabel, MenuItem, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography
} from "@mui/material";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { formatDateTime, formatUsd } from "../format.js";
import { useLoad } from "../useLoad.js";

const pct = (v) => (v == null ? "-" : `${Math.round(v * 100)}%`);
const MODES = {
  labelled: "Test tenders with known answers (simulated)",
  tenders: "Every tender in the portal (permitted layers, no known answers)",
  both: "Both"
};

function Scorecard({ items }) {
  return (
    <Table size="small">
      <TableHead><TableRow><TableCell>Measure</TableCell><TableCell align="right">Result</TableCell><TableCell align="right">Pass mark</TableCell><TableCell>Verdict</TableCell></TableRow></TableHead>
      <TableBody>{items.map((s) => (
        <TableRow key={s.key}>
          <TableCell>{s.label}</TableCell>
          <TableCell align="right">{pct(s.value)}</TableCell>
          <TableCell align="right">{s.lowerIsBetter ? `at most ${pct(s.target)}` : `at least ${pct(s.target)}`}</TableCell>
          <TableCell><Chip size="small" color={s.pass == null ? "default" : s.pass ? "success" : "error"} label={s.pass == null ? "not measured" : s.pass ? "pass" : "fail"} /></TableCell>
        </TableRow>
      ))}</TableBody>
    </Table>
  );
}

function Result({ run }) {
  const r = run.result || {};
  if (run.status === "running") return <Alert severity="info">Running. This can take several minutes; the page updates itself.</Alert>;
  if (run.status === "failed") return <Alert severity="error">{run.error}</Alert>;
  return (
    <Stack spacing={2}>
      <Alert severity="warning">{r.note}</Alert>
      {r.scorecard && <Card><CardContent><Typography variant="h6" gutterBottom>Scorecard</Typography><Scorecard items={r.scorecard} />
        {r.labelled?.measures && <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          Also: said "open" for something the proposal does cover: {pct(r.labelled.measures.missedCovered)}. Gave a confident export answer to a vague notice: {r.labelled.measures.overconfident} time(s).
        </Typography>}</CardContent></Card>}
      {r.labelled && <Card><CardContent sx={{ overflowX: "auto" }}><Typography variant="h6" gutterBottom>Test tenders</Typography>
        <Table size="small">
          <TableHead><TableRow><TableCell>Case</TableCell><TableCell>Expected export class</TableCell><TableCell>AI said</TableCell><TableCell align="right">Found</TableCell>
            <TableCell align="right">Quoted</TableCell><TableCell align="right">False "covered"</TableCell><TableCell align="right">Invented</TableCell><TableCell align="right">Same each run</TableCell><TableCell align="right">Seconds</TableCell></TableRow></TableHead>
          <TableBody>{r.labelled.cases.map((c) => (
            <TableRow key={c.id}>
              <TableCell>{c.title}{c.error && <Typography variant="caption" color="error" display="block">{c.error}</Typography>}</TableCell>
              <TableCell>{c.expectedRegime}</TableCell>
              <TableCell>{c.regimes ? Object.entries(c.regimes).map(([k, n]) => `${k} x${n}`).join(", ") : "-"}{c.failedRuns ? ` (${c.failedRuns} failed)` : ""}</TableCell>
              <TableCell align="right">{pct(c.recall)}</TableCell><TableCell align="right">{pct(c.grounded)}</TableCell>
              <TableCell align="right">{c.falseCovered ?? "-"}</TableCell><TableCell align="right">{c.invented ?? "-"}</TableCell>
              <TableCell align="right">{pct(c.consistency)}</TableCell><TableCell align="right">{c.seconds ?? "-"}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table></CardContent></Card>}
      {r.tenders && <Card><CardContent sx={{ overflowX: "auto" }}><Typography variant="h6" gutterBottom>Your tenders (permitted layers)</Typography>
        <Typography variant="body2" color="text.secondary" gutterBottom>There are no known answers here, so this shows only whether the AI is grounded and steady, not whether it is right.</Typography>
        <Table size="small">
          <TableHead><TableRow><TableCell>Tender</TableCell><TableCell align="right">Requirements found per run</TableCell><TableCell>Export class per run</TableCell>
            <TableCell align="right">Quoted</TableCell><TableCell align="right">Same each run</TableCell><TableCell align="right">Seconds</TableCell></TableRow></TableHead>
          <TableBody>{r.tenders.map((t) => (
            <TableRow key={t.id}>
              <TableCell>{t.title}</TableCell>
              {t.skipped || t.error ? <TableCell colSpan={5}>{t.skipped || t.error}</TableCell> : <>
                <TableCell align="right">{t.requirements.join(", ")}</TableCell>
                <TableCell>{Object.entries(t.regimes).map(([k, n]) => `${k} x${n}`).join(", ")}</TableCell>
                <TableCell align="right">{pct(t.grounded)}</TableCell><TableCell align="right">{pct(t.consistency)}</TableCell><TableCell align="right">{t.seconds}</TableCell></>}
            </TableRow>
          ))}</TableBody>
        </Table></CardContent></Card>}
      {r.liveSignals && <Card><CardContent><Typography variant="h6" gutterBottom>How people treated the AI in real use</Typography>
        {r.liveSignals.length === 0 ? <Typography color="text.secondary">No AI decisions have been approved, rejected or held yet.</Typography> :
          <Table size="small"><TableHead><TableRow><TableCell>Decision</TableCell><TableCell align="right">Approved</TableCell><TableCell align="right">Rejected</TableCell><TableCell align="right">Held</TableCell><TableCell align="right">Pushed back</TableCell></TableRow></TableHead>
            <TableBody>{r.liveSignals.map((s) => (
              <TableRow key={s.code}><TableCell>{s.code}</TableCell><TableCell align="right">{s.approved}</TableCell><TableCell align="right">{s.rejected}</TableCell><TableCell align="right">{s.held}</TableCell><TableCell align="right">{pct(s.pushedBack)}</TableCell></TableRow>
            ))}</TableBody></Table>}</CardContent></Card>}
      {r.usage && <Typography variant="body2" color="text.secondary">Cost of this run: {r.usage.calls} AI calls, {r.usage.tokens.toLocaleString()} tokens, {formatUsd(r.usage.costUsd)}.</Typography>}
    </Stack>
  );
}

export default function Evaluations() {
  const list = useLoad(api.evals, []);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [form, setForm] = useState({ mode: "labelled", runs: 3, ack: false });
  const [error, setError] = useState("");
  const runs = list.data || [];
  const current = selected || runs[0]?.id;
  const running = runs.some((r) => r.status === "running") || detail?.status === "running";

  useEffect(() => {
    if (!current) return undefined;
    let alive = true;
    const pull = () => api.evalRun(current).then((d) => { if (alive) setDetail(d); }).catch((e) => setError(e.message));
    pull();
    if (!running) return () => { alive = false; };
    const timer = setInterval(() => { pull(); list.reload(); }, 5000);
    return () => { alive = false; clearInterval(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, running]);

  const start = async () => {
    setError("");
    try {
      const { id } = await api.startEval(form);
      setSelected(id);
      await list.reload();
    } catch (failure) {
      setError(failure.message);
    }
  };

  return (
    <Stack spacing={2}>
      <Typography variant="h4">AI evaluation</Typography>
      <Typography color="text.secondary">
        How good and how dependable is the AI? Run the checks after every model change and compare the results.
        Live tenders use Layers 1 and 2, plus Layers 3 and 4 only where both global permission and tender opt-in allow them.
        Pass marks are proposals, not a standard.
      </Typography>
      <Card><CardContent><Stack spacing={1.5}>
        <Stack direction={{ xs: "column", md: "row" }} spacing={1} useFlexGap flexWrap="wrap">
          <TextField select size="small" label="What to run" value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })} sx={{ minWidth: 340 }}>
            {Object.entries(MODES).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Repeats" value={form.runs} onChange={(e) => setForm({ ...form, runs: Number(e.target.value) })} sx={{ width: 110 }}>
            {[1, 2, 3, 5].map((n) => <MenuItem key={n} value={n}>{n}</MenuItem>)}
          </TextField>
          <Button variant="contained" onClick={start} disabled={running || (form.mode !== "labelled" && !form.ack)}>Run evaluation</Button>
        </Stack>
        {form.mode !== "labelled" && (
          <FormControlLabel control={<Checkbox checked={form.ack} onChange={(e) => setForm({ ...form, ack: e.target.checked })} />}
            label="I confirm that every tender's permitted layers may go to the configured AI model and any remote agent hosts." />
        )}
        <Typography variant="caption" color="text.secondary">Each repeat is a full run of the AI steps, so more repeats cost more and take longer. Running the test tenders alone sends no real tender text.</Typography>
        {error && <Alert severity="error">{error}</Alert>}
      </Stack></CardContent></Card>

      <LoadState loading={list.loading} error={list.error} onRetry={list.reload} rows={3}>
        {runs.length > 0 && <Card><CardContent sx={{ overflowX: "auto" }}><Typography variant="h6" gutterBottom>Past runs (compare models here)</Typography>
          <Table size="small">
            <TableHead><TableRow><TableCell>When</TableCell><TableCell>Model</TableCell><TableCell>What</TableCell><TableCell>Repeats</TableCell><TableCell>Status</TableCell>
              <TableCell>Passed</TableCell></TableRow></TableHead>
            <TableBody>{runs.map((r) => {
              const total = r.scorecard?.length || 0;
              return (
                <TableRow key={r.id} hover selected={r.id === current} onClick={() => setSelected(r.id)} sx={{ cursor: "pointer" }}>
                  <TableCell>{formatDateTime(r.createdAt)}</TableCell><TableCell>{r.model}</TableCell><TableCell>{r.mode}</TableCell><TableCell>{r.runs}</TableCell>
                  <TableCell><Chip size="small" color={r.status === "done" ? "success" : r.status === "failed" ? "error" : "info"} label={r.status} /></TableCell>
                  <TableCell>{total ? `${r.scorecard.filter((s) => s.pass).length} of ${total}` : "-"}</TableCell>
                </TableRow>
              );
            })}</TableBody>
          </Table></CardContent></Card>}
        {detail && detail.id === current && <Result run={detail} />}
      </LoadState>
    </Stack>
  );
}
