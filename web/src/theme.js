import { createTheme } from "@mui/material/styles";

export function buildTheme(mode) {
  const dark = mode === "dark";
  return createTheme({
    palette: {
      mode,
      primary: { main: dark ? "#fd8ea1" : "#b11f4b", contrastText: dark ? "#1a1a1a" : "#ffffff" },
      secondary: { main: dark ? "#4da6ff" : "#0078d4" },
      success: { main: dark ? "#4ade80" : "#16a34a" },
      error: { main: dark ? "#f87171" : "#dc2626" },
      warning: { main: dark ? "#fbbf24" : "#f59e0b" },
      text: dark ? { primary: "#dedede", secondary: "#919191" } : { primary: "#242424", secondary: "#5c5c5c" },
      divider: dark ? "#474747" : "#dedede",
      background: dark
        ? { default: "#3d3b3a", paper: "#292929" }
        : { default: "#f7f4ef", paper: "#ffffff" }
    },
    shape: { borderRadius: 10 },
    typography: {
      fontFamily: '"Segoe UI", Aptos, Calibri, "Roboto", -apple-system, BlinkMacSystemFont, sans-serif',
      h4: { fontWeight: 700, letterSpacing: "-0.02em" },
      h5: { fontWeight: 700 },
      h6: { fontWeight: 600 },
      button: { textTransform: "none", fontWeight: 600 }
    },
    components: {
      MuiCard: {
        defaultProps: { elevation: 0 },
        styleOverrides: {
          root: ({ theme }) => ({
            border: `1px solid ${theme.palette.divider}`,
            transition: "box-shadow 160ms ease, transform 160ms ease"
          })
        }
      },
      MuiPaper: { defaultProps: { elevation: 0 } },
      MuiButton: { defaultProps: { disableElevation: true } },
      MuiTableCell: {
        styleOverrides: { head: { fontWeight: 700, whiteSpace: "nowrap" } }
      }
    }
  });
}
