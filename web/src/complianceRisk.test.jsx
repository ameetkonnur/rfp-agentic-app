import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ComplianceRisk } from "./components/ComplianceRisk.jsx";

describe("compliance risk summary", () => {
  it("shows expired proof and concrete reasons, not colour alone", () => {
    const markup = renderToStaticMarkup(<ComplianceRisk value={{ status: "high", parts: 3, suppliers: 3,
      proofOnFile: 5, proofGaps: 2, issues: [{ message: "Facility clearance has expired." },
        { message: "Supplier licence statement is missing." }] }} />);
    expect(markup).toContain("High compliance risk");
    expect(markup).toContain("Facility clearance has expired.");
    expect(markup).toContain("Supplier licence statement is missing.");
    expect(markup).toContain("3 parts | 3 suppliers | 5 proofs on file | 2 proof gaps");
  });

  it("distinguishes unassessed tenders from tenders with no flagged gaps", () => {
    expect(renderToStaticMarkup(<ComplianceRisk />)).toContain("Not yet assessed");
    const markup = renderToStaticMarkup(<ComplianceRisk value={{ status: "clear", parts: 3, suppliers: 3,
      proofOnFile: 6, proofGaps: 0, issues: [] }} />);
    expect(markup).toContain("No flagged gaps");
    expect(markup).not.toContain("compliant");
  });
});
