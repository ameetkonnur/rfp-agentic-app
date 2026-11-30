import { Box, Card, CardContent, Chip, Stack, Typography } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";

import { api } from "../api.js";
import { LoadState } from "../components/LoadState.jsx";
import { STAGE_COLORS } from "../format.js";
import { useLoad } from "../useLoad.js";

const AGENTS = {
  ingestion: "Intake agent",
  screening: "Screening agent",
  "export-classification": "Export Classification agent",
  "supplier-screening": "Supplier Screening agent",
  "licence-planning": "Licence Planning agent",
  "proposal-compliance": "Proposal Compliance agent"
};

const STAGE_NOTES = {
  intake: { agents: ["ingestion", "screening"], human: "Confirm a candidate into Qualification or dismiss it." },
  submitted: { agents: [], human: "Bid submitted. The decision trail stays in the audit log." }
};

function StageStep({ stage, index, decisions, roles }) {
  const color = STAGE_COLORS[stage.id] || "#b11f4b";
  const note = STAGE_NOTES[stage.id];
  const agents = note?.agents ?? [...new Set(decisions.map((d) => d.agent))];
  const regulations = [...new Set(decisions.flatMap((d) => d.regulations))];
  return (
    <Card sx={{ borderLeft: `6px solid ${color}` }}>
      <CardContent>
        <Stack direction="row" alignItems="center" spacing={1.5} flexWrap="wrap" useFlexGap>
          <Chip size="small" label={`Stage ${index + 1}`} sx={{ bgcolor: color, color: "#fff", fontWeight: 700 }} />
          <Typography variant="h6" component={RouterLink} to={`/stage/${stage.id}`} sx={{ color: "inherit" }}>
            {stage.label}
          </Typography>
          <Chip size="small" variant="outlined" label={`${stage.tender_count} ${stage.tender_count === 1 ? "tender" : "tenders"}`} />
        </Stack>
        {agents.length > 0 && (
          <Stack direction="row" spacing={1} sx={{ mt: 1.5 }} flexWrap="wrap" useFlexGap>
            {agents.map((agent) => <Chip key={agent} size="small" color="primary" variant="outlined" label={AGENTS[agent] || agent} />)}
          </Stack>
        )}
        {note?.human && <Typography variant="body2" sx={{ mt: 1.5 }}>{note.human}</Typography>}
        {decisions.length > 0 && (
          <Box component="ul" sx={{ m: 0, mt: 1.5, pl: 2.5 }}>
            {decisions.map((d) => (
              <li key={d.code}>
                <Typography variant="body2">
                  <strong>{d.title}</strong> – approved by {roles[d.role]}
                  {!d.mandatory && " (only when the notice triggers it)"}
                  {d.impacts.map((impact) => <Chip key={impact} size="small" variant="outlined" color="secondary" label={impact} sx={{ ml: 0.75 }} />)}
                </Typography>
              </li>
            ))}
          </Box>
        )}
        {regulations.length > 0 && (
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1.5 }}>
            Basis: {regulations.join("; ")}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}

export default function Journey() {
  const funnel = useLoad(api.funnel, []);
  const catalogue = useLoad(api.catalogue, []);
  const loading = funnel.loading || catalogue.loading;
  const error = funnel.error || catalogue.error;
  return (
    <Stack spacing={2}>
      <Box>
        <Typography variant="h4">Bid journey</Typography>
        <Typography color="text.secondary">
          One RFP, from notice to submission. Each stage names the agents that work on it, the decisions a person must
          approve before the tender moves on, and the regulation behind each decision.
        </Typography>
      </Box>
      <LoadState loading={loading} error={error} onRetry={() => { funnel.reload(); catalogue.reload(); }}>
        {funnel.data && catalogue.data && funnel.data.stages.map((stage, index) => (
          <StageStep
            key={stage.id} stage={stage} index={index} roles={catalogue.data.roles}
            decisions={catalogue.data.decisions.filter((d) => d.stage === stage.id)}
          />
        ))}
      </LoadState>
    </Stack>
  );
}
