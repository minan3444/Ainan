// Kayıt ekranı: web kaydını başlatır veya mobil cihaz ekranı üzerinde tıklayarak adım toplar.
let recorded = null; // düzenleyiciye taşınacak senaryo

function openInEditor(testCase) {
  recorded = testCase;
  location.hash = "#/tests/new";
}

async function recordPage() {
  const [options_, environments] = await Promise.all([api("/record/options"), api("/environments")]);
  const notice = h("p", { class: "notice", role: "alert" });
  const stage = h("div");
  const environment = h("select", { "aria-label": "Ortam" }, environments.map((e) => h("option", { value: e.id }, e.name)));

  // --- web ---
  const url = h("input", { class: "grow", "aria-label": "Başlangıç adresi", value: "{{base_url}}" });
  const machines = [...(options_.local ? [["", "Bu bilgisayar"]] : []), ...options_.agents.map((a) => [a, a])];
  const machine = h("select", { "aria-label": "Tarayıcının açılacağı makine" },
    machines.map(([value, label]) => h("option", { value }, label)));
  const startWeb = h("button", { type: "button", class: "primary" }, "Tarayıcıyı aç ve kaydet");
  startWeb.disabled = !machines.length;
  startWeb.addEventListener("click", action(notice, async () => {
    const { id } = await api("/record/web", "POST", { url: url.value, environment_id: Number(environment.value), target: machine.value });
    const status = h("p", {}, "Açılan tarayıcıda işlemleri yapın; doğrulama için Alt + tıklayın. Bitince tarayıcı penceresini kapatın.");
    const cancel = h("button", { type: "button", onclick: action(notice, async () => { await api(`/record/web/${id}`, "DELETE"); render(); }) }, "İptal");
    stage.replaceChildren(panel("Kayıt sürüyor", status, cancel));
    const poll = async () => {
      if (!status.isConnected) return;
      try {
        const job = await api(`/record/web/${id}`);
        if (job.status === "done") return openInEditor(job.case);
        if (job.status === "failed") return (notice.textContent = job.error);
        timer = setTimeout(poll, 1500);
      } catch (error) { notice.textContent = error.message; }
    };
    poll();
  }));

  // --- mobil ---
  const device = h("select", { "aria-label": "Cihaz" }, options_.devices.map((d) =>
    h("option", { value: d.name }, `${d.name} (${PLATFORM_NAMES[d.platform]}) · ${DEVICE_STATES[d.state][1]}`)));
  const startMobile = h("button", { type: "button", class: "primary" }, "Cihazı bağla");
  startMobile.disabled = !options_.devices.length;
  startMobile.addEventListener("click", action(notice, async () => {
    startMobile.disabled = true;
    try {
      const session = await api("/record/mobile", "POST", { device: device.value, environment_id: Number(environment.value) });
      stage.replaceChildren(...mobileStage(session, options_.secrets, notice));
    } finally { startMobile.disabled = false; }
  }));

  return [
    head("Kayıt ile senaryo", h("span", { class: "muted" }, "Ortam"), environment),
    notice,
    panel("Web", h("div", { class: "actions" }, url, machine, startWeb),
      machines.length ? null : h("p", { class: "muted" }, "Sunucudan başka bir bilgisayardasınız. Kendi bilgisayarınızda `tap agent --record` çalıştırın.")),
    panel("Android / iOS", h("div", { class: "actions" }, device, startMobile),
      options_.devices.length ? null : h("div", {}, h("p", {}, "Henüz cihaz yok. ",
        can("admin") ? h("a", { href: "#/devices" }, "Cihaz ekle") : "Yöneticiden cihaz eklemesini isteyin."), deviceSteps())),
    stage,
  ];
}

function mobileStage(session, secrets, notice) {
  const base = `/record/mobile/${session.id}`;
  const image = h("img", { class: "phone", alt: "Cihaz ekranı" });
  const list = h("ol", { class: "steps" });
  const mode = h("select", { "aria-label": "Ekrana tıklayınca" },
    [["tap", "Tıkla"], ["type", "Yaz"], ["assert", "Doğrula"]].map(([v, t]) => h("option", { value: v }, t)));
  const value = h("input", { "aria-label": "Değer", placeholder: "Yazılacak / beklenen metin" });
  const secret = h("select", { "aria-label": "Gizli değer" }, options(secrets.map((s) => [s, s]), "Gizli değer yok"));
  const show = (data) => {
    // Görüntü saklanmaz; her işlemden sonra cihazdan yeniden istenir.
    image.src = `/api${base}/screen?t=${Date.now()}`;
    list.replaceChildren(...data.steps.map((s) => h("li", {}, `${ACTIONS[s.action]} ${s.target ? Object.values(s.target).join(" ") : ""} ${s.value || ""}`)));
  };
  let busy = false;
  const send = async (body) => {
    if (busy) return;
    busy = true;
    notice.textContent = "";
    image.classList.add("busy");
    try { show(await api(`${base}/act`, "POST", body)); } catch (error) { notice.textContent = error.message; }
    image.classList.remove("busy");
    busy = false;
  };
  image.addEventListener("click", (event) => {
    const box = image.getBoundingClientRect();
    const hidden = mode.value === "type" && secret.value;
    send({ kind: mode.value, x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height,
      value: mode.value === "tap" || hidden ? "" : value.value, secret: mode.value === "type" ? secret.value : "" });
  });
  const button = (text, body) => h("button", { type: "button", onclick: () => send(body) }, text);
  const name = h("input", { "aria-label": "Senaryo adı", value: "Kaydedilen mobil senaryo" });
  const finish = h("button", { type: "button", class: "primary", onclick: action(notice, async () => {
    openInEditor((await api(`${base}/finish`, "POST", { name: name.value })).case);
  }) }, "Bitir ve düzenleyicide aç");
  const cancel = h("button", { type: "button", onclick: action(notice, async () => { await api(base, "DELETE"); render(); }) }, "İptal");
  show(session);
  return [panel("Cihaz",
    h("p", { class: "muted" }, "Ekrana tıklayın: seçili işlem cihazda uygulanır ve adım eklenir. Yalnız test verisi kullanın."),
    h("div", { class: "actions" }, mode, value, secret),
    h("div", { class: "actions" }, button("Yukarı kaydır", { kind: "swipe", value: "up" }), button("Aşağı kaydır", { kind: "swipe", value: "down" }),
      button("Geri", { kind: "back" }), button("Ekranı yenile", { kind: "refresh" }), button("Son adımı sil", { kind: "undo" })),
    h("div", { class: "recorder" }, image, list),
    h("div", { class: "actions" }, name, finish, cancel))];
}
