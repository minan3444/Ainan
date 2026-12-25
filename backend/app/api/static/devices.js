// Cihaz yönetimi: mobil test ve kayıtta kullanılacak gerçek veya sanal cihazlar.
const DEVICE_STATES = {
  ready: ["passed", "Hazır"], busy: ["running", "Dolu"], offline: ["failed", "Kapalı"], disabled: ["queued", "Devre dışı"],
};
const deviceBadge = (state) => h("span", { class: `badge ${DEVICE_STATES[state][0]}` }, DEVICE_STATES[state][1]);
const PLATFORM_NAMES = { android: "Android", ios: "iOS" };

const deviceSteps = () => h("ol", { class: "muted" },
  h("li", {}, "Cihazı hazırlayın: USB ile telefon takın (geliştirici modu açık) veya emülatör / simülatör başlatın."),
  h("li", {}, "Aynı makinede Appium sunucusunu başlatın (varsayılan adres http://127.0.0.1:4723)."),
  h("li", {}, "Cihazlar ekranından ekleyin ve \"Bağlantıyı dene\" ile doğrulayın. Ayrıntı: docs/KURULUM.md, Mobil."));

async function devicesPage() {
  const list = await api("/devices");
  const notice = h("p", { class: "notice", role: "alert" });
  let editing = null;
  const input = (label, placeholder) => h("input", { "aria-label": label, placeholder });
  const name = input("Cihaz adı", "ör. Pixel 8 emülatör");
  const platform = h("select", { "aria-label": "Platform" },
    Object.entries(PLATFORM_NAMES).map(([value, text]) => h("option", { value }, text)));
  const server = input("Appium adresi", "http://127.0.0.1:4723");
  const udid = input("Cihaz kimliği (udid)", "ör. emulator-5554");
  const app = input("Uygulama kimliği", "ör. com.kurum.mobil");
  const activity = input("Açılış ekranı (Android)", "ör. .MainActivity");
  const check = (label) => h("input", { type: "checkbox", "aria-label": label });
  const screenshots = check("Hata görüntüsü al");
  const active = check("Etkin");
  active.checked = true;
  const title = h("h2", {}, "Yeni cihaz");
  const edit = (device) => {
    editing = device.id;
    title.textContent = `Cihazı düzenle: ${device.name}`;
    [name.value, platform.value, server.value] = [device.name, device.platform, device.server];
    [udid.value, app.value, activity.value] = [device.udid || "", device.app || "", device.activity || ""];
    screenshots.checked = device.screenshots;
    active.checked = device.active;
    name.focus();
  };
  const save = action(notice, async () => {
    await api(editing ? `/devices/${editing}` : "/devices", editing ? "PUT" : "POST", {
      name: name.value, platform: platform.value, server: server.value, udid: udid.value, app: app.value,
      activity: activity.value, screenshots: screenshots.checked, active: active.checked,
    });
    render();
  });
  const tryOut = (device) => action(notice, async () => {
    notice.textContent = `${device.name}: deneniyor…`;
    await api(`/devices/${encodeURIComponent(device.name)}/test`, "POST");
    notice.textContent = `${device.name}: bağlantı başarılı.`;
  });
  const remove = (device) => action(notice, async () => {
    if (!confirm(`"${device.name}" listeden kaldırılsın mı?`)) return;
    await api(`/devices/${device.id}`, "DELETE");
    render();
  });
  return [
    head("Cihazlar"),
    notice,
    panel(null, list.length
      ? table(["Cihaz", "Platform", "Durum", "Appium adresi", ""], list.map((d) => [d.name, PLATFORM_NAMES[d.platform],
        deviceBadge(d.state), d.server, h("span", { class: "actions" },
          d.state !== "disabled" && h("button", { type: "button", onclick: tryOut(d) }, "Bağlantıyı dene"),
          d.id ? h("button", { type: "button", onclick: () => edit(d) }, "Düzenle") : h("span", { class: "muted" }, "ayar dosyasından"),
          d.id && h("button", { type: "button", onclick: remove(d) }, "Kaldır"))]), "")
      : h("div", {}, h("p", {}, "Henüz cihaz yok."), deviceSteps()),
    h("p", { class: "muted" }, "\"Hazır\": Appium yanıt veriyor. Cihazın gerçekten bağlı olduğunu \"Bağlantıyı dene\" doğrular.")),
    h("section", { class: "panel" }, title,
      h("div", { class: "grid3" }, field("Cihaz adı", name), field("Platform", platform), field("Appium adresi", server),
        field("Cihaz kimliği (udid)", udid), field("Uygulama kimliği", app), field("Açılış ekranı (Android)", activity)),
      h("p", {}, h("label", {}, screenshots, " Hata görüntüsü al (girilen değerler maskelenemez)"), " ",
        h("label", {}, active, " Etkin")),
      h("p", {}, h("button", { type: "button", class: "primary", onclick: save }, "Cihazı kaydet"))),
  ];
}
