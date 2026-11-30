import AccountTreeRounded from "@mui/icons-material/AccountTreeRounded";
import DarkModeRounded from "@mui/icons-material/DarkModeRounded";
import LightModeRounded from "@mui/icons-material/LightModeRounded";
import ScienceRounded from "@mui/icons-material/ScienceRounded";
import {
  AppBar, Box, Button, Container, CssBaseline, IconButton, Menu, MenuItem, Toolbar, Tooltip, Typography, useMediaQuery
} from "@mui/material";
import { ThemeProvider } from "@mui/material/styles";
import { useMemo, useState } from "react";
import { Link as RouterLink, Route, Routes } from "react-router-dom";

import { AgentStatus } from "./components/AgentStatus.jsx";
import { Notifications } from "./components/Notifications.jsx";
import Audit from "./pages/Audit.jsx";
import Operations from "./pages/Operations.jsx";
import Evaluations from "./pages/Evaluations.jsx";
import Approvals from "./pages/Approvals.jsx";
import Configuration from "./pages/Configuration.jsx";
import Backtest from "./pages/Backtest.jsx";
import Funnel from "./pages/Funnel.jsx";
import Journey from "./pages/Journey.jsx";
import Tracker from "./pages/Tracker.jsx";
import Rules from "./pages/Rules.jsx";
import Stage from "./pages/Stage.jsx";
import Pack from "./pages/Pack.jsx";
import Tender from "./pages/Tender.jsx";
import Workspace from "./pages/Workspace.jsx";
import Suppliers from "./pages/Suppliers.jsx";
import TenderStage from "./pages/TenderStage.jsx";
import { buildTheme } from "./theme.js";
import { DemoRoleProvider, DemoRoleSelector, RoleAccess, useDemoRole } from "./demoRoles.jsx";

function ToolMenu() {
  const { can } = useDemoRole();
  const [anchor, setAnchor] = useState(null);
  const close = () => setAnchor(null);
  return (
    <>
      <Button id="tool-menu-button" color="inherit" aria-haspopup="menu" aria-expanded={Boolean(anchor)}
        aria-controls={anchor ? "tool-menu" : undefined} onClick={(event) => setAnchor(event.currentTarget)}>Tools</Button>
      <Menu id="tool-menu" anchorEl={anchor} open={Boolean(anchor)} onClose={close}
        slotProps={{ list: { "aria-labelledby": "tool-menu-button" } }}>
        {[
          ["/tracker?view=compliance", "Compliance risk tracker"], ["/tracker?view=export", "Export control tracker"],
          ["/suppliers", "Supplier follow-up"], ["/rules", "Screening rules", "rules"], ["/backtest", "Backtest", "backtest"],
          ["/audit", "Audit"], ["/operations", "Operations", "operations"], ["/evaluations", "AI evaluation", "evaluations"]
        ].filter(([, , permission]) => !permission || can(permission)).map(([to, label]) => <MenuItem key={to} component={RouterLink} to={to} onClick={close}>{label}</MenuItem>)}
        {can("intake") && <MenuItem component="a" href="/simulation/demo.html" onClick={close}><ScienceRounded sx={{ mr: 1 }} /> Simulation</MenuItem>}
      </Menu>
    </>
  );
}

export default function App() {
  return <DemoRoleProvider><Portal /></DemoRoleProvider>;
}

function Portal() {
  const { persona, can } = useDemoRole();
  const systemDark = useMediaQuery("(prefers-color-scheme: dark)");
  const [override, setOverride] = useState(() => localStorage.getItem("portal-theme"));
  const mode = override || (systemDark ? "dark" : "light");
  const theme = useMemo(() => buildTheme(mode), [mode]);

  const toggle = () => {
    const next = mode === "dark" ? "light" : "dark";
    localStorage.setItem("portal-theme", next);
    setOverride(next);
  };

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Notifications>
        <AppBar
          position="sticky"
          elevation={0}
          sx={{ background: "linear-gradient(120deg, #6e1230 0%, #b11f4b 65%, #d94a72 100%)" }}
        >
          <Toolbar sx={{ gap: 1, flexWrap: "wrap", py: 0.5 }}>
            <AccountTreeRounded sx={{ mr: 1 }} />
            <Typography
              variant="h6" component={RouterLink} to="/"
              sx={{ color: "inherit", textDecoration: "none", flexGrow: 1 }}
            >
              Bid Compliance Portal
            </Typography>
            <AgentStatus />
            <DemoRoleSelector />
            <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 0.5 }}>
            <Button color="inherit" component={RouterLink} to="/">Bid funnel</Button>
            <Button color="inherit" component={RouterLink} to="/journey">All tenders</Button>
            {can("approvals") && <Button color="inherit" component={RouterLink} to="/approvals">My approvals</Button>}
            {can("configuration") && <Button color="inherit" component={RouterLink} to="/configuration">Configuration</Button>}
            <ToolMenu />
            <Tooltip title={mode === "dark" ? "Switch to light theme" : "Switch to dark theme"}>
              <IconButton color="inherit" onClick={toggle} aria-label="Toggle colour theme">
                {mode === "dark" ? <LightModeRounded /> : <DarkModeRounded />}
              </IconButton>
            </Tooltip>
            </Box>
          </Toolbar>
        </AppBar>
        <Container maxWidth="xl" sx={{ py: 4 }}>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>Demo persona: {persona.name} ({persona.label}). Role switching is not sign-in or a security boundary.</Typography>
          <Routes key={persona.role}>
            <Route path="/" element={<Funnel />} />
            <Route path="/stage/:stage" element={<Stage />} />
            <Route path="/tender/:id" element={<Workspace />} />
            <Route path="/tender/:id/history" element={<Tender />} />
            <Route path="/tender/:id/pack" element={<Pack />} />
            <Route path="/tender/:id/:stage" element={<TenderStage />} />
            <Route path="/tracker" element={<Tracker />} />
            <Route path="/suppliers" element={<Suppliers />} />
            <Route path="/suppliers/:supplierId" element={<Suppliers />} />
            <Route path="/journey" element={<Journey />} />
            <Route path="/approvals" element={<RoleAccess permission="approvals"><Approvals /></RoleAccess>} />
            <Route path="/rules" element={<RoleAccess permission="rules"><Rules /></RoleAccess>} />
            <Route path="/configuration" element={<RoleAccess permission="configuration"><Configuration /></RoleAccess>} />
            <Route path="/backtest" element={<RoleAccess permission="backtest"><Backtest /></RoleAccess>} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/operations" element={<RoleAccess permission="operations"><Operations /></RoleAccess>} />
            <Route path="/evaluations" element={<RoleAccess permission="evaluations"><Evaluations /></RoleAccess>} />
            <Route path="*" element={<Funnel />} />
          </Routes>
        </Container>
        <Box component="footer" sx={{ py: 3, textAlign: "center", color: "text.secondary" }}>
          <Typography variant="caption">
            Unclassified demo only. Role-based screens demonstrate hand-offs; no regulated approvals are granted here.
          </Typography>
        </Box>
      </Notifications>
    </ThemeProvider>
  );
}
