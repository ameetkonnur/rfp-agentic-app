import assert from "node:assert/strict";
import test from "node:test";

import { portfolioSeed } from "../src/data.js";
import { buildDecisionBrief, calculateFitScore, TenderPortfolio } from "../src/portfolio.js";

test("supports autonomous and manual intake in the same funnel", () => {
  const portfolio = new TenderPortfolio([]);
  const autonomous = portfolio.ingestAutonomous();
  const manual = portfolio.addManual({
    title: "Manual tender",
    framework: "NATO",
    region: "NATO",
    deadline: "2028-01-01",
    valueSek: 900_000_000,
    componentKey: "secure-radio",
    supplierKey: "nordic-cleared"
  });

  assert.equal(autonomous.source, "Autonomous");
  assert.equal(manual.source, "Manual");
  assert.equal(portfolio.all().length, 2);
  assert.equal(manual.stage, "intake");
});

test("fit scoring is deterministic and bounded", () => {
  const score = calculateFitScore({
    framework: "EU EDIP",
    region: "EU",
    deadline: "2028-01-01",
    valueSek: 2_000_000_000
  });

  assert.equal(score, 96);
});

test("moves one stage at a time and records the responsible actor", () => {
  const portfolio = new TenderPortfolio(portfolioSeed);
  const intakeTender = portfolio.find("FI-BORDER-2027");
  assert.equal(intakeTender.stage, "intake");

  const scored = portfolio.runNext(intakeTender.id);
  assert.equal(scored.stage, "qualification");
  assert.equal(scored.history.at(-1).actor, "Tender Screening Agent");
  assert.ok(scored.fitScore >= 0);

  const qualified = portfolio.runNext(intakeTender.id);
  assert.equal(qualified.stage, "compliance");
});

test("does not advance a submitted tender", () => {
  const portfolio = new TenderPortfolio(portfolioSeed);
  const submitted = portfolio.runNext("BALTIC-COMMS-2028");
  assert.equal(submitted.stage, "submitted");
});

test("builds a complete and explainable decision brief", () => {
  const portfolio = new TenderPortfolio(portfolioSeed);
  const tender = portfolio.find("EDIP-ISR-2027");
  const brief = buildDecisionBrief(tender);

  assert.ok(brief.regulations.some((item) => item.name.includes("2009/81/EC")));
  assert.ok(brief.regulations.some((item) => item.name.includes("2021/821")));
  assert.ok(brief.risks.some((item) => item.area === "Schedule"));
  assert.ok(brief.precedents.some((item) => item.outcome === "Won"));
  assert.ok(brief.supplierOrigins.preferred.includes("Sweden"));
  assert.equal(brief.licence.leadDays, 75);
  assert.equal(brief.lastUpdate.by, "Export Classification Agent");
  assert.equal(brief.lastUpdate.area, "Export control");
  assert.equal(brief.timeline.publishedDate, "2026-06-15");
  assert.equal(brief.timeline.bidDeliveryDate, "2027-09-30");
  assert.equal(brief.timeline.deliveryStartDate, "2028-07-01");
  assert.equal(brief.timeline.projectDurationMonths, 60);
  assert.ok(brief.competition.candidates.some((item) => item.name === "HENSOLDT"));
  assert.match(brief.competition.assumption, /(not|none).*confirmed bidders/i);
});

test("records who updated a tender and in which area", () => {
  const portfolio = new TenderPortfolio(portfolioSeed);
  const updated = portfolio.runNext("FI-BORDER-2027");

  assert.equal(updated.lastUpdatedBy, "Tender Screening Agent");
  assert.equal(updated.lastUpdatedType, "Agent");
  assert.equal(updated.updateArea, "Fit and eligibility");
  assert.ok(updated.lastUpdatedAt);
});

test("derives indicative delivery dates and duration when the notice does not provide them", () => {
  const brief = buildDecisionBrief({
    id: "TEST",
    title: "Test secure communications tender",
    framework: "NATO",
    region: "NATO",
    source: "Manual",
    discoveredBy: "Test user",
    stage: "intake",
    fitScore: null,
    publishedDate: "2026-10-06",
    deadline: "2027-10-06",
    valueSek: 900_000_000,
    componentKey: "secure-radio",
    supplierKey: "nordic-cleared",
    updated: "Created"
  });

  assert.equal(brief.timeline.deliveryStartConfidence, "Indicative");
  assert.equal(brief.timeline.durationConfidence, "Indicative");
  assert.equal(brief.timeline.projectDurationMonths, 48);
  assert.ok(brief.competition.candidates.length > 0);
});
