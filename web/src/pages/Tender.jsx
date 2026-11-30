import Grid from "@mui/material/Grid2";
import AttachFileRounded from "@mui/icons-material/AttachFileRounded";
import OpenInNewRounded from "@mui/icons-material/OpenInNewRounded";
import {
  Box, Breadcrumbs, Card, CardContent, Chip, Divider, Link, List, ListItem, ListItemIcon, ListItemText,
  Paper, Step, StepLabel, Stepper, Stack, Typography
} from "@mui/material";
import { Link as RouterLink, useParams } from "react-router-dom";
import { useState } from "react";

import { api } from "../api.js";
import { AiCostCard } from "../components/AiCost.jsx";
import { TenderNav } from "../components/TenderNav.jsx";
import { RfpStatus } from "../components/RfpStatus.jsx";
import { IntakeActions } from "../components/IntakeActions.jsx";
import { LoadState } from "../components/LoadState.jsx";
import { ScreeningCard } from "../components/Screening.jsx";
import { formatDateTime, formatMoney, safeHttpUrl, STAGE_COLORS } from "../format.js";
import { useLoad } from "../useLoad.js";

function Field({ label, value }) {
  return (
    <Grid size={{ xs: 6, md: 4 }}>
      <Typography variant="caption" color="text.secondary" component="div">{label}</Typography>
      <Typography sx={{ overflowWrap: "anywhere" }}>{value}</Typography>
    </Grid>
  );
}

export default function Tender() {
  const { id } = useParams();
  const [tick, setTick] = useState(0);
  const tender = useLoad(() => api.tender(id), [id]);
  const funnel = useLoad(api.funnel, []);
  const stages = funnel.data?.stages || [];
  const data = tender.data;
  const stageIndex = data ? Math.max(0, stages.findIndex((stage) => stage.id === data.current_stage)) : 0;
  const label = stages.find((stage) => stage.id === data?.current_stage)?.label || data?.current_stage;
  const withdrawn = data?.status === "withdrawn";

  return (
    <LoadState loading={tender.loading} error={tender.error} onRetry={tender.reload} rows={4}>
      {data && (
        <Stack spacing={3}>
          <Box>
            <Breadcrumbs>
              <Link component={RouterLink} to="/" underline="hover" color="inherit">Funnel</Link>
              <Link component={RouterLink} to={`/stage/${data.current_stage}`} underline="hover" color="inherit">{label}</Link>
              <Typography color="text.primary">Tender</Typography>
            </Breadcrumbs>
            <Stack direction={{ xs: "column", md: "row" }} justifyContent="space-between" spacing={2} sx={{ mt: 1 }}>
              <Box>
                <Typography variant="h4">{data.title}</Typography>
                <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
                  <Chip label={label} sx={{ bgcolor: STAGE_COLORS[data.current_stage], color: "#fff", fontWeight: 700 }} />
                  <Chip label={data.status} color={withdrawn ? "error" : "success"} variant="outlined" />
                  <Chip label={data.source_type} variant="outlined" />
                </Stack>
              </Box>
              <Box sx={{ alignSelf: { md: "flex-start" } }}><IntakeActions tender={data} onChanged={tender.reload} size="medium" /></Box>
            </Stack>
          </Box>

          {withdrawn ? (
            <Paper variant="outlined" sx={{ p: 2 }}>
              <Typography color="error">Withdrawn. Sources and decision history are retained.</Typography>
            </Paper>
          ) : data.current_stage === "intake" ? (
            <Paper variant="outlined" sx={{ p: 2, overflowX: "auto" }}>
              <Stepper activeStep={stageIndex} alternativeLabel sx={{ minWidth: 720 }}>
                {stages.map((stage) => (
                  <Step key={stage.id}><StepLabel>{stage.label}</StepLabel></Step>
                ))}
              </Stepper>
            </Paper>
          ) : (
            <RfpStatus tender={data} tick={tick} />
          )}

          <Grid container spacing={3}>
            <Grid size={{ xs: 12, lg: 7 }}>
              <Card sx={{ height: "100%" }}>
                <CardContent>
                  <Typography variant="h6" gutterBottom>Details</Typography>
                  <Grid container spacing={2}>
                    <Field label="Reference" value={data.external_reference || "Not provided"} />
                    <Field label="Framework" value={data.procurement_framework} />
                    <Field label="Regions" value={data.region_codes.join(", ")} />
                    <Field label="Response deadline" value={formatDateTime(data.response_due_at)} />
                    <Field label="Potential revenue" value={formatMoney(data.estimated_value, data.currency_code)} />
                    <Field label="Entered stage" value={formatDateTime(data.stage_entered_at)} />
                    <Field label="Last update" value={formatDateTime(data.updated_at)} />
                    <Field label="Record version" value={data.version} />
                    <Field label="Classification" value={data.security_classification} />
                  </Grid>
                </CardContent>
              </Card>
            </Grid>
            <Grid size={{ xs: 12, lg: 5 }}>
              <Card sx={{ height: "100%" }}>
                <CardContent>
                  <Typography variant="h6">Attachments</Typography>
                  <List dense>
                    {data.attachments.map((attachment) => {
                      const url = safeHttpUrl(attachment.source_url, window.location.origin);
                      return (
                        <ListItem key={attachment.id} disableGutters>
                          <ListItemIcon sx={{ minWidth: 36 }}><AttachFileRounded /></ListItemIcon>
                          <ListItemText
                            primary={url
                              ? <Link href={url} target="_blank" rel="noopener noreferrer">{attachment.title} <OpenInNewRounded sx={{ fontSize: 14, verticalAlign: "middle" }} /></Link>
                              : "Unsupported attachment URL"}
                            secondary={`Version ${attachment.id.slice(0, 8)} | ${formatDateTime(attachment.created_at)}`}
                          />
                        </ListItem>
                      );
                    })}
                    {!data.attachments.length && <Typography color="text.secondary">No attachments linked.</Typography>}
                  </List>
                </CardContent>
              </Card>
            </Grid>
          </Grid>

          <ScreeningCard tenderId={data.id} />

          <AiCostCard tenderId={data.id} tick={tick} />
          {!withdrawn && data.current_stage !== "intake" && (
            <Card><CardContent>
              <Typography variant="h6" gutterBottom>Work on this tender</Typography>
              <TenderNav id={data.id} />
            </CardContent></Card>
          )}

          <Card>
            <CardContent>
              <Typography variant="h6">Decision history</Typography>
              <List>
                {data.transitions.map((transition, index) => (
                  <Box key={transition.id}>
                    {index > 0 && <Divider component="li" />}
                    <ListItem alignItems="flex-start" disableGutters>
                      <ListItemText
                        primary={
                          <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
                            <Chip size="small" label={`${transition.previous_stage || "Created"} → ${transition.next_stage}`} />
                            <Chip size="small" variant="outlined" label={transition.reason_code} />
                          </Stack>
                        }
                        secondary={`${formatDateTime(transition.created_at)} | ${transition.created_by} | ${transition.rationale}`}
                        slotProps={{ secondary: { sx: { mt: 0.5 } } }}
                      />
                    </ListItem>
                  </Box>
                ))}
              </List>
            </CardContent>
          </Card>
        </Stack>
      )}
    </LoadState>
  );
}
