import { CacheProvider } from "@emotion/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { createStyleCache } from "../theme/styles.js";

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
const THEMES = { light: theme("light"), dark: theme("dark") };

export const savedTheme = () => (localStorage.getItem("theme") === "dark" ? "dark" : "light");
export const applyTheme = (mode = savedTheme()) => { document.documentElement.dataset.theme = mode; };

export const Themed = ({ children }) => (
  <CacheProvider value={cache}>
    <ThemeProvider theme={THEMES[document.documentElement.dataset.theme === "dark" ? "dark" : "light"]}>{children}</ThemeProvider>
  </CacheProvider>
);
