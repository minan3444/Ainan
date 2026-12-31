// Cihaz yönetimi: mobil test ve kayıtta kullanılacak gerçek veya sanal cihazlar. Ekran: frontend/src/pages/DevicesPage.jsx
// Kayıt ekranının da kullandığı ortak tanımlar.
const DEVICE_STATES = {
  ready: ["passed", "Hazır"], busy: ["running", "Dolu"], offline: ["failed", "Kapalı"], disabled: ["queued", "Devre dışı"],
};
const PLATFORM_NAMES = { android: "Android", ios: "iOS" };

async function devicesPage() {
  const devices = await api("/devices");
  return mountPage("devices", {
    devices,
    onSave: async (id, body) => { await api(id ? `/devices/${id}` : "/devices", id ? "PUT" : "POST", body); render(); },
    onTest: (name) => api(`/devices/${encodeURIComponent(name)}/test`, "POST"),
    onRemove: async (device) => {
      if (!await window.AinanUI.confirm(`"${device.name}" listeden kaldırılsın mı?`)) return;
      await api(`/devices/${device.id}`, "DELETE");
      render();
    },
  });
}
