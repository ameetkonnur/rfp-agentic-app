import DeleteRounded from "@mui/icons-material/DeleteRounded";
import {
  Alert, Box, Button, Chip, FormControlLabel, IconButton, MenuItem, Paper, Stack, Switch, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TextField, Typography
} from "@mui/material";
import { useState } from "react";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { useNotify } from "../components/Notifications.jsx";
import { useLoad } from "../useLoad.js";

const STAGE_OPTIONS = [
  { value: "intake", label: "Intake" },
  { value: "qualification", label: "Qualification" },
  { value: "intake,qualification", label: "Intake and Qualification" }
];
const EMPTY = { name: "", text: "", weight: 10, hard: false, stages: "qualification" };
const PARAM_LABELS = {
  strategic: "Portfolio tags that count (one per line)", min_days: "Minimum days to respond",
  comfortable_days: "Comfortable days to respond", preferred: "Preferred countries or groups (one per line, e.g. SE, EU, NATO)",
  terms: "Words that flag classified handling (one per line)"
};
const paramsForm = (params) => Object.fromEntries(Object.entries(params || {}).map(([key, value]) => [
  key, Array.isArray(value) ? value.join("\n") : String(value)
]));
const paramsValue = (form, params) => Object.fromEntries(Object.entries(form).map(([key, value]) => [
  key, Array.isArray(params[key]) ? value.split("\n").map((line) => line.trim()).filter(Boolean) : Number(value)
]));

function RuleRow({ rule, onChanged }) {
  const notify = useNotify();
  const [draft, setDraft] = useState({ text: rule.text, weight: rule.weight, params: paramsForm(rule.params) });
  const paramsDirty = JSON.stringify(draft.params) !== JSON.stringify(paramsForm(rule.params));
  const dirty = draft.text !== rule.text || Number(draft.weight) !== rule.weight || paramsDirty;

  const save = (changes) =>
    api.updateRule(rule.id, changes).then(onChanged).catch((error) => notify(error.message, "error"));
  const remove = () => api.deleteRule(rule.id).then(onChanged).catch((error) => notify(error.message, "error"));

  return (
    <TableRow>
      <TableCell sx={{ minWidth: 160 }}>
        <Typography fontWeight={600}>{rule.name}</Typography>
        <Chip size="small" variant="outlined" label={rule.check_name ? "Deterministic" : "AI judged"} sx={{ mr: 0.5 }} />
        {rule.hard && <Chip size="small" color="error" variant="outlined" label="Hard fail" />}
      </TableCell>
      <TableCell sx={{ minWidth: 320 }}>
        <TextField
          fullWidth multiline size="small" value={draft.text} disabled={Boolean(rule.check_name)}
          helperText={rule.check_name ? "Built-in check: the wording is a description. Change its values below." : undefined}
          onChange={(event) => setDraft({ ...draft, text: event.target.value })}
        />
        {Object.entries(draft.params).map(([key, value]) => (
          <TextField
            key={key} fullWidth size="small" sx={{ mt: 1 }} label={PARAM_LABELS[key] || key} value={value}
            multiline={Array.isArray(rule.params[key])} type={Array.isArray(rule.params[key]) ? "text" : "number"}
            onChange={(event) => setDraft({ ...draft, params: { ...draft.params, [key]: event.target.value } })}
          />
        ))}
      </TableCell>
      <TableCell>
        <TextField
          size="small" type="number" sx={{ width: 80 }} value={draft.weight}
          slotProps={{ htmlInput: { min: 0, max: 100 } }}
          onChange={(event) => setDraft({ ...draft, weight: event.target.value })}
        />
      </TableCell>
      <TableCell>{STAGE_OPTIONS.find((option) => option.value === rule.stages)?.label}</TableCell>
      <TableCell>
        <Switch checked={rule.enabled} onChange={(event) => save({ enabled: event.target.checked })}
          inputProps={{ "aria-label": `Enable ${rule.name}` }} />
      </TableCell>
      <TableCell>
        <Button size="small" disabled={!dirty} onClick={() => save({
          text: draft.text, weight: Number(draft.weight),
          ...(paramsDirty ? { params: paramsValue(draft.params, rule.params) } : {})
        })}>
          Save
        </Button>
        {rule.id.startsWith("custom-") && (
          <IconButton aria-label={`Delete ${rule.name}`} onClick={remove}><DeleteRounded /></IconButton>
        )}
      </TableCell>
    </TableRow>
  );
}

function AddRule({ onAdded }) {
  const notify = useNotify();
  const [form, setForm] = useState(EMPTY);
  const set = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  const submit = (event) => {
    event.preventDefault();
    api.addRule({ ...form, weight: Number(form.weight) })
      .then(() => { setForm(EMPTY); onAdded(); })
      .catch((error) => notify(error.message, "error"));
  };

  return (
    <Paper variant="outlined" component="form" onSubmit={submit} sx={{ p: 2 }}>
      <Typography variant="h6" gutterBottom>Add a rule</Typography>
      <Stack spacing={2}>
        <TextField required label="Name" value={form.name} onChange={set("name")} />
        <TextField
          required multiline minRows={2} label="Rule in plain language" value={form.text} onChange={set("text")}
          helperText="Describe what a good tender looks like. An AI model judges each tender against it."
        />
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <TextField label="Weight (0-100)" type="number" value={form.weight} onChange={set("weight")} />
          <TextField select label="Applies at" value={form.stages} onChange={set("stages")} sx={{ minWidth: 220 }}>
            {STAGE_OPTIONS.map((option) => <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>)}
          </TextField>
          <TextField select label="If it fails" value={form.hard ? "hard" : "soft"}
            onChange={(event) => setForm({ ...form, hard: event.target.value === "hard" })} sx={{ minWidth: 220 }}>
            <MenuItem value="soft">Lower the score</MenuItem>
            <MenuItem value="hard">Mark ineligible</MenuItem>
          </TextField>
        </Stack>
        <Box><Button type="submit" variant="contained">Add rule</Button></Box>
      </Stack>
    </Paper>
  );
}

const SCORE_FIELDS = [
  ["pursueAt", "Recommend pursuing from score"],
  ["reviewAt", "Not recommended below score"],
  ["maxAiChecksPerRun", "AI rule checks per run"]
];

function ScoreSettings({ data, save }) {
  const initial = Object.fromEntries(SCORE_FIELDS.map(([key]) => [key, String(data[key])]));
  const [form, setForm] = useState(initial);
  return (
    <>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }} sx={{ mt: 2 }}>
        {SCORE_FIELDS.map(([key, label]) => (
          <TextField key={key} size="small" type="number" label={label} sx={{ width: 230 }} value={form[key]}
            slotProps={{ htmlInput: { min: 0 } }} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />
        ))}
        <Button disabled={JSON.stringify(form) === JSON.stringify(initial)}
          onClick={() => save(Object.fromEntries(Object.entries(form).map(([key, value]) => [key, Number(value)])))}>
          Save
        </Button>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        Scores in between are marked "needs review". Changing the cut-offs re-scores tenders on the next run.
        Rule checks over the AI limit wait for the next run.
      </Typography>
    </>
  );
}

function AutoQualify() {
  const notify = useNotify();
  const { data, reload } = useLoad(() => api.settings(), []);
  const [score, setScore] = useState(null);
  if (!data) return null;
  const shown = score ?? data.minScore;
  const save = (changes) => api.updateSettings(changes).then(reload).catch((error) => notify(error.message, "error"));

  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Typography variant="h6" gutterBottom>Auto-qualify and scoring</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <FormControlLabel
          label="Move high-scoring Intake tenders to Qualification"
          control={<Switch checked={data.autoQualify} onChange={(event) => save({ autoQualify: event.target.checked })} />}
        />
        <TextField
          size="small" type="number" label="Minimum score" sx={{ width: 140 }} value={shown}
          slotProps={{ htmlInput: { min: 0, max: 100 } }} onChange={(event) => setScore(event.target.value)}
        />
        <Button disabled={score === null || Number(score) === data.minScore}
          onClick={() => save({ minScore: Number(score) }).then(() => setScore(null))}>
          Save
        </Button>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        Applies to tenders confirmed from a feed candidate, and only when no hard rule fails. Qualification
        rules run as soon as a tender arrives, and a person can discard it there. Every move is audited.
      </Typography>
      <ScoreSettings key={SCORE_FIELDS.map(([key]) => data[key]).join("-")} data={data} save={save} />
    </Paper>
  );
}

export default function Rules() {
  const list = useLoad(() => api.rules(), []);
  return (
    <Stack spacing={3}>
      <Typography variant="h4">Screening rules</Typography>
      <Alert severity="info">
        The Screening agent scores tenders at Intake and Qualification with these rules. Scores are advisory
        and rank tenders by their potential for the next stage; a person always decides. Changing a rule
        re-scores the tenders on the next run. Rules the AI cannot judge are left out of the score.
      </Alert>
      <AutoQualify />
      <LoadState loading={list.loading} error={list.error} onRetry={list.reload}>
        <TableContainer component={Paper} variant="outlined">
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Rule</TableCell><TableCell>Description</TableCell><TableCell>Weight</TableCell>
                <TableCell>Applies at</TableCell><TableCell>Enabled</TableCell><TableCell />
              </TableRow>
            </TableHead>
            <TableBody>
              {list.data?.map((rule) => <RuleRow key={`${rule.id}-${rule.text}-${rule.weight}-${JSON.stringify(rule.params)}`} rule={rule} onChanged={list.reload} />)}
            </TableBody>
          </Table>
        </TableContainer>
      </LoadState>
      <AddRule onAdded={list.reload} />
    </Stack>
  );
}
