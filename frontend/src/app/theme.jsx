import { CacheProvider } from "@emotion/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { createStyleCache } from "../theme/styles.js";

const cache = createStyleCache();
// Bütün renkler burada. app.css'teki değişkenler de buradan yazılır.
const COLORS = {
  light: { bg: "#f4f6f8", panel: "#ffffff", line: "#e1e5ea", text: "#1c2025", muted: "#55616e",
    accent: "#00796b", soft: "#e0f0ee", ok: "#1b873f", bad: "#d03b3b", wait: "#8a5a00" },
  dark: { bg: "#0f1415", panel: "#171e1f", line: "#2b3637", text: "#e8edee", muted: "#9fb0b2",
    accent: "#4db6ac", soft: "#16312e", ok: "#3fb96a", bad: "#f0696d", wait: "#e0a63c" },
};
const theme = (mode) => {
  const c = COLORS[mode];
  return createTheme({
    palette: {
      mode,
      primary: { main: c.accent },
      success: { main: c.ok },
      error: { main: c.bad },
      background: { default: c.bg, paper: c.panel },
      text: { primary: c.text, secondary: c.muted },
      divider: c.line,
    },
    shape: { borderRadius: 8 },
    components: {
      // Material UI varsayılanı (%42) yer tutucuyu zor okutuyor
      MuiInputBase: { styleOverrides: { input: { "&::placeholder": { opacity: 0.65 } } } },
      // Kartlar: ağır gölge yerine ince çerçeve
      MuiPaper: { styleOverrides: { root: { backgroundImage: "none" },
        elevation1: { border: `1px solid ${c.line}`, boxShadow: mode === "light" ? "0 1px 2px #0000000d" : "none" } } },
      MuiTableCell: { styleOverrides: { head: { fontSize: 12, fontWeight: 600, color: c.muted } } },
    },
    typography: { fontFamily: '"Segoe UI Variable Text", "Segoe UI", Roboto, system-ui, sans-serif', button: { textTransform: "none", fontWeight: 600 } },
  });
};
const THEMES = { light: theme("light"), dark: theme("dark") };

export const savedTheme = () => (localStorage.getItem("theme") === "dark" ? "dark" : "light");
export const applyTheme = (mode = savedTheme()) => {
  const root = document.documentElement;
  root.dataset.theme = mode;
  root.style.colorScheme = mode;
  for (const [name, value] of Object.entries(COLORS[mode])) root.style.setProperty(`--${name}`, value);
};

export const Themed = ({ children }) => (
  <CacheProvider value={cache}>
    <ThemeProvider theme={THEMES[document.documentElement.dataset.theme === "dark" ? "dark" : "light"]}>{children}</ThemeProvider>
  </CacheProvider>
);
