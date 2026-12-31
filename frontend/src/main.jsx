import { CacheProvider } from "@emotion/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { createRoot } from "react-dom/client";
import AuditPage from "./pages/AuditPage.jsx";
import BatchPage from "./pages/BatchPage.jsx";
import BlocksPage from "./pages/BlocksPage.jsx";
import DataPage from "./pages/DataPage.jsx";
import { SideMenu, TopBar } from "./components/Chrome.jsx";
import { ConfirmDialog, Message } from "./components/messages.jsx";
import Desk from "./pages/Desk.jsx";
import DevicesPage from "./pages/DevicesPage.jsx";
import EditorPage from "./pages/EditorPage.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";
import IntegrationsPage from "./pages/IntegrationsPage.jsx";
import LoginPage, { NewPasswordPage } from "./pages/LoginPage.jsx";
import PlansPage from "./pages/PlansPage.jsx";
import ProjectsPage from "./pages/ProjectsPage.jsx";
import ProposalsPage from "./pages/ProposalsPage.jsx";
import RecordPage from "./pages/RecordPage.jsx";
import ReportsPage from "./pages/ReportsPage.jsx";
import RunPage from "./pages/RunPage.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import SuitesPage from "./pages/SuitesPage.jsx";
import { createStyleCache } from "./theme/styles.js";
import { Header } from "./components/ui.jsx";
import TestsPage from "./pages/TestsPage.jsx";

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

const PAGES = { desk: Desk, tests: TestsPage, suites: SuitesPage, plans: PlansPage,
  projects: ProjectsPage, history: HistoryPage, audit: AuditPage,
  batch: BatchPage, proposals: ProposalsPage, devices: DevicesPage,
  run: RunPage, reports: ReportsPage,
  settings: SettingsPage, integrations: IntegrationsPage, blocks: BlocksPage, data: DataPage, record: RecordPage, editor: EditorPage, login: LoginPage, newPassword: NewPasswordPage, menu: SideMenu, topbar: TopBar,
  error: ({ message }) => <><Header title="Sayfa açılamadı" /><Message kind="error" text={message} /></> };
const CHROME = ["menu", "topbar"]; // çerçeve parçaları: sarmalayıcıları yerleşimde yer kaplamaz
const mounted = {}; // sayfa adı -> { host, root }

const themed = (content) => (
  <CacheProvider value={cache}>
    <ThemeProvider theme={theme(document.documentElement.dataset.theme === "dark" ? "dark" : "light")}>{content}</ThemeProvider>
  </CacheProvider>
);

// Klasik sayfalar (app.js) dönen öğeyi yerleştirir; veriyi ve işlemleri o verir.
window.AinanUI = {
  confirm(message) {
    return new Promise((resolve) => {
      const host = document.body.appendChild(document.createElement("div"));
      const root = createRoot(host);
      const close = (answer) => { root.unmount(); host.remove(); resolve(answer); };
      root.render(themed(<ConfirmDialog message={message} onClose={close} />));
    });
  },
  show(name, props, key) {
    if (!mounted[name]) {
      const host = document.createElement("div");
      host.className = CHROME.includes(name) ? "desk chrome" : "desk";
      mounted[name] = { host, root: createRoot(host) };
    }
    const { host, root } = mounted[name];
    const Page = PAGES[name];
    root.render(themed(<Page key={key} {...props} />));
    return host;
  },
};
