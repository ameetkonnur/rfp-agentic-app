import { renderToStaticMarkup } from "react-dom/server";
import { Route, Routes } from "react-router-dom";
import { StaticRouter } from "react-router-dom/server";
import { describe, expect, it } from "vitest";

import { TenderNav } from "./components/TenderNav.jsx";
import Stage from "./pages/Stage.jsx";
import { tenderWorkPath } from "./stageGuide.js";

describe("funnel navigation", () => {
  it("keeps all stage links available while the counts load", () => {
    const markup = renderToStaticMarkup(
      <StaticRouter location="/stage/licensing">
        <Routes><Route path="/stage/:stage" element={<Stage />} /></Routes>
      </StaticRouter>
    );
    expect(markup).toContain('href="/stage/intake"');
    expect(markup).toContain('href="/stage/submitted"');
    expect(markup).toMatch(/<a [^>]*aria-current="page"[^>]*href="\/stage\/licensing"/);
    expect(markup).toContain("To Proposal:");
  });

  it("identifies Proof pack as the selected page without giving it a workflow gate", () => {
    const markup = renderToStaticMarkup(
      <StaticRouter location="/tender/42/pack"><TenderNav id="42" current="pack" /></StaticRouter>
    );
    expect(markup).toMatch(/<a [^>]*aria-current="page"[^>]*href="\/tender\/42\/pack"/);
    expect(markup).toContain('href="/tender/42/approval"');
    expect(markup).not.toContain("When this is the current stage");
  });

  it("opens work pages only for stages with tender decision routes", () => {
    expect(tenderWorkPath("42", "approval")).toBe("/tender/42/approval");
    for (const stage of ["intake", "submitted", "pack", "unknown"]) {
      expect(tenderWorkPath("42", stage)).toBe("/tender/42");
    }
  });
});
