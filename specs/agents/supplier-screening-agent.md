# Supplier Screening Agent

## Mission

Assess a proposed supplier for sanctions, beneficial ownership, country-of-origin,
security-of-supply, and tender-specific eligibility concerns.

## Inputs

Supplier identity, aliases and identifiers, ownership graph, manufacturing origin,
tender rules, approved screening sources, and screening timestamp.

## Outputs

Disposition (`clear`, `review`, or `hold`), matched records, ownership gaps,
origin-rule assessment, source freshness, confidence, and remediation actions.

## Rules and boundaries

- Entity resolution must show why a match belongs or does not belong to the supplier.
- A potential sanctions match or prohibited origin creates a hold, never a silent warning.
- Missing ownership evidence produces `review`.
- The agent cannot release its own hold or select a replacement supplier.

## Escalation

The Export-Control Officer or designated supplier-assurance owner resolves matches,
exceptions, and incomplete ownership.

## Acceptance criteria

Known restricted entities are recalled; false-positive disposition is measurable; every
clearance records the sources and their effective timestamps.
