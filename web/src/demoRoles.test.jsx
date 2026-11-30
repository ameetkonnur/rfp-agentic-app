import { renderToStaticMarkup } from "react-dom/server";
import { StaticRouter } from "react-router-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "./App.jsx";
import { Decision } from "./components/BidDecisions.jsx";
import { IntakeActions } from "./components/IntakeActions.jsx";
import { canAdvance, demoPersona, DemoRoleProvider, DemoRoleSelector, hasPermission, RoleAccess } from "./demoRoles.jsx";
import { Queue } from "./pages/Approvals.jsx";
import { TenderLayerAi } from "./pages/Pack.jsx";
import Stage from "./pages/Stage.jsx";
import { Route, Routes } from "react-router-dom";

const item = { code: "classification", title: "Classify product", role: "export_control_officer", roleLabel: "Export-control officer",
  stage: "compliance", status: "proposed", applies: true, impacts: [], regulations: [], depends_on: [] };
const renderRole = (role, children) => renderToStaticMarkup(<DemoRoleProvider initialRole={role}>{children}</DemoRoleProvider>);

afterEach(() => vi.unstubAllGlobals());

describe("demo role screens", () => {
  it.each(["viewer", "administrator", "bid_director"])("keeps %s from acting on the officer's decisions, including not-applicable ones", (role) => {
    for (const status of ["proposed", "na", "approved"]) {
      const markup = renderToStaticMarkup(<Decision item={{ ...item, status }} actor={demoPersona(role)} act={() => {}} />);
      expect(markup).not.toContain(">Approve<");
      expect(markup).not.toContain(">Reject<");
      expect(markup).not.toContain("Mark as applicable");
      expect(markup).not.toContain("Re-open");
      expect(markup).not.toContain("<input");
    }
  });

  it("lets the decision owner approve, reopen and mark a decision applicable", () => {
    const actor = demoPersona("export_control_officer");
    const render = (status) => renderToStaticMarkup(<Decision item={{ ...item, status }} actor={actor} act={() => {}} />);
    expect(render("proposed")).toContain(">Approve<");
    expect(render("na")).toContain("Mark as applicable");
    expect(render("approved")).toContain("Re-open");
  });

  it("keeps intake actions with the director", () => {
    const tender = { id: "42", current_stage: "intake", status: "active", version: 1 };
    expect(renderRole("bid_director", <IntakeActions tender={tender} />)).toContain(">Qualify<");
    for (const role of ["export_control_officer", "administrator", "viewer"]) {
      const markup = renderRole(role, <IntakeActions tender={tender} />);
      expect(markup).not.toContain("<button");
      expect(markup).toContain("Read-only");
    }
  });

  it("keeps the intake creation dialog unavailable to other roles while showing stage navigation", () => {
    const stage = <StaticRouter location="/stage/intake"><Routes><Route path="/stage/:stage" element={<Stage />} /></Routes></StaticRouter>;
    expect(renderRole("bid_director", stage)).toContain("Add tender");
    const markup = renderRole("viewer", stage);
    expect(markup).not.toContain("Add tender</button>");
    expect(markup).toContain('href="/stage/licensing"');
  });

  it("uses only the selected approver in the queue and links to their work stage", () => {
    const tenders = [{ id: "42", title: "Fictional tender", decisions: [item, { ...item, code: "bid", title: "Director decision", role: "bid_director" }],
      gate: { stage: "compliance", canAdvance: true, next: "licensing" } }];
    const officer = renderRole("export_control_officer", <StaticRouter><Queue tenders={tenders} /></StaticRouter>);
    expect(officer).toContain("Classify product");
    expect(officer).not.toContain("Director decision");
    expect(officer).toContain('href="/tender/42/compliance"');
    expect(officer).toContain("Ready to advance");
    const director = renderRole("bid_director", <StaticRouter><Queue tenders={tenders} /></StaticRouter>);
    expect(director).toContain("Director decision");
    expect(director).not.toContain("Classify product");
    expect(director).not.toContain("Ready to advance");
    expect(renderRole("viewer", <StaticRouter><Queue tenders={tenders} /></StaticRouter>)).not.toContain("Ready to advance");
  });

  it("blocks a tool's content, not just its navigation link", () => {
    expect(renderRole("viewer", <RoleAccess permission="configuration"><div>Secret editor</div></RoleAccess>)).not.toContain("Secret editor");
    expect(renderRole("administrator", <RoleAccess permission="configuration"><div>Config editor</div></RoleAccess>)).toContain("Config editor");
    vi.stubGlobal("localStorage", { getItem: (key) => key === "bidRole" ? "viewer" : null });
    const markup = renderToStaticMarkup(<StaticRouter location="/configuration"><App /></StaticRouter>);
    expect(markup).toContain("This page is not available");
    expect(markup).not.toContain('href="/configuration"');
    expect(markup).not.toContain('href="/approvals"');
    expect(markup).not.toContain("Configuration key");
  });

  it("restores a preset name from the saved role rather than an arbitrary old name", () => {
    vi.stubGlobal("localStorage", { getItem: (key) => key === "bidRole" ? "export_control_officer" : "Old name" });
    const markup = renderToStaticMarkup(<DemoRoleProvider><DemoRoleSelector /></DemoRoleProvider>);
    expect(markup).toContain("Sam Taylor - Compliance officer");
    expect(markup).not.toContain("Old name");
  });

  it("falls back to read-only for unknown saved roles", () => {
    for (const role of ["unknown", "toString", "__proto__"]) {
      expect(demoPersona(role).role).toBe("viewer");
      expect(hasPermission({ role }, "configuration")).toBe(false);
    }
  });

  it("separates preparing the work from compliance sign-off", () => {
    expect(hasPermission(demoPersona("export_licence_officer"), "supplyPrepare")).toBe(true);
    expect(hasPermission(demoPersona("export_licence_officer"), "supplyReview")).toBe(false);
    expect(hasPermission(demoPersona("export_control_officer"), "supplyPrepare")).toBe(false);
    expect(hasPermission(demoPersona("export_control_officer"), "supplyReview")).toBe(true);
    for (const role of ["bid_director", "supplier_manager", "viewer", "administrator"]) {
      expect(hasPermission(demoPersona(role), "supplyReview")).toBe(false);
      expect(hasPermission(demoPersona(role), "supplyPrepare")).toBe(false);
    }
  });

  it("keeps tender AI settings visible but non-editable in read-only mode", () => {
    const policy = { tender: { layer3: true, layer4: false }, global: { layer3: true, layer4: true }, effective: { layer3: true, layer4: false } };
    const markup = renderToStaticMarkup(<TenderLayerAi policy={policy} readOnly />);
    expect(markup).toContain("AI enabled");
    expect(markup).not.toContain("Save tender AI permissions");
    expect(markup.match(/<input[^>]*disabled=""/g)).toHaveLength(2);
  });
});

describe("stage hand-offs", () => {
  it("assigns compliance/licensing to the officer and bid/proposal/submission to the director", () => {
    for (const stage of ["qualification", "compliance", "licensing", "proposal", "approval"]) {
      const officerOwns = ["compliance", "licensing"].includes(stage);
      expect(canAdvance(demoPersona("export_control_officer"), stage)).toBe(officerOwns);
      expect(canAdvance(demoPersona("bid_director"), stage)).toBe(!officerOwns);
      expect(canAdvance(demoPersona("administrator"), stage)).toBe(false);
      expect(canAdvance(demoPersona("viewer"), stage)).toBe(false);
    }
    for (const stage of ["intake", "submitted", "unknown", "toString"]) {
      expect(canAdvance(demoPersona("bid_director"), stage)).toBe(false);
      expect(canAdvance(demoPersona("export_control_officer"), stage)).toBe(false);
    }
  });
});
