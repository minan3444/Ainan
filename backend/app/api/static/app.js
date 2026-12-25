// Sunucudan gelen her metin textContent ile yazılır; innerHTML kullanılmaz (XSS önlemi).
const root = document.getElementById("app");
const LEVELS = ["viewer", "runner", "designer", "admin"];
const STATUS = { queued: "Sırada", running: "Koşuyor", passed: "Geçti", failed: "Kaldı", error: "Hata" };
const PROVIDERS = {
  anthropic: { label: "Claude (Anthropic)", url: "https://api.anthropic.com", model: "claude-opus-5-6" },
  gemini: { label: "Gemini (Google)", url: "https://generativelanguage.googleapis.com", model: "gemini-3.8-flash" },
  openai_compatible: { label: "Qwen / yerel model (OpenAI uyumlu: vLLM, Ollama)", url: "http://localhost:11434/v1", model: "" },
};
let me = null;
let timer = null;

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.entries(props).forEach(([key, value]) => {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value);
  });
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-Requested-With": "tap", "X-Project": localStorage.getItem("team") || "" },
    body: body && JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  if (response.status === 401 && path !== "/login") showLogin();
  throw new Error(typeof data.detail === "string" ? data.detail : "İstek başarısız");
}

const can = (role) => LEVELS.indexOf(me.role) >= LEVELS.indexOf(role);
const when = (iso) => new Date(iso).toLocaleString("tr-TR");
const badge = (status) => h("span", { class: `badge ${status}` }, STATUS[status]);
const panel = (title, ...body) => h("section", { class: "panel" }, title && h("h2", {}, title), body);
const head = (title, ...actions) => h("div", { class: "head" }, h("h1", {}, title), h("div", { class: "actions" }, actions));

function table(columns, rows, empty) {
  if (!rows.length) return h("p", { class: "muted" }, empty);
  return h("table", {},
    h("thead", {}, h("tr", {}, columns.map((c) => h("th", {}, c)))),
    h("tbody", {}, rows.map((row) => h("tr", {}, row.map((cell) => h("td", {}, cell))))));
}

const runTable = (runs) => table(
  ["Durum", "Test", "Ortam", "Başlatan", "Zaman", "Süre"],
  runs.map((r) => [h("span", {}, badge(r.status), r.healed && h("span", { class: "badge queued" }, "iyileştirildi"),
    r.tries > 1 && h("span", { class: "badge queued" }, `${r.tries}. deneme`)), h("a", { href: `#/runs/${r.id}` }, `${r.test} (v${r.version})${r.row ? ` · satır ${r.row}` : ""}`),
    r.environment, r.requested_by, when(r.created_at), r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn`]),
  "Henüz koşum yok. Testler sayfasından bir test çalıştırın.");

// Sade çizgi simgeleri (24x24); ek kütüphane yok.
const ICONS = {
  home: "M3 11l9-8 9 8M5 10v10h14V10",
  tests: "M9 6h11M9 12h11M9 18h11M4 6l.5.5L6 5M4 12l.5.5L6 11M4 18l.5.5L6 17",
  blocks: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  suites: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
  plans: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  audit: "M12 3l8 3v6c0 5-3.5 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4",
  settings: "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
  manage: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c1-5 5-6 8-6s7 1 8 6",
  devices: "M7 3h10v18H7zM11 18h2",
  play: "M8 5l11 7-11 7z",
  check: "M5 13l4 4L19 7",
  alert: "M12 4l9 16H3zM12 10v4M12 17v.5",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

function meter(percent) {
  const fill = h("i");
  fill.style.width = `${percent}%`;
  return h("div", { class: "meter", title: `%${percent} geçti` }, fill);
}

const filters = { days: "14", environment: "", screen: "" };

// Uzun dönemlerde sütunlar okunabilsin diye günler haftalara toplanır.
function buckets(trend) {
  if (trend.length <= 30) return trend.map((t) => ({ ...t, label: t.day.slice(8), name: t.day }));
  const weeks = [];
  for (let end = trend.length; end > 0; end -= 7) {
    const days = trend.slice(Math.max(0, end - 7), end);
    weeks.unshift({
      label: `${days[0].day.slice(8)}.${days[0].day.slice(5, 7)}`,
      name: `${days[0].day} – ${days[days.length - 1].day}`,
      passed: days.reduce((sum, t) => sum + t.passed, 0),
      failed: days.reduce((sum, t) => sum + t.failed, 0),
    });
  }
  return weeks;
}

function change(now, before, unit, lessIsBetter = false) {
  if (now == null || before == null) return h("small", { class: "muted" }, "önceki dönem yok");
  const diff = now - before;
  if (!diff) return h("small", { class: "muted" }, "değişmedi");
  const good = lessIsBetter ? diff < 0 : diff > 0;
  return h("small", { class: good ? "passed" : "failed" }, `${diff > 0 ? "▲" : "▼"} ${Math.abs(diff)}${unit} önceki döneme göre`);
}

async function dashboardPage() {
  const query = new URLSearchParams({ days: filters.days });
  if (filters.environment) query.set("environment", filters.environment);
  if (filters.screen) query.set("screen", filters.screen);
  const d = await api(`/dashboard?${query}`);
  if (d.queued || d.running) timer = setTimeout(render, 3000);
  const pick = (name, label, items, empty) => {
    const node = h("select", { "aria-label": label },
      empty && h("option", { value: "" }, empty),
      items.map(([value, text]) => h("option", { value, selected: String(value) === filters[name] }, text)));
    node.addEventListener("change", () => { filters[name] = node.value; render(); });
    return node;
  };
  const trend = buckets(d.trend);
  const max = Math.max(1, ...trend.map((t) => t.passed + t.failed));
  const bar = (kind, count) => {
    if (!count) return null;
    const node = h("div", { class: `bar ${kind}` });
    node.style.height = `${(count / max) * 130}px`;
    return node;
  };
  const card = (name, label, value, extra) =>
    h("div", { class: "card" }, icon(name), h("div", {}, h("span", {}, label), h("b", {}, String(value)), extra));
  const share = (s) => (s.passed + s.failed ? Math.round((100 * s.passed) / (s.passed + s.failed)) : 0);
  const link = (item) => h("a", { href: `#/runs/${item.last_run}`, title: "Son koşumu aç" }, item.test);
  const past = d.previous;
  return [
    head("Genel bakış",
      pick("days", "Dönem", [["7", "Son 7 gün"], ["14", "Son 14 gün"], ["30", "Son 30 gün"], ["90", "Son 90 gün"]]),
      pick("environment", "Ortam süzgeci", d.environments.map((e) => [e.id, e.name]), "Tüm ortamlar"),
      pick("screen", "Ekran süzgeci", d.screen_names.map((s) => [s, s]), "Tüm ekranlar")),
    h("div", { class: "cards" },
      card("tests", "Test sayısı", d.tests),
      card("play", `Koşum (${d.days} gün)`, d.runs, change(d.runs, past.runs || null, "")),
      card("check", "Başarı oranı", d.pass_rate == null ? "—" : `%${d.pass_rate}`,
        [d.pass_rate != null && meter(d.pass_rate), change(d.pass_rate, past.pass_rate, " puan")]),
      card("alert", "Kalan / hatalı", d.failed, change(d.failed, past.runs ? past.failed : null, "", true)),
      card("audit", "Ortalama süre", d.avg_seconds == null ? "—" : `${d.avg_seconds} sn`),
      card("plans", "Kuyrukta / koşuyor", `${d.queued} / ${d.running}`)),
    h("div", { class: "grid2" },
      panel(`Son ${d.days} gün`,
        h("div", { class: "legend" }, h("span", {}, "Geçti"), h("span", { class: "bad" }, "Kaldı / hata")),
        h("div", { class: "chart" }, trend.map((t) =>
          h("div", { class: "day", title: `${t.name}: ${t.passed} geçti, ${t.failed} kaldı` },
            bar("failed", t.failed), bar("passed", t.passed), h("small", {}, t.label)))),
        h("details", {}, h("summary", {}, "Tablo olarak göster"),
          table(["Dönem", "Geçti", "Kaldı"], trend.map((t) => [t.name, t.passed, t.failed]), ""))),
      panel("Ekranlara göre", table(["Ekran", "Başarı", "Geçti", "Kaldı"],
        d.screens.map((s) => [s.screen, meter(share(s)), s.passed, h("span", { class: s.failed ? "failed" : "" }, String(s.failed))]),
        "Koşum olunca ekran bazlı sonuçlar burada görünür."))),
    h("div", { class: "grid3" },
      panel("En çok kalan testler", table(["Test", "Kalan"],
        d.top_failing.map((t) => [link(t), h("span", { class: "failed" }, `${t.failed} / ${t.runs}`)]),
        "Bu dönemde kalan test yok.")),
      panel("Kararsız testler", table(["Test", "Geçti / kaldı"],
        d.flaky.map((t) => [link(t), `${t.passed} / ${t.failed}`]),
        "Aynı sürümü hem geçip hem kalan test yok.")),
      panel("En yavaş testler", table(["Test", "Ortalama"],
        d.slowest.map((t) => [link(t), `${t.seconds} sn`]),
        "Süre bilgisi yeni koşumlarla oluşur."))),
    d.machines.length > 0 && panel("Koşum makineleri", table(["Makine", "Grup", "Platform", "Durum"],
      d.machines.map((m) => [m.name, m.group || "—", m.platforms, h("span", { class: `badge ${m.online ? "passed" : "failed"}` }, m.online ? "Çevrimiçi" : "Çevrimdışı")]), "")),
    panel("Son koşumlar", runTable(d.recent)),
  ];
}

async function testsPage() {
  const [tests, environments] = await Promise.all([api("/tests"), api("/environments")]);
  const select = h("select", { "aria-label": "Ortam" }, environments.map((e) => h("option", { value: e.id }, e.name)));
  const target = await targetSelect();
  const notice = h("p", { class: "notice", role: "alert" });
  const start = (test) => async () => {
    try {
      const run = await api("/runs", "POST", { test_id: test.id, environment_id: Number(select.value), target: target.value });
      location.hash = run.batch_id ? `#/batches/${run.batch_id}` : `#/runs/${run.id}`;
    } catch (error) { notice.textContent = error.message; }
  };
  const search = h("input", { class: "grow", "aria-label": "Test ara", placeholder: "Ara: ad, ekran veya etiket" });
  const screen = h("select", { "aria-label": "Ekran" }, options(unique(tests.map((t) => t.screen)).map((s) => [s, s]), "Tüm ekranlar"));
  const count = h("span", { class: "muted" });
  const list = h("div");
  const filter = () => {
    const words = search.value.toLocaleLowerCase("tr");
    const shown = tests.filter((t) => (!screen.value || t.screen === screen.value)
      && [t.name, t.screen, ...t.tags].join(" ").toLocaleLowerCase("tr").includes(words));
    count.textContent = `${shown.length} / ${tests.length} test`;
    list.replaceChildren(table(["Test", "Ekran", "Etiketler", "Sürüm", "Son değiştiren", "Tarih", ""],
      shown.map((t) => [h("span", {}, h("a", { href: `#/tests/${t.id}` }, t.name), " ",
        t.approval === "pending" && h("span", { class: "badge queued" }, "Onay bekliyor")), t.screen, t.tags.join(", "),
        `v${t.version}`, t.updated_by, when(t.updated_at),
        can("runner") && h("button", { onclick: start(t) }, "Çalıştır")]),
      "Test bulunamadı."));
  };
  search.addEventListener("input", filter);
  screen.addEventListener("change", filter);
  filter();
  return [
    head("Testler", h("span", { class: "muted" }, "Ortam"), select, h("span", { class: "muted" }, "Makine"), target,
      can("designer") && h("a", { href: "#/record" }, h("button", {}, "Kayıt ile oluştur")),
      can("designer") && h("a", { href: "#/tests/new" }, h("button", { class: "primary" }, "Yeni test"))),
    notice,
    h("div", { class: "actions" }, search, screen, count),
    panel(null, list),
  ];
}

async function settingsPage() {
  const { current, allowed_urls: urls } = await api("/settings/ai");
  const provider = h("select", {}, Object.entries(PROVIDERS).map(([id, p]) => h("option", { value: id }, p.label)));
  const model = h("input", { autocomplete: "off" });
  const url = h("select", {}, urls.map((u) => h("option", { value: u }, u)));
  const key = h("input", { type: "password", autocomplete: "off" });
  const notice = h("p", { class: "notice", role: "status" });
  const preset = () => {
    model.value = PROVIDERS[provider.value].model;
    url.value = PROVIDERS[provider.value].url;
    if (!url.value) url.selectedIndex = 0; // varsayılan adres ayarda yoksa ilk izinli adres
  };
  provider.addEventListener("change", preset);
  if (current) { provider.value = current.provider; model.value = current.model; url.value = current.base_url; }
  else preset();
  key.placeholder = current?.has_key ? "Kayıtlı (değiştirmek için yenisini yazın)" : "API anahtarı";

  const run = (action, success) => async () => {
    notice.textContent = "Bekleyin…";
    try {
      await action();
      notice.textContent = success;
    } catch (error) { notice.textContent = error.message; }
  };
  const save = run(async () => {
    await api("/settings/ai", "PUT", { provider: provider.value, model: model.value, base_url: url.value, api_key: key.value });
    key.value = "";
    key.placeholder = "Kaydedildi (değiştirmek için yenisini yazın)";
  }, "Kaydedildi");
  return [
    head("Ayarlar"),
    panel("Yapay zekâ sağlayıcısı",
      h("div", { class: "form" },
        field("Sağlayıcı", provider), field("Model", model), field("Adres", url), field("API anahtarı", key),
        h("div", { class: "actions" },
          h("button", { class: "primary", onclick: save }, "Kaydet"),
          h("button", { onclick: run(() => api("/settings/ai/test", "POST"), "Bağlantı başarılı") }, "Bağlantıyı dene")),
        notice)),
  ];
}

async function runPage(id) {
  const run = await api(`/runs/${id}`);
  if (run.status === "queued" || run.status === "running") timer = setTimeout(render, 1500);
  return [
    head(`${run.test} (v${run.version})`, badge(run.status)),
    h("p", { class: "muted" }, `${run.environment} · ${run.requested_by} · ${when(run.created_at)}`),
    run.error && h("p", { class: "notice" }, run.error),
    run.cause && h("p", { class: "muted" }, `Olası neden (öneri): ${run.cause}`),
    run.status === "queued" && run.platform !== "web" && h("p", { class: "muted" },
      `Boş bir ${run.platform === "ios" ? "iOS" : "Android"} cihazı olan makine bekleniyor (docs/KURULUM.md, Mobil).`),
    run.tries > 1 && h("p", { class: "muted" }, `Test ${run.tries} kez denendi; aşağıdaki adımlar son denemenindir.`),
    panel("Adımlar", run.steps.length
      ? h("ol", { class: "steps" }, run.steps.map((s) =>
          h("li", { class: s.passed ? "passed" : "failed" },
            h("span", {}, `${s.passed ? "✓" : "✗"} ${s.number}. ${s.description}`),
            s.error && h("div", { class: "notice" }, s.error),
            s.healed && h("div", { class: "queued" }, `Asıl hedef bulunamadı, yedek seçici kullanıldı: ${s.healed}. Senaryoyu güncelleyin.`),
            s.evidence && h("details", {}, h("summary", {}, "Konsol ve ağ hataları"), h("pre", {}, s.evidence)),
            s.screenshot && h("img", { src: `/api/runs/${id}/steps/${s.number}/screenshot`, alt: `Adım ${s.number} ekran görüntüsü` }))))
      : h("p", { class: "muted" }, "Sonuç bekleniyor…")),
  ];
}

async function auditPage() {
  const log = await api("/audit");
  return [
    head("Denetim kaydı", h("span", { class: `badge ${log.intact ? "passed" : "failed"}` },
      log.intact ? "Zincir sağlam" : "ZİNCİR BOZUK")),
    panel(null, table(["Zaman", "Kim", "İşlem", "Ayrıntı"],
      log.entries.map((e) => [when(e.at), e.actor, e.action, JSON.stringify(e.detail)]), "Kayıt yok.")),
  ];
}

// Seçili ekip yalnız bir süzgeçtir; yetkiyi sunucu denetler.
function teamPicker() {
  if (me.teams.length < 2) return me.teams.length ? h("div", { class: "team" }, me.teams[0].name) : null;
  const picker = h("select", { class: "team", "aria-label": "Ekip" },
    options(me.teams.map((t) => [t.id, t.name]), "Tüm ekiplerim"));
  picker.value = me.teams.some((t) => String(t.id) === localStorage.getItem("team")) ? localStorage.getItem("team") : "";
  picker.addEventListener("change", () => {
    localStorage.setItem("team", picker.value);
    if (location.hash === "#/" || !location.hash) render(); else location.hash = "#/";
  });
  return picker;
}

// Ayrıntı ekranlarında "Geri": uygulama içinde gezildiyse önceki ekran, doğrudan açıldıysa üst liste.
let moves = 0;
window.addEventListener("hashchange", () => { moves += 1; });
function backLink(page) {
  const parents = { runs: "#/tests", tests: "#/tests", record: "#/tests", batches: "#/plans", blocks: "#/blocks",
    suites: "#/suites", plans: "#/plans" };
  const detail = page === "record" || location.hash.split("/")[2];
  if (!detail || !parents[page]) return null;
  return h("button", { type: "button", class: "back",
    onclick: () => { if (moves) history.back(); else location.hash = parents[page]; } }, "← Geri");
}

function shell(page, content) {
  const link = (hash, name, label) => h("a", { href: hash, "aria-current": page === hash.slice(2) && "page" }, icon(name), label);
  const logout = async () => { await api("/logout", "POST"); showLogin(); };
  return h("div", { class: "shell" },
    h("nav", { class: "side" },
      h("div", { class: "brand" }, h("img", { src: "mark.png", alt: "" }), "Ainan"),
      teamPicker(),
      link("#/", "home", "Genel bakış"), link("#/tests", "tests", "Testler"), link("#/blocks", "blocks", "Adım blokları"),
      link("#/suites", "suites", "Setler"), link("#/plans", "plans", "Planlar"),
      can("admin") && link("#/audit", "audit", "Denetim kaydı"), can("admin") && link("#/devices", "devices", "Cihazlar"), can("admin") && link("#/settings", "settings", "Ayarlar"),
      link("#/manage", "manage", "Yönetim"),
      h("div", { class: "user" }, `${me.username} · ${me.role} `, h("button", { onclick: logout }, "Çıkış"))),
    h("main", {}, backLink(page), content));
}

function showLogin() {
  me = null;
  clearTimeout(timer);
  const user = h("input", { name: "username", autocomplete: "username", placeholder: "Kullanıcı adı", required: "" });
  const password = h("input", { type: "password", autocomplete: "current-password", placeholder: "Parola", required: "" });
  const notice = h("p", { class: "notice", role: "alert" });
  const submit = async (event) => {
    event.preventDefault();
    try {
      await api("/login", "POST", { username: user.value, password: password.value });
      render();
    } catch (error) { notice.textContent = error.message; }
  };
  const scenery = ["sky", "orbit", "planet"].map((part) => h("div", { class: part, "aria-hidden": "true" }));
  root.replaceChildren(h("div", { class: "login-page" }, scenery, h("form", { class: "login panel", onsubmit: submit },
    h("h1", {}, h("img", { src: "logo.jpg", alt: "Ainan: Automation in Adaptive Navigation" })), h("p", { class: "muted" }, "Test otomasyon platformu"),
    user, password, h("button", { class: "primary" }, "Giriş yap"), notice)));
}

let generation = 0;
async function render() {
  clearTimeout(timer);
  const current = ++generation;
  const [, page = "", id] = location.hash.split("/");
  try {
    me = me || await api("/me");
    let content;
    if (page === "tests") content = id ? await editorPage(id) : await testsPage();
    else if (page === "runs") content = await runPage(id);
    else if (page === "record") content = await recordPage();
    else if (page === "devices") content = await devicesPage();
    else if (page === "blocks") content = await blocksPage(id);
    else if (page === "manage") content = await managePage();
    else if (page === "suites") content = await suitesPage(id);
    else if (page === "plans") content = await plansPage(id);
    else if (page === "batches") content = await batchPage(id);
    else if (page === "audit") content = await auditPage();
    else if (page === "settings") content = await settingsPage();
    else content = await dashboardPage();
    if (current === generation) root.replaceChildren(shell(page, content));
  } catch (error) {
    if (me && current === generation) root.replaceChildren(shell(page, [h("p", { class: "notice" }, error.message)]));
  }
}

window.addEventListener("hashchange", render);
render();
