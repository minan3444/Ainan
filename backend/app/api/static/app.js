// Sunucudan gelen her metin textContent ile yazılır; innerHTML kullanılmaz (XSS önlemi).
const root = document.getElementById("app");
const LEVELS = ["viewer", "runner", "designer", "admin"];
const STATUS = { queued: "Sırada", running: "Koşuyor", passed: "Geçti", failed: "Kaldı", error: "Hata" };
const TEMPLATE = `name: Yeni test
screen: ""      # ekran / modül, ör. "Kredi Başvurusu"
tags: []        # ör. [smoke, regresyon]
steps:
  - action: goto
    url: "{{base_url}}"
  - action: assert_visible
    target: {text: "Giriş"}
`;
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
  node.append(...children.flat().filter((c) => c !== null && c !== false));
  return node;
}

async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-Requested-With": "tap" },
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
  runs.map((r) => [badge(r.status), h("a", { href: `#/runs/${r.id}` }, `${r.test} (v${r.version})`),
    r.environment, r.requested_by, when(r.created_at), r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn`]),
  "Henüz koşum yok. Testler sayfasından bir test çalıştırın.");

async function dashboardPage() {
  const d = await api("/dashboard");
  const max = Math.max(1, ...d.trend.map((t) => t.passed + t.failed));
  const bar = (kind, count) => {
    const node = h("div", { class: `bar ${kind}` });
    node.style.height = `${(count / max) * 100}px`;
    return node;
  };
  const card = (label, value) => h("div", { class: "card" }, h("span", {}, label), h("b", {}, String(value)));
  return [
    head("Genel bakış"),
    h("div", { class: "cards" },
      card("Test sayısı", d.tests), card("Koşum (14 gün)", d.runs),
      card("Başarı oranı", d.pass_rate == null ? "—" : `%${d.pass_rate}`), card("Kalan / hatalı", d.failed)),
    panel("Son 14 gün (yeşil: geçti, kırmızı: kaldı)",
      h("div", { class: "chart" }, d.trend.map((t) =>
        h("div", { class: "day", title: `${t.day}: ${t.passed} geçti, ${t.failed} kaldı` },
          bar("failed", t.failed), bar("passed", t.passed), h("small", {}, t.day.slice(8)))))),
    panel("Son koşumlar", runTable(d.recent)),
  ];
}

async function testsPage() {
  const [tests, environments] = await Promise.all([api("/tests"), api("/environments")]);
  const select = h("select", { "aria-label": "Ortam" }, environments.map((e) => h("option", { value: e.id }, e.name)));
  const notice = h("p", { class: "notice", role: "alert" });
  const start = (test) => async () => {
    try {
      const run = await api("/runs", "POST", { test_id: test.id, environment_id: Number(select.value) });
      location.hash = `#/runs/${run.id}`;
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
      shown.map((t) => [h("a", { href: `#/tests/${t.id}` }, t.name), t.screen, t.tags.join(", "),
        `v${t.version}`, t.updated_by, when(t.updated_at),
        can("runner") && h("button", { onclick: start(t) }, "Çalıştır")]),
      "Test bulunamadı."));
  };
  search.addEventListener("input", filter);
  screen.addEventListener("change", filter);
  filter();
  return [
    head("Testler", h("span", { class: "muted" }, "Ortam"), select,
      can("designer") && h("a", { href: "#/tests/new" }, h("button", { class: "primary" }, "Yeni test"))),
    notice,
    h("div", { class: "actions" }, search, screen, count),
    panel(null, list),
  ];
}

async function editorPage(id) {
  const test = id === "new" ? { name: "Yeni test", source: TEMPLATE } : await api(`/tests/${id}`);
  const source = h("textarea", { spellcheck: "false", "aria-label": "Test tanımı (YAML)" });
  source.value = test.source;
  source.readOnly = !can("designer");
  const notice = h("p", { class: "notice", role: "alert" });
  const save = async () => {
    try {
      await api(id === "new" ? "/tests" : `/tests/${id}`, id === "new" ? "POST" : "PUT", { source: source.value });
      location.hash = "#/tests";
    } catch (error) { notice.textContent = error.message; }
  };
  return [
    head(test.name, can("designer") && h("button", { class: "primary", onclick: save }, "Kaydet")),
    notice,
    can("designer") && await draftPanel(source, notice),
    panel("Adımlar: goto, fill, click, assert_visible, assert_text", source),
  ];
}

async function draftPanel(source, notice) {
  const environments = await api("/environments");
  const select = h("select", { "aria-label": "Taslak ortamı" }, environments.map((e) => h("option", { value: e.id }, e.name)));
  const sentence = h("input", { class: "grow", "aria-label": "Ne test etmek istiyorsun?",
    placeholder: "Örn: Kullanıcı adı ve şifre ile giriş yap, 'Hoş geldiniz' yazısını gör" });
  const button = h("button", {}, "Taslak üret");
  button.addEventListener("click", async () => {
    button.disabled = true;
    notice.textContent = "";
    button.textContent = "Üretiliyor…";
    try {
      const draft = await api("/drafts", "POST", { sentence: sentence.value, environment_id: Number(select.value) });
      source.value = draft.source;
    } catch (error) { notice.textContent = error.message; }
    button.disabled = false;
    button.textContent = "Taslak üret";
  });
  return panel("Yapay zekâ ile taslak",
    h("div", { class: "actions" }, sentence, select, button),
    h("p", { class: "muted" }, "Cümle ve sayfanın yapısı seçili sağlayıcıya gönderilir. Taslağı inceleyip siz kaydedersiniz."));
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
    panel("Adımlar", run.steps.length
      ? h("ol", { class: "steps" }, run.steps.map((s) =>
          h("li", { class: s.passed ? "passed" : "failed" },
            h("span", {}, `${s.passed ? "✓" : "✗"} ${s.number}. ${s.description}`),
            s.error && h("div", { class: "notice" }, s.error),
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

function shell(page, content) {
  const link = (hash, label) => h("a", { href: hash, "aria-current": page === hash.slice(2) && "page" }, label);
  const logout = async () => { await api("/logout", "POST"); showLogin(); };
  return h("div", { class: "shell" },
    h("nav", { class: "side" },
      h("div", { class: "brand" }, "tap"),
      link("#/", "Genel bakış"), link("#/tests", "Testler"), link("#/suites", "Setler"), link("#/plans", "Planlar"), can("admin") && link("#/audit", "Denetim kaydı"),
      can("admin") && link("#/settings", "Ayarlar"),
      h("div", { class: "user" }, `${me.username} · ${me.role} `, h("button", { onclick: logout }, "Çıkış"))),
    h("main", {}, content));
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
  root.replaceChildren(h("form", { class: "login panel", onsubmit: submit },
    h("h1", {}, "tap"), user, password, h("button", { class: "primary" }, "Giriş yap"), notice));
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
