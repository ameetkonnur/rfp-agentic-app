import { useEffect, useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, CardContent, Chip, Divider,
  Stack, TextField, Typography
} from "@mui/material";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";

import { api } from "../api.js";
import { formatDateTime } from "../format.js";
import { LoadState } from "./LoadState.jsx";
import { useLoad } from "../useLoad.js";
import { canAdvance, DEMO_ROLES, stageOwner, useDemoRole } from "../demoRoles.jsx";

export const STATUS_COLOR = {
  approved: "success", proposed: "info", held: "error", rejected: "error", stale: "warning", pending: "default", na: "default"
};
export const STATUS_LABEL = { na: "not applicable", pending: "waiting" };
const STAGE_LABELS = {
  qualification: "Qualification", compliance: "Compliance review", licensing: "Licence plan",
  proposal: "Proposal", approval: "Approval"
};

const lines = (text) => text.split("\n").map((line) => line.trim()).filter(Boolean);
const parts = (line, keys) => Object.fromEntries(line.split("|").map((value, index) => [keys[index], value.trim()]).filter(([key]) => key));

function toForm(inputs) {
  return {
    destinations: (inputs.destinations || []).join(", "),
    endUser: inputs.endUser || "",
    firstDeliveryDate: inputs.firstDeliveryDate || "",
    products: (inputs.products || []).map((p) => `${p.name || ""} | ${p.description || ""}`).join("\n"),
    suppliers: (inputs.suppliers || []).map((s) => `${s.name || ""} | ${s.country || ""} | ${s.owner || ""}`).join("\n")
  };
}

function Inputs({ inputs, actor, onSaved, setError }) {
  const { can } = useDemoRole();
  const [form, setForm] = useState(toForm(inputs));
  const [busy, setBusy] = useState(false);
  useEffect(() => setForm(toForm(inputs)), [inputs]);
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  const save = async () => {
    setBusy(true);
    try {
      onSaved(await api.saveInputs(actor.id, {
        destinations: form.destinations.split(",").map((value) => value.trim()).filter(Boolean),
        endUser: form.endUser,
        firstDeliveryDate: form.firstDeliveryDate,
        products: lines(form.products).map((line) => parts(line, ["name", "description"])),
        suppliers: lines(form.suppliers).map((line) => parts(line, ["name", "country", "owner"])),
        role: actor.role, name: actor.name
      }));
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Accordion variant="outlined" disableGutters>
      <AccordionSummary expandIcon={<ExpandMoreRounded />}>
        <Typography fontWeight={600}>Bid inputs (unclassified data only)</Typography>
      </AccordionSummary>
      <AccordionDetails>
        <Stack spacing={2}>
          <Typography variant="body2" color="text.secondary">
            The agents work from these facts. Changing one re-opens the decisions that depend on it.
            Do not enter classified content.
          </Typography>
          <TextField disabled={!can("inputs")} label="Destination countries (ISO codes, comma separated)" value={form.destinations} onChange={set("destinations")} size="small" />
          <TextField disabled={!can("inputs")} label="End user" value={form.endUser} onChange={set("endUser")} size="small" />
          <TextField label="First delivery date" type="date" value={form.firstDeliveryDate} onChange={set("firstDeliveryDate")}
            disabled={!can("inputs")} size="small" slotProps={{ inputLabel: { shrink: true } }} />
          <TextField label="Products, one per line: name | description and technical parameters" value={form.products}
            disabled={!can("inputs")} onChange={set("products")} multiline minRows={3} size="small" />
          <TextField label="Suppliers, one per line: name | country | ultimate owner" value={form.suppliers}
            disabled={!can("inputs")} onChange={set("suppliers")} multiline minRows={3} size="small" />
          {can("inputs") && <Box><Button variant="contained" onClick={save} disabled={busy}>Save and re-run agents</Button></Box>}
        </Stack>
      </AccordionDetails>
    </Accordion>
  );
}

function Documents({ documents, actor, run }) {
  const { can } = useDemoRole();
  const upload = (kind) => (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file) run(() => api.uploadDocument(actor.id, file, { kind, role: actor.role, user: actor.name }));
  };
  return (
    <Accordion variant="outlined" disableGutters>
      <AccordionSummary expandIcon={<ExpandMoreRounded />}>
        <Typography fontWeight={600}>Documents ({documents.length})</Typography>
      </AccordionSummary>
      <AccordionDetails>
        <Stack spacing={1.5}>
          <Typography variant="body2" color="text.secondary">
            Attach the buyer's ITT or specification (PDF or text) so the agents read more than the notice, and your proposal
            draft so requirement coverage can be checked. Unclassified documents only; scanned PDFs are not supported.
            Restricted annexes (layer 3) and classified parts (layer 4) are not uploaded here. Use Proof pack, Information layers.
          </Typography>
          {documents.map((d) => (
            <Stack key={d.id} direction="row" spacing={1} alignItems="center">
              <Chip size="small" label={d.kind === "buyer" ? "buyer document" : "proposal draft"} />
              {Boolean(d.aiHeld) && <Chip size="small" color="warning" label="Excluded from AI: review and re-upload" />}
              <Typography variant="body2" sx={{ flexGrow: 1 }}>{d.name} ({d.chars.toLocaleString()} characters, added by {d.added_by})</Typography>
              {can(d.kind === "buyer" ? "buyerDocuments" : "proposal") && <Button size="small" color="error" onClick={() => run(() => api.removeDocument(actor.id, d.id, { role: actor.role, user: actor.name }))}>Remove</Button>}
            </Stack>
          ))}
          <Stack direction="row" spacing={1}>
            {can("buyerDocuments") && <Button variant="outlined" component="label">Add buyer document<input hidden type="file" accept=".pdf,.txt,.md" onChange={upload("buyer")} /></Button>}
            {can("proposal") && <Button variant="outlined" component="label">Add proposal draft<input hidden type="file" accept=".pdf,.txt,.md" onChange={upload("proposal")} /></Button>}
          </Stack>
        </Stack>
      </AccordionDetails>
    </Accordion>
  );
}

function Recommendation({ rec }) {
  if (!rec) return null;
  return (
    <Stack spacing={0.5} sx={{ mt: 1 }}>
      <Typography variant="body2">
        <strong>Agent recommends: {rec.outcome}</strong>{rec.confidence ? ` (${rec.confidence} confidence)` : ""}
        {rec.simulated ? " - simulated demo assessment" : rec.ai ? " - AI assisted" : " - rule based"}. {rec.rationale}
      </Typography>
      {rec.entries?.length > 0 && <Typography variant="body2">Entries: {rec.entries.map((e) => `${e.code} ${e.reason || ""}`).join("; ")}</Typography>}
      {rec.regime && <Typography variant="body2">Regime: {rec.regime}</Typography>}
      {rec.destinations?.map((d) => <Typography key={d.destination} variant="body2">{d.destination}: {d.class}</Typography>)}
      {rec.routes?.map((r) => (
        <Typography key={r.destination} variant="body2">{r.destination}: {r.licence}{r.authority ? ` (${r.authority})` : ""}. {r.basis}</Typography>
      ))}
      {rec.milestones?.map((m) => <Typography key={m.step} variant="body2">{m.date}: {m.step}</Typography>)}
      {rec.leadTimesAreAssumptions && <Typography variant="caption" color="text.secondary">Lead times are planning assumptions, not authority commitments.</Typography>}
      {rec.clause && <Typography variant="body2" sx={{ fontStyle: "italic" }}>{rec.clause}</Typography>}
      {rec.requirements?.map((r) => (
        <Typography key={r.requirement} variant="body2">[{r.coverage}] {r.requirement}{r.quote ? ` - "${r.quote}"` : ""}{r.proposalQuote ? ` | Proposal: "${r.proposalQuote}"` : ""}</Typography>
      ))}
      {rec.actions?.map((a) => <Typography key={a} variant="body2">Action: {a}</Typography>)}
      {rec.evidence?.map((e) => <Typography key={e} variant="caption" color="text.secondary" component="div">"{e}"</Typography>)}
      {rec.missing?.map((m) => <Typography key={m} variant="caption" color="warning.main" component="div">Missing: {m}</Typography>)}
    </Stack>
  );
}

export function Decision({ item, actor, act, busy }) {
  const [note, setNote] = useState("");
  const mine = actor.role === item.role;
  const send = (action) => act(item.code, action, note).then((ok) => ok && setNote(""));
  const canDecide = mine && ["proposed", "held", "pending", "stale"].includes(item.status);
  const manual = ["pending", "stale"].includes(item.status) || (item.recommendation && item.recommendation.outcome !== "recommend");
  return (
    <Card variant="outlined" sx={{ opacity: item.status === "na" ? 0.7 : 1 }}>
      <CardContent>
        <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
          <Typography fontWeight={700}>{item.title}</Typography>
          <Chip size="small" color={STATUS_COLOR[item.status]} label={STATUS_LABEL[item.status] || item.status} />
          <Chip size="small" variant="outlined" label={`Decides: ${item.roleLabel}`} />
          {item.impacts.map((impact) => <Chip key={impact} size="small" variant="outlined" color="secondary" label={`${impact} impact`} />)}
        </Stack>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>{item.question} Basis: {item.regulations.join("; ")}.</Typography>
        {item.trigger && <Typography variant="caption" color="text.secondary" component="div">Triggered by: "{item.trigger}"</Typography>}
        {item.status === "pending" && !item.recommendation && item.depends_on.length > 0 && (
          <Typography variant="body2" color="text.secondary">Waits for approved: {item.depends_on.join(", ")}.</Typography>
        )}
        <Recommendation rec={item.recommendation} />
        {item.decidedBy && (
          <Typography variant="caption" component="div" sx={{ mt: 1 }}>
            {item.status} by {item.decidedBy} on {formatDateTime(item.decidedAt)}{item.note ? `: ${item.note}` : ""}
          </Typography>
        )}
        <Stack direction="row" spacing={1} sx={{ mt: 1.5 }} useFlexGap flexWrap="wrap" alignItems="center">
          {(canDecide || (mine && item.status === "na")) && (
            <TextField size="small" label={item.status === "na" ? "Why does this apply?" : manual ? "Note (required to override the AI)" : "Note"} value={note}
              onChange={(event) => setNote(event.target.value)} sx={{ minWidth: 260, flex: 1 }} />
          )}
          {canDecide && (
            <>
              <Button size="small" variant="contained" disabled={busy} onClick={() => send("approve")}>
                {item.status === "held" ? "Release hold and approve" : manual ? "Approve (manual)" : "Approve"}
              </Button>
              <Button size="small" color="error" disabled={busy} onClick={() => send("reject")}>Reject</Button>
            </>
          )}
          {mine && item.status === "na" && <Button size="small" disabled={busy} onClick={() => send("require")}>Mark as applicable</Button>}
          {mine && ["approved", "rejected"].includes(item.status) && (
            <Button size="small" disabled={busy} onClick={() => send("reopen")}>Re-open</Button>
          )}
          {!mine && ["proposed", "held", "pending", "stale", "na"].includes(item.status) && (
            <Typography variant="caption" color="text.secondary">Switch role to {item.roleLabel} to decide.</Typography>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}

export function BidDecisions({ tender, stage, onChanged, onActivity }) {
  const { persona, can } = useDemoRole();
  const { role, name } = persona;
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const actor = { id: tender.id, role, name };
  const load = useLoad(() => api.decisions(tender.id), [tender.id, tender.current_stage]);
  const current = state || load.data;
  useEffect(() => setState(null), [load.data]);

  const run = async (call) => {
    setBusy(true);
    setError("");
    try {
      const next = await call();
      setState(next);
      onActivity?.();
      if (next.stage !== tender.current_stage) onChanged();
      return true;
    } catch (failure) {
      setError(failure.message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const act = (code, action, note) => run(() => api.decide(tender.id, code, { action, role, name, note }));

  return (
    <Card>
      <CardContent>
        <Typography variant="h6">Bid decisions, gates and compliance impact</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Agents prepare each decision; a named role approves it. A stage can only be left when its decisions are approved.
          The demo role is selected in the header and is not authenticated.
        </Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ mb: 2 }}>
          <Typography variant="body2">Acting as {name} ({persona.label})</Typography>
          {can("runAgents") && <Button disabled={busy} onClick={() => run(() => api.runAgents(tender.id))}>Run agents now</Button>}
        </Stack>
        {error && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError("")}>{error}</Alert>}
        <LoadState loading={load.loading && !current} error={load.error} onRetry={load.reload} rows={3}>
          {current && (
            <Stack spacing={2}>
              {["compliance", "licensing"].includes(stage) && <Inputs inputs={current.inputs} actor={actor} setError={setError} onSaved={(next) => { setState(next); onActivity?.(); }} />}
              {["compliance", "proposal"].includes(stage) && <Documents documents={current.documents || []} actor={actor} run={run} />}
              {Object.entries(STAGE_LABELS).filter(([id]) => id === stage).map(([id, label]) => {
                const items = current.decisions.filter((d) => d.stage === id);
                if (!items.length) return <Typography key={id} color="text.secondary">No decisions in this stage yet.</Typography>;
                const active = current.stage === id;
                return (
                  <Box key={id}>
                    <Divider sx={{ mb: 1.5 }}><Chip size="small" color={active ? "primary" : "default"} label={label} /></Divider>
                    <Stack spacing={1.5}>{items.map((item) => <Decision key={item.code} item={item} actor={actor} act={act} busy={busy} />)}</Stack>
                  </Box>
                );
              })}
              {current.gate && current.gate.stage === stage && (
                <Alert severity={current.gate.canAdvance ? "success" : "info"} action={
                  canAdvance(persona, current.gate.stage) && <Button color="inherit" size="small" disabled={!current.gate.canAdvance || busy}
                    onClick={() => run(() => api.advance(tender.id, { role, name }))}>
                    {current.gate.next === "submitted" ? "Mark submitted" : "Advance"}
                  </Button>
                }>
                  {current.gate.canAdvance
                    ? `All ${STAGE_LABELS[current.gate.stage]} decisions are approved.`
                    : `Approve before advancing: ${current.gate.blocking.join(", ")}.`}
                  {!canAdvance(persona, current.gate.stage) && ` The ${DEMO_ROLES[stageOwner(current.gate.stage)].label} advances this stage.`}
                </Alert>
              )}
              <Typography variant="caption" color="text.secondary">
                Reference lists, restricted countries and licence lead times are a configured snapshot dated {current.referenceAsOf},
                not an authoritative feed. Check them against the current EU and national sources before relying on them.
              </Typography>
            </Stack>
          )}
        </LoadState>
      </CardContent>
    </Card>
  );
}
