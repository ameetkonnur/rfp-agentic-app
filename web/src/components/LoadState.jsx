import { Alert, Button, Skeleton, Stack } from "@mui/material";

export function LoadState({ loading, error, onRetry, children, rows = 3 }) {
  if (error) {
    return (
      <Alert severity="error" action={onRetry && <Button color="inherit" onClick={onRetry}>Retry</Button>}>
        {error}
      </Alert>
    );
  }
  if (loading) {
    return (
      <Stack spacing={2} aria-busy="true" aria-label="Loading">
        {Array.from({ length: rows }, (_, index) => (
          <Skeleton key={index} variant="rounded" height={96} />
        ))}
      </Stack>
    );
  }
  return children;
}
