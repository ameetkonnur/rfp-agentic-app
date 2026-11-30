import { Alert, Box, Button, Card, CardContent, Checkbox, Chip, Divider, FormControlLabel, MenuItem, Paper, Stack, Tab, Tabs, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { useLoad } from "../useLoad.js";

function PromptEditor({ data, disabled, save }) {
  const [id, setId] = useState(data.prompts[0].id);
  const [drafts, setDrafts] = useState({});
  const prompt = data.prompts.find((p) => p.id === id);
  const current = prompt.override ?? prompt.default;
  const text = drafts[id] ?? current;
  const submit = async (value, message) => {
    if (await save((key) => api.savePrompt(id, value, key), message)) {
      setDrafts((previous) => ({ ...previous, [id]: undefined }));
    }
  };
  return (
    <Stack spacing={2} component="section" aria-label="Task prompts">
      <Typography color="text.secondary">
        Pick a task to see what the AI is asked to do. Keep the requested output fields when editing.
        Do not enter sensitive information or secrets.
        Changes apply to future model calls, including evaluations, not to saved assessments.
      </Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <TextField select label="AI task" value={id} onChange={(e) => setId(e.target.value)} fullWidth>
          {data.prompts.map((p) => <MenuItem key={p.id} value={p.id}>{p.stage}: {p.label}</MenuItem>)}
        </TextField>
        <Chip label={prompt.override === null ? "Default" : "Custom"} color={prompt.override === null ? "default" : "primary"} />
      </Stack>
      <TextField label="Task instructions" multiline minRows={6} fullWidth value={text}
        onChange={(e) => setDrafts({ ...drafts, [id]: e.target.value })}
        slotProps={{ htmlInput: { readOnly: disabled, maxLength: 8000 } }} />
      {prompt.override !== null && (
        <Box component="details">
          <Typography component="summary" sx={{ cursor: "pointer" }}>Show original default</Typography>
          <Typography sx={{ mt: 1, whiteSpace: "pre-wrap" }}>{prompt.default}</Typography>
        </Box>
      )}
      <Stack direction="row" spacing={1}>
        <Button variant="contained" disabled={disabled || text === current || !text.trim()}
          onClick={() => submit(text, "Prompt saved.")}>Save prompt</Button>
        <Button disabled={disabled || prompt.override === null}
          onClick={() => submit(null, "Default prompt restored.")}>Restore default</Button>
      </Stack>
      <Divider />
      <Box component="details">
        <Typography component="summary" sx={{ cursor: "pointer", fontWeight: 600 }}>Standing instructions and safety rules (read-only)</Typography>
        <Stack spacing={2} sx={{ mt: 2 }}>
          {data.standingInstructions.map((p) => (
            <Box key={p.label}>
              <Typography variant="subtitle2">{p.label}</Typography>
              <Box component="ul" sx={{ mt: 0 }}>{p.instructions.map((text, i) => <li key={i}>{text}</li>)}</Box>
            </Box>
          ))}
          <Typography color="text.secondary">Steps that follow fixed rules, such as licence planning and human approvals, have no AI prompt to edit.</Typography>
        </Stack>
      </Box>
    </Stack>
  );
}

function SourcesEditor({ data, disabled, save }) {
  const [sources, setSources] = useState(data.sources);
  const update = (key, value) => setSources((prev) => ({ ...prev, [key]: value }));
  return (
    <Stack spacing={2} component="section" aria-label="Data sources">
      <Typography variant="h6">Tender intake</Typography>
      <Typography color="text.secondary">Use public URLs only. Leave a URL empty to turn that source off.</Typography>
      <TextField label="Single notice URL" value={sources.notice_url} disabled={disabled}
        onChange={(e) => update("notice_url", e.target.value)} />
      <TextField label="UK Find a Tender OCDS feed URL" value={sources.ocds_url} disabled={disabled}
        onChange={(e) => update("ocds_url", e.target.value)} />
      <Typography variant="body2" color="text.secondary">
        Approved hosts: {data.allowedHosts.join(", ") || "none"}. An administrator sets these on the server.
      </Typography>
      <Box>
        <FormControlLabel disabled={disabled} control={<Checkbox checked={sources.ted}
          onChange={(e) => update("ted", e.target.checked)} />} label="EU Tenders Electronic Daily (TED)" />
        <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: "anywhere" }}>{data.tedUrl}</Typography>
      </Box>
      <FormControlLabel disabled={disabled} control={<Checkbox checked={sources.nato_simulated}
        onChange={(e) => update("nato_simulated", e.target.checked)} />} label="Allow simulated NATO notices (manual run only)" />
      <Divider />
      <Typography variant="h6">Compliance checks</Typography>
      <Typography color="text.secondary">Choose which deployment-approved sanctions lists to check. A missing match is not clearance.</Typography>
      {data.sanctionsLists.map(({ id, label }) => (
        <FormControlLabel key={id} disabled={disabled} control={<Checkbox checked={sources.sanctions.includes(id)}
          onChange={(e) => update("sanctions", e.target.checked ? [...sources.sanctions, id] : sources.sanctions.filter((x) => x !== id))}
        />} label={label} />
      ))}
      {!data.sanctionsLists.length && <Alert severity="warning">No sanctions list is provisioned.</Alert>}
      {data.sanctionsLists.length > 0 && sources.sanctions.length === 0 && <Alert severity="warning">No live sanctions lists selected.</Alert>}
      <Typography color="text.secondary">Export controls and other legal references use a dated snapshot shipped with the app, not a live feed.</Typography>
      <Stack direction="row" spacing={1}>
        <Button variant="contained" disabled={disabled || JSON.stringify(sources) === JSON.stringify(data.sources)}
          onClick={() => save((key) => api.saveSources(sources, key), "Sources saved.")}>Save sources</Button>
        <Button disabled={disabled} onClick={() => save((key) => api.saveSources(null, key), "Deployment defaults restored.")}>Restore defaults</Button>
      </Stack>
    </Stack>
  );
}

const lines = (list) => list.join("\n");
// Spaces inside a line are kept on purpose: " uav" only matches a separate word.
const toList = (text) => text.split("\n").filter((line) => line.trim());
const DISCOVERY_NUMBERS = [
  ["intakeScore", "AI score to enter Intake (0-1)", 0.05],
  ["frameworkIntakeScore", "AI score to enter Intake for framework tenders (0-1)", 0.05],
  ["maxAiReviewsPerRun", "AI reviews per source per run", 1],
  ["maxPagesPerRun", "Feed pages read per run", 1],
  ["maxNoticeAgeDays", "Ignore notices older than (days)", 1]
];

function DiscoveryEditor({ data, disabled, save }) {
  const toForm = (values) => ({
    ...values,
    commsCpvPrefixes: lines(values.commsCpvPrefixes), defenceCpvPrefixes: lines(values.defenceCpvPrefixes),
    defenceTerms: lines(values.defenceTerms),
    capabilityTerms: Object.fromEntries(Object.entries(values.capabilityTerms).map(([tag, terms]) => [tag, lines(terms)]))
  });
  const initial = toForm(data.discovery);
  const [form, setForm] = useState(initial);
  const [newTag, setNewTag] = useState("");
  const update = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  const setTerms = (tag, text) => setForm({ ...form, capabilityTerms: { ...form.capabilityTerms, [tag]: text } });
  const payload = () => ({
    ...form,
    ...Object.fromEntries(DISCOVERY_NUMBERS.map(([key]) => [key, Number(form[key])])),
    commsCpvPrefixes: toList(form.commsCpvPrefixes), defenceCpvPrefixes: toList(form.defenceCpvPrefixes),
    defenceTerms: toList(form.defenceTerms),
    capabilityTerms: Object.fromEntries(Object.entries(form.capabilityTerms)
      .map(([tag, text]) => [tag, toList(text)]).filter(([, terms]) => terms.length))
  });
  const listField = (key, label, helperText) => (
    <TextField label={label} multiline minRows={3} value={form[key]} disabled={disabled}
      onChange={update(key)} helperText={helperText} />
  );
  return (
    <Stack spacing={2} component="section" aria-label="Discovery settings">
      <Typography variant="h6">How notices move from Discovered to Intake</Typography>
      <Typography color="text.secondary">
        Every notice is reviewed by AI. A notice enters Intake only when the AI says it is likely relevant, the score is at
        least the value below, the source is official and the deadline is open. Lower scores go to "Needs a look".
      </Typography>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2} useFlexGap flexWrap="wrap">
        {DISCOVERY_NUMBERS.map(([key, label, step]) => (
          <TextField key={key} type="number" label={label} value={form[key]} disabled={disabled}
            onChange={update(key)} slotProps={{ htmlInput: { step, min: 0 } }} sx={{ minWidth: 260 }} />
        ))}
      </Stack>
      <Typography variant="body2" color="text.secondary">
        Notices over the AI review limit wait for the next run. Raising the limit uses more AI calls.
      </Typography>
      <Divider />
      <Typography variant="h6">TED search</Typography>
      <TextField label="TED search query" multiline minRows={2} value={form.tedQuery} disabled={disabled}
        onChange={update("tedQuery")} helperText="Uses the TED expert search syntax. It decides which EU notices are fetched at all." />
      <Divider />
      <Typography variant="h6">Keyword tags</Typography>
      <Typography color="text.secondary">
        Tags decide which waiting notices the AI reviews first, and feed the Portfolio match rule in screening.
        They never stop a notice from reaching the AI. One term per line; matching ignores case.
      </Typography>
      {Object.entries(form.capabilityTerms).map(([tag, text]) => (
        <TextField key={tag} label={tag} multiline minRows={2} value={text} disabled={disabled}
          onChange={(event) => setTerms(tag, event.target.value)}
          helperText={tag === "secure-communications" ? "Required tag. Clear the terms of another tag to remove it." : undefined} />
      ))}
      <Stack direction="row" spacing={1}>
        <TextField size="small" label="New tag name" value={newTag} disabled={disabled} onChange={(e) => setNewTag(e.target.value)} />
        <Button disabled={disabled || !newTag.trim() || newTag.trim() in form.capabilityTerms}
          onClick={() => { setTerms(newTag.trim(), ""); setNewTag(""); }}>Add tag</Button>
      </Stack>
      {listField("commsCpvPrefixes", "Communications product codes (CPV prefixes)",
        "One per line. A notice with no keyword match but one of these codes is tagged secure-communications.")}
      {listField("defenceCpvPrefixes", "Defence product codes (CPV prefixes)", "One per line. Adds the defence tag.")}
      {listField("defenceTerms", "Defence words in title, description or buyer", "One per line, whole words. Adds the defence tag.")}
      <Stack direction="row" spacing={1}>
        <Button variant="contained" disabled={disabled || JSON.stringify(form) === JSON.stringify(initial)}
          onClick={() => save((key) => api.saveDiscovery(payload(), key), "Discovery settings saved. They apply from the next run.")}>
          Save discovery settings</Button>
        <Button disabled={disabled || JSON.stringify(data.discovery) === JSON.stringify(data.discoveryDefaults)}
          onClick={() => save((key) => api.saveDiscovery(null, key), "Discovery defaults restored.")}>Restore defaults</Button>
      </Stack>
    </Stack>
  );
}

export function LayerAiEditor({ data, disabled, save }) {
  const [options, setOptions] = useState(data.layerAi);
  return (
    <Stack spacing={2} component="section" aria-label="Layer AI permissions">
      <Typography variant="h6">Allow AI for restricted and classified layers</Typography>
      <Alert severity="warning">
        Enable a layer only when this installation, its model and any remote agent hosts are approved for that information.
        These settings do not move data to a different model or make an environment accredited. Use fictional data in the demo.
      </Alert>
      <Typography>Both layers are off by default. Each tender also needs its own opt-in. The same permission applies to document reading, assessments, proposal work and evaluations.</Typography>
      {[3, 4].map((layer) => (
        <FormControlLabel key={layer} disabled={disabled} control={<Checkbox checked={options[`layer${layer}`]}
          onChange={(e) => setOptions({ ...options, [`layer${layer}`]: e.target.checked })} />}
          label={`Portal Layer ${layer} AI: ${options[`layer${layer}`] ? "ON" : "OFF"} (tender opt-in still required)`} />
      ))}
      <Typography color="text.secondary">
        Changing these permissions reopens saved assessments across all tenders. Existing proposals are kept for review but excluded from AI.
        Review and upload approved copies or create new drafts. Calls already dispatched cannot be recalled.
      </Typography>
      <Box><Button variant="contained" disabled={disabled || JSON.stringify(options) === JSON.stringify(data.layerAi)}
        onClick={() => save((key) => api.saveLayerAi(options, key), "Layer AI permissions saved. Assessments reopened.")}>Save layer permissions</Button></Box>
    </Stack>
  );
}

export function LayerModelEndpointsEditor({ data, disabled, save }) {
  const normal = { endpoint: "", deployment: "", protocol: "azure-openai", api_version: "2024-10-21",
    authentication: "managed-identity", api_key_env: "", token_scope: "https://cognitiveservices.azure.com/.default" };
  const names = ["default", "layer1", "layer2", "layer3", "layer4"];
  const initial = Object.fromEntries(names.map((name) => [name, { ...normal, ...data.layerModelEndpoints[name] }]));
  const [endpoints, setEndpoints] = useState(initial);
  const update = (layer, key) => (event) => setEndpoints((previous) => ({
    ...previous, [layer]: { ...previous[layer], [key]: event.target.value }
  }));
  return (
    <Stack spacing={2} component="section" aria-label="Layer model endpoints">
      <Typography variant="h6">AI models and endpoints</Typography>
      <Typography>
        The portal default applies to all AI: intake, screening, backtests, compliance, proposal writing and evaluations.
        Each RFP information layer can override it. A request containing several layers uses the highest included layer's model.
      </Typography>
      <Alert severity="warning">
        Layer 3 and Layer 4 still require both the portal ON switch and this tender's ON switch. Choosing a model does not turn AI on.
        Endpoint changes reopen assessments and keep existing proposals out of AI until reviewed.
      </Alert>
      <Typography color="text.secondary">
        Hosts must use HTTPS and be approved in MODEL_ALLOWED_HOSTS (LAYER_MODEL_ALLOWED_HOSTS is also supported): {data.allowedModelHosts.join(", ") || "none configured"}.
        No API key is stored here. For API-key authentication, set the named environment variable as a server secret.
      </Typography>
      {data.modelDefaults && <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: "anywhere" }}>
        Deployment default: {data.modelDefaults.deployment} at {data.modelDefaults.endpoint || "no endpoint configured"}.
        Blank portal settings preserve the deployed agent/model routing. Explicit settings take priority over those agent hosts.
      </Typography>}
      {names.map((layer) => {
        const config = endpoints[layer];
        const title = { default: "Portal default model - all AI", layer1: "Layer 1 model - public notice",
          layer2: "Layer 2 model - buyer documents and responses", layer3: "Layer 3 model - restricted annexes",
          layer4: "Layer 4 model - controlled information" }[layer];
        const inherited = endpoints.default.endpoint ? endpoints.default.deployment : data.modelDefaults?.deployment;
        return (
          <Card key={layer} variant="outlined"><CardContent><Stack spacing={1.5}>
            <Typography fontWeight={700}>{title}</Typography>
            <TextField label="HTTPS endpoint" placeholder="https://model.example" value={config.endpoint || ""}
              disabled={disabled} onChange={update(layer, "endpoint")} helperText={layer === "default"
                ? "Leave endpoint and model blank to keep deployment defaults."
                : `Leave endpoint and model blank to inherit the portal default${inherited ? ` (${inherited})` : ""}.`} />
            <TextField label="Model or deployment name" value={config.deployment} disabled={disabled}
              onChange={update(layer, "deployment")} />
            <TextField select label="API format" value={config.protocol} disabled={disabled}
              onChange={update(layer, "protocol")}>
              <MenuItem value="azure-openai">Azure OpenAI compatible</MenuItem>
              <MenuItem value="openai-compatible">OpenAI-compatible /v1 API</MenuItem>
            </TextField>
            {config.protocol === "azure-openai" && <TextField label="API version" value={config.api_version} disabled={disabled}
              onChange={update(layer, "api_version")} />}
            <TextField select label="Authentication" value={config.authentication} disabled={disabled}
              onChange={update(layer, "authentication")}>
              <MenuItem value="managed-identity">Microsoft Entra managed identity</MenuItem>
              <MenuItem value="api-key">API key from server environment</MenuItem>
              <MenuItem value="none">No authentication (only for an approved private endpoint)</MenuItem>
            </TextField>
            {config.authentication === "api-key" && <>
              <TextField label="API key environment variable name" value={config.api_key_env || ""} disabled={disabled}
                onChange={update(layer, "api_key_env")} helperText={config.api_key_configured ? "Server key is configured; the value is not shown." : "Server key is not configured."} />
            </>}
            {config.authentication === "managed-identity" && <TextField label="Entra token scope" value={config.token_scope || "https://cognitiveservices.azure.com/.default"} disabled={disabled}
              onChange={update(layer, "token_scope")} />}
          </Stack></CardContent></Card>
        );
      })}
      <Typography variant="body2" color="text.secondary">
        Endpoints use the matching API format. Entra authentication uses the server's managed identity; API keys are read only from
        the named server environment variable. Use separate deployments or environments when a model endpoint has no supported adapter.
      </Typography>
      <Box><Button variant="contained" disabled={disabled || JSON.stringify(endpoints) === JSON.stringify(initial)}
        onClick={() => save((key) => api.saveLayerModelEndpoints(Object.fromEntries(Object.entries(endpoints).map(([layer, config]) => [
          layer, Object.fromEntries(Object.entries(config).filter(([name]) => name !== "api_key_configured"))
        ])), key), "AI models saved. Assessments reopened.")}>Save AI models</Button>
        <Button sx={{ ml: 1 }} disabled={disabled} onClick={() => save((key) => api.saveLayerModelEndpoints(
          Object.fromEntries(names.map((name) => [name, { endpoint: "", deployment: "" }])), key),
        "All layers now use deployment defaults. Layer 3/4 permissions are unchanged.")}>Restore deployment defaults</Button></Box>
    </Stack>
  );
}

export default function Configuration() {
  const [params, setParams] = useSearchParams();
  const tab = ["sources", "discovery", "layers", "endpoints"].includes(params.get("tab")) ? params.get("tab") : "prompts";
  const [key, setKey] = useState("");
  const [access, setAccess] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);
  const { data, error, loading, reload } = useLoad(() => api.configuration(access), [access]);
  const save = async (action, success) => {
    setBusy(true);
    setMessage(null);
    try {
      await action(access);
      setMessage({ text: success, severity: "success" });
      await reload();
      return true;
    } catch (e) {
      setMessage({ text: e.message, severity: "error" });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Stack spacing={2}>
      <Box>
        <Typography variant="h4">Configuration</Typography>
        <Typography color="text.secondary">Configure AI models for the whole portal and Layers 1-4, plus prompts, data sources, discovery rules and Layer 3/4 permissions.</Typography>
      </Box>
      <LoadState loading={loading} error={error} onRetry={reload}>
        {data && (
          <>
            {!data.editingEnabled && <Alert severity="info">Read-only. Set PORTAL_CONFIG_ADMIN_KEY on the server to enable editing.</Alert>}
            {data.editingEnabled && !data.canEdit && (
              <Stack component="form" direction={{ xs: "column", sm: "row" }} spacing={1}
                onSubmit={(e) => { e.preventDefault(); setAccess(key); setKey(""); }}>
                <TextField size="small" type="password" label="Configuration key" value={key}
                  autoComplete="off" onChange={(e) => setKey(e.target.value)} />
                <Button type="submit" variant="outlined" disabled={!key}>Unlock editing</Button>
                {access && <Alert severity="error">Configuration key not accepted.</Alert>}
              </Stack>
            )}
            {data.canEdit && <Button sx={{ alignSelf: "flex-start" }} onClick={() => { setAccess(""); setMessage(null); }}>Lock editing</Button>}
            {message && <Alert severity={message.severity} onClose={() => setMessage(null)}>{message.text}</Alert>}
            <Paper variant="outlined">
              <Tabs value={tab} onChange={(_, value) => setParams(value === "prompts" ? {} : { tab: value })} aria-label="Configuration sections">
                <Tab value="prompts" label="AI prompts" />
                <Tab value="sources" label="Data sources" />
                <Tab value="discovery" label="Discovery" />
                <Tab value="layers" label="Layer AI" />
                <Tab value="endpoints" label="AI models" />
              </Tabs>
              <Box sx={{ p: { xs: 2, sm: 3 } }}>
                {tab === "prompts" && <PromptEditor data={data} disabled={!data.canEdit || busy} save={save} />}
                {tab === "sources" && <SourcesEditor key={JSON.stringify(data.sources)} data={data} disabled={!data.canEdit || busy} save={save} />}
                {tab === "discovery" && <DiscoveryEditor key={JSON.stringify(data.discovery)} data={data} disabled={!data.canEdit || busy} save={save} />}
                {tab === "layers" && <LayerAiEditor key={JSON.stringify(data.layerAi)} data={data} disabled={!data.canEdit || busy} save={save} />}
                {tab === "endpoints" && <LayerModelEndpointsEditor key={JSON.stringify(data.layerModelEndpoints)} data={data} disabled={!data.canEdit || busy} save={save} />}
              </Box>
            </Paper>
          </>
        )}
      </LoadState>
    </Stack>
  );
}
