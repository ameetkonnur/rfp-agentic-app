import CheckCircleRounded from "@mui/icons-material/CheckCircleRounded";
import DoNotDisturbRounded from "@mui/icons-material/DoNotDisturbRounded";
import { Button, Stack, Typography } from "@mui/material";
import { useState } from "react";

import { api } from "../api.js";
import { useNotify } from "./Notifications.jsx";
import { RationaleDialog } from "./RationaleDialog.jsx";
import { useDemoRole } from "../demoRoles.jsx";

const ACTIONS = {
  qualify: {
    title: "Send to qualification",
    confirm: "Send to qualification",
    done: "Tender moved to qualification.",
    color: "primary"
  },
  withdraw: {
    title: "Withdraw tender",
    confirm: "Withdraw",
    done: "Tender withdrawn; history retained.",
    color: "error"
  }
};

export function IntakeActions({ tender, onChanged, size = "small" }) {
  const { can } = useDemoRole();
  const [pending, setPending] = useState(null);
  const notify = useNotify();
  const canQualify = tender.current_stage === "intake";
  const discard = !["intake", "submitted"].includes(tender.current_stage);

  if (!can("intake") || tender.current_stage === "submitted" || tender.status !== "active") {
    return <Typography variant="body2" color="text.secondary">Read-only</Typography>;
  }

  const submit = async (rationale) => {
    try {
      await api.act(tender.id, { action: pending, version: tender.version, rationale });
      notify(ACTIONS[pending].done);
      setPending(null);
      await onChanged();
    } catch (error) {
      notify(error.message, "error");
    }
  };

  return (
    <>
      <Stack direction="row" spacing={1}>
        {canQualify && (
          <Button
            size={size} variant="contained" startIcon={<CheckCircleRounded />}
            onClick={() => setPending("qualify")}
          >
            Qualify
          </Button>
        )}
        <Button
          size={size} variant="outlined" color="error" startIcon={<DoNotDisturbRounded />}
          onClick={() => setPending("withdraw")}
        >
          {discard ? "Discard" : "Withdraw"}
        </Button>
      </Stack>
      <RationaleDialog
        open={Boolean(pending)} onClose={() => setPending(null)} onSubmit={submit}
        title={pending ? `${ACTIONS[pending].title}: ${tender.title}` : ""}
        confirmLabel={pending ? ACTIONS[pending].confirm : ""}
        color={pending ? ACTIONS[pending].color : "primary"}
      >
        <Typography variant="body2" color="text.secondary">
          This records a human decision and does not assign an agent fit score.
        </Typography>
      </RationaleDialog>
    </>
  );
}
