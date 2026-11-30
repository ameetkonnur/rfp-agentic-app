import { Alert, Breadcrumbs, Button, Link, Stack, Typography } from "@mui/material";
import { Link as RouterLink, useParams } from "react-router-dom";

import { api } from "../api.js";
import { BidDecisions } from "../components/BidDecisions.jsx";
import { LoadState } from "../components/LoadState.jsx";
import { TenderNav } from "../components/TenderNav.jsx";
import { TENDER_PAGES, tenderPath } from "../routes.js";
import { useLoad } from "../useLoad.js";

export default function TenderStage() {
  const { id, stage } = useParams();
  const tender = useLoad(() => api.tender(id), [id]);
  const page = TENDER_PAGES.find((p) => p.path === stage);
  const data = tender.data;
  return (
    <LoadState loading={tender.loading} error={tender.error} onRetry={tender.reload} rows={4}>
      {data && (
        <Stack spacing={3}>
          <Breadcrumbs>
            <Link component={RouterLink} to="/" underline="hover" color="inherit">Funnel</Link>
            <Link component={RouterLink} to={tenderPath(id)} underline="hover" color="inherit">{data.title}</Link>
            <Typography color="text.primary">{page?.label || stage}</Typography>
          </Breadcrumbs>
          <TenderNav id={id} current={stage} />
          <Alert severity="info" action={<Button component={RouterLink} to={tenderPath(id)}>Open tender workspace</Button>}>
            Looking for a named part, supplier or proof? Use the tender workspace. These are the detailed stage decisions.
            Our delivery permission and a supplier's permission to send a part to us are different checks.
          </Alert>
          {page ? <BidDecisions tender={data} stage={stage} onChanged={tender.reload} /> : <Typography>Unknown page.</Typography>}
        </Stack>
      )}
    </LoadState>
  );
}
