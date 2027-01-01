import { CacheProvider } from "@emotion/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { createStyleCache } from "../theme/styles.js";

const cache = createStyleCache();
const theme = (mode) => createTheme({
  palette: {
    mode,
    primary: { main: mode === "light" ? "#00796b" : "#4db6ac" },
    // açık temada ikincil yazı bir ton koyu (okunabilirlik)
    ...(mode === "light" && { background: { default: "#f4f6f8", paper: "#ffffff" }, text: { secondary: "rgba(0, 0, 0, 0.68)" } }),
  },
  shape: { borderRadius: 8 },
  // Material UI varsayılanı (%42) yer tutucuyu zor okutuyor
  components: { MuiInputBase: { styleOverrides: { input: { "&::placeholder": { opacity: 0.65 } } } } },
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
