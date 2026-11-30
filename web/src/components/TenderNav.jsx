import { Box, Button, Stack, Typography } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";

import { TENDER_PAGES, tenderPath } from "../routes.js";
import { nextStage, STAGE_GUIDE, stageGuide } from "../stageGuide.js";

export function TenderNav({ id, current = "" }) {
  const stages = STAGE_GUIDE.filter((guide) => TENDER_PAGES.some((page) => page.path === guide.id));
  const supporting = TENDER_PAGES.filter((page) => !stageGuide(page.path));
  const selected = stageGuide(current);
  const next = nextStage(current);
  const pageLink = (path, label) => (
    <Button size="small" component={RouterLink} to={tenderPath(id, path)}
      variant={current === path ? "contained" : "outlined"} aria-current={current === path ? "page" : undefined}>
      {label}
    </Button>
  );

  return (
    <Stack spacing={2}>
      <Stack component="nav" aria-label="Tender pages" spacing={1}>
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
          {pageLink("", "Overview")}
          {supporting.map((page) => <Box key={page.path}>{pageLink(page.path, page.label)}</Box>)}
        </Stack>
        <Typography variant="caption" color="text.secondary">Decision pages, in stage order</Typography>
        <Stack component="ol" role="list" direction="row" spacing={1} useFlexGap flexWrap="wrap" sx={{ listStyle: "none", m: 0, p: 0 }}>
          {stages.map((guide) => (
            <Box component="li" key={guide.id}>{pageLink(guide.id, `${guide.number}. ${guide.label}`)}</Box>
          ))}
        </Stack>
      </Stack>
      {selected && (
        <Box>
          <Typography variant="body2">{selected.action}</Typography>
          <Typography variant="body2" color="text.secondary">
            <strong>When this is the current stage{next ? `, to move to ${next.label}` : ""}:</strong> {selected.gate}
          </Typography>
        </Box>
      )}
    </Stack>
  );
}
