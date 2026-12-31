// Ayarlar sayfasının verisini toplar; ekran frontend/src/pages/SettingsPage.jsx ile çizilir.
const SETTING_SECTIONS = [["environments", "Ortamlar", "Yönetim"], ["allowlist", "İzin verilen siteler", "Yönetim"], ["teams", "Ekipler", "Yönetim"],
  ["databases", "Veritabanları", "Yönetim"], ["users", "Kullanıcılar", "Yönetim"], ["machines", "Koşum makineleri", "Yönetim"], ["appearance", "Görünüm", "Hesabım"], ["password", "Parolam", "Hesabım"]];

async function settingsPage(id) {
  const sections = can("admin") ? SETTING_SECTIONS
    : SETTING_SECTIONS.filter(([key]) => key === "appearance" || key === "password");
  const current = (sections.find(([key]) => key === id) || sections[0])[0];
  const needs = { environments: ["environments"], allowlist: ["allowlist"], teams: ["teams"], users: ["users", "teams"], machines: ["agents", "teams"], databases: ["data-sources", "teams"] };
  const wanted = needs[current] || [];
  const loaded = Object.fromEntries(await Promise.all(wanted.map(async (name) => [name, await api(`/${name}`)])));
  return mountPage("settings", {
    ...loaded, sections, current, api, refresh: () => render(), theme: savedTheme(), sorting, compare: compareCells,
    onTheme: (value) => { localStorage.setItem("theme", value); applyTheme(); render(); },
    onTeamAdded: () => { me = null; render(); }, // ekip listesi yenilensin
  });
}
