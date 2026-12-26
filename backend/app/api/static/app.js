// Sunucudan gelen her metin textContent ile yazılır; innerHTML kullanılmaz (XSS önlemi).
const root = document.getElementById("app");
const LEVELS = ["viewer", "runner", "designer", "admin"];
const STATUS = { queued: "Sırada", running: "Koşuyor", passed: "Geçti", failed: "Kaldı", error: "Hata" };
const PROVIDERS = {
  anthropic: { label: "Claude (Anthropic)", url: "https://api.anthropic.com", model: "claude-opus-5-6" },
  gemini: { label: "Gemini (Google)", url: "https://generativelanguage.googleapis.com", model: "gemini-3.8-flash" },
  openai_compatible: { label: "Qwen / yerel model (OpenAI uyumlu: vLLM, Ollama)", url: "http://localhost:11434/v1", model: "" },
};
const savedTheme = () => (localStorage.getItem("theme") === "dark" ? "dark" : "light");
const applyTheme = (theme = savedTheme()) => { document.documentElement.dataset.theme = theme; };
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
const has = (feature) => me.features.includes(feature); // kapalı özellik menüde görünmez
const when = (iso) => new Date(iso).toLocaleString("tr-TR");
const badge = (status) => h("span", { class: `badge ${status}` }, STATUS[status]);
const panel = (title, ...body) => h("section", { class: "panel" }, title && h("h2", {}, title), body);
const head = (title, ...actions) => h("div", { class: "head" }, h("h1", {}, title), h("div", { class: "actions" }, actions));

const sorting = new Map(); // tablo -> { column, direction }; yeniden çizimde korunur

// Tarih (25.12.2026 14:00) ve sayı ("12 sn", "%80") metin gibi değil değerine göre sıralanır.
function sortValue(text) {
  const date = text.match(/^(\d{2})\.(\d{2})\.(\d{4})(.*)$/);
  if (date) return `${date[3]}${date[2]}${date[1]}${date[4]}`;
  const number = text.match(/^%?(-?\d+(\.\d+)?)( sn)?$/);
  return number ? Number(number[1]) : text;
}

function compareCells(a, b) {
  const x = sortValue(a), y = sortValue(b);
  return typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "tr", { numeric: true });
}

// Her tablo başlığından artan / azalan sıralanır (başlıksız ve seçim kutulu sütunlar hariç).
function table(columns, rows, empty) {
  if (!rows.length) return h("p", { class: "muted" }, empty);
  const key = columns.filter((c) => typeof c === "string").join("|");
  const body = h("tbody");
  const trs = rows.map((row) => h("tr", {}, row.map((cell) => h("td", {}, cell))));
  const sortable = (c) => typeof c === "string" && c !== "";
  const heads = columns.map((c, index) => h("th", {}, sortable(c)
    ? h("button", { type: "button", class: "sort", title: `${c}: sırala`, onclick: () => sort(index) }, c) : c));
  const show = () => {
    const state = sorting.get(key);
    const ordered = state ? [...trs].sort((a, b) => state.direction
      * compareCells(a.children[state.column].textContent.trim(), b.children[state.column].textContent.trim())) : trs;
    heads.forEach((th, i) => {
      if (state?.column === i) th.setAttribute("aria-sort", state.direction > 0 ? "ascending" : "descending");
      else th.removeAttribute("aria-sort");
    });
    body.replaceChildren(...ordered);
  };
  const sort = (column) => {
    const state = sorting.get(key);
    sorting.set(key, { column, direction: state?.column === column ? -state.direction : 1 });
    show();
  };
  show();
  return h("table", {}, h("thead", {}, h("tr", {}, heads)), body);
}

const runTable = (runs) => table(
  ["Durum", "Test", "Öncelik", "Ortam", "Başlatan", "Zaman", "Süre"],
  runs.map((r) => [h("span", {}, badge(r.status), r.healed && h("span", { class: "badge queued" }, "iyileştirildi"), r.quarantined && h("span", { class: "badge queued" }, "karantina"), r.precondition && h("span", { class: "badge queued" }, "ön koşul"),
    r.tries > 1 && h("span", { class: "badge queued" }, `${r.tries}. deneme`)), h("a", { href: `#/runs/${r.id}` }, `${r.code} ${r.test} (v${r.version})${r.row ? ` · satır ${r.row}` : ""}`),
    r.priority, r.environment, r.requested_by, when(r.created_at), r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn`]),
  "Henüz koşum yok. Testler sayfasından bir test çalıştırın.");

// Sade çizgi simgeleri (24x24); ek kütüphane yok.
const ICONS = {
  home: "M3 11l9-8 9 8M5 10v10h14V10",
  reports: "M5 20V10M12 20V4M19 20v-7",
  pin: "M9 3h6l-1 6 4 4H6l4-4zM12 13v8",
  logout: "M10 4H4v16h6M15 8l4 4-4 4M19 12H9",
  projects: "M3 6h6l2 2h10v11H3z",
  tests: "M9 6h11M9 12h11M9 18h11M4 6l.5.5L6 5M4 12l.5.5L6 11M4 18l.5.5L6 17",
  blocks: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  suites: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
  plans: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  history: "M4 12a8 8 0 1 0 2.5-5.8M4 4v5h5M12 8v4l3 2",
  audit: "M12 3l8 3v6c0 5-3.5 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4",
  settings: "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
  integrations: "M9 3v5M15 3v5M7 8h10v3a5 5 0 01-10 0zM12 16v5",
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

const filters = { days: "14", environment: "", screen: "" };
const listFilters = { project: "", screen: "", kind: "" }; // testler, setler ve planlar aynı seçimi kullanır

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

// Raporlarda açık sekme ve "yalnız kalanlar" seçimi sayfa yenilense de kalır.
let dashboardTab = 0;
let onlyFailed = false;

// Genel bakış: QA çalışma masası (Material UI, frontend/ klasöründen derlenen desk.js).
async function deskPage() {
  const query = new URLSearchParams({ days: filters.days });
  if (filters.environment) query.set("environment", filters.environment);
  const [d, plans, suites] = await Promise.all([api(`/dashboard?${query}`), api("/plans"), api("/suites")]);
  if (d.queued || d.running) timer = setTimeout(render, 3000);
  const environmentName = (id) => d.environments.find((e) => e.id === id)?.name || "";
  const pick = (name, label, items, empty) => {
    const node = h("select", { "aria-label": label }, empty && h("option", { value: "" }, empty),
      items.map(([value, text]) => h("option", { value, selected: String(value) === filters[name] }, text)));
    node.addEventListener("change", () => { filters[name] = node.value; render(); });
    return node;
  };
  const quick = [
    ...plans.map((p) => ({ key: `p${p.id}`, name: p.name, note: `Plan · ${environmentName(p.environment_id)}`, path: `/plans/${p.id}/runs` })),
    ...suites.map((s) => ({ key: `s${s.id}`, name: s.name, note: `Test seti · ${s.count} senaryo`, path: `/suites/${s.id}/runs`,
      body: { environment_id: Number(filters.environment) || d.environments[0]?.id, target: "" } })),
  ];
  const host = window.AinanUI.show("desk", {
    failing: d.changes.filter((c) => c.kind !== "fixed").map((c) => ({ test: c.test, row: c.row, runId: c.last_run,
      cause: c.cause, isNew: c.kind === "new", environment: environmentName(c.environment_id) })),
    flaky: d.flaky.map((t) => ({ test: t.test, passed: t.passed, failed: t.failed, runId: t.last_run })),
    quick, recent: d.recent, canRun: can("runner"), canDesign: can("designer"), canRecord: has("recording"),
    onRun: async (item) => {
      const batch = await api(item.path, "POST", item.body);
      location.hash = `#/batches/${batch.id}`;
    },
  });
  return [h("div", { class: "desk-page" },
    head("Bugün ilgilenmen gerekenler",
      teamSelect("Ekip süzgeci"),
      pick("days", "Dönem", [["7", "Son 7 gün"], ["14", "Son 14 gün"], ["30", "Son 30 gün"], ["90", "Son 90 gün"]]),
      pick("environment", "Ortam süzgeci", d.environments.map((e) => [e.id, e.name]), "Tüm ortamlar")),
    d.healing_alarm && h("p", { class: "notice", role: "alert" },
      `Koşumların %${d.healing_alarm.percent} kadarı yedek seçiciyle tamamlandı (eşik %${d.healing_alarm.limit}). Senaryoları güncelleyin.`),
    host)];
}

async function reportsPage() {
  const query = new URLSearchParams({ days: filters.days });
  if (filters.environment) query.set("environment", filters.environment);
  if (filters.screen) query.set("screen", filters.screen);
  const d = await api(`/dashboard?${query}`);
  if (d.queued || d.running) timer = setTimeout(render, 3000);
  return mountPage("reports", {
    data: { ...d, recent: d.recent.map((r) => ({ ...r, when: when(r.created_at) })) },
    icons: ICONS, trend: buckets(d.trend), period: { ...filters }, teams: me.teams, team: selectedTeam(),
    tab: dashboardTab, onlyFailed, canRecord: can("designer") && has("recording"),
    onFilter: (name, value) => { filters[name] = value; render(); },
    onTeam: selectTeam, onRefresh: () => render(),
    onTab: (value) => { dashboardTab = value; },
    onOnlyFailed: (value) => { onlyFailed = value; },
  });
}

const PLATFORMS = { web: "Web", api: "API", android: "Mobil (Android)", ios: "Mobil (iOS)" };

async function testsPage() {
  const [tests, environments, projects, plans, targets] = await Promise.all(
    [api("/tests"), api("/environments"), api("/projects"), api("/plans"), api("/targets")]);
  const teams = allTeams();
  const openBatch = (batch) => { location.hash = `#/batches/${batch.id}`; };
  return [h("div", { class: "desk-page" }, window.AinanUI.show("tests", {
    tests: tests.map((t) => ({ ...t, kind: PLATFORMS[t.platform], updated: when(t.updated_at),
      team: teams ? me.teams.find((team) => team.id === t.team_id)?.name || "—" : "" })),
    environments, projects, plans, targets, teamColumn: teams, filters: listFilters, sorting, compare: compareCells,
    canDesign: can("designer"), canRun: can("runner"),
    showBrowser: localStorage.getItem("showBrowser") === "1",
    onShowBrowser: (on) => localStorage.setItem("showBrowser", on ? "1" : "0"),
    onRun: async (body) => {
      const run = await api("/runs", "POST", body);
      location.hash = run.batch_id ? `#/batches/${run.batch_id}` : `#/runs/${run.id}`;
    },
    onCreateSet: async (name, ids) => {
      await api("/suites", "POST", { name, test_ids: ids });
      location.hash = "#/suites";
    },
    onQuickRun: async (body) => openBatch(await api("/quick-runs", "POST", body)),
  }, generation))];
}

// Kalma nedeni kural önerisidir; tasarımcı düzeltebilir.
function causeLine(id, run) {
  if (!run.cause) return null;
  const label = run.cause_by_user ? "Neden" : "Olası neden (öneri)";
  if (!can("designer") || !["failed", "error"].includes(run.status)) return h("p", { class: "muted" }, `${label}: ${run.cause}`);
  const notice = h("span", { class: "muted", role: "status" });
  const picker = h("select", { "aria-label": "Kalma nedeni" },
    h("option", { value: "" }, "Kural önerisine dön"),
    run.causes.map((c) => h("option", { value: c }, c)), !run.causes.includes(run.cause) && h("option", { value: run.cause }, run.cause));
  picker.value = run.cause;
  picker.addEventListener("change", action(notice, async () => {
    await api(`/runs/${id}/cause`, "PUT", { cause: picker.value });
    render();
  }));
  return h("div", { class: "actions" }, h("span", { class: "muted" }, `${label}:`), picker, notice);
}

async function runPage(id) {
  const run = await api(`/runs/${id}`);
  if (run.status === "queued" || run.status === "running") timer = setTimeout(render, 1500);
  const designer = can("designer");
  return mountPage("run", {
    id, run: { ...run, steps: run.steps.map((s) => ({ ...s, text: readableStep(s.description) })) },
    meta: `${run.environment} · ${run.requested_by} · ${when(run.created_at)}`,
    waiting: run.status === "queued" && ["android", "ios"].includes(run.platform)
      && `Boş bir ${run.platform === "ios" ? "iOS" : "Android"} cihazı olan makine bekleniyor (docs/KURULUM.md, Mobil).`,
    cause: causeLine(id, run),
    explain: ["failed", "error"].includes(run.status) && has("ai") && designer && explainButton(id),
    extras: run.steps.map((s) => ({
      baseline: !s.passed && s.screenshot && s.description.startsWith("assert_screenshot") && designer && baselineButton(id, s.number),
      suggest: s.can_suggest && has("ai") && designer && suggestButton(id, s.number),
    })),
  });
}

async function auditPage() {
  const log = await api("/audit");
  return mountPage("audit", { intact: log.intact,
    entries: log.entries.map((e) => ({ ...e, when: when(e.at), detail: JSON.stringify(e.detail) })) });
}

// Seçili ekip yalnız bir süzgeçtir; yetkiyi sunucu denetler.
function teamPicker() {
  if (me.teams.length < 2) return me.teams.length ? h("div", { class: "team" }, me.teams[0].name) : null;
  return teamSelect("Ekip", "team");
}

const selectedTeam = () => (me.teams.some((t) => String(t.id) === localStorage.getItem("team")) ? localStorage.getItem("team")
  : me.teams.length > 1 || !me.teams.length ? "" : String(me.teams[0].id));

function selectTeam(value) {
  localStorage.setItem("team", value);
  filters.screen = ""; // ekran adı öbür ekipte olmayabilir
  Object.assign(listFilters, { project: "", screen: "" });
  // açık kayıt öbür ekibe ait olabilir: ayrıntıdan listeye dönülür
  const [, page = "", id] = location.hash.split("/");
  if (id) location.hash = `#/${page}`; else render();
}

// Kenar menüde ve genel bakışın süzgeçlerinde aynı seçim.
function teamSelect(label, className) {
  if (!me.teams.length) return null;
  const picker = h("select", { class: className, "aria-label": label },
    options(me.teams.map((t) => [t.id, t.name]), me.teams.length > 1 ? "Tüm ekiplerim" : null));
  picker.value = selectedTeam();
  picker.addEventListener("change", () => selectTeam(picker.value));
  return picker;
}

// Birden çok ekibin kayıtları birlikte listelenirken "Ekip" sütunu eklenir.
const allTeams = () => me.teams.length > 1 && !localStorage.getItem("team");
const teamHead = () => (allTeams() ? ["Ekip"] : []);
const teamCell = (id) => (allTeams() ? [me.teams.find((t) => t.id === id)?.name || "—"] : []);

// İlk girişte (veya başka kullanıcıdan kalan seçimde) ilk ekip seçilir; "" = tüm ekipler.
function chooseTeam() {
  const stored = localStorage.getItem("team");
  if (me.teams.length > 1 && stored !== "" && !me.teams.some((t) => String(t.id) === stored)) {
    localStorage.setItem("team", me.teams[0].id);
  }
}

// Ayrıntı ekranlarında "Geri": uygulama içinde gezildiyse önceki ekran, doğrudan açıldıysa üst liste.
let moves = 0;
window.addEventListener("hashchange", () => { moves += 1; });
function backLink(page) {
  const parents = { projects: "#/projects", runs: "#/tests", tests: "#/tests", record: "#/tests", batches: "#/plans", blocks: "#/blocks",
    suites: "#/suites", plans: "#/plans", history: "#/history" };
  const detail = page === "record" || location.hash.split("/")[2];
  if (!detail || !parents[page]) return null;
  return h("button", { type: "button", class: "back",
    onclick: () => { if (moves) history.back(); else location.hash = parents[page]; } }, "← Geri");
}

// Menüden sayfa seçilince menü kapanır; fare menüden çıkana kadar yeniden açılmaz.
// Yoksa açık menü, yeni sayfanın solundaki düğme ve kutuların üstünde kalır.
let menuQuiet = false;
// Geri düğmesi solda, ekip seçimi sağ üstte; ikisi de yoksa satır çizilmez.
function topBar(page) {
  const back = backLink(page);
  const team = teamPicker();
  return (back || team) && h("div", { class: "topbar" }, back, team);
}

function shell(page, content) {
  applyTheme();
  const link = (hash, name, label) => h("a", { href: hash, title: label, "aria-current": page === hash.slice(2) && "page" }, icon(name), h("span", {}, label));
  const group = (label) => h("p", { class: "group" }, label);
  const logout = async () => { await api("/logout", "POST"); showLogin(); };
  const pinned = () => localStorage.getItem("menuPinned") === "1";
  const pin = h("button", { type: "button", class: "pin", title: "Menüyü sabitle / bırak", "aria-label": "Menüyü sabitle", "aria-pressed": String(pinned()) }, icon("pin"));
  const frame = h("div", { class: `shell${pinned() ? " pinned" : ""}${menuQuiet ? " quiet" : ""}` });
  const quiet = (value) => { menuQuiet = value; frame.classList.toggle("quiet", value); };
  pin.addEventListener("click", () => {
    localStorage.setItem("menuPinned", pinned() ? "0" : "1");
    frame.classList.toggle("pinned", pinned());
    pin.setAttribute("aria-pressed", String(pinned()));
    pin.blur();
  });
  const opener = h("button", { type: "button", class: "menu-open", "aria-label": "Menü", onclick: (event) => { event.stopPropagation(); frame.classList.toggle("open"); } }, "☰");
  frame.addEventListener("click", (event) => {
    if (event.target.closest(".side a")) quiet(true);
    if (!event.target.closest(".side")) frame.classList.remove("open");
  });
  frame.addEventListener("mousemove", (event) => { if (menuQuiet && !event.target.closest(".side")) quiet(false); });
  frame.append(opener,
    h("nav", { class: "side", "aria-label": "Ana menü", onmouseleave: () => quiet(false) },
      h("div", { class: "brand" }, h("img", { src: "mark.png", alt: "" }), h("span", {}, "Ainan"), pin),
      link("#/", "home", "Genel bakış"),
      group("1 · Hazırla"), link("#/projects", "projects", "Projeler"), link("#/tests", "tests", "Testler"), link("#/blocks", "blocks", "Ortak adımlar"),
      group("2 · Koştur"), link("#/suites", "suites", "Test setleri"), link("#/plans", "plans", "Planlar"),
      group("3 · Sonuçlar"), link("#/reports", "reports", "Raporlar"), link("#/history", "history", "Koşum geçmişi"), has("ai") && link("#/proposals", "check", "Öneriler"),
      group("Yönetim"), can("admin") && has("mobile") && link("#/devices", "devices", "Cihazlar"), can("admin") && link("#/audit", "audit", "Denetim kaydı"),
      can("admin") && link("#/integrations", "integrations", "Entegrasyonlar"), link("#/settings", "settings", "Ayarlar"),
      h("div", { class: "user" }, h("span", {}, `${me.username} · ${me.role}`),
        h("button", { type: "button", title: "Çıkış", onclick: logout }, icon("logout"), h("span", {}, "Çıkış")))),
    h("main", {}, topBar(page), content));
  return frame;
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
  applyTheme("dark"); // logo ve uzay sahnesi koyu zemin için çizildi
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
    if (!me) {
      me = await api("/me");
      chooseTeam();
    }
    let content;
    if (page === "tests") content = id ? await editorPage(id) : await testsPage();
    else if (page === "runs") content = await runPage(id);
    else if (page === "projects") content = await projectsPage(id);
    else if (page === "record") content = await recordPage();
    else if (page === "devices") content = await devicesPage();
    else if (page === "blocks") content = await blocksPage(id);
    else if (page === "settings") content = await settingsPage(id);
    else if (page === "suites") content = await suitesPage(id);
    else if (page === "plans") content = await plansPage(id);
    else if (page === "batches") content = await batchPage(id);
    else if (page === "history") content = await historyPage(id);
    else if (page === "proposals") content = await proposalsPage();
    else if (page === "audit") content = await auditPage();
    else if (page === "integrations") content = await integrationsPage(id, location.hash.split("/")[3]);
    else if (page === "reports") content = await reportsPage();
    else content = await deskPage();
    if (current === generation) root.replaceChildren(shell(page, content));
  } catch (error) {
    if (me && current === generation) root.replaceChildren(shell(page, [h("p", { class: "notice" }, error.message)]));
  }
}

window.addEventListener("hashchange", render);
render();

// Yeni görünüm bilerek değiştiyse referans yapılır; eski sonuç değişmez.
function baselineButton(run, step) {
  const notice = h("span", { class: "muted", role: "status" });
  const button = h("button", { type: "button" }, "Yeni görünümü onayla");
  button.addEventListener("click", action(notice, async () => {
    await api(`/runs/${run}/steps/${step}/baseline`, "POST");
    button.disabled = true;
    notice.textContent = "Referans güncellendi. Testi yeniden koşun.";
  }));
  return h("div", { class: "actions" }, button, notice);
}
