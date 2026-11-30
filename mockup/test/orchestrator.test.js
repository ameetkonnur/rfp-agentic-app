import assert from "node:assert/strict";
import test from "node:test";

import { components, suppliers, tenders } from "../src/data.js";
import { BidComplianceOrchestrator } from "../src/orchestrator.js";

const baseInput = {
  tender: tenders["EDIP-ISR-2027"],
  deadline: "2027-09-30",
  component: components["sensor-suite"],
  supplier: suppliers["nordic-cleared"]
};

test("starts with three independent screening results and an officer gate", () => {
  const orchestrator = new BidComplianceOrchestrator();
  const snapshot = orchestrator.start(baseInput);

  assert.equal(snapshot.results.length, 3);
  assert.equal(snapshot.gates[0].id, "export-officer");
  assert.equal(snapshot.pack.submissionStatus, "draft only");
});

test("requires classification approval before creating the licence plan", () => {
  const orchestrator = new BidComplianceOrchestrator();
  orchestrator.start(baseInput);
  const snapshot = orchestrator.continue();

  assert.equal(snapshot.results[3].status, "blocked");
  assert.match(snapshot.results[3].summary, /Waiting for export-control/);
});

test("produces a low-risk pack only after both mandatory approvals", () => {
  const orchestrator = new BidComplianceOrchestrator();
  orchestrator.start(baseInput);
  orchestrator.approve("export-officer");
  const snapshot = orchestrator.approve("bid-director");

  assert.equal(snapshot.results.length, 5);
  assert.equal(snapshot.results[3].status, "complete");
  assert.equal(snapshot.results[4].status, "complete");
  assert.equal(snapshot.pack.submissionStatus, "approved for submission");
  assert.equal(snapshot.pack.risk, "low");
});

test("keeps a supplier with origin conflict on hold until officer release", () => {
  const orchestrator = new BidComplianceOrchestrator();
  orchestrator.start({
    ...baseInput,
    supplier: suppliers["restricted-origin"]
  });
  let snapshot = orchestrator.approve("export-officer");

  assert.equal(snapshot.results[2].status, "blocked");
  assert.equal(snapshot.pack.risk, "high");

  snapshot = orchestrator.approve("supplier-release");
  assert.equal(snapshot.results[2].status, "complete");
});
