# Bid Compliance Command Centre mockup

The portal UI now lives in `web/` (React + Material UI). This folder holds the original
in-memory simulation (`index.html`, `demo.html`), served by the API at `/simulation/`.

The original in-memory simulation remains at `demo.html`. It demonstrates a shared
tender pipeline using representative, unclassified sample data.

## Demo flow

1. Open `http://localhost:4173/demo.html` and review the simulation's portfolio KPIs,
   funnel stages, and agent control plane.
2. Select **Run autonomous intake** to simulate procurement-portal monitoring.
3. Select **Upload tender** to add a manually sourced opportunity.
4. Open a tender to review fit, regulations, precedent risks, supplier guidance,
   licence timing, competition, and accountable owner.
5. Advance the tender one controlled stage at a time through submission.

## Commands

```powershell
npm start
npm test
```

The initial simulation design is in [`data/schema.sql`](data/schema.sql), with design
notes in [`docs/data-model.md`](docs/data-model.md). The portal's executable schema is
[`../ingestion/src/ingestion_service/portal_schema.sql`](../ingestion/src/ingestion_service/portal_schema.sql).
