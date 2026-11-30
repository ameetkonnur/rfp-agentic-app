import DownloadRounded from "@mui/icons-material/DownloadRounded";
import {
  Alert, Box, Breadcrumbs, Button, Card, CardContent, Checkbox, Chip, FormControlLabel, Link, MenuItem, Stack, Tab, Table, TableBody, TableCell, TableHead,
  TableRow, Tabs, TextField, Typography
} from "@mui/material";
import { useState } from "react";
import { Link as RouterLink, useParams } from "react-router-dom";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { TenderNav } from "../components/TenderNav.jsx";
import { formatDate } from "../format.js";
import { tenderPath } from "../routes.js";
import { useLoad } from "../useLoad.js";
import { useDemoRole } from "../demoRoles.jsx";

const COVER = { covered: "success", partial: "warning", missing: "error" };
const Empty = ({ children }) => <Typography color="text.secondary">{children}</Typography>;

function Requirements({ pack, id, reload }) {
  const { persona, can } = useDemoRole();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { requirements: req, draft } = pack;
  const create = async () => {
    setBusy(true);
    setError("");
    try {
      await api.proposalDraft(id, persona.role, persona.name);
      reload();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Stack spacing={2}>
      {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
      {(pack.heldProposals || []).map((document) => (
        <Box key={document.id} component="details">
          <Typography component="summary" sx={{ cursor: "pointer" }}>{document.name}: excluded from AI after a permission change</Typography>
          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", mt: 1 }}>{document.text}</Typography>
          <Typography variant="caption" color="text.secondary">Review before uploading an approved copy on the Proposal page. This stored version remains excluded from AI.</Typography>
        </Box>
      ))}
      {!req.rows.length ? <Empty>No requirements found yet. Add the buyer's document on the Compliance page.</Empty> : (
        <Table size="small">
          <TableHead><TableRow><TableCell>#</TableCell><TableCell>What the buyer asks</TableCell><TableCell>Our answer covers it?</TableCell></TableRow></TableHead>
          <TableBody>
            {req.rows.map((r) => (
              <TableRow key={r.n}>
                <TableCell>{r.n}</TableCell>
                <TableCell>{r.requirement}{r.quote && <Typography variant="caption" color="text.secondary" component="div">"{r.quote}"</Typography>}</TableCell>
                <TableCell><Chip size="small" color={COVER[r.coverage] || "default"} label={r.coverage} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <Stack direction="row" spacing={2} alignItems="center" useFlexGap flexWrap="wrap">
        <Typography variant="h6">Proposal response</Typography>
        {can("proposal") && <Button variant="contained" disabled={busy || !req.rows.length} onClick={create}>{draft ? "Redo AI draft" : "Create AI draft"}</Button>}
      </Stack>
      {!draft ? <Empty>No response yet. Create an AI draft, or attach your own on the Proposal page.</Empty> : (
        <Stack spacing={1.5}>
          <Typography variant="caption" color="text.secondary">{draft.name}, added by {draft.addedBy}. This is a draft for people to check. Parts marked [TO CONFIRM] need a person to fill in.</Typography>
          {draft.sections.map((s) => (
            <Card key={s.n} variant="outlined"><CardContent>
              <Typography fontWeight={700}>R{s.n}. {s.requirement} {s.toConfirm && <Chip size="small" color="warning" label="to confirm" />}</Typography>
              <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", mt: 0.5 }}>{s.response}</Typography>
            </CardContent></Card>
          ))}
        </Stack>
      )}
    </Stack>
  );
}

function Suppliers({ rows }) {
  if (!rows.length) return <Empty>No suppliers entered yet. Add them on the Compliance page.</Empty>;
  return (
    <Stack spacing={1.5}>
      {rows.map((s) => (
        <Card key={s.name} variant="outlined"><CardContent>
          <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
            <Typography fontWeight={700}>{s.name}</Typography>
            <Chip size="small" variant="outlined" label={`${s.countryName || s.country || "no country"} (${s.countryClass})`} />
            {s.owner && <Chip size="small" variant="outlined" label={`Owner: ${s.owner}`} />}
          </Stack>
          <Typography variant="body2" sx={{ mt: 1 }}><strong>Licence:</strong> {s.licensing}</Typography>
          <Typography variant="body2"><strong>Export rule:</strong> {s.exportRule}{s.leadDays ? ` Plan about ${s.leadDays} days.` : ""}</Typography>
          {s.messages?.length > 0 && <Typography variant="body2" color="warning.main">{s.messages.join(" ")}</Typography>}
        </CardContent></Card>
      ))}
    </Stack>
  );
}

function Applications({ apps }) {
  if (!apps.length) return null;
  return (
    <Stack spacing={1.5}>
      <Typography variant="h6">Draft licence applications</Typography>
      <Alert severity="info">Simulated layout: the authority form fields are not public in a usable form. The Export-control officer completes and submits.</Alert>
      {apps.map((a) => (
        <Card key={a.destination} variant="outlined"><CardContent>
          <Typography fontWeight={700}>{a.destination}: {a.licence} ({a.authority})</Typography>
          <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", mt: 1 }}>{a.text}</Typography>
        </CardContent></Card>
      ))}
    </Stack>
  );
}

function Evidence({ pack, id, reload }) {
  const { persona, can } = useDemoRole();
  const kinds = useLoad(api.evidenceKinds, []);
  const [form, setForm] = useState({ kind: "facility-clearance", title: "", reference: "", supplier: "", valid_until: "" });
  const [error, setError] = useState("");
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  const actor = { role: persona.role, name: persona.name };
  const save = async () => {
    setError("");
    try {
      await api.addEvidence(id, { ...form, ...actor });
      setForm({ ...form, title: "", reference: "", supplier: "", valid_until: "" });
      reload();
    } catch (failure) {
      setError(failure.message);
    }
  };
  const remove = (evidenceId) => api.removeEvidence(id, evidenceId, actor.role, actor.name).then(reload);
  return (
    <Stack spacing={2}>
      <Alert severity="info">Record where each proof is kept, not the file. Classified files stay in the accredited enclave; text with a classified marking is rejected.</Alert>
      {pack.evidence.length === 0 && <Empty>No proof recorded yet.</Empty>}
      {pack.evidence.map((e) => (
        <Card key={e.id} variant="outlined"><CardContent>
          <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
            <Typography fontWeight={700}>{e.title}</Typography>
            <Chip size="small" variant="outlined" label={e.label} />
            {e.supplier && <Chip size="small" variant="outlined" label={e.supplier} />}
            {e.valid_until && <Chip size="small" color={e.expired ? "error" : "default"} label={`${e.expired ? "Expired" : "Valid until"} ${e.valid_until}`} />}
            {can("evidence") && <Button size="small" color="error" onClick={() => remove(e.id)}>Remove</Button>}
          </Stack>
          <Typography variant="body2">Kept at: {e.reference}. Added by {e.added_by}.</Typography>
          {/^\/demo-proofs\/(facility-clearance|security-of-supply|offset|supplier-licence|our-export|other)\.txt$/.test(e.reference) && (
            <Link href={e.reference} target="_blank" rel="noopener">Open simulated proof document</Link>
          )}
        </CardContent></Card>
      ))}
      {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
      {can("evidence") && <Stack direction={{ xs: "column", md: "row" }} spacing={1} useFlexGap flexWrap="wrap">
        <TextField select size="small" label="Type" value={form.kind} onChange={set("kind")} sx={{ minWidth: 240 }}>
          {Object.entries(kinds.data || {}).map(([value, text]) => <MenuItem key={value} value={value}>{text}</MenuItem>)}
        </TextField>
        <TextField size="small" label="Title" value={form.title} onChange={set("title")} />
        <TextField size="small" label="Where it is kept" value={form.reference} onChange={set("reference")} />
        <TextField size="small" label="Supplier (if any)" value={form.supplier} onChange={set("supplier")} />
        <TextField size="small" label="Valid until (YYYY-MM-DD)" value={form.valid_until} onChange={set("valid_until")} />
        <Button variant="contained" onClick={save}>Add</Button>
      </Stack>}
    </Stack>
  );
}

export function TenderLayerAi({ policy, id, actor, reload, readOnly = true }) {
  const [options, setOptions] = useState(policy.tender);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      await api.saveTenderLayerAi(id, { ...options, ...actor });
      await reload();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card variant="outlined"><CardContent><Stack spacing={1}>
      <Typography fontWeight={700}>AI permission for this tender</Typography>
      <Typography variant="body2">Layer 3 and Layer 4 each need global permission in Configuration and an opt-in here. Both are off by default. Models for all four layers are set in Configuration under AI models.</Typography>
      {[3, 4].map((layer) => (
        <Stack key={layer} direction={{ xs: "column", sm: "row" }} spacing={1} alignItems={{ sm: "center" }}>
          <FormControlLabel disabled={readOnly || busy} control={<Checkbox checked={options[`layer${layer}`]}
            onChange={(e) => setOptions({ ...options, [`layer${layer}`]: e.target.checked })} />}
            label={`Layer ${layer} AI for this tender: ${options[`layer${layer}`] ? "ON" : "OFF"}`} />
          <Chip size="small" color={policy.effective[`layer${layer}`] ? "success" : "default"}
            label={policy.effective[`layer${layer}`] ? "AI enabled" : policy.global[`layer${layer}`] ? "Tender opt-in needed" : "Blocked by global setting"} />
        </Stack>
      ))}
      <Typography variant="body2" color="text.secondary">
        Confirm that the installation, configured model and remote agent hosts are approved for this tender's information.
        Saving a change reopens its assessments and excludes existing proposals from AI. Review and upload approved copies or create a new draft.
        Calls already sent cannot be recalled.
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!readOnly && <Box><Button variant="contained" disabled={busy || JSON.stringify(options) === JSON.stringify(policy.tender)}
        onClick={save}>Save tender AI permissions</Button></Box>}
    </Stack></CardContent></Card>
  );
}

function Layers({ pack, id, reload }) {
  const { persona, can } = useDemoRole();
  const kinds = useLoad(api.layerKinds, []);
  const blank = { kind: "unclassified-brief", title: "", text: "", prepared_by: "", declared: false };
  const [form, setForm] = useState(blank);
  const [error, setError] = useState("");
  const [ack, setAck] = useState(false);
  const [reading, setReading] = useState(false);
  const [readLayer, setReadLayer] = useState(3);
  const canRead = can("layers") && pack.layerAi.effective[`layer${readLayer}`];
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  const actor = { role: persona.role, name: persona.name };
  const save = async () => {
    setError("");
    try {
      await api.addLayerInput(id, { ...form, ...actor });
      setForm({ ...blank, kind: form.kind });
      reload();
    } catch (failure) {
      setError(failure.message);
    }
  };
  const remove = (inputId) => api.removeLayerInput(id, inputId, actor.role, actor.name).then(reload);
  const readAnnex = async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    setReading(true);
    setError("");
    try {
      const result = await api.extractAnnex(id, file, readLayer);
      setForm({ ...form, kind: readLayer === 3 ? "annex-requirements" : "classified-requirements",
        title: `Requirements read from ${file.name}`, text: result.text, declared: false });
      if (result.unverified || result.truncated) {
        setError(`${result.unverified} line(s) have no matching quote in the annex${result.truncated ? "; only the first 30,000 characters were read" : ""}. Check them.`);
      }
    } catch (failure) {
      setError(failure.message);
    } finally {
      setReading(false);
    }
  };
  return (
    <Stack spacing={2}>
      <Alert severity="warning">
        Use fictional material in this demo. Restricted and classified information needs an approved environment.
        A summary can carry the same restrictions as its source. Layer 3 and 4 AI is controlled separately below.
      </Alert>
      <TenderLayerAi key={JSON.stringify(pack.layerAi)} policy={pack.layerAi} id={id} actor={actor} reload={reload} readOnly={!can("layers")} />
      <Table size="small">
        <TableHead><TableRow><TableCell>Layer</TableCell><TableCell>How open</TableCell><TableCell>How the app handles it</TableCell><TableCell>On file</TableCell></TableRow></TableHead>
        <TableBody>{pack.layers.map((l) => (
          <TableRow key={l.layer}>
            <TableCell><Stack direction="row" spacing={1} alignItems="center">
              <Typography variant="body2" fontWeight={700}>{l.layer}. {l.name}</Typography>
              {l.classified && <Chip size="small" color="error" label="CLASSIFIED AREA" />}
            </Stack></TableCell>
            <TableCell>{l.openness}</TableCell><TableCell>{l.handling}</TableCell><TableCell>{l.count}</TableCell>
          </TableRow>
        ))}</TableBody>
      </Table>
      {pack.layerInputs.map((i) => (
        <Card key={i.id} variant="outlined"><CardContent>
          <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
            <Typography fontWeight={700}>{i.title}</Typography>
            <Chip size="small" variant="outlined" label={i.label} />
            {can("layers") && <Button size="small" color="error" onClick={() => remove(i.id)}>Remove</Button>}
          </Stack>
          <Typography variant="body2" component="pre" sx={{ whiteSpace: "pre-wrap", fontFamily: "inherit", my: 1 }}>{i.text}</Typography>
          <Typography variant="caption" color="text.secondary">Prepared by {i.prepared_by}. Entered by {i.added_by}.</Typography>
        </CardContent></Card>
      ))}
      {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
      {can("layers") && <Card variant="outlined"><CardContent>
        <Stack spacing={1}>
          <Typography fontWeight={700}>Read a Layer 3 or Layer 4 document with AI</Typography>
          <TextField select size="small" label="Document layer" value={readLayer}
            onChange={(e) => { setReadLayer(Number(e.target.value)); setAck(false); }}>
            <MenuItem value={3}>Layer 3: restricted annex</MenuItem>
            <MenuItem value={4}>Layer 4: classified parts (approved environment only)</MenuItem>
          </TextField>
          <Alert severity="error">
            The text goes to this installation's configured AI model and any remote agent host, whether in cloud, local or an enclave.
            Verify all destinations before enabling this layer. The portal does not store the original file.
            Only reviewed text that you save is kept. Provider retention rules still apply.
          </Alert>
          {!canRead && <Alert severity="info">Layer {readLayer} AI needs both global permission and a saved tender opt-in.</Alert>}
          <FormControlLabel disabled={!canRead || reading} control={<Checkbox checked={ack} onChange={(e) => setAck(e.target.checked)} />}
            label="I confirm this document may be processed by the configured model and agent hosts." />
          <Box><Button variant="outlined" component="label" disabled={!ack || !canRead || reading}>
            {reading ? "Reading..." : "Choose document (PDF or text)"}
            <input hidden type="file" accept=".pdf,.txt,.md" onChange={readAnnex} />
          </Button></Box>
          <Typography variant="caption" color="text.secondary">
            The proposed list is filled into the form below. Check every line, fix it, then confirm and add it.
          </Typography>
        </Stack>
      </CardContent></Card>}
      {can("layers") && <Stack spacing={1}>
        <TextField select size="small" label="Type" value={form.kind} onChange={set("kind")}>
          {Object.entries(kinds.data || {}).map(([value, text]) => (
            <MenuItem key={value} value={value} disabled={value === "classified-requirements" && !pack.layerAi.effective.layer4}>{text}</MenuItem>
          ))}
        </TextField>
        <TextField size="small" label="Title" value={form.title} onChange={set("title")} />
        <TextField size="small" label="Reviewed requirements or brief (if there is nothing, say so)"
          value={form.text} onChange={set("text")} multiline minRows={4} />
        <TextField size="small" label="Prepared by (name of the authorised or cleared person)" value={form.prepared_by} onChange={set("prepared_by")} />
        <FormControlLabel control={<Checkbox checked={form.declared} onChange={(e) => setForm({ ...form, declared: e.target.checked })} />}
          label="I confirm this text is permitted in this installation and I am allowed to enter it. An unclassified brief must contain no classified information." />
        <Box><Button variant="contained" onClick={save}>Add</Button></Box>
      </Stack>}
    </Stack>
  );
}

function Export({ data }) {
  return (
    <Stack spacing={1.5}>
      <Typography variant="body2">Rule set: <strong>{data.regime || "not decided yet"}</strong> | Classification: {data.classificationStatus} | End user: {data.endUser || "not entered"}</Typography>
      {data.entries.length > 0 && <Typography variant="body2">List entries: {data.entries.map((e) => `${e.code} ${e.reason || ""}`).join("; ")}</Typography>}
      {data.submitBy && <Alert severity={data.daysToSubmitBy < 30 ? "warning" : "info"}>Apply for the licence by <strong>{formatDate(data.submitBy)}</strong> for first delivery {formatDate(data.firstDelivery)}. Lead times are planning guesses.</Alert>}
      {!data.routes.length ? <Empty>Licence routes appear once classification and destinations are approved.</Empty> : (
        <Table size="small">
          <TableHead><TableRow><TableCell>Destination</TableCell><TableCell>Licence</TableCell><TableCell>Authority</TableCell><TableCell>Lead time</TableCell><TableCell>Why</TableCell></TableRow></TableHead>
          <TableBody>{data.routes.map((r) => (
            <TableRow key={r.destination}><TableCell>{r.destination}</TableCell><TableCell>{r.licence}</TableCell><TableCell>{r.authority || "-"}</TableCell>
              <TableCell>{r.leadDays ? `${r.leadDays} days` : "-"}</TableCell><TableCell>{r.basis}</TableCell></TableRow>
          ))}</TableBody>
        </Table>
      )}
    </Stack>
  );
}

function Laws({ laws, asOf }) {
  if (!laws.length) return <Empty>No laws matched yet. They appear as decisions apply to this tender.</Empty>;
  return (
    <Stack spacing={1.5}>
      {laws.map((l) => (
        <Card key={l.id} variant="outlined"><CardContent>
          <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
            <Chip size="small" color="primary" label={l.level} /><Typography fontWeight={700}>{l.name}</Typography>
          </Stack>
          <Typography variant="body2" sx={{ mt: 0.5 }}>{l.summary}</Typography>
          <Typography variant="body2" sx={{ mt: 1 }} fontWeight={700}>Conditions</Typography>
          <ul style={{ margin: 0 }}>{l.conditions.map((c) => <li key={c}><Typography variant="body2">{c}</Typography></li>)}</ul>
          <Typography variant="caption" color="text.secondary">Used by: {l.usedBy.map((u) => u.title).join("; ")}</Typography>
        </CardContent></Card>
      ))}
      <Typography variant="caption" color="text.secondary">Plain summaries as of {asOf}. They are planning guidance, not legal advice.</Typography>
    </Stack>
  );
}

function Security({ rows }) {
  if (!rows.length) return <Empty>No security or clearance duties apply so far.</Empty>;
  return (
    <Stack spacing={1.5}>
      {rows.map((o) => (
        <Card key={o.code} variant="outlined"><CardContent>
          <Stack direction="row" spacing={1} alignItems="center"><Typography fontWeight={700}>{o.title}</Typography><Chip size="small" label={o.status} /></Stack>
          {o.trigger && <Typography variant="caption" color="text.secondary" component="div">Because the buyer wrote: "{o.trigger}"</Typography>}
          {o.rationale && <Typography variant="body2">{o.rationale}</Typography>}
          {o.actions.map((a) => <Typography key={a} variant="body2">To do: {a}</Typography>)}
          {o.missing.map((m) => <Typography key={m} variant="body2" color="warning.main">Missing: {m}</Typography>)}
        </CardContent></Card>
      ))}
    </Stack>
  );
}

export default function Pack() {
  const { id } = useParams();
  const load = useLoad(() => api.pack(id), [id]);
  const [tab, setTab] = useState(0);
  const p = load.data;
  return (
    <LoadState loading={load.loading && !p} error={load.error} onRetry={load.reload} rows={4}>
      {p && (
        <Stack spacing={3}>
          <Breadcrumbs>
            <Link component={RouterLink} to="/" underline="hover" color="inherit">Funnel</Link>
            <Link component={RouterLink} to={tenderPath(id)} underline="hover" color="inherit">{p.title}</Link>
            <Typography color="text.primary">Proof pack</Typography>
          </Breadcrumbs>
          <TenderNav id={id} current="pack" />
          <Stack direction="row" justifyContent="space-between" alignItems="center" useFlexGap flexWrap="wrap" spacing={1}>
            <Typography variant="h5">Proof pack: {p.title}</Typography>
            <Button startIcon={<DownloadRounded />} href={api.packUrl(id)}>Download</Button>
          </Stack>
          {p.gaps.length > 0 && (
            <Alert severity="warning"><strong>Still missing:</strong><ul style={{ margin: 0 }}>{p.gaps.map((g) => <li key={g}>{g}</li>)}</ul></Alert>
          )}
          <Card><CardContent>
            <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" sx={{ mb: 2 }}>
              <Tab label={`Requirements and response (${p.requirements.rows.length})`} />
              <Tab label={`Suppliers (${p.suppliers.length})`} />
              <Tab label="Export and licences" />
              <Tab label={`Laws and conditions (${p.laws.length})`} />
              <Tab label={`Security and clearance (${p.obligations.length})`} />
              <Tab label={`Proof on file (${p.evidence.length})`} />
              <Tab label={`Information layers (${p.layerInputs.length})`} />
            </Tabs>
            {tab === 0 && <Requirements pack={p} id={id} reload={load.reload} />}
            {tab === 1 && <Suppliers rows={p.suppliers} />}
            {tab === 2 && <Stack spacing={3}><Export data={p.export} /><Applications apps={p.licenceApplications} /></Stack>}
            {tab === 3 && <Laws laws={p.laws} asOf={p.referenceAsOf} />}
            {tab === 4 && <Security rows={p.obligations} />}
            {tab === 5 && <Evidence pack={p} id={id} reload={load.reload} />}
            {tab === 6 && <Layers pack={p} id={id} reload={load.reload} />}
          </CardContent></Card>
        </Stack>
      )}
    </LoadState>
  );
}
