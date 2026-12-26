// Cihaz yönetimi: mobil test ve kayıtta kullanılacak gerçek veya sanal cihazlar. Ekran: frontend/src/DevicesPage.jsx
// Kayıt ekranının da kullandığı ortak tanımlar.
const DEVICE_STATES = {
  ready: ["passed", "Hazır"], busy: ["running", "Dolu"], offline: ["failed", "Kapalı"], disabled: ["queued", "Devre dışı"],
};
const PLATFORM_NAMES = { android: "Android", ios: "iOS" };

const deviceSteps = () => h("ol", { class: "muted" },
  h("li", {}, "Cihazı hazırlayın: USB ile telefon takın (geliştirici modu açık) veya emülatör / simülatör başlatın."),
  h("li", {}, "Aynı makinede Appium sunucusunu başlatın (varsayılan adres http://127.0.0.1:4723)."),
  h("li", {}, "Cihazlar ekranından ekleyin ve \"Bağlantıyı dene\" ile doğrulayın. Ayrıntı: docs/KURULUM.md, Mobil."));

async function devicesPage() {
  const devices = await api("/devices");
  return mountPage("devices", {
    devices,
    onSave: async (id, body) => { await api(id ? `/devices/${id}` : "/devices", id ? "PUT" : "POST", body); render(); },
    onTest: (name) => api(`/devices/${encodeURIComponent(name)}/test`, "POST"),
    onRemove: async (device) => {
      if (!window.confirm(`"${device.name}" listeden kaldırılsın mı?`)) return;
      await api(`/devices/${device.id}`, "DELETE");
      render();
    },
  });
}
