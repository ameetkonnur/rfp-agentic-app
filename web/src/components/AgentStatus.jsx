import SmartToyRounded from "@mui/icons-material/SmartToyRounded";
import { Chip, Stack, Tooltip } from "@mui/material";
import { useEffect } from "react";

import { api } from "../api.js";
import { formatDateTime } from "../format.js";
import { useLoad } from "../useLoad.js";

const REFRESH_MS = 30000;

function AgentChip({ name, state }) {
  const failing = Boolean(state.last_error);
  const label = state.enabled
    ? `${name} agent running · every ${Math.round(state.interval_seconds / 60) || 1} min`
    : `${name} agent on demand`;
  const detail = state.last_run_at ? `Last run ${formatDateTime(state.last_run_at)}` : "No run yet";
  return (
    <Tooltip title={failing ? `${detail}. Last error: ${state.last_error}` : detail}>
      <Chip
        icon={<SmartToyRounded />} label={label} size="small" color={failing ? "warning" : "default"}
        sx={{ bgcolor: "rgba(255,255,255,0.18)", color: "#fff", "& .MuiChip-icon": { color: "#fff" } }}
      />
    </Tooltip>
  );
}

export function AgentStatus() {
  const { data, error, reload } = useLoad(api.agentsStatus, []);
  useEffect(() => {
    const timer = setInterval(reload, REFRESH_MS);
    return () => clearInterval(timer);
  }, [reload]);

  if (error || !data) return null;
  return (
    <Stack direction="row" spacing={1} sx={{ display: { xs: "none", md: "flex" } }}>
      <AgentChip name="Intake" state={data.ingestion} />
      <AgentChip name="Screening" state={data.screening} />
      {data.bidflow && <AgentChip name="Bid compliance" state={data.bidflow} />}
    </Stack>
  );
}
