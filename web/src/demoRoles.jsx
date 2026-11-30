import { Alert, MenuItem, TextField } from "@mui/material";
import { createContext, useContext, useState } from "react";

export const DEMO_ROLES = {
  bid_director: { label: "Bid director", name: "Alex Morgan",
    permissions: ["intake", "inputs", "buyerDocuments", "proposal", "evidence", "layers", "runAgents", "advance", "approvals", "rules", "backtest", "evaluations"] },
  export_control_officer: { label: "Compliance officer", name: "Sam Taylor",
    permissions: ["inputs", "buyerDocuments", "evidence", "layers", "runAgents", "advance", "approvals", "supplyReview"] },
  export_licence_officer: { label: "Export-licence officer", name: "Riley Chen",
    permissions: ["inputs", "buyerDocuments", "evidence", "layers", "runAgents", "supplyPrepare"] },
  supplier_manager: { label: "Supplier relationship manager", name: "Morgan Blake", permissions: [] },
  administrator: { label: "Administrator", name: "Casey Patel", permissions: ["configuration", "operations", "evaluations"] },
  viewer: { label: "Viewer", name: "Jordan Lee", permissions: [] }
};

const STAGE_OWNERS = {
  qualification: "bid_director", compliance: "export_control_officer", licensing: "export_control_officer",
  proposal: "bid_director", approval: "bid_director"
};

export function demoPersona(role) {
  const id = Object.hasOwn(DEMO_ROLES, role) ? role : "viewer";
  return { role: id, ...DEMO_ROLES[id] };
}

export function hasPermission(persona, permission) {
  return Object.hasOwn(DEMO_ROLES, persona.role) && DEMO_ROLES[persona.role].permissions.includes(permission);
}

export function stageOwner(stage) {
  return Object.hasOwn(STAGE_OWNERS, stage) ? STAGE_OWNERS[stage] : null;
}

export function canAdvance(persona, stage) {
  return hasPermission(persona, "advance") && persona.role === stageOwner(stage);
}

const DemoRoleContext = createContext({ persona: demoPersona("viewer"), selectRole: () => {} });

export function DemoRoleProvider({ children, initialRole }) {
  const [role, setRole] = useState(() => initialRole ?? (typeof localStorage === "undefined" ? "bid_director" : localStorage.getItem("bidRole") || "bid_director"));
  const persona = demoPersona(role);
  const selectRole = (id) => {
    const next = demoPersona(id);
    localStorage.setItem("bidRole", next.role);
    localStorage.setItem("bidName", next.name);
    setRole(next.role);
  };
  return <DemoRoleContext.Provider value={{ persona, selectRole }}>{children}</DemoRoleContext.Provider>;
}

export function useDemoRole() {
  const { persona, selectRole } = useContext(DemoRoleContext);
  return { persona, selectRole, can: (permission) => hasPermission(persona, permission) };
}

export function DemoRoleSelector() {
  const { persona, selectRole } = useDemoRole();
  return <TextField select size="small" value={persona.role}
    slotProps={{ htmlInput: { "aria-label": "Demo role" } }}
    onChange={(event) => selectRole(event.target.value)} sx={{
      minWidth: 245,
      "& .MuiOutlinedInput-root": { color: "inherit", bgcolor: "rgba(255,255,255,0.12)", borderRadius: 4, fontSize: 14 },
      "& .MuiOutlinedInput-notchedOutline": { borderColor: "rgba(255,255,255,0.45)" },
      "& .MuiOutlinedInput-root:hover .MuiOutlinedInput-notchedOutline": { borderColor: "rgba(255,255,255,0.8)" },
      "& .MuiOutlinedInput-root.Mui-focused .MuiOutlinedInput-notchedOutline": { borderColor: "#fff" },
      "& .MuiSelect-icon": { color: "inherit" },
      "& .MuiSelect-select": { py: 0.6 },
    }}>
    {Object.entries(DEMO_ROLES).map(([id, p]) => <MenuItem key={id} value={id}>{p.name} - {p.label}</MenuItem>)}
  </TextField>;
}

export function RoleAccess({ permission, children }) {
  const { can } = useDemoRole();
  return can(permission) ? children : <Alert severity="info">This page is not available to the selected demo role. Choose another role in the header.</Alert>;
}
