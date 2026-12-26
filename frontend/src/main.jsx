import { CacheProvider } from "@emotion/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { createRoot } from "react-dom/client";
import Desk from "./Desk.jsx";
import { createStyleCache } from "./styles.js";

const cache = createStyleCache();
const theme = (mode) => createTheme({
  palette: {
    mode,
    primary: { main: mode === "light" ? "#00796b" : "#4db6ac" },
    ...(mode === "light" && { background: { default: "#f4f6f8", paper: "#ffffff" } }),
  },
  shape: { borderRadius: 8 },
  typography: { fontFamily: '"Segoe UI Variable Text", "Segoe UI", Roboto, system-ui, sans-serif', button: { textTransform: "none", fontWeight: 600 } },
});

const host = document.createElement("div");
host.className = "desk";
const root = createRoot(host);

// Klasik sayfalar (app.js) bu öğeyi yerleştirir; veriyi ve işlemleri o verir.
window.AinanDesk = {
  render(props) {
    root.render(
      <CacheProvider value={cache}>
        <ThemeProvider theme={theme(document.documentElement.dataset.theme === "dark" ? "dark" : "light")}>
          <Desk {...props} />
        </ThemeProvider>
      </CacheProvider>,
    );
    return host;
  },
};
