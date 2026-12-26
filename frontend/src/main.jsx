import { CacheProvider } from "@emotion/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { createRoot } from "react-dom/client";
import AuditPage from "./AuditPage.jsx";
import BatchPage from "./BatchPage.jsx";
import BlocksPage from "./BlocksPage.jsx";
import { SideMenu, TopBar } from "./Chrome.jsx";
import Desk from "./Desk.jsx";
import DevicesPage from "./DevicesPage.jsx";
import EditorPage from "./EditorPage.jsx";
import HistoryPage from "./HistoryPage.jsx";
import IntegrationsPage from "./IntegrationsPage.jsx";
import LoginPage from "./LoginPage.jsx";
import PlansPage from "./PlansPage.jsx";
import ProjectsPage from "./ProjectsPage.jsx";
import ProposalsPage from "./ProposalsPage.jsx";
import RecordPage from "./RecordPage.jsx";
import ReportsPage from "./ReportsPage.jsx";
import RunPage from "./RunPage.jsx";
import SettingsPage from "./SettingsPage.jsx";
import SuitesPage from "./SuitesPage.jsx";
import { createStyleCache } from "./styles.js";
import TestsPage from "./TestsPage.jsx";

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
  settings: SettingsPage, integrations: IntegrationsPage, blocks: BlocksPage, record: RecordPage, editor: EditorPage, login: LoginPage, menu: SideMenu, topbar: TopBar };
const CHROME = ["menu", "topbar"]; // çerçeve parçaları: sarmalayıcıları yerleşimde yer kaplamaz
const mounted = {}; // sayfa adı -> { host, root }

// Klasik sayfalar (app.js) dönen öğeyi yerleştirir; veriyi ve işlemleri o verir.
window.AinanUI = {
  show(name, props, key) {
    if (!mounted[name]) {
      const host = document.createElement("div");
      host.className = CHROME.includes(name) ? "desk chrome" : "desk";
      mounted[name] = { host, root: createRoot(host) };
    }
    const { host, root } = mounted[name];
    const Page = PAGES[name];
    root.render(
      <CacheProvider value={cache}>
        <ThemeProvider theme={theme(document.documentElement.dataset.theme === "dark" ? "dark" : "light")}>
          <Page key={key} {...props} />
        </ThemeProvider>
      </CacheProvider>,
    );
    return host;
  },
};
