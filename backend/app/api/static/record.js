// Kayıt ekranı (frontend/src/RecordPage.jsx): web kaydını başlatır veya mobil cihaz ekranı üzerinde tıklayarak adım toplar.
let recorded = null; // düzenleyiciye taşınacak senaryo

function openInEditor(testCase) {
  recorded = testCase;
  location.hash = "#/tests/new";
}

async function recordPage() {
  const [found, environments] = await Promise.all([api("/record/options"), api("/environments")]);
  const names = found.devices.map((d) => [d.name, `${d.name} (${PLATFORM_NAMES[d.platform]}) · ${DEVICE_STATES[d.state][1]}`]);
  return mountPage("record", {
    environments, agents: found.agents, local: found.local, devices: found.devices, secrets: found.secrets,
    deviceNames: Object.fromEntries(names), deviceSteps: deviceSteps(), actions: ACTIONS, canAdmin: can("admin"),
    api, openInEditor, refresh: () => render(),
  });
}
