// Kayıt ekranı (frontend/src/pages/RecordPage.jsx): web kaydını başlatır veya mobil cihaz ekranı üzerinde tıklayarak adım toplar.
let recorded = null; // düzenleyiciye taşınacak senaryo

function openInEditor(testCase, project) {
  recorded = { case: testCase, project }; // project: kayıtta seçilen ad, "" = proje yok
  location.hash = "#/tests/new";
}

async function recordPage() {
  const [found, environments, projects] = await Promise.all(
    [api("/record/options"), api("/environments"), api("/projects")]);
  const names = found.devices.map((d) => [d.name, `${d.name} (${PLATFORM_NAMES[d.platform]}) · ${DEVICE_STATES[d.state][1]}`]);
  return mountPage("record", {
    environments, projects: projects.map((p) => ({ ...p, team: teamName(p.team_id) })), teamColumn: allTeams(), agents: found.agents, local: found.local, devices: found.devices, secrets: found.secrets,
    deviceNames: Object.fromEntries(names), actions: ACTIONS, canAdmin: can("admin"),
    api, openInEditor, refresh: () => render(),
  });
}
