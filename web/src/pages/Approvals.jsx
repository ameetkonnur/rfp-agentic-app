import {
  Alert, Box, Chip, Paper, Stack, Tab, Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  Tabs, Tooltip, Typography
} from "@mui/material";
import { useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { api } from "../api.js";
import { STATUS_COLOR, STATUS_LABEL } from "../components/BidDecisions.jsx";
import { LoadState } from "../components/LoadState.jsx";
import { useLoad } from "../useLoad.js";
import { canAdvance, useDemoRole } from "../demoRoles.jsx";
import { tenderWorkPath } from "../stageGuide.js";

const NEEDS_ACTION = ["proposed", "held", "stale"];

function waiting(tenders, role) {
  const rows = [];
  for (const tender of tenders) {
    for (const d of tender.decisions) {
      if (d.applies && NEEDS_ACTION.includes(d.status) && (!role || d.role === role)) rows.push({ tender, decision: d });
    }
  }
  return rows;
}

export function Queue({ tenders }) {
  const { persona } = useDemoRole();
  const rows = waiting(tenders, persona.role);
  const ready = tenders.filter((t) => t.gate?.canAdvance && canAdvance(persona, t.gate.stage));
  return (
    <Stack spacing={2}>
      <Typography>Waiting for {persona.name} ({persona.label})</Typography>
      {ready.length > 0 && (
        <Alert severity="success">
          Ready to advance:{" "}
          {ready.map((t, i) => (
            <span key={t.id}>{i > 0 && ", "}<RouterLink to={tenderWorkPath(t.id, t.gate.stage)}>{t.title}</RouterLink> → {t.gate.next}</span>
          ))}
        </Alert>
      )}
      {rows.length === 0 ? (
        <Alert severity="info">Nothing is waiting for a decision.</Alert>
      ) : (
        <TableContainer component={Paper}>
          <Table size="small">
            <TableHead>
              <TableRow><TableCell>Tender</TableCell><TableCell>Decision</TableCell><TableCell>Approver</TableCell><TableCell>Status</TableCell></TableRow>
            </TableHead>
            <TableBody>
              {rows.map(({ tender, decision }) => (
                <TableRow key={`${tender.id}-${decision.code}`} hover>
                  <TableCell><RouterLink to={tenderWorkPath(tender.id, decision.stage)}>{tender.title}</RouterLink></TableCell>
                  <TableCell>{decision.title}</TableCell>
                  <TableCell>{decision.roleLabel}</TableCell>
                  <TableCell><Chip size="small" color={STATUS_COLOR[decision.status]} label={STATUS_LABEL[decision.status] || decision.status} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Stack>
  );
}

function Register({ tenders, decisions }) {
  if (tenders.length === 0) return <Alert severity="info">No tender has reached Qualification yet.</Alert>;
  return (
    <TableContainer component={Paper}>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Tender</TableCell>
            {decisions.map((d) => <TableCell key={d.code} sx={{ minWidth: 110 }}>{d.title}</TableCell>)}
          </TableRow>
        </TableHead>
        <TableBody>
          {tenders.map((t) => {
            const byCode = Object.fromEntries(t.decisions.map((d) => [d.code, d]));
            return (
              <TableRow key={t.id} hover>
                <TableCell>
                  <RouterLink to={`/tender/${t.id}`}>{t.title}</RouterLink>
                  <Typography variant="caption" component="div" color="text.secondary">{t.stage}</Typography>
                </TableCell>
                {decisions.map((d) => {
                  const item = byCode[d.code];
                  const status = item && item.applies ? item.status : "na";
                  return (
                    <TableCell key={d.code}>
                      <Tooltip title={`${d.title}: ${STATUS_LABEL[status] || status}`}>
                        <Chip size="small" color={STATUS_COLOR[status]} variant={status === "na" ? "outlined" : "filled"} label={STATUS_LABEL[status] || status} />
                      </Tooltip>
                    </TableCell>
                  );
                })}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export default function Approvals() {
  const journey = useLoad(api.journey, []);
  const catalogue = useLoad(api.catalogue, []);
  const [tab, setTab] = useState(0);
  return (
    <Stack spacing={2}>
      <Box>
        <Typography variant="h4">Approvals</Typography>
        <Typography color="text.secondary">
          What is waiting for a person across all tenders, and the status of every compliance decision per tender.
        </Typography>
      </Box>
      <Tabs value={tab} onChange={(_, value) => setTab(value)}>
        <Tab label="Waiting for approval" />
        <Tab label="Decision register" />
      </Tabs>
      <LoadState
        loading={journey.loading || catalogue.loading} error={journey.error || catalogue.error}
        onRetry={() => { journey.reload(); catalogue.reload(); }}
      >
        {journey.data && catalogue.data && (tab === 0
          ? <Queue tenders={journey.data.tenders} />
          : <Register tenders={journey.data.tenders} decisions={catalogue.data.decisions} />)}
      </LoadState>
    </Stack>
  );
}
