import { Alert, Snackbar } from "@mui/material";
import { createContext, useCallback, useContext, useMemo, useState } from "react";

const NotificationContext = createContext(() => {});

export function useNotify() {
  return useContext(NotificationContext);
}

export function Notifications({ children }) {
  const [message, setMessage] = useState(null);
  const notify = useCallback((text, severity = "success") => setMessage({ text, severity }), []);
  const value = useMemo(() => notify, [notify]);
  return (
    <NotificationContext.Provider value={value}>
      {children}
      <Snackbar
        open={Boolean(message)}
        autoHideDuration={message?.severity === "error" ? 9000 : 4500}
        onClose={(_, reason) => reason !== "clickaway" && setMessage(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        {message ? (
          <Alert severity={message.severity} variant="filled" onClose={() => setMessage(null)} role="status">
            {message.text}
          </Alert>
        ) : undefined}
      </Snackbar>
    </NotificationContext.Provider>
  );
}
