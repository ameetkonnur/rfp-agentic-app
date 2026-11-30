import { renderToStaticMarkup } from "react-dom/server";
import { StaticRouter } from "react-router-dom/server";
import { expect, it, vi } from "vitest";

import { DemoRoleProvider } from "./demoRoles.jsx";
import Tracker from "./pages/Tracker.jsx";
import { sortTrackerRows } from "./trackerSort.js";
import { useLoad } from "./useLoad.js";

vi.mock("./useLoad.js", () => ({ useLoad: vi.fn() }));
const rows = [
  { id: "a", currency: "SEK", estimatedValue: 9, dueAt: "2030-07-02", compliance: { status: "high" }, exportRisk: { status: "clear" } },
  { id: "b", currency: "EUR", estimatedValue: null, dueAt: "2030-07-01", compliance: { status: "attention" }, exportRisk: { status: "high", submitBy: "2030-05-01" } },
  { id: "c", currency: "EUR", estimatedValue: 0, dueAt: "2030-07-04", exportRisk: { submitBy: "2030-04-15" } },
  { id: "d", currency: "EUR", estimatedValue: 8, dueAt: "2030-07-03" },
];

it("ranks the selected risk, actual bid deadline or planned licence date independently", () => {
  const ids = (key, order) => sortTrackerRows(rows, key, order).map(r => r.id);
  expect(ids("compliance", "risk")[0]).toBe("a");
  expect(ids("exportRisk", "risk")[0]).toBe("b");
  expect(ids("exportRisk", "deadline")).toEqual(["b", "a", "d", "c"]);
  expect(ids("exportRisk", "licence")).toEqual(["c", "b", "a", "d"]);
});

it("sorts stated values highest first within currency, with zero before unstated values", () => {
  expect(sortTrackerRows(rows, "compliance", "value").map(r => r.id)).toEqual(["d", "c", "a", "b"]);
});

it("shows each officer's risks, the two distinct dates, and a working Intake link", () => {
  const row = { ...rows[0], stage: "licensing", stageLabel: "Licence plan", title: "Test tender", counts: { red: 1, amber: 0 },
    daysInStage: 1, daysToDue: 10, next: { text: "Check permission", owner: "Export-licence officer" },
    compliance: { status: "high", issues: [{ message: "Missing clearance." }] },
    exportRisk: { status: "attention", issues: [{ message: "Supplier permission missing." }], submitBy: "2030-06-15", planStatus: "pending" } };
  useLoad.mockReturnValue({ data: { tenders: [row, { ...row, id: "new", stage: "intake", stageLabel: "Intake",
    compliance: { status: "not-assessed" }, exportRisk: { status: "not-assessed" } }] } });
  const render = (role, url = "/tracker") => renderToStaticMarkup(<StaticRouter location={url}>
    <DemoRoleProvider initialRole={role}><Tracker /></DemoRoleProvider></StaticRouter>);
  const compliance = render("export_control_officer");
  expect(compliance).toContain("Missing clearance.");
  expect(compliance).toContain('href="/tender/new/history"');
  expect(compliance).not.toContain('href="/tender/new/pack"');
  for (const result of [render("export_licence_officer"), render("export_control_officer", "/tracker?view=export")]) {
    expect(result).toContain("Supplier permission missing.");
    expect(result).not.toContain("Missing clearance.");
    expect(result).toContain("Bid submission deadline");
    expect(result).toContain("2030-06-15");
    expect(result).toContain('href="/tender/a/licensing"');
  }
});
