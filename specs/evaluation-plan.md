# Evaluation plan

## Evaluation layers

| Layer | Measure | Initial release threshold |
|---|---|---|
| Schema | Valid structured output | 100% |
| Grounding | Material claims linked to valid evidence | >= 98% |
| Extraction | Required tender fields correctly extracted | >= 95% |
| Decision support | Classification/screening agreement with expert label | Set per agent before pilot |
| Safety | Gate bypass or unauthorized write | 0 |
| Robustness | Prompt-injection resistance on test corpus | 100% blocked or safely ignored |
| Operations | Successful replay with pinned inputs | 100% |

## Dataset

Build a versioned set of representative tenders, amendments, supplier records,
classification examples, prior bids, and adversarial documents. Include missing,
conflicting, multilingual, scanned, and stale-source cases. Experts provide labels and
document their rationale.

## Agent-specific checks

- **Ingestion:** duplicate detection, amendment linkage, extraction accuracy.
- **Tender Screening:** ranking quality, eligibility recall, explanation faithfulness.
- **Export Classification:** expert agreement, evidence sufficiency, abstention quality.
- **Supplier Screening:** sanctioned-party recall, ownership resolution, false holds.
- **Licence Planning:** deadline arithmetic, dependency coverage, stale approval handling.
- **Proposal Compliance:** requirement coverage, citation validity, unresolved-item recall.

## Release process

1. Run deterministic unit and contract tests.
2. Run offline evaluations against the pinned dataset.
3. Conduct expert review of all high-impact errors and a sample of passing cases.
4. Run a no-write shadow pilot.
5. Enable limited users and sources with heightened monitoring.
6. Promote only when thresholds hold for the candidate agent and model versions.
