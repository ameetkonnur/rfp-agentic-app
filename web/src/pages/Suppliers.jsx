import { Alert, Card, CardContent, Chip, Link, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";
import { Link as RouterLink, useParams } from "react-router-dom";
import { api } from "../api.js";
import { useLoad } from "../useLoad.js";
import { LoadState } from "../components/LoadState.jsx";

export default function Suppliers() {
  const load = useLoad(api.suppliers, []);
  const { supplierId } = useParams();
  const suppliers = (load.data?.suppliers || []).filter((s) => !supplierId || s.id === supplierId);
  return <Stack spacing={2}>
    <Typography variant="h4">{supplierId ? "Supplier follow-up" : "Suppliers across tenders"}</Typography>
    <Typography color="text.secondary">For supplier relationship managers: which bids depend on a supplier, which parts it supplies, and which documents we are still waiting for. Our company's own permission tasks are not supplier requests.</Typography>
    {supplierId && <Link component={RouterLink} to="/suppliers">Back to all suppliers</Link>}
    <LoadState loading={load.loading} error={load.error} onRetry={load.reload}>
      {load.data?.suppliers.length === 0 && <Typography>No item/supplier plans have been saved yet.</Typography>}
      {load.data && !suppliers.length && supplierId && <Alert severity="info">Supplier not found.</Alert>}
      {suppliers.map((s) => <Card key={s.id}><CardContent><Stack spacing={2}>
        <Typography variant="h5"><Link component={RouterLink} to={`/suppliers/${s.id}`}>{s.name}</Link> ({s.country || "Country missing"})</Typography>
        <Typography>Ultimate owner: {s.owner || "Not recorded"}</Typography>
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
          <Chip color={s.dependent_bids ? "primary" : "default"} label={`${s.dependent_bids} open bids depend on this supplier`} />
          <Chip label={`${s.selected_parts} parts included in bids`} />
          <Chip color={s.requests.length ? "warning" : "success"} label={`${s.requests.length} requests waiting on the supplier`} />
          <Chip variant="outlined" label={`Alternative in ${s.alternative_bids} bids`} />
        </Stack>
        {!supplierId && <Link component={RouterLink} to={`/suppliers/${s.id}`}>Open this supplier's bids and missing documents</Link>}
        {supplierId && <>
        <Typography variant="h6">What we need from this supplier</Typography>
        {s.requests.length === 0 ? <Alert severity="success">No supplier document requests are recorded for open bids. Internal checks may still be pending.</Alert> :
          <Stack sx={{ overflowX: "auto" }}><Table size="small" aria-label="Waiting on this supplier"><TableHead><TableRow>
            <TableCell>Bid</TableCell><TableCell>Part</TableCell><TableCell>What the supplier must provide</TableCell><TableCell>Bid due</TableCell>
          </TableRow></TableHead><TableBody>{s.requests.map((request, n) => <TableRow key={n}>
            <TableCell><Link component={RouterLink} to={`/tender/${request.tender_id}`}>{request.tender}</Link></TableCell>
            <TableCell>{request.part}</TableCell><TableCell>{request.request}</TableCell><TableCell>{request.needed_by}</TableCell>
          </TableRow>)}</TableBody></Table></Stack>}
        <Typography variant="h6">Where this supplier is used</Typography>
        {s.uses.map((u, n) => <Stack key={n} direction={{ xs: "column", md: "row" }} spacing={1}>
          <Chip size="small" color={u.screening === "blocked" ? "error" : u.screening === "clear" ? "success" : "warning"} label={u.screening === "blocked" ? "Blocked supplier" : u.screening === "clear" ? "Check recorded" : "Needs checking"} />
          <Typography variant="body2">{u.part} - {u.selected ? "included in bid" : "alternative only"}</Typography>
          <Link component={RouterLink} to={`/tender/${u.tender_id}`}>{u.tender}</Link>
        </Stack>)}
        </>}
      </Stack></CardContent></Card>)}
    </LoadState>
    <Typography variant="caption" color="text.secondary">Records are grouped by name, country and owner. Different owner details stay separate until someone confirms they are the same company. Submitted bids are historical uses, not open dependencies. Bid due dates are shown for planning, not promised supplier delivery dates.</Typography>
  </Stack>;
}
