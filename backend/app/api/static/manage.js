// Ayarlar sayfasının verisini toplar; ekran frontend/src/SettingsPage.jsx ile çizilir.
const SETTING_SECTIONS = [["environments", "Ortamlar"], ["allowlist", "İzin verilen siteler"], ["teams", "Ekipler"], ["users", "Kullanıcılar"],
  ["machines", "Koşum makineleri"], ["appearance", "Görünüm"], ["password", "Parolam"]];

async function settingsPage(id) {
  const sections = can("admin") ? SETTING_SECTIONS
    : SETTING_SECTIONS.filter(([key]) => key === "appearance" || key === "password");
  const current = (sections.find(([key]) => key === id) || sections[0])[0];
  const needs = { environments: ["environments"], allowlist: ["allowlist"], teams: ["teams"], users: ["users", "teams"], machines: ["agents", "teams"] };
  const wanted = needs[current] || [];
  const loaded = Object.fromEntries(await Promise.all(wanted.map(async (name) => [name, await api(`/${name}`)])));
  const machines = (loaded.agents || []).map((m) => ({ ...m, seen: m.last_seen ? when(m.last_seen) : "hiç" }));
  return mountPage("settings", {
    ...loaded, machines, sections, current, api, refresh: () => render(), theme: savedTheme(),
    onTheme: (value) => { localStorage.setItem("theme", value); applyTheme(); render(); },
    onTeamAdded: () => { me = null; render(); }, // ekip listesi yenilensin
  });
}
