import Grid from "@mui/material/Grid2";
import AddRounded from "@mui/icons-material/AddRounded";
import AutoAwesomeRounded from "@mui/icons-material/AutoAwesomeRounded";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import OpenInNewRounded from "@mui/icons-material/OpenInNewRounded";
import SearchRounded from "@mui/icons-material/SearchRounded";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Breadcrumbs, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent,
  DialogTitle, InputAdornment, Link, Paper, Stack, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TextField, Typography
} from "@mui/material";
import { useEffect, useState } from "react";
import { Link as RouterLink, useNavigate, useParams } from "react-router-dom";

import { api } from "../api.js";
import { IntakeActions } from "../components/IntakeActions.jsx";
import { LoadState } from "../components/LoadState.jsx";
import { useNotify } from "../components/Notifications.jsx";
import { RationaleDialog } from "../components/RationaleDialog.jsx";
import { ScreeningChip } from "../components/Screening.jsx";
import { formatDate, formatMoney, formatUsd, safeHttpUrl } from "../format.js";
import { daysText } from "../components/RfpStatus.jsx";
import { nextStage, STAGE_GUIDE, stageGuide, stagePath, tenderWorkPath } from "../stageGuide.js";
import { useLoad } from "../useLoad.js";
import { useDemoRole } from "../demoRoles.jsx";

const EMPTY_FORM = {
  title: "", external_reference: "", procurement_framework: "NATO", regions: "NATO",
  deadline: "", estimated_value: "", attachment_url: ""
};

function ManualIntakeDialog({ open, onClose }) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [busy, setBusy] = useState(false);
  const notify = useNotify();
  const navigate = useNavigate();
  const set = (name) => (event) => setForm((previous) => ({ ...previous, [name]: event.target.value }));

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    try {
      const tender = await api.createTender({
        title: form.title,
        external_reference: form.external_reference || null,
        procurement_framework: form.procurement_framework,
        region_codes: form.regions.split(",").map((item) => item.trim()),
        response_due_at: new Date(form.deadline).toISOString(),
        estimated_value: form.estimated_value === "" ? null : Number(form.estimated_value),
        currency_code: "SEK",
        attachment_url: form.attachment_url || null
      });
      notify("Tender added to Intake.");
      setForm(EMPTY_FORM);
      navigate(`/tender/${tender.id}`);
    } catch (error) {
      notify(error.message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onClose={busy ? undefined : onClose} fullWidth maxWidth="md" component="form" onSubmit={submit}>
      <DialogTitle>Add tender to Intake</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Enter unclassified metadata and an optional HTTP(S) source attachment link.
        </Typography>
        <Grid container spacing={2}>
          <Grid size={{ xs: 12, md: 8 }}>
            <TextField label="Title" value={form.title} onChange={set("title")} required fullWidth slotProps={{ htmlInput: { maxLength: 300 } }} />
          </Grid>
          <Grid size={{ xs: 12, md: 4 }}>
            <TextField label="External reference" value={form.external_reference} onChange={set("external_reference")} fullWidth slotProps={{ htmlInput: { maxLength: 100 } }} />
          </Grid>
          <Grid size={{ xs: 12, md: 6 }}>
            <TextField label="Framework" value={form.procurement_framework} onChange={set("procurement_framework")} required fullWidth slotProps={{ htmlInput: { maxLength: 100 } }} />
          </Grid>
          <Grid size={{ xs: 12, md: 6 }}>
            <TextField label="Region codes (comma-separated)" value={form.regions} onChange={set("regions")} required fullWidth />
          </Grid>
          <Grid size={{ xs: 12, md: 6 }}>
            <TextField
              label="Response deadline (your local time)" type="datetime-local" value={form.deadline}
              onChange={set("deadline")} required fullWidth slotProps={{ inputLabel: { shrink: true } }}
            />
          </Grid>
          <Grid size={{ xs: 12, md: 6 }}>
            <TextField
              label="Potential value" type="number" value={form.estimated_value} onChange={set("estimated_value")}
              fullWidth slotProps={{ htmlInput: { min: 0, step: 1 }, input: { endAdornment: <InputAdornment position="end">SEK</InputAdornment> } }}
            />
          </Grid>
          <Grid size={12}>
            <TextField label="Attachment URL" type="url" placeholder="https://..." value={form.attachment_url} onChange={set("attachment_url")} fullWidth />
          </Grid>
        </Grid>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
        <Button type="submit" variant="contained" disabled={busy}>Add to Intake</Button>
      </DialogActions>
    </Dialog>
  );
}

function CandidateCard({ candidate, onConfirmed }) {
  const { can } = useDemoRole();
  const [open, setOpen] = useState(false);
  const [framework, setFramework] = useState("");
  const notify = useNotify();
  const navigate = useNavigate();

  const confirm = async (rationale) => {
    try {
      const tender = await api.confirmCandidate(candidate.id, { procurement_framework: framework, rationale });
      notify("Candidate confirmed into Intake.");
      setOpen(false);
      await onConfirmed();
      navigate(`/tender/${tender.id}`);
    } catch (error) {
      notify(error.message, "error");
    }
  };

  return (
    <Card sx={{ height: "100%" }}>
      <CardContent>
        <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
          <Chip size="small" color="warning" icon={<AutoAwesomeRounded />} label="Needs a look" />
          {candidate.relevance?.score != null && (
            <Chip size="small" variant="outlined" label={`${Math.round(candidate.relevance.score * 100)}% discovery match`} />
          )}
          {candidate.frameworkOpportunity && <Chip size="small" color="info" variant="outlined" label="Framework · parts may come later" />}
          {candidate.sample
            ? <Chip size="small" variant="outlined" label="Demo sample" />
            : <Chip size="small" variant="outlined" color="success" label="Live notice" />}
        </Stack>
        <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>{candidate.title}</Typography>
        <Typography variant="body2" color="text.secondary">
          {candidate.externalReference}{candidate.issuingAuthority ? ` · ${candidate.issuingAuthority}` : ""}
        </Typography>
        {candidate.triage?.reason && <Typography variant="body2" sx={{ mt: 1 }}>{candidate.triage.reason}</Typography>}
        {candidate.relevance?.reasons?.length > 0 && (
          <Typography variant="caption" component="p" color="text.secondary" sx={{ mt: 0.5 }}>{candidate.relevance.reasons[0]}</Typography>
        )}
        {!candidate.sample && safeHttpUrl(candidate.sourceUrl, window.location.origin) && (
          <Link href={safeHttpUrl(candidate.sourceUrl, window.location.origin)} target="_blank" rel="noopener noreferrer" variant="body2">
            View source notice <OpenInNewRounded sx={{ fontSize: 14, verticalAlign: "middle" }} />
          </Link>
        )}
        {candidate.sampleNotice && <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1 }}>{candidate.sampleNotice}</Typography>}
        <Box sx={{ mt: 2 }}>
          {candidate.confirmedTenderId ? (
            <Button component={RouterLink} to={`/tender/${candidate.confirmedTenderId}`} endIcon={<OpenInNewRounded />}>
              View confirmed tender
            </Button>
          ) : can("intake") && (
            <Button variant="contained" onClick={() => setOpen(true)}>Confirm into Intake</Button>
          )}
        </Box>
        <RationaleDialog
          open={open} onClose={() => setOpen(false)} onSubmit={confirm}
          title="Confirm discovered candidate" confirmLabel="Confirm into Intake"
        >
          <Alert severity="info">Confirming adds this notice to Intake for review. It does not mean you have decided to bid.</Alert>
          <TextField
            label="Confirmed procurement framework" value={framework} required
            onChange={(event) => setFramework(event.target.value)} slotProps={{ htmlInput: { maxLength: 100 } }}
          />
        </RationaleDialog>
      </CardContent>
    </Card>
  );
}

function SavedNotices({ candidates, pending = false }) {
  const [search, setSearch] = useState("");
  const query = search.trim().toLowerCase();
  const matching = candidates.filter((candidate) =>
    `${candidate.title} ${candidate.externalReference} ${candidate.issuingAuthority || ""}`.toLowerCase().includes(query));

  return (
    <Accordion variant="outlined" sx={{ mt: 2 }}>
      <AccordionSummary expandIcon={<ExpandMoreRounded />}>
        <Typography>{pending ? "Waiting for AI review" : "Outside the work queue"} ({candidates.length})</Typography>
      </AccordionSummary>
      <AccordionDetails>
        {pending && <Alert severity="info" sx={{ mb: 2 }}>These notices are saved, not rejected. AI reviews them automatically in batches, including notices with no keyword match.</Alert>}
        <TextField
          value={search} onChange={(event) => setSearch(event.target.value)}
          placeholder="Search title, reference or buyer" size="small" fullWidth
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRounded /></InputAdornment> } }}
          sx={{ mb: 1 }}
        />
        {matching.slice(0, 20).map((candidate) => (
          <Box key={candidate.id} sx={{ py: 1, borderBottom: 1, borderColor: "divider" }}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>{candidate.title}</Typography>
            <Typography variant="caption" color="text.secondary" display="block">
              {candidate.externalReference}{candidate.issuingAuthority ? ` · ${candidate.issuingAuthority}` : ""}
              {candidate.triage?.reason ? ` · ${candidate.triage.reason}` : ""}
            </Typography>
            {candidate.relevance?.reasons?.length > 0 && (
              <Typography variant="caption" color="text.secondary" display="block">AI: {candidate.relevance.reasons.join(" ")}</Typography>
            )}
            {!candidate.sample && safeHttpUrl(candidate.sourceUrl, window.location.origin) && (
              <Link href={safeHttpUrl(candidate.sourceUrl, window.location.origin)} target="_blank" rel="noopener noreferrer" variant="caption" display="block">
                View source notice
              </Link>
            )}
          </Box>
        ))}
        {!matching.length && <Typography variant="body2" color="text.secondary">No notices match that search.</Typography>}
        {matching.length > 20 && <Typography variant="caption" color="text.secondary">Showing the first 20 matches. Refine your search to see others.</Typography>}
      </AccordionDetails>
    </Accordion>
  );
}

export function Candidates() {
  const { can } = useDemoRole();
  const { data, error, loading, reload } = useLoad(api.candidates, []);
  const { data: sourceStatus } = useLoad(api.agentStatus, []);
  const [running, setRunning] = useState(false);
  const notify = useNotify();
  useEffect(() => {
    const timer = setInterval(reload, 30000);
    return () => clearInterval(timer);
  }, [reload]);

  const ingest = async (simulated = false) => {
    setRunning(true);
    try {
      await (simulated ? api.ingestNatoSimulated() : api.ingest());
      await reload();
      notify(simulated
        ? "Simulated NATO notices added. They are invented and labelled SIMULATED."
        : "Notices saved. Strong matches go to Intake; notices still waiting for AI are shown separately.");
    } catch (failure) {
      notify(failure.message, "error");
    } finally {
      setRunning(false);
    }
  };

  const candidates = data?.items || [];
  const needsReview = candidates.filter((candidate) => !candidate.confirmedTenderId
    && !["excluded", "pending-ai"].includes(candidate.triage?.route));
  const pending = candidates.filter((candidate) => !candidate.confirmedTenderId && candidate.triage?.route === "pending-ai");
  const excluded = candidates.filter((candidate) => candidate.triage?.route === "excluded");

  return (
    <Paper variant="outlined" sx={{ p: 3 }}>
      <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" spacing={2} sx={{ mb: 2 }}>
        <Box>
          <Typography variant="h6">Needs a look</Typography>
          <Typography variant="body2" color="text.secondary">
            AI checks every complete, open notice from the selected feeds, even without matching keywords. Strong official matches go to Intake; uncertain results stay here for a person to check.
          </Typography>
        </Box>
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" alignItems="flex-start">
          {can("intake") && <Button variant="outlined" startIcon={<AutoAwesomeRounded />} onClick={() => ingest(false)}
            disabled={running || sourceStatus?.sources.length === 0}>
            {running ? "Running ingestion..." : "Run agent now"}
          </Button>}
          {can("intake") && <Button variant="outlined" onClick={() => ingest(true)} disabled={running || sourceStatus?.nato_simulated === false}
            title="NATO portals have no public feed, so this adds invented notices labelled SIMULATED">
            Scan NATO (simulated)
          </Button>}
          {can("configuration") && <Button component={RouterLink} to="/configuration?tab=sources">Source settings</Button>}
        </Stack>
      </Stack>
      <LoadState loading={loading} error={error} onRetry={reload} rows={1}>
        {needsReview.length ? (
          <Grid container spacing={2}>
            {needsReview.map((candidate) => (
              <Grid key={candidate.id} size={{ xs: 12, md: 6, lg: 4 }}>
                <CandidateCard candidate={candidate} onConfirmed={reload} />
              </Grid>
            ))}
          </Grid>
        ) : (
          <Alert severity="success">Nothing needs a person to review it. Notices waiting for AI are listed separately below.</Alert>
        )}
      </LoadState>
      {!loading && !error && pending.length > 0 && <SavedNotices candidates={pending} pending />}
      {!loading && !error && excluded.length > 0 && <SavedNotices candidates={excluded} />}
    </Paper>
  );
}

export default function Stage() {
  const { stage } = useParams();
  const funnel = useLoad(api.funnel, []);
  const guide = stageGuide(stage);
  return guide ? <StageQueue key={stage} guide={guide} funnel={funnel} /> : (
    <Stack spacing={2} alignItems="flex-start">
      <Typography component="h1" variant="h4">Stage not found</Typography>
      <Link component={RouterLink} to="/">Return to the funnel</Link>
    </Stack>
  );
}

function StageQueue({ guide, funnel }) {
  const { can } = useDemoRole();
  const stage = guide.id;
  const next = nextStage(stage);
  const [adding, setAdding] = useState(false);
  const list = useLoad(() => api.tenders(stage), [stage]);
  const status = useLoad(() => api.stageRfps(stage), [stage]);
  const byId = Object.fromEntries((status.data?.items || []).map((item) => [item.id, item]));
  const counts = Object.fromEntries((funnel.data?.stages || []).map((item) => [item.id, item.tender_count]));
  const screened = stage === "intake" || stage === "qualification";

  const refresh = async () => {
    await Promise.all([funnel.reload(), list.reload(), status.reload()]);
  };

  return (
    <Stack spacing={3}>
      <Box>
        <Breadcrumbs aria-label="Breadcrumb">
          <Link component={RouterLink} to="/" color="inherit">Funnel</Link>
          <Typography color="text.primary" aria-current="page">{guide.label}</Typography>
        </Breadcrumbs>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1} justifyContent="space-between"
          alignItems={{ xs: "flex-start", sm: "center" }} sx={{ mt: 1 }}>
          <Box>
            <Typography variant="overline" color="text.secondary">Stage {guide.number} of {STAGE_GUIDE.length}</Typography>
            <Typography component="h1" variant="h4">{guide.label}</Typography>
          </Box>
          {stage === "intake" && can("intake") && (
            <Button variant="contained" startIcon={<AddRounded />} onClick={() => setAdding(true)}>Add tender</Button>
          )}
        </Stack>
      </Box>
      <Paper component="nav" aria-label="Funnel stages" variant="outlined" sx={{ p: 1 }}>
        <Stack component="ol" role="list" direction="row" spacing={1} useFlexGap flexWrap="wrap" sx={{ listStyle: "none", m: 0, p: 0 }}>
          {STAGE_GUIDE.map((item) => (
            <Box component="li" key={item.id}>
              <Button size="small" component={RouterLink} to={stagePath(item.id)}
                variant={item.id === stage ? "contained" : "outlined"} aria-current={item.id === stage ? "page" : undefined}>
                {item.number}. {item.label}{counts[item.id] != null ? ` (${counts[item.id]})` : ""}
              </Button>
            </Box>
          ))}
        </Stack>
      </Paper>
      <Paper component="section" aria-labelledby="stage-action" variant="outlined" sx={{ p: 2 }}>
        <Typography id="stage-action" component="h2" variant="h6">What to do here</Typography>
        <Typography>{guide.action}</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          <strong>{next ? `To ${next.label}:` : "Outcome:"}</strong> {guide.gate}
        </Typography>
        {stage === "intake" && <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          Strong official-source matches can be added here automatically. The discovery score is an early match estimate, not the later fit screening or a bid decision.
        </Typography>}
      </Paper>
      <Box component="section" aria-labelledby="stage-tenders">
        <Typography id="stage-tenders" component="h2" variant="h6" sx={{ mb: 1 }}>Tenders in {guide.label}</Typography>
        {status.error && (
          <Alert severity="warning" sx={{ mb: 1 }} action={<Button color="inherit" size="small" onClick={status.reload}>Retry</Button>}>
            Could not load risk, next actions or AI cost.
          </Alert>
        )}
        {list.data?.items.length > 0 && (
          <Typography variant="caption" component="p" color="text.secondary" sx={{ mb: 1, display: { xs: "block", lg: "none" } }}>
            Scroll the table sideways to see all columns.
          </Typography>
        )}
        <LoadState loading={list.loading} error={list.error} onRetry={list.reload}>
          <TableContainer component={Paper} variant="outlined" role="region" aria-label={`${guide.label} tender table`} tabIndex={0}
            sx={{ "&:focus-visible": { outline: "2px solid", outlineColor: "primary.main", outlineOffset: 2 } }}>
          <Table size="small" aria-labelledby="stage-tenders">
            <TableHead>
              <TableRow>
                <TableCell>Tender</TableCell><TableCell>Next action</TableCell><TableCell>Status</TableCell>
                {screened && <TableCell>Rank</TableCell>}
                {stage === "intake" && <TableCell>Discovery match</TableCell>}
                {screened && <TableCell>Screening</TableCell>}
                <TableCell>Deadline</TableCell>
                <TableCell align="right">Potential revenue</TableCell><TableCell align="right">AI cost</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {list.data?.items.map((tender) => {
                const s = byId[tender.id];
                const workPath = tenderWorkPath(tender.id, stage);
                const overviewPath = tenderWorkPath(tender.id);
                return (
                <TableRow key={tender.id} hover>
                  <TableCell component="th" scope="row" sx={{ minWidth: 180, verticalAlign: "top" }}>
                    <Link component={RouterLink} to={overviewPath} sx={{ fontWeight: 600 }}>{tender.title}</Link>
                    <Typography variant="caption" component="div" color="text.secondary">{tender.external_reference} | {tender.source_type}</Typography>
                    {workPath !== overviewPath && (
                      <Link component={RouterLink} to={workPath} aria-label={`Open stage decisions: ${guide.label} for ${tender.title}`}
                        sx={{ display: "inline-block", mt: 0.5 }}>
                        Open stage decisions
                      </Link>
                    )}
                    <Box sx={{ mt: 1 }}>
                      <IntakeActions tender={tender} onChanged={refresh} />
                    </Box>
                  </TableCell>
                  <TableCell sx={{ minWidth: 180, verticalAlign: "top" }}>
                    {s?.next ? (
                      <Box>
                        <Typography variant="body2" sx={{ fontWeight: 600 }}>{s.next.text}</Typography>
                        {s.next.owner && <Typography variant="caption" component="div">{s.next.owner}{s.next.daysLeft != null ? ` | ${daysText(s.next.daysLeft)}` : ""}</Typography>}
                      </Box>
                    ) : (status.loading ? "Loading…" : "—")}
                  </TableCell>
                  <TableCell>
                    {s && (s.atRisk
                      ? <Chip size="small" color={s.risk.red ? "error" : "warning"} label={s.risk.red ? `${s.risk.red} red` : `${s.risk.amber} amber`} />
                      : <Chip size="small" color="success" variant="outlined" label="On track" />)}
                    {s?.topFlag && <Typography variant="caption" component="div" color="text.secondary" sx={{ maxWidth: 260 }}>{s.topFlag}</Typography>}
                  </TableCell>
                  {screened && <TableCell>{tender.screening_rank ?? "—"}</TableCell>}
                  {stage === "intake" && (
                    <TableCell sx={{ minWidth: 150 }}>
                      {tender.discovery_score == null ? "Manual entry" : (
                        <>
                          <Typography variant="body2">{Math.round(tender.discovery_score * 100)}% match</Typography>
                          {tender.framework_opportunity && <Chip size="small" color="info" variant="outlined" label="Framework · parts may come later" sx={{ mt: 0.5 }} />}
                          {tender.discovery_reasons?.[0] && <Typography variant="caption" component="div" color="text.secondary">{tender.discovery_reasons[0]}</Typography>}
                        </>
                      )}
                    </TableCell>
                  )}
                  {screened && (
                    <TableCell>
                      <ScreeningChip recommendation={tender.screening_recommendation} score={tender.screening_score} />
                    </TableCell>
                  )}
                  <TableCell>{formatDate(tender.response_due_at)}</TableCell>
                  <TableCell align="right">{formatMoney(tender.estimated_value, tender.currency_code)}</TableCell>
                  <TableCell align="right">{s ? formatUsd(s.aiCostUsd) : "—"}</TableCell>
                </TableRow>
                );
              })}
              {!list.data?.items.length && (
                <TableRow><TableCell colSpan={(screened ? 8 : 6) + (stage === "intake" ? 1 : 0)} align="center" sx={{ py: 5, color: "text.secondary" }}>No active tenders in this stage.</TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
        </LoadState>
      </Box>
      {stage === "intake" && <Candidates />}
      {can("intake") && <ManualIntakeDialog open={adding} onClose={() => setAdding(false)} />}
    </Stack>
  );
}
