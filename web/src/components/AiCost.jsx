import { Alert, Card, CardContent, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";

import { api } from "../api.js";
import { formatDateTime, formatUsd } from "../format.js";
import { useLoad } from "../useLoad.js";

export function AiCostTable({ data }) {
  if (!data.calls) return <Alert severity="info">No AI calls recorded yet.</Alert>;
  return (
    <Stack spacing={2}>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Stage</TableCell><TableCell align="right">Calls</TableCell><TableCell align="right">Input tokens</TableCell>
            <TableCell align="right">Output tokens</TableCell><TableCell align="right">Est. cost</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {data.byStage.map((s) => (
            <TableRow key={s.stage}>
              <TableCell sx={{ textTransform: "capitalize" }}>{s.stage}</TableCell><TableCell align="right">{s.calls}</TableCell>
              <TableCell align="right">{s.promptTokens.toLocaleString()}</TableCell>
              <TableCell align="right">{s.completionTokens.toLocaleString()}</TableCell>
              <TableCell align="right">{formatUsd(s.costUsd)}</TableCell>
            </TableRow>
          ))}
          <TableRow>
            <TableCell><strong>Total</strong></TableCell><TableCell align="right"><strong>{data.calls}</strong></TableCell>
            <TableCell align="right"><strong>{data.promptTokens.toLocaleString()}</strong></TableCell>
            <TableCell align="right"><strong>{data.completionTokens.toLocaleString()}</strong></TableCell>
            <TableCell align="right"><strong>{formatUsd(data.costUsd)}</strong></TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <Typography variant="caption" color="text.secondary">
        Estimate at ${data.pricePerMillion.input} / ${data.pricePerMillion.output} per million input / output tokens.
        Last call {formatDateTime(data.recent[0]?.created_at)}.
      </Typography>
    </Stack>
  );
}

export function AiCostCard({ tenderId, tick }) {
  const { data } = useLoad(() => api.aiUsage(tenderId), [tenderId, tick]);
  return (
    <Card>
      <CardContent>
        <Typography variant="h6" gutterBottom>AI usage and estimated cost</Typography>
        {data ? <AiCostTable data={data} /> : <Typography color="text.secondary">Loading…</Typography>}
      </CardContent>
    </Card>
  );
}
