import { Button, Dialog, DialogActions, DialogContent, DialogTitle, Stack, TextField } from "@mui/material";
import { useState } from "react";

// Shared modal that collects a human rationale before a decision is recorded.
export function RationaleDialog({ open, title, confirmLabel, color = "primary", children, onClose, onSubmit }) {
  const [rationale, setRationale] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    try {
      await onSubmit(rationale.trim());
      setRationale("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onClose={busy ? undefined : onClose} fullWidth maxWidth="sm" component="form" onSubmit={submit}>
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {children}
          <TextField
            label="Decision rationale" value={rationale} required multiline minRows={2}
            onChange={(event) => setRationale(event.target.value)}
            slotProps={{ htmlInput: { maxLength: 2000 } }} autoFocus
          />
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
        <Button type="submit" variant="contained" color={color} disabled={busy || !rationale.trim()}>
          {confirmLabel}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
