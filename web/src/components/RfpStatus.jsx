import CheckCircleRounded from "@mui/icons-material/CheckCircleRounded";
import ErrorRounded from "@mui/icons-material/ErrorRounded";
import RadioButtonUncheckedRounded from "@mui/icons-material/RadioButtonUncheckedRounded";
import WarningRounded from "@mui/icons-material/WarningRounded";
import {
  Alert, Box, Card, CardContent, Chip, Paper, Stack, Step, StepLabel, Stepper, Tab, Table, TableBody, TableCell,
  TableHead, TableRow, Tabs, Typography
} from "@mui/material";
import Grid from "@mui/material/Grid2";
import { useState } from "react";

import { api } from "../api.js";
import { formatDate, formatDateTime, formatMoney } from "../format.js";
import { useLoad } from "../useLoad.js";
import { LoadState } from "./LoadState.jsx";

const STATE_ICON = {
  ok: <CheckCircleRounded color="success" fontSize="small" />,
  todo: <RadioButtonUncheckedRounded color="disabled" fontSize="small" />,
  amber: <WarningRounded color="warning" fontSize="small" />,
  red: <ErrorRounded color="error" fontSize="small" />
};
const SUPPLIER_CHIP = {
  red: { color: "error", label: "Hold" }, amber: { color: "warning", label: "Review" },
  green: { color: "success", label: "Clear" }, grey: { color: "default", label: "Not screened" }
};

export const deadlineColor = (days) => (days == null ? "default" : days < 0 ? "error" : days < 14 ? "warning" : "success");
export const daysText = (days) => (days == null ? "no date" : days < 0 ? `${-days} days overdue` : `${days} days left`);

function Stat({ label, value, detail, color }) {
  return (
    <Paper variant="outlined" sx={{ p: 2, height: "100%", borderLeft: color ? 6 : 1, borderLeftColor: color ? `${color}.main` : undefined }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="h6" sx={{ lineHeight: 1.25 }}>{value}</Typography>
      {detail && <Typography variant="body2" color="text.secondary">{detail}</Typography>}
    </Paper>
  );
}

function Checklist({ items }) {
  const stages = [...new Set(items.map((c) => c.stage))];
  return (
    <Stack spacing={2}>
      {stages.map((stage) => (
        <Box key={stage}>
          <Typography variant="subtitle2" sx={{ textTransform: "capitalize", mb: 0.5 }}>{stage}</Typography>
          {items.filter((c) => c.stage === stage).map((c) => (
            <Stack key={c.label} direction="row" spacing={1} alignItems="flex-start" sx={{ py: 0.5 }}>
              {STATE_ICON[c.state]}
              <Box>
                <Typography variant="body2" fontWeight={600}>{c.label} <Typography component="span" variant="caption" color="text.secondary">({c.owner})</Typography></Typography>
                {c.detail && <Typography variant="body2" color="text.secondary">{c.detail}</Typography>}
              </Box>
            </Stack>
          ))}
        </Box>
      ))}
    </Stack>
  );
}

function Suppliers({ rows }) {
  if (!rows.length) return <Typography color="text.secondary">No suppliers entered yet. Add them under Bid inputs; each one is screened for sanctions, ownership and origin.</Typography>;
  return (
    <Table size="small">
      <TableHead><TableRow><TableCell>Supplier</TableCell><TableCell>Country</TableCell><TableCell>Ultimate owner</TableCell><TableCell>Screening</TableCell><TableCell>Risks flagged</TableCell></TableRow></TableHead>
      <TableBody>
        {rows.map((s) => (
          <TableRow key={s.name}>
            <TableCell>{s.name}</TableCell><TableCell>{s.country || "-"}</TableCell><TableCell>{s.owner || "-"}</TableCell>
            <TableCell><Chip size="small" {...SUPPLIER_CHIP[s.status]} /></TableCell>
            <TableCell>{s.messages.length ? s.messages.join(" ") : "None"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function Licences({ data }) {
  if (!data.routes.length) return <Typography color="text.secondary">Licence routes appear once classification and destinations are approved.</Typography>;
  return (
    <Stack spacing={2}>
      {data.submitBy && (
        <Alert severity={data.daysToSubmitBy < 0 ? "error" : data.daysToSubmitBy < 30 ? "warning" : "info"}>
          Latest date to submit the licence application: <strong>{formatDate(data.submitBy)}</strong> ({daysText(data.daysToSubmitBy)}) for first delivery {formatDate(data.firstDelivery)}.
          Lead times are planning assumptions, not authority commitments.
        </Alert>
      )}
      <Table size="small">
        <TableHead><TableRow><TableCell>Destination</TableCell><TableCell>Licence needed</TableCell><TableCell>Authority</TableCell><TableCell>Lead time</TableCell><TableCell>Basis</TableCell></TableRow></TableHead>
        <TableBody>
          {data.routes.map((r) => (
            <TableRow key={r.destination}>
              <TableCell>{r.destination}</TableCell>
              <TableCell>{r.blocked ? <Chip size="small" color="error" label={r.licence} /> : r.licence}</TableCell>
              <TableCell>{r.authority || "-"}</TableCell><TableCell>{r.leadDays ? `${r.leadDays} days` : "-"}</TableCell><TableCell>{r.basis}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Stack>
  );
}

function Activity({ rows }) {
  return (
    <Stack spacing={1}>
      {rows.map((a, index) => (
        a.level
          ? <Alert key={index} severity={a.level === "red" ? "error" : "warning"} sx={{ py: 0 }}>
              <strong>{formatDateTime(a.at)}</strong> | {a.actor} | {a.text}
            </Alert>
          : <Typography key={index} variant="body2" sx={{ px: 2 }}><strong>{formatDateTime(a.at)}</strong> | {a.actor} | {a.text}</Typography>
      ))}
    </Stack>
  );
}

export function RfpStatus({ tender, tick }) {
  const load = useLoad(() => api.dossier(tender.id), [tender.id, tender.current_stage, tick]);
  const [tab, setTab] = useState(0);
  const d = load.data;
  return (
    <LoadState loading={load.loading && !d} error={load.error} onRetry={load.reload} rows={3}>
      {d && (
        <Stack spacing={2}>
          <Grid container spacing={2}>
            <Grid size={{ xs: 6, md: 3 }}><Stat label="Where it is" value={d.stageLabel} detail={`${d.daysInStage} day(s) in this stage`} /></Grid>
            <Grid size={{ xs: 6, md: 3 }}>
              <Stat label="Response deadline" value={formatDate(d.dueAt)} detail={daysText(d.daysToDue)} color={deadlineColor(d.daysToDue)} />
            </Grid>
            <Grid size={{ xs: 12, md: 3 }}>
              <Stat label="Next step" value={d.next.text} color="primary"
                detail={d.next.owner ? `Owner: ${d.next.owner}${d.next.daysLeft != null ? ` | ${daysText(d.next.daysLeft)}` : ""}${d.next.more ? ` | +${d.next.more} more` : ""}` : undefined} />
            </Grid>
            <Grid size={{ xs: 6, md: 3 }}>
              <Stat label="Red flags" value={`${d.counts.red} red, ${d.counts.amber} amber`}
                detail={d.estimatedValue ? `Value ${formatMoney(d.estimatedValue, d.currency)}` : undefined}
                color={d.counts.red ? "error" : d.counts.amber ? "warning" : "success"} />
            </Grid>
          </Grid>

          <Paper variant="outlined" sx={{ p: 2, overflowX: "auto" }}>
            <Stepper activeStep={d.timeline.findIndex((s) => s.state === "current")} alternativeLabel sx={{ minWidth: 720 }}>
              {d.timeline.map((s) => (
                <Step key={s.code} completed={s.state === "done"}>
                  <StepLabel optional={s.enteredAt ? <Typography variant="caption">{formatDate(s.enteredAt)}</Typography> : null}>{s.label}</StepLabel>
                </Step>
              ))}
            </Stepper>
          </Paper>

          <Card>
            <CardContent>
              <Typography variant="h6" gutterBottom>Flags to clear before this RFP can move on</Typography>
              {d.flags.length === 0 && <Alert severity="success">No red or amber flags at this stage.</Alert>}
              <Stack spacing={1}>
                {d.flags.map((f, index) => (
                  <Alert key={index} severity={f.level === "red" ? "error" : "warning"}>
                    {f.message} <Typography component="span" variant="caption">({f.stage}, owner: {f.owner})</Typography>
                  </Alert>
                ))}
              </Stack>
            </CardContent>
          </Card>

          <Card>
            <CardContent>
              <Tabs value={tab} onChange={(_, value) => setTab(value)} sx={{ mb: 2 }} variant="scrollable">
                <Tab label="Compliance checklist" /><Tab label={`Suppliers (${d.suppliers.length})`} />
                                <Tab label={`Licences (${d.licences.routes.length})`} /><Tab label="Audit trail" />
              </Tabs>
              {tab === 0 && <Checklist items={d.checklist} />}
              {tab === 1 && <Suppliers rows={d.suppliers} />}
              {tab === 2 && <Licences data={d.licences} />}
              {tab === 3 && <Activity rows={d.activity} />}
              <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 2 }}>
                Checks are rule based from the decision register and bid inputs. Reference data is dated {d.referenceAsOf}; sanctions screening covers the EU list only.
                A clear result is not a legal finding.
              </Typography>
            </CardContent>
          </Card>
        </Stack>
      )}
    </LoadState>
  );
}
