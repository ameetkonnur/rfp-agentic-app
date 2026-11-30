import { useEffect, useState } from "react";
import { Link as RouterLink, useParams } from "react-router-dom";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, CardContent, Checkbox, Chip,
  FormControlLabel, Link, MenuItem, Stack, Tab, Tabs, TextField, Typography
} from "@mui/material";

import { api } from "../api.js";
import { useLoad } from "../useLoad.js";
import { LoadState } from "../components/LoadState.jsx";
import { useDemoRole } from "../demoRoles.jsx";
import { stageGuide } from "../stageGuide.js";

const freshId = () => crypto.randomUUID();
const labels = { unknown: "Not checked", needed: "Needed - not applied yet", applied: "Waiting for permission",
  granted: "Permission received", not_needed: "Not needed - reason recorded", refused: "Permission refused" };
const screeningLabels = { not_checked: "Not checked", clear: "Check recorded - no issue found", review: "Needs a closer look", blocked: "Blocked - do not use" };
const colour = (s) => ["refused", "blocked"].includes(s) ? "error" : ["granted", "not_needed", "clear"].includes(s) ? "success" : "warning";

function Permission({ value, supplier, plan, proof, editable, update }) {
  return (
    <Card variant="outlined"><CardContent><Stack spacing={1.5}>
      <Typography fontWeight={700}>
        {value.holder === "supplier" ? `${supplier.name} sends this part to us` : "Our company sends this part to the customer"}
      </Typography>
      <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
        <Chip label={`${value.from_country || "Country missing"} to ${value.to_country || "Country missing"}`} size="small" />
        <Chip color={colour(value.status)} label={labels[value.status]} size="small" />
      </Stack>
      <Typography variant="body2" color="text.secondary">This permission is for the part and supplier shown above, not a general permission for the whole company.</Typography>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
        <TextField select size="small" label="Who needs the permission?" value={value.holder} disabled={!editable} onChange={(e) => update({ holder: e.target.value })} sx={{ minWidth: 220 }}>
          <MenuItem value="supplier">This supplier</MenuItem><MenuItem value="our_company">Our company</MenuItem>
        </TextField>
        <TextField size="small" label="From country (e.g. SE)" value={value.from_country} disabled={!editable} onChange={(e) => update({ from_country: e.target.value.toUpperCase() })} />
        <TextField size="small" label="To country (e.g. FI)" value={value.to_country} disabled={!editable} onChange={(e) => update({ to_country: e.target.value.toUpperCase() })} />
        <TextField select size="small" label="Permission status" value={value.status} disabled={!editable} onChange={(e) => update({ status: e.target.value })} sx={{ minWidth: 230 }}>
          {Object.entries(labels).map(([v, label]) => <MenuItem key={v} value={v}>{label}</MenuItem>)}
        </TextField>
      </Stack>
      <TextField size="small" label="What does this permission cover?" value={value.permission} disabled={!editable} onChange={(e) => update({ permission: e.target.value })} />
      <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
        <TextField size="small" label="Permission number or reference" value={value.reference} disabled={!editable} onChange={(e) => update({ reference: e.target.value })} fullWidth />
        <TextField size="small" type="date" label="Valid until (if it expires)" value={value.valid_until || ""} disabled={!editable}
          sx={{ minWidth: 180 }} slotProps={{ inputLabel: { shrink: true } }} onChange={(e) => update({ valid_until: e.target.value || null })} />
      </Stack>
      <TextField select size="small" label="Proof for this permission" value={value.proof_ids} disabled={!editable}
        slotProps={{ select: { multiple: true } }} onChange={(e) => update({ proof_ids: e.target.value })}>
        {proof.map((p) => <MenuItem key={p.id} value={p.id}>{p.title}{p.supplier ? ` - ${p.supplier}` : ""}{p.expired ? " (EXPIRED)" : ""}</MenuItem>)}
      </TextField>
      <TextField size="small" multiline label="What was checked? If no permission is needed, explain why." value={value.note} disabled={!editable} onChange={(e) => update({ note: e.target.value })} />
    </Stack></CardContent></Card>
  );
}

export function Items({ plan, proof, editable, change }) {
  const [choices, setChoices] = useState({});
  const updatePart = (id, patch) => change({ ...plan, parts: plan.parts.map((p) => p.id === id ? { ...p, ...patch } : p) });
  const updateOption = (id, patch) => change({ ...plan, options: plan.options.map((o) => o.id === id ? { ...o, ...patch } : o) });
  const optionIssues = (o) => !o.checked || o.classification === "unknown" || o.licences.some((p) => !["granted", "not_needed"].includes(p.status));
  const ordered = [];
  const visit = (parent, depth) => plan.parts.filter((p) => p.parent_id === parent).forEach((p) => { ordered.push({ ...p, depth }); visit(p.id, depth + 1); });
  visit("", 0);
  return <Stack spacing={2}>
    <Typography variant="h5">1. Items needed and who supplies them</Typography>
    <Typography color="text.secondary">An item can contain smaller parts. Add supplier options for each purchased part, then tick the suppliers included in this bid. Only included options count towards readiness.</Typography>
    {ordered.map((part) => <Card key={part.id} variant="outlined" sx={{ ml: { md: Math.min(part.depth, 3) * 2 }, borderLeft: "4px solid", borderLeftColor: part.purchased ? "primary.main" : "divider" }}><CardContent><Stack spacing={2}>
      <Typography variant="h6">{part.name} <Typography component="span" color="text.secondary">{part.purchased ? `- quantity ${part.quantity}` : "- contains parts"}</Typography></Typography>
      {editable && <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
        <TextField size="small" label="Item or part name" value={part.name} onChange={(e) => updatePart(part.id, { name: e.target.value })} fullWidth />
        <TextField size="small" type="number" label="Quantity" value={part.quantity} onChange={(e) => updatePart(part.id, { quantity: Number(e.target.value) })} sx={{ minWidth: 110 }} />
        <FormControlLabel control={<Checkbox checked={part.purchased} onChange={(e) => updatePart(part.id, { purchased: e.target.checked })} />} label="Buy this item" />
      </Stack>}
      {editable ? <TextField size="small" label="What is needed?" value={part.description} onChange={(e) => updatePart(part.id, { description: e.target.value })} /> : <Typography variant="body2">{part.description}</Typography>}
      {plan.options.filter((o) => o.part_id === part.id).map((option) => {
        const supplier = plan.suppliers.find((s) => s.id === option.supplier_id);
        return <Accordion key={option.id} variant="outlined" disableGutters>
          <AccordionSummary expandIcon={<ExpandMoreRounded />}><Stack spacing={0.75}>
            <Typography fontWeight={700}>{supplier.name} ({supplier.country || "country missing"})</Typography>
            <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
              <Chip size="small" label={option.selected ? "Included in this bid" : "Alternative supplier"} color={option.selected ? "primary" : "default"} />
              <Chip size="small" label={screeningLabels[supplier.screening]} color={colour(supplier.screening)} />
              {option.selected && <Chip size="small" color={optionIssues(option) ? "warning" : "info"} label={optionIssues(option) ? "Work still needed" : "Officer checks recorded"} />}
            </Stack>
          </Stack></AccordionSummary>
          <AccordionDetails><Stack spacing={2}>
            <FormControlLabel control={<Checkbox checked={option.selected} disabled={!editable} onChange={(e) => updateOption(option.id, { selected: e.target.checked })} />} label={`Include ${supplier.name} for ${part.name}`} />
            <Typography variant="body2">Supplier owner: {supplier.owner || "Missing - please add it below"}. Screening: {supplier.screening_reference || "No check recorded"}.</Typography>
            <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
              <TextField size="small" select label="Part type for export rules" disabled={!editable} value={option.classification} onChange={(e) => updateOption(option.id, { classification: e.target.value })} sx={{ minWidth: 250 }}>
                <MenuItem value="unknown">Not checked</MenuItem><MenuItem value="military">Military item</MenuItem><MenuItem value="dual-use">Civil item with controlled uses</MenuItem><MenuItem value="not-controlled">Not controlled - checked by officer</MenuItem>
              </TextField>
              <TextField size="small" label="Control list entry (if controlled)" value={option.control_entry} disabled={!editable} onChange={(e) => updateOption(option.id, { control_entry: e.target.value })} />
            </Stack>
            {option.licences.map((permission) => <Permission key={permission.id} value={permission} supplier={supplier} plan={plan} proof={proof} editable={editable}
              update={(patch) => updateOption(option.id, { licences: option.licences.map((p) => p.id === permission.id ? { ...p, ...patch } : p) })} />)}
            {editable && <Button onClick={() => updateOption(option.id, { licences: [...option.licences, { id: freshId(), holder: "our_company", from_country: plan.assembly_country,
              to_country: plan.destinations[0] || "", permission: "", status: "unknown", reference: "", valid_until: null, note: "", proof_ids: [] }] })}>Add a permission check</Button>}
            <TextField size="small" multiline label="Officer's notes for this supplier and part" value={option.note} disabled={!editable} onChange={(e) => updateOption(option.id, { note: e.target.value })} />
            <FormControlLabel control={<Checkbox checked={option.checked} disabled={!editable} onChange={(e) => updateOption(option.id, { checked: e.target.checked })} />} label="I checked this part, supplier, permissions and linked proof" />
          </Stack></AccordionDetails>
        </Accordion>;
      })}
      {editable && part.purchased && <Stack direction="row" spacing={1}>
        <TextField select size="small" label="Add a supplier option" value={choices[part.id] || ""} sx={{ minWidth: 240 }} onChange={(e) => setChoices({ ...choices, [part.id]: e.target.value })}>
          {plan.suppliers.filter((s) => !plan.options.some((o) => o.part_id === part.id && o.supplier_id === s.id)).map((s) => <MenuItem key={s.id} value={s.id}>{s.name}</MenuItem>)}
        </TextField>
        <Button disabled={!choices[part.id]} onClick={() => { const supplier = plan.suppliers.find((s) => s.id === choices[part.id]);
          change({ ...plan, options: [...plan.options, { id: freshId(), part_id: part.id, supplier_id: supplier.id, selected: false, classification: "unknown", control_entry: "", checked: false, note: "",
            licences: [{ id: freshId(), holder: "supplier", from_country: supplier.country, to_country: plan.assembly_country, permission: "Supplier sends this part to us", status: "unknown", reference: "", valid_until: null, note: "", proof_ids: [] }] }] });
          setChoices({ ...choices, [part.id]: "" }); }}>Add option</Button>
      </Stack>}
      {editable && <Stack direction="row" spacing={1}>
        <Button onClick={() => change({ ...plan, parts: [...plan.parts, { id: freshId(), name: "New part", parent_id: part.id, description: "", quantity: 1, purchased: true }] })}>Add a part inside this item</Button>
        <Button color="error" disabled={plan.parts.some((p) => p.parent_id === part.id)} onClick={() => change({ ...plan, parts: plan.parts.filter((p) => p.id !== part.id), options: plan.options.filter((o) => o.part_id !== part.id) })}>Remove item</Button>
      </Stack>}
    </Stack></CardContent></Card>)}
    {editable && <Button variant="outlined" onClick={() => change({ ...plan, parts: [...plan.parts, { id: freshId(), name: "New required item", parent_id: "", description: "", quantity: 1, purchased: true }] })}>Add an item the tender needs</Button>}
  </Stack>;
}

function Suppliers({ plan, editable, change }) {
  const update = (id, patch) => change({ ...plan, suppliers: plan.suppliers.map((s) => s.id === id ? { ...s, ...patch } : s) });
  return <Stack spacing={2}>
    <Typography variant="h5">2. Supplier and owner checks</Typography>
    <Typography color="text.secondary">Check both the supplier and its ultimate owner against the required ban lists. Record the source and date. A saved tick is not a live check of every official list.</Typography>
    {plan.suppliers.map((s) => <Accordion key={s.id} variant="outlined" disableGutters><AccordionSummary expandIcon={<ExpandMoreRounded />}>
      <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap"><Typography fontWeight={700}>{s.name}</Typography><Chip size="small" color={colour(s.screening)} label={screeningLabels[s.screening]} /></Stack>
    </AccordionSummary><AccordionDetails><Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
        <TextField size="small" label="Supplier name" value={s.name} disabled={!editable} onChange={(e) => update(s.id, { name: e.target.value })} fullWidth />
        <TextField size="small" label="Country (e.g. SE)" value={s.country} disabled={!editable} onChange={(e) => update(s.id, { country: e.target.value.toUpperCase() })} />
        <TextField size="small" label="Ultimate owner" value={s.owner} disabled={!editable} onChange={(e) => update(s.id, { owner: e.target.value })} fullWidth />
      </Stack>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
        <TextField size="small" select label="Supplier and owner check" value={s.screening} disabled={!editable} onChange={(e) => update(s.id, { screening: e.target.value })} sx={{ minWidth: 280 }}>
          {Object.entries(screeningLabels).map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
        </TextField>
        <TextField size="small" label="List checked / result reference" value={s.screening_reference} disabled={!editable} onChange={(e) => update(s.id, { screening_reference: e.target.value })} fullWidth />
        <TextField size="small" label="Checked on" type="date" value={s.screened_on || ""} disabled={!editable} slotProps={{ inputLabel: { shrink: true } }} onChange={(e) => update(s.id, { screened_on: e.target.value || null })} />
      </Stack>
      <TextField size="small" multiline label="What did the check find?" value={s.screening_note} disabled={!editable} onChange={(e) => update(s.id, { screening_note: e.target.value })} />
    </Stack></AccordionDetails></Accordion>)}
    {editable && <Button variant="outlined" onClick={() => change({ ...plan, suppliers: [...plan.suppliers, { id: freshId(), name: "New supplier", country: "", owner: "", screening: "not_checked", screening_reference: "", screening_note: "", screened_on: null }] })}>Add a supplier</Button>}
  </Stack>;
}

function Proof({ data, id, editable, actor, run, blocked }) {
  const [form, setForm] = useState({ kind: "supplier-licence", title: "", reference: "", supplier: "", valid_until: "" });
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  return <Stack spacing={2}>
    <Typography variant="h5">3. Proof documents</Typography>
    <Alert severity="info">Upload unclassified PDF or text proof only. For restricted or classified proof, record where it is held; do not upload the file. Link each permission to its proof in the item above. Company-wide proof, such as a site clearance, is separate from permission to move a specific part.</Alert>
    {data.proof.map((e) => <Card key={e.id} variant="outlined"><CardContent><Stack spacing={1}>
      <Typography fontWeight={700}>{e.title}</Typography>
      <Typography variant="body2">{e.supplier ? `Supplier: ${e.supplier}` : "Our company / tender-wide proof"}. {e.valid_until ? `${e.expired ? "Expired" : "Valid until"}: ${e.valid_until}` : "No expiry date recorded"}.</Typography>
      {e.expired && <Chip size="small" color="error" label="Expired - replace this proof" sx={{ alignSelf: "flex-start" }} />}
      <Typography variant="body2">Kept at: {e.reference}</Typography>
      {/^\/demo-proofs\/[a-z-]+\.txt$/.test(e.reference) && <Link href={e.reference} target="_blank" rel="noopener">Open simulated proof document</Link>}
      {data.files.filter((f) => f.evidence_id === e.id).map((f) => <Link key={f.id} href={`/api/tenders/${id}/proof-files/${f.id}`}>Download {f.file_name}</Link>)}
      {editable && <Button component="label" disabled={blocked} sx={{ alignSelf: "flex-start" }}>Upload proof for this entry<input hidden type="file" accept=".pdf,.txt,.md" onChange={(event) => {
        const file = event.target.files[0]; event.target.value = ""; if (file) run(() => api.uploadProof(id, e.id, file, actor));
      }} /></Button>}
      {editable && <Button color="error" disabled={blocked} sx={{ alignSelf: "flex-start" }} onClick={() => run(async () => {
        await api.removeEvidence(id, e.id, actor.role, actor.name); return api.workspace(id);
      })}>Remove this proof entry</Button>}
    </Stack></CardContent></Card>)}
    {editable && <Card variant="outlined"><CardContent><Stack spacing={2}>
      <Typography fontWeight={700}>Add a proof entry, then upload or link its document</Typography>
      <TextField size="small" label="What does this prove?" value={form.title} onChange={set("title")} />
      <TextField size="small" select label="Proof type" value={form.kind} onChange={set("kind")}>
        <MenuItem value="supplier-licence">Supplier permission for a part</MenuItem><MenuItem value="facility-clearance">Our site's clearance</MenuItem>
        <MenuItem value="personnel-clearance">Staff clearance</MenuItem><MenuItem value="security-of-supply">Plan to keep supplying</MenuItem>
        <MenuItem value="offset">Local work / participation plan</MenuItem><MenuItem value="other">Our export permission or other proof</MenuItem>
      </TextField>
      <TextField size="small" select label="Whose proof?" value={form.supplier} onChange={set("supplier")}>
        <MenuItem value="">Our company / this tender</MenuItem>{data.plan.suppliers.map((s) => <MenuItem key={s.id} value={s.name}>{s.name}</MenuItem>)}
      </TextField>
      <TextField size="small" label="Document number or where it is kept" value={form.reference} onChange={set("reference")} />
      <TextField size="small" type="date" label="Valid until (if it expires)" value={form.valid_until} slotProps={{ inputLabel: { shrink: true } }} onChange={set("valid_until")} />
      <Button disabled={blocked || !form.title || !form.reference} variant="outlined" onClick={() => run(async () => { await api.addEvidence(id, { ...form, ...actor });
        setForm({ ...form, title: "", reference: "" }); return api.workspace(id); })}>Add proof entry</Button>
    </Stack></CardContent></Card>}
  </Stack>;
}

export default function Workspace() {
  const { id } = useParams();
  const { persona, can } = useDemoRole();
  const load = useLoad(() => api.workspace(id), [id]);
  const [changed, setChanged] = useState(null);
  const [plan, setPlan] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [tab, setTab] = useState(0);
  const data = changed || load.data;
  useEffect(() => { setChanged(null); }, [id]);
  useEffect(() => { setPlan(data?.plan || null); setDirty(false); }, [data]);
  const actor = { role: persona.role, name: persona.name };
  const editable = can("supplyPrepare") && data?.tender.status === "active" && data?.tender.current_stage !== "submitted";
  const change = (value) => { setPlan(value); setDirty(true); };
  const run = async (fn) => { setBusy(true); setError(""); try { setChanged(await fn()); } catch (e) { setError(e.message); } finally { setBusy(false); } };
  const action = (name) => run(() => api.workspaceAction(id, name, { fingerprint: data.fingerprint, ...actor, note }));
  return <LoadState loading={load.loading} error={load.error} onRetry={load.reload}>
    {data && plan && <Stack spacing={3} sx={(theme) => ({
      "& .MuiInputBase-input.Mui-disabled": { WebkitTextFillColor: theme.palette.text.primary },
      "& .MuiInputLabel-root.Mui-disabled": { color: theme.palette.text.secondary }
    })}>
      <Box><Link component={RouterLink} to="/">All tenders</Link><Typography variant="h4" sx={{ mt: 1 }}>{data.tender.title}</Typography>
        <Typography color="text.secondary">{stageGuide(data.tender.current_stage)?.label || data.tender.current_stage} | Due {data.tender.response_due_at.slice(0, 10)}</Typography>
      </Box>
      <Alert severity={data.issues.some((i) => i.high) ? "error" : data.issues.length ? "warning" : "success"}>
        <strong>{data.issues.length ? `${data.issues.length} checks need attention` : "Item, supplier and proof checks recorded"}.</strong> The export-licence officer prepares the work. The compliance officer reviews it, runs the final AI check, then releases it to the bid director. Nothing is submitted to the buyer automatically.
      </Alert>
      {data.stale && <Alert severity="warning">This record changed after handover. The earlier review no longer covers it. Hand over and check the new version again.</Alert>}
      {data.issues.length > 0 && <Card variant="outlined"><CardContent><Typography variant="h6">What needs fixing</Typography>
        <Box component="ul" sx={{ pl: 2.5 }}>{data.issues.slice(0, 5).map((i, n) => <li key={n}><Typography variant="body2">{i.message}</Typography></li>)}</Box>
        {data.issues.length > 5 && <Accordion disableGutters elevation={0}><AccordionSummary expandIcon={<ExpandMoreRounded />}>Show {data.issues.length - 5} more checks</AccordionSummary><AccordionDetails>
          {data.issues.slice(5).map((i, n) => <Typography key={n} variant="body2">{i.message}</Typography>)}
        </AccordionDetails></Accordion>}
      </CardContent></Card>}
      {error && <Alert severity="error">{error}</Alert>}
      {!data.version && <Alert severity="info">Existing items and suppliers are shown, but their links have not been confirmed. Select the export-licence officer role to connect them and save a plan.</Alert>}
      <Card><CardContent><Stack spacing={2}>
        <Typography variant="h6">Where does it go?</Typography>
        <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
          <TextField size="small" label="Our assembly country" sx={{ minWidth: 180 }} value={plan.assembly_country} disabled={!editable} onChange={(e) => change({ ...plan, assembly_country: e.target.value.toUpperCase() })} />
          <TextField size="small" label="Customer countries (e.g. FI, NO)" sx={{ minWidth: 220 }} value={plan.destinations.join(", ")} disabled={!editable} onChange={(e) => change({ ...plan, destinations: e.target.value.toUpperCase().split(",").map((s) => s.trim()).filter(Boolean) })} />
          <TextField size="small" label="Who will use the items?" value={plan.end_user} disabled={!editable} onChange={(e) => change({ ...plan, end_user: e.target.value })} fullWidth />
          <TextField size="small" type="date" label="First delivery" sx={{ minWidth: 180 }} value={plan.delivery_date || ""} disabled={!editable} slotProps={{ inputLabel: { shrink: true } }} onChange={(e) => change({ ...plan, delivery_date: e.target.value || null })} />
        </Stack>
      </Stack></CardContent></Card>
      <Tabs value={tab} onChange={(_, value) => setTab(value)} variant="scrollable" scrollButtons="auto" aria-label="Tender workspace sections">
        <Tab label="Items and suppliers" /><Tab label="Supplier checks" /><Tab label="Proof documents" /><Tab label="Review and send" />
      </Tabs>
      {tab === 0 && <Items plan={plan} proof={data.proof} editable={editable && !busy} change={change} />}
      {tab === 1 && <Suppliers plan={plan} editable={editable && !busy} change={change} />}
      {editable && <Box sx={{ position: "sticky", bottom: 8, p: 2, bgcolor: "background.paper", border: "1px solid", borderColor: "divider", borderRadius: 2, zIndex: 2 }}>
        <Button variant="contained" disabled={!dirty || busy} onClick={() => run(() => api.saveWorkspace(id, { version: data.version, plan, ...actor }))}>Save items, suppliers and checks</Button>
        <Typography variant="caption" sx={{ ml: 2 }}>{dirty ? "Unsaved changes - save before proof uploads or review." : "Saved. Any later change will require a new review."}</Typography>
      </Box>}
      {tab === 2 && <Proof data={data} id={id} editable={editable} actor={actor} run={run} blocked={dirty || busy} />}
      {tab === 3 && <><Card><CardContent><Stack spacing={2}>
        <Typography variant="h5">4. Buyer requirements and our response</Typography>
        <Typography color="text.secondary">The final check compares the response with the buyer's requirements as well as the item and supplier checks above.</Typography>
        {data.documents.map((d) => <Typography key={d.id}>{d.kind === "buyer" ? "Buyer document" : "Our response"}: {d.name}{d.ai_held ? " - excluded from AI; review and upload an approved copy" : ""}</Typography>)}
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
          {[["buyer", "buyerDocuments", "Add buyer document"], ["proposal", "proposal", "Add our response"]].filter(([, permission]) => can(permission)).map(([kind, , label]) =>
            <Button component="label" key={kind} disabled={dirty || busy}>{label}<input hidden type="file" accept=".pdf,.txt,.md" onChange={(event) => {
              const file = event.target.files[0]; event.target.value = ""; if (file) run(async () => { await api.uploadDocument(id, file, { kind, role: actor.role, user: actor.name }); return api.workspace(id); });
            }} /></Button>)}
          <Link component={RouterLink} to={`/tender/${id}/pack`}>View requirements, proof and information handling details</Link>
        </Stack>
      </Stack></CardContent></Card>
      <Card><CardContent><Stack spacing={2}>
        <Typography variant="h5">5. Review and permission to submit</Typography>
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
          {[["Work handed over", data.prepared], ["Compliance signed off", data.signed_off], ["Final AI check clear", data.rechecked], ["Released to bid director", data.released]].map(([label, done]) =>
            <Chip key={label} color={done ? "success" : "default"} label={`${label}: ${done ? "yes" : "not yet"}`} />)}
        </Stack>
        <Typography variant="body2">AI checks the saved, unclassified record for gaps and conflicting claims. It cannot grant an export permission, verify a classified file, or submit the bid. If anything changes, the handover and review must be repeated.</Typography>
        {data.final_issues.length > data.issues.length && <Alert severity="info">Before the final check: {data.final_issues.slice(data.issues.length).map((i) => i.message).join(" ")}</Alert>}
        {data.workflow.recheck && <Alert severity={data.rechecked ? "success" : "warning"}>
          Final check: {data.workflow.recheck.outcome === "clear" ? "no additional gaps found" : "not clear"}.
          {data.workflow.recheck.findings.map((f, n) => <Typography key={n} variant="body2">{f}</Typography>)}
        </Alert>}
        <TextField size="small" label="Handover or review note" value={note} onChange={(e) => setNote(e.target.value)} />
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
          {can("supplyPrepare") && <Button variant="contained" disabled={busy || dirty || !data.version || data.issues.length > 0} onClick={() => action("prepare")}>Send to compliance officer</Button>}
          {can("supplyReview") && <>
            <Button variant="contained" disabled={busy || dirty || !data.prepared || data.final_issues.length > 0} onClick={() => action("review")}>{busy ? "Checking..." : "Sign off and run final AI check"}</Button>
            <Button variant="outlined" disabled={busy || !data.rechecked || data.released} onClick={() => action("release")}>Release to bid director</Button>
            <Button color="warning" disabled={busy || note.trim().length < 10} onClick={() => action("return")}>Send back for changes</Button>
          </>}
        </Stack>
        {Object.entries(data.workflow).filter(([, value]) => value.by).map(([step, value]) => <Typography key={step} variant="caption">{step.replaceAll("_", " ")}: {value.by}, {value.at}{value.note ? ` - ${value.note}` : ""}</Typography>)}
      </Stack></CardContent></Card>
      </>}
      <Accordion variant="outlined"><AccordionSummary expandIcon={<ExpandMoreRounded />}><Typography>Detailed stage decisions and history</Typography></AccordionSummary><AccordionDetails><Stack spacing={1}>
        <Typography variant="body2">These pages show the older, detailed decision register. The main workspace above links each part, supplier, permission and proof. Stage submission is still recorded by the bid director after release.</Typography>
        {["qualification", "compliance", "licensing", "proposal", "approval", "history"].map((stage) => <Link key={stage} component={RouterLink} to={`/tender/${id}/${stage}`}>{stage === "history" ? "Tender details and history" : stageGuide(stage)?.label || stage}</Link>)}
      </Stack></AccordionDetails></Accordion>
    </Stack>}
  </LoadState>;
}
