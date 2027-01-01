// Ayarlar, entegrasyonlar ve cihazlar.
import { applyTheme, savedTheme } from "../app/theme.jsx";
import { INTEGRATIONS, PROVIDERS } from "../domain/integrations.js";
import { api } from "../lib/api.js";
import { confirm } from "../lib/dialogs.jsx";
import { can, chooseTeam, setMe } from "../lib/session.js";
import DevicesPage from "../pages/admin/DevicesPage.jsx";
import IntegrationsPage from "../pages/admin/IntegrationsPage.jsx";
import SettingsPage from "../pages/settings/SettingsPage.jsx";
import { screen } from "./common.js";

const SECTIONS = [["environments", "Ortamlar", "Yönetim"], ["allowlist", "İzin verilen siteler", "Yönetim"], ["teams", "Ekipler", "Yönetim"],
  ["databases", "Veritabanları", "Yönetim"], ["users", "Kullanıcılar", "Yönetim"], ["machines", "Koşum makineleri", "Yönetim"],
  ["login", "Giriş ekranı", "Yönetim"], ["appearance", "Görünüm", "Hesabım"], ["password", "Parolam", "Hesabım"]];
const NEEDS = { environments: ["environments"], allowlist: ["allowlist"], teams: ["teams"], users: ["users", "teams"], machines: ["agents", "teams"], databases: ["data-sources", "teams"], login: ["login-options"] };

export async function settings({ id, refresh }) {
  const sections = can("admin") ? SECTIONS : SECTIONS.filter(([key]) => key === "appearance" || key === "password");
  const current = (sections.find(([key]) => key === id) || sections[0])[0];
  const loaded = Object.fromEntries(await Promise.all((NEEDS[current] || []).map(async (name) => [name, await api(`/${name}`)])));
  return screen(SettingsPage, {
    ...loaded, sections, current, api, refresh, theme: savedTheme(),
    onTheme: (value) => { localStorage.setItem("theme", value); applyTheme(); refresh(); },
    onTeamAdded: async () => { setMe(await api("/me")); chooseTeam(); refresh(); }, // ekip listesi yenilensin
  });
}

// Adres: #/integrations/<kategori>/<kart>
export async function integrations({ id: category, sub: chosen, refresh }) {
  const [{ current, allowed_urls: urls }, state, teams] = await Promise.all(
    [api("/settings/ai"), api("/integrations"), api("/teams")]);
  const key = INTEGRATIONS[category] ? category : "ai";
  const cards = INTEGRATIONS[key][1];
  const preferred = key === "ai" && current ? current.provider : cards[0][0];
  const selected = (cards.find(([id]) => id === chosen) || cards.find(([id]) => id === preferred))[0];
  const connected = {
    anthropic: current?.provider === "anthropic" && current.has_key,
    gemini: current?.provider === "gemini" && current.has_key,
    openai_compatible: current?.provider === "openai_compatible",
    jira: Boolean(state.jira), teams: Boolean(state.teams) || state.webhook_file,
    smtp: state.smtp_file || Boolean(state.smtp), ldap: state.ldap_file || Boolean(state.ldap),
  };
  return screen(IntegrationsPage, {
    sections: Object.entries(INTEGRATIONS).map(([id, [label]]) => [id, label]), category: key, cards, selected, connected,
    current, urls, providers: PROVIDERS, state, teams, api, refresh,
  });
}

export async function devices({ refresh }) {
  const found = await api("/devices");
  return screen(DevicesPage, {
    devices: found,
    onSave: async (id, body) => { await api(id ? `/devices/${id}` : "/devices", id ? "PUT" : "POST", body); refresh(); },
    onTest: (name) => api(`/devices/${encodeURIComponent(name)}/test`, "POST"),
    onRemove: async (device) => {
      if (!await confirm(`"${device.name}" listeden kaldırılsın mı?`)) return;
      await api(`/devices/${device.id}`, "DELETE");
      refresh();
    },
  });
}
