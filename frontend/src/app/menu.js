// Yan menü: sade çizgi simgeleri (24x24; ek kütüphane yok) ve yetkiye göre bağlantılar.
import { can, has } from "../lib/session.js";

export const ICONS = {
  home: "M3 11l9-8 9 8M5 10v10h14V10",
  reports: "M5 20V10M12 20V4M19 20v-7",
  pin: "M9 3h6l-1 6 4 4H6l4-4zM12 13v8",
  logout: "M10 4H4v16h6M15 8l4 4-4 4M19 12H9",
  projects: "M3 6h6l2 2h10v11H3z",
  tests: "M9 6h11M9 12h11M9 18h11M4 6l.5.5L6 5M4 12l.5.5L6 11M4 18l.5.5L6 17",
  data: "M3 5h18v14H3zM5 7v3h6V7zm8 0v3h6V7zM5 12v5h6v-5zm8 0v5h6v-5z",
  blocks: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  suites: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
  plans: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  history: "M4 12a8 8 0 1 0 2.5-5.8M4 4v5h5M12 8v4l3 2",
  audit: "M12 3l8 3v6c0 5-3.5 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4",
  settings: "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
  integrations: "M9 3v5M15 3v5M7 8h10v3a5 5 0 01-10 0zM12 16v5",
  devices: "M7 3h10v18H7zM11 18h2",
  play: "M8 5l11 7-11 7z",
  check: "M5 13l4 4L19 7",
  alert: "M12 4l9 16H3zM12 10v4M12 17v.5",
};

export const menuGroups = () => [
  [null, [["#/", "home", "Genel bakış"]]],
  ["1 · Hazırla", [["#/projects", "projects", "Projeler"], ["#/tests", "tests", "Testler"], ["#/blocks", "blocks", "Ortak adımlar"], ["#/data", "data", "Veri tabloları"]]],
  ["2 · Koştur", [["#/suites", "suites", "Test setleri"], ["#/plans", "plans", "Planlar"]]],
  ["3 · Sonuçlar", [["#/reports", "reports", "Raporlar"], ["#/history", "history", "Koşum geçmişi"], has("ai") && ["#/proposals", "check", "Öneriler"]]],
  ["Yönetim", [can("admin") && has("mobile") && ["#/devices", "devices", "Cihazlar"], can("admin") && ["#/audit", "audit", "Denetim kaydı"],
    can("admin") && ["#/integrations", "integrations", "Entegrasyonlar"], ["#/settings", "settings", "Ayarlar"]]],
].map(([title, links]) => [title, links.filter(Boolean)]);
