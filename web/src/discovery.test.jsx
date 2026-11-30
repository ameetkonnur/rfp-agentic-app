import { renderToStaticMarkup } from "react-dom/server";
import { StaticRouter } from "react-router-dom/server";
import { afterEach, expect, it, vi } from "vitest";

import { api } from "./api.js";
import { DemoRoleProvider } from "./demoRoles.jsx";
import { Candidates } from "./pages/Stage.jsx";
import { useLoad } from "./useLoad.js";

vi.mock("./useLoad.js", () => ({ useLoad: vi.fn() }));
afterEach(() => vi.unstubAllGlobals());

function renderCandidates(items) {
  vi.stubGlobal("window", { location: { origin: "https://portal.example" } });
  useLoad.mockImplementation((loader) => ({
    data: loader === api.candidates ? { items } : { sources: [], nato_simulated: false },
    loading: false, error: null, reload: () => {},
  }));
  return renderToStaticMarkup(<StaticRouter><DemoRoleProvider initialRole="bid_director"><Candidates /></DemoRoleProvider></StaticRouter>);
}

it("keeps unscored notices out of human review and does not show a fake score or confirmation button", () => {
  const markup = renderCandidates([{ id: "waiting", title: "Saved notice", externalReference: "FTS-waiting",
    triage: { route: "pending-ai", reason: "Waiting for AI review." }, relevance: {} }]);
  expect(markup).toContain("Waiting for AI review (1)");
  expect(markup).toContain("Saved notice");
  expect(markup).not.toContain("% discovery match");
  expect(markup).not.toContain("Confirm into Intake");
});

it("shows uncertain notices for review and the AI reason for excluded notices", () => {
  const markup = renderCandidates([
    { id: "unsure", title: "Scope needs checking", externalReference: "TED-unsure", triage: { route: "needs-review" },
      relevance: { classification: "uncertain", score: 0.1, reasons: ["Delivery scope missing"] } },
    { id: "excluded", title: "Park maintenance", externalReference: "FTS-park", triage: { route: "excluded", reason: "Not a match" },
      relevance: { classification: "irrelevant", score: 0.05, reasons: ["Only groundskeeping is being purchased"] } },
  ]);
  expect(markup).toContain("Confirm into Intake");
  expect(markup).toContain("Delivery scope missing");
  expect(markup).toContain("Outside the work queue (1)");
  expect(markup).toContain("AI: Only groundskeeping is being purchased");
});
