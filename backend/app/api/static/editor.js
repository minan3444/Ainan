// Senaryo ve adım bloğu editörü: YAML bilmeden form ile adım yazılır.
const ACTIONS = { goto: "Sayfaya git", fill: "Alana yaz", click: "Tıkla", select: "Listeden seç", press: "Tuşa bas",
  hover: "Üzerine gel", upload: "Dosya yükle", assert_visible: "Görünür olmalı", assert_hidden: "Görünmemeli",
  assert_text: "Metni içermeli", assert_url: "Adres içermeli", assert_response: "API yanıtı doğru olmalı", assert_screenshot: "Görüntü aynı olmalı", assert_accessible: "Erişilebilirlik uygun olmalı", back: "Geri git", swipe: "Kaydır", use: "Ortak adım kullan" };
const KEYS = ["Enter", "Tab", "Escape", "Space", "Backspace", "Delete", "Home", "End", "PageUp", "PageDown",
  "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"];
const SWIPES = [["up", "yukarı"], ["down", "aşağı"], ["left", "sola"], ["right", "sağa"]];
// Koşum ve taslak ekranlarında adımı okunur gösterir. step: nesne veya "eylem hedef" metni.
const TARGET_NOUN = { button: "düğmesi", link: "bağlantısı", label: "alanı", text: "yazısı" };
function readableStep(step) {
  if (typeof step === "string") {
    const [, action, rest = ""] = step.match(/^(\w+)(?: ([\s\S]*))?$/) || [];
    if (!ACTIONS[action]) return step;
    const target = {};
    for (const [, key, quoted, plain] of rest.matchAll(/(\w+)=(?:(['"])?((?:\\.|(?!\2).)*)\2)/g)) target[key] = plain;
    const isTarget = /^(role|label|text|test_id|css)=/.test(rest);
    step = isTarget ? { action, target } : { action, value: rest };
  }
  const { action, target, url, value } = step;
  let what = "";
  if (target) {
    const kind = target.role || ["label", "text", "test_id", "css"].find((k) => target[k] != null);
    const name = target.name ?? target[kind];
    what = TARGET_NOUN[kind] ? `“${name}” ${TARGET_NOUN[kind]}` : `${kind}: ${name}`;
    if (target.nth != null && target.nth !== "") what += ` (sıra ${target.nth})`;
  }
  const extra = url || value || "";
  return [ACTIONS[action] || action, [what, extra].filter(Boolean).join(" → ")].filter(Boolean).join(": ");
}
const VALUE_HINT = { fill: "Değer", assert_text: "Değer", select: "Seçenek adı", upload: "Dosya yolu (izinli klasörde)" };
const TARGETS = { button: "Düğme", link: "Bağlantı", label: "Alan (etiketiyle)", text: "Yazı", test_id: "Test kimliği", css: "CSS seçici", role: "Başka rol" };

function targetKind(target = {}) {
  if (target.role === "button" || target.role === "link") return target.role;
  return target.role ? "role" : ["label", "text", "test_id", "css"].find((k) => target[k] != null) || "button";
}

// steps dizisini yerinde değiştirir.
function stepsEditor(steps, blocks, readOnly, shareable, api) {
  const list = h("div", { class: "rows" });
  const input = (label, value, onInput, placeholder) => {
    const node = h("input", { "aria-label": label, placeholder: placeholder || label, value: value ?? "" });
    node.addEventListener("input", () => onInput(node.value));
    node.disabled = readOnly;
    return node;
  };
  const choose = (label, entries, value, onChange) => {
    const node = h("select", { "aria-label": label }, entries.map(([v, text]) => h("option", { value: v }, text)));
    node.value = value;
    node.disabled = readOnly;
    node.addEventListener("change", () => onChange(node.value));
    return node;
  };
  const move = (from, to) => { steps.splice(to, 0, ...steps.splice(from, 1)); draw(); };
  const chosen = new Set();
  const notice = h("span", { class: "muted", role: "status" });
  const name = h("input", { "aria-label": "Ortak adım adı", placeholder: "Ortak adım adı (ör. Giriş yap)", maxlength: 100 });
  const share = h("div", { class: "actions selection" }, name, h("button", { type: "button", onclick: async () => {
    try {
      const picked = steps.filter((s) => chosen.has(s));
      const saved = { name: name.value.trim(), steps: structuredClone(picked) };
      await api("/blocks", "POST", saved);
      blocks.push(saved);
      // seçilenlerin yerine tek "ortak adım" satırı gelir
      steps.splice(steps.indexOf(picked[0]), 0, { action: "use", value: saved.name });
      picked.forEach((s) => steps.splice(steps.indexOf(s), 1));
      chosen.clear();
      name.value = "";
      notice.textContent = `"${saved.name}" ortak adım olarak kaydedildi.`;
      draw();
    } catch (error) { notice.textContent = error.message; }
  } }, "Seçilenleri ortak adım yap"));

  function row(step, i) {
    const n = i + 1;
    const fields = [];
    const actions = Object.entries(ACTIONS).filter(([key]) => (key !== "use" || blocks.length)
      && (!api || key === "use" || key === "assert_response"));
    fields.push(choose(`Eylem ${n}`, actions, step.action, (action) => { steps[i] = newStep(action, blocks); draw(); }));
    if (step.action === "goto") {
      fields.push(input(`Adres ${n}`, step.url, (v) => (step.url = v), "Adres"));
      const box = h("input", { type: "checkbox", "aria-label": `Açılır pencereyi kapat ${n}` });
      box.checked = Boolean(step.close_popups);
      box.disabled = readOnly;
      box.addEventListener("change", () => { if (box.checked) step.close_popups = true; else delete step.close_popups; });
      fields.push(h("label", { class: "muted check", title: "Sayfada açılır pencere çıkarsa kapatılır" }, box, "pop-up kapat"));
    }
    else if (step.action === "assert_screenshot") fields.push(input(`Referans adı ${n}`, step.value, (v) => (step.value = v), "Referans görüntü adı (ör. ana-sayfa)"));
    else if (step.action === "assert_accessible") fields.push(choose(`Düzey ${n}`, [["critical", "yalnız kritik"], ["serious", "ciddi ve üstü"], ["moderate", "orta ve üstü"], ["minor", "hepsi"]], step.value, (v) => (step.value = v)));
    else if (step.action === "assert_url") fields.push(input(`Değer ${n}`, step.value, (v) => (step.value = v), "Adresin içereceği metin"));
    else if (step.action === "assert_response") {
      const optional = (key, label, hint, convert = (v) => v) => input(`${label} ${n}`, step[key] ?? "", (v) => {
        if (v === "") delete step[key]; else step[key] = convert(v);
      }, hint);
      fields.push(choose(`Yöntem ${n}`, ["GET", "POST", "PUT", "PATCH", "DELETE"].map((k) => [k, k]), step.method || "GET",
        (v) => (step.method = v)));
      fields.push(input(`Adres ${n}`, step.url, (v) => (step.url = v), "Adres"));
      fields.push(optional("body", "Gövde", "İstek gövdesi (JSON)"));
      const headers = h("textarea", { class: "headers", "aria-label": `Başlıklar ${n}`, spellcheck: "false",
        placeholder: "Başlıklar, satır başına bir tane\nAuthorization: Bearer {{secret:ad}}" });
      headers.value = Object.entries(step.headers || {}).map(([k, v]) => `${k}: ${v}`).join("\n");
      headers.readOnly = readOnly;
      headers.addEventListener("input", () => {
        const pairs = headers.value.split("\n").filter((line) => line.trim()).map((line) => {
          const at = line.indexOf(":");
          return at < 0 ? [line.trim(), ""] : [line.slice(0, at).trim(), line.slice(at + 1).trim()];
        });
        if (pairs.length) step.headers = Object.fromEntries(pairs); else delete step.headers;
      });
      fields.push(headers);
      fields.push(optional("status", "Durum kodu", "200", Number));
      fields.push(optional("value", "Yanıtta geçmeli", "Yanıtta geçmeli"));
    } else if (step.action === "back") fields.push(h("span", { class: "muted" }, "önceki ekrana döner"));
    else if (step.action === "swipe") fields.push(choose(`Yön ${n}`, SWIPES, step.value, (v) => (step.value = v)));
    else if (step.action === "use") {
      fields.push(choose(`Blok ${n}`, blocks.map((b) => [b.name, b.name]), step.value, (v) => (step.value = v)));
    } else {
      const kind = targetKind(step.target);
      const main = kind === "button" || kind === "link" ? step.target.name : kind === "role" ? step.target.role : step.target[kind];
      const setTarget = (k, value, name) => {
        const nth = step.target.nth;
        step.target = k === "button" || k === "link" ? { role: k, ...(value && { name: value }) }
          : k === "role" ? { role: value, ...(name && { name }) } : { [k]: value };
        if (nth != null) step.target.nth = nth;
      };
      fields.push(choose(`Öğe türü ${n}`, Object.entries(TARGETS), kind, (k) => { setTarget(k, main || ""); draw(); }));
      fields.push(input(`Öğe ${n}`, main, (v) => setTarget(kind, v, step.target.name),
        kind === "role" ? "Rol (ör. heading)" : "Ekranda görünen ad"));
      if (kind === "role") fields.push(input(`Ad ${n}`, step.target.name, (v) => setTarget("role", step.target.role, v), "Ad (isteğe bağlı)"));
      if (step.action in VALUE_HINT) {
        fields.push(input(`Değer ${n}`, step.value, (v) => (step.value = v), VALUE_HINT[step.action]));
      }
      if (step.action === "press") fields.push(choose(`Tuş ${n}`, KEYS.map((k) => [k, k]), step.value, (v) => (step.value = v)));
      const nth = input(`Sıra ${n}`, step.target.nth == null ? "" : step.target.nth + 1, (v) => {
        if (Number(v) >= 1) step.target.nth = Number(v) - 1; else delete step.target.nth;
      }, "Kaçıncı");
      nth.type = "number";
      nth.min = "1";
      nth.className = "nth";
      fields.push(nth);
      if (step.action === "click" || step.action === "hover") {
        const box = h("input", { type: "checkbox", "aria-label": `İsteğe bağlı ${n}`, checked: step.optional });
        box.disabled = readOnly;
        box.addEventListener("change", () => (step.optional = box.checked));
        fields.push(h("label", { class: "muted", title: "Öğe görünmezse adım atlanır" }, box, " isteğe bağlı"));
      }
    }
    let pick = null;
    if (shareable && !readOnly && step.action !== "use") {
      pick = h("input", { type: "checkbox", "aria-label": `${n}. adımı seç` });
      pick.checked = chosen.has(step);
      pick.addEventListener("change", () => { chosen[pick.checked ? "add" : "delete"](step); share.hidden = !chosen.size; });
    }
    return h("div", { class: "row" }, pick, h("b", {}, String(n)), fields, !readOnly && h("span", { class: "row-tools" },
      h("button", { type: "button", "aria-label": `${n}. adımı yukarı al`, onclick: () => i && move(i, i - 1) }, "↑"),
      h("button", { type: "button", "aria-label": `${n}. adımı aşağı al`, onclick: () => i < steps.length - 1 && move(i, i + 1) }, "↓"),
      h("button", { type: "button", "aria-label": `${n}. adımı sil`, onclick: () => { steps.splice(i, 1); draw(); } }, "✕")));
  }

  function draw() {
    list.replaceChildren(...steps.map(row));
    share.hidden = !chosen.size;
  }
  draw();
  const add = (step) => { steps.push(step); draw(); };
  return h("div", {}, list, !readOnly && h("div", { class: "actions" },
    h("button", { type: "button", onclick: () => add(newStep(api ? "assert_response" : "click", blocks)) }, "+ Adım ekle"),
    shareable && h("button", { type: "button", onclick: () => {
      if (blocks.length) add(newStep("use", blocks));
      else notice.textContent = "Henüz ortak adım yok. Adımları işaretleyip \"ortak adım yap\" diyerek oluşturun.";
    } }, "+ Ortak adım ekle"), notice), shareable && !readOnly && share);
}

// Senaryonun bir bölümü: ön koşul, test adımları veya bitince yapılacaklar.
function section(kind, title, hint, editor) {
  return h("section", { class: `panel zone ${kind}` }, h("h2", {}, title), h("p", { class: "muted" }, hint), editor);
}

function newStep(action, blocks) {
  if (action === "goto") return { action, url: "{{base_url}}" };
  if (action === "use") return { action, value: blocks[0].name };
  if (action === "assert_url" || action === "assert_screenshot") return { action, value: "" };
  if (action === "assert_accessible") return { action, value: "serious" };
  if (action === "back") return { action };
  if (action === "assert_response") return { action, url: "{{base_url}}" };
  if (action === "swipe") return { action, value: "up" };
  const step = { action, target: ["fill", "select", "upload"].includes(action) ? { label: "" } : { role: "button" } };
  if (action === "press") step.value = "Enter";
  else if (action in VALUE_HINT) step.value = "";
  return step;
}

const NEW_CASE = () => ({ name: "Yeni test", screen: "", tags: [],
  steps: [{ action: "goto", url: "{{base_url}}" }, { action: "assert_visible", target: { text: "Giriş" } }] });

// İlk satır sütun adları; her satır ayrı koşum. Excel'den yapıştırılabilir (sekme veya ;).
function dataEditor(data, readOnly) {
  const rows = data.data || [];
  const separator = rows.some((r) => Object.values(r).some((v) => String(v).includes(";"))) ? "\t" : ";";
  const node = h("textarea", { class: "data", spellcheck: "false", "aria-label": "Test verisi",
    placeholder: "kullanici;beklenen\ndemo;Hoş geldiniz" });
  if (rows.length) {
    node.value = [Object.keys(rows[0]), ...rows.map((r) => Object.values(r))].map((c) => c.join(separator)).join("\n");
  }
  node.readOnly = readOnly;
  node.addEventListener("input", () => {
    const lines = node.value.split("\n").filter((line) => line.trim());
    const by = lines[0]?.includes("\t") ? "\t" : ";";
    const [names, ...values] = lines.map((line) => line.split(by).map((cell) => cell.trim()));
    if (values.length) data.data = values.map((cells) => Object.fromEntries(names.map((n, i) => [n, cells[i] ?? ""])));
    else delete data.data;
  });
  const file = h("input", { type: "file", accept: ".csv,.txt", "aria-label": "CSV dosyası" });
  file.addEventListener("change", async () => {
    if (!file.files[0]) return;
    const text = (await file.files[0].text()).replace(/^\uFEFF/, "").replace(/\r/g, "");
    const head = text.split("\n")[0];
    node.value = head.includes(";") || head.includes("\t") ? text : text.replace(/,/g, ";"); // basit CSV (tırnaksız)
    node.dispatchEvent(new Event("input"));
  });
  return h("div", {}, node, !readOnly && h("label", { class: "muted" }, "CSV dosyasından yükle ", file), h("p", { class: "muted" }, "Adımlarda {{sütun}} olarak kullanın. Parola yazmayın; {{secret:ad}} kullanın."));
}

function platformSelect(data, readOnly, changed) {
  const node = h("select", {}, [["web", "Web"], ["api", "API (tarayıcısız)"], ["android", "Android"], ["ios", "iOS"]]
    .map(([value, text]) => h("option", { value, selected: value === (data.platform || "web") }, text)));
  node.disabled = readOnly;
  node.addEventListener("change", () => { data.platform = node.value; changed(); });
  return node;
}

function prioritySelect(data, readOnly) {
  const node = h("select", {}, [["P1", "P1 · kritik"], ["P2", "P2 · normal"], ["P3", "P3 · düşük"]]
    .map(([value, text]) => h("option", { value, selected: value === (data.priority || "P2") }, text)));
  node.disabled = readOnly;
  node.addEventListener("change", () => (data.priority = node.value));
  return node;
}

async function editorPage(id) {
  const [test, blocks, projects] = await Promise.all([
    id === "new" ? { name: "Yeni test", case: recorded || NEW_CASE() } : api(`/tests/${id}`), api("/blocks"), api("/projects")]);
  let project = test.project || (id === "new" && projects.find((p) => String(p.id) === listFilters.project)?.name) || "";
  if (id === "new") recorded = null; // kayıttan gelen senaryo bir kez açılır
  const readOnly = !can("designer");
  const notice = h("p", { class: "notice", role: "alert" });
  const body = h("div");
  let data = test.case;
  let source = null; // YAML görünümündeyken metin alanı

  // Açılır liste; listede yoksa "Yeni proje" seçilip adı yazılır (kayıtta eklenir).
  const projectField = () => {
    const known = projects.map((p) => p.name);
    const names = unique(project && !known.includes(project) ? [...known, project] : known);
    const NEW = "\u0000yeni";
    const list = h("select", { "aria-label": "Proje" },
      options(names.map((n) => [n, n]), "— proje seçin —"), !readOnly && h("option", { value: NEW }, "+ Yeni proje…"));
    const name = h("input", { "aria-label": "Yeni proje adı", placeholder: "Yeni proje adı", maxlength: 100, hidden: "" });
    list.value = project;
    list.disabled = readOnly;
    list.addEventListener("change", () => {
      name.hidden = list.value !== NEW;
      project = list.value === NEW ? name.value : list.value;
      if (!name.hidden) name.focus();
    });
    name.addEventListener("input", () => (project = name.value));
    return h("div", { class: "field" }, h("span", {}, "Proje"), list, name);
  };
  const showForm = () => {
    source = null;
    const text = (label, value, onInput, placeholder) => {
      const node = h("input", { value: value ?? "", placeholder });
      node.addEventListener("input", () => onInput(node.value));
      node.disabled = readOnly;
      return field(label, node);
    };
    data.setup = data.setup || [];
    data.steps = data.steps || [];
    data.teardown = data.teardown || [];
    body.replaceChildren(
      panel(null, h("div", { class: "grid3" },
        text("Senaryo adı", data.name, (v) => (data.name = v)),
        field("Tür", platformSelect(data, readOnly, () => {
          // Dokunulmamış yeni senaryo API'ye çevrilirse hazır adımlar da API adımı olur.
          if (data.platform === "api" && JSON.stringify(data.steps) === JSON.stringify(NEW_CASE().steps))
            data.steps = [newStep("assert_response", blocks)];
          showForm();
          showDryRun();
        })),
        field("Öncelik", prioritySelect(data, readOnly)),
        projectField(),
        text("Ekran / modül", data.screen, (v) => (data.screen = v), "ör. Kredi Başvurusu"),
        text("Test hesabı havuzu", data.account, (v) => (data.account = v), "boş: kullanılmaz"),
        text("Etiketler", (data.tags || []).join(", "), (v) => (data.tags = v.split(",").map((t) => t.trim()).filter(Boolean)), "smoke, regresyon"),
        text("Gereksinimler", (data.requirements || []).join(", "), (v) => (data.requirements = v.split(",").map((t) => t.trim()).filter(Boolean)), "ör. KRD-12, KRD-15"))),
      section("pre", "Ön koşul", "Testten önce hazır olması gerekenler (ör. giriş). Burada kalınırsa sonuç \"ön koşul sağlanamadı\" olur.",
        stepsEditor(data.setup, blocks, readOnly, true, data.platform === "api")),
      section("main", "Test adımları", "Asıl doğrulanan akış. En az bir doğrulama adımı gerekir.",
        stepsEditor(data.steps, blocks, readOnly, true, data.platform === "api")),
      section("post", "Bitince", "Temizlik adımları (ör. çıkış). Test kalsa da çalışır, sonucu değiştirmez.",
        stepsEditor(data.teardown, blocks, readOnly, true, data.platform === "api")),
      panel("Test verisi (isteğe bağlı)", dataEditor(data, readOnly)));
  };
  const showYaml = async () => {
    source = h("textarea", { spellcheck: "false", "aria-label": "Test tanımı (YAML)" });
    source.value = (await api("/convert", "POST", { case: data })).source;
    source.readOnly = readOnly;
    body.replaceChildren(panel("Adımlar (YAML)", source));
  };
  const toggle = h("button", { type: "button" }, "YAML görünümü");
  toggle.addEventListener("click", action(notice, async () => {
    if (source) {
      data = (await api("/convert", "POST", { source: source.value })).case;
      showForm();
      showDryRun();
    } else await showYaml();
    toggle.textContent = source ? "Form görünümü" : "YAML görünümü";
  }));

  const save = action(notice, async () => {
    const text = source ? source.value : (await api("/convert", "POST", { case: data })).source;
    await api(id === "new" ? "/tests" : `/tests/${id}`, id === "new" ? "POST" : "PUT", { source: text, project });
    location.hash = "#/tests";
  });
  // Listeye dönmeden çalıştırma; değişiklik varsa önce kaydeder (yoksa yeni sürüm açılmaz).
  async function runControls() {
    const environments = await api("/environments");
    const select = h("select", { "aria-label": "Çalıştırma ortamı" }, environments.map((e) => h("option", { value: e.id }, e.name)));
    const last = localStorage.getItem("runEnvironment");
    if (environments.some((e) => String(e.id) === last)) select.value = last;
    const loaded = id === "new" ? null : (await api("/convert", "POST", { case: test.case })).source;
    const loadedProject = project;
    const start = action(notice, async () => {
      localStorage.setItem("runEnvironment", select.value);
      let testId = id;
      const text = readOnly ? loaded : await current();
      if (!readOnly && (text !== loaded || project !== loadedProject)) {
        const saved = await api(id === "new" ? "/tests" : `/tests/${id}`, id === "new" ? "POST" : "PUT", { source: text, project });
        testId = saved.id || id;
      }
      const run = await api("/runs", "POST", { test_id: Number(testId), environment_id: Number(select.value),
        show_browser: localStorage.getItem("showBrowser") === "1" });
      location.hash = run.batch_id ? `#/batches/${run.batch_id}` : `#/runs/${run.id}`;
    });
    return [select, h("button", { type: "button", title: "Değişiklik varsa önce kaydeder", onclick: start }, "Çalıştır")];
  }
  const copy = action(notice, async () => {
    const text = (await api("/convert", "POST", { case: { ...data, name: `${data.name} (kopya)` } })).source;
    const saved = await api("/tests", "POST", { source: text, project });
    location.hash = `#/tests/${saved.id}`;
  });
  const draft = !readOnly && has("ai") && await draftPanel((result) => {
    data = result.case;
    showForm();
    toggle.textContent = "YAML görünümü";
  }, notice);

  showForm();
  const current = async () => source ? source.value : (await api("/convert", "POST", { case: data })).source;
  const dryRun = !readOnly && await dryRunPanel(current, notice);
  const showDryRun = () => { if (dryRun) dryRun.hidden = (data.platform || "web") !== "web"; };
  showDryRun();
  const runner = can("runner") && await runControls();
  // Karantina: yalnız yönetici; ayardan açılmadıysa panel görünmez.
  const q = test.quarantine;
  const quarantinePanel = () => {
    if (!q || !can("admin") || !(q.allowed_days || q.until)) return null;
    const reason = h("input", { class: "grow", "aria-label": "Karantina gerekçesi", placeholder: "Gerekçe (ör. üçüncü taraf servis kararsız)" });
    const days = h("input", { type: "number", class: "nth", "aria-label": "Karantina günü", min: 1, max: q.allowed_days, value: Math.min(7, q.allowed_days) });
    const set = (value) => action(notice, async () => {
      await api(`/tests/${id}/quarantine`, "PUT", { days: value(), reason: reason.value });
      render();
    });
    return panel("Karantina", q.until
      ? [h("p", {}, `${q.until} gününe kadar karantinada: ${q.reason}. Kalması pipeline'ı düşürmez.`),
        h("button", { type: "button", onclick: set(() => 0) }, "Karantinadan çıkar")]
      : [h("p", { class: "muted" }, "Kararsız bir testi süreli olarak kapının dışında tutar; koşmaya ve raporda görünmeye devam eder."),
        h("div", { class: "actions" }, reason, days, h("button", { type: "button", onclick: set(() => Number(days.value)) }, "Karantinaya al"))]);
  };
  return [
    head(test.code ? `${test.code} · ${test.name}` : test.name, test.approval === "pending" && h("span", { class: "badge queued" }, "Onay bekliyor"),
      !readOnly && test.approval === "pending" && h("button", { type: "button", onclick: action(notice, async () => {
        await api(`/tests/${id}/approve`, "POST", { version: test.version });
        render();
      }) }, "Onayla"),
      toggle, !readOnly && id !== "new" && h("button", { type: "button", onclick: copy }, "Kopyala"),
      !readOnly && h("button", { class: "primary", onclick: save }, "Kaydet"), runner),
    notice, draft, body, dryRun, quarantinePanel(),
  ];
}

// Kaydetmeden deneme: hiçbir şey yazılmaz / tıklanmaz; sonuç bilgi amaçlıdır.
const CHECK_STATE = { found: ["Bulundu", "passed"], missing: ["Bulunamadı", "failed"], skipped: ["Denenemedi", "queued"] };

async function dryRunPanel(source, notice) {
  const environments = await api("/environments");
  const select = h("select", { "aria-label": "Deneme ortamı" }, environments.map((e) => h("option", { value: e.id }, e.name)));
  const results = h("div");
  const button = h("button", { type: "button" }, "Senaryoyu dene");
  button.addEventListener("click", action(notice, async () => {
    button.disabled = true;
    try {
      const reply = await api("/drafts/check", "POST", { source: await source(), environment_id: Number(select.value) });
      results.replaceChildren(table(["#", "Adım", "Sonuç"], reply.steps.map((s) => [s.number, readableStep(s.description),
        h("span", { class: `badge ${CHECK_STATE[s.state][1]}` }, CHECK_STATE[s.state][0])]), "Adım yok."));
    } finally { button.disabled = false; }
  }));
  return panel("Kuru koşum (değiştirmeden dene)", h("div", { class: "actions" }, select, button),
    h("p", { class: "muted" }, "Sayfa açılır ve öğeler aranır; yazılmaz, tıklanmaz. İlk tıklamadan sonraki adımlar denenemez."), results);
}

// Gereksinim metninden birden fazla taslak; her biri kullanıcı "Kaydet" derse kaydedilir.
function requirementDrafts(environment, notice) {
  const text = h("textarea", { class: "data", "aria-label": "Gereksinim metni",
    placeholder: "Gereksinimi veya kontrol listesini yapıştırın" });
  const file = h("input", { type: "file", accept: ".txt,.md,.csv", "aria-label": "Gereksinim dosyası" });
  file.addEventListener("change", async () => { if (file.files[0]) text.value = (await file.files[0].text()).slice(0, 8000); });
  const output = h("div");
  const button = h("button", { type: "button" }, "Metinden taslaklar üret");
  const card = (draft) => {
    if (draft.error) return h("p", { class: "notice" }, `${draft.sentence} — üretilemedi: ${draft.error}`);
    const state = h("span", { class: "muted", role: "status" });
    const save = h("button", { type: "button" }, "Kaydet");
    save.addEventListener("click", action(state, async () => {
      await api("/tests", "POST", { source: draft.source });
      save.disabled = true;
      state.textContent = "Kaydedildi";
    }));
    return h("details", {}, h("summary", {}, draft.sentence),
      h("ol", {}, draft.case.steps.map((s) => h("li", {}, readableStep(s)))),
      h("details", {}, h("summary", {}, "YAML"), h("pre", {}, draft.source)), h("div", { class: "actions" }, save, state));
  };
  button.addEventListener("click", action(notice, async () => {
    button.disabled = true;
    button.textContent = "Üretiliyor…";
    try {
      const reply = await api("/drafts/scenarios", "POST", { text: text.value, environment_id: Number(environment.value) });
      output.replaceChildren(...reply.drafts.map(card));
    } finally {
      button.disabled = false;
      button.textContent = "Metinden taslaklar üret";
    }
  }));
  return h("details", {}, h("summary", {}, "Gereksinim metninden birden fazla taslak"), text,
    h("div", { class: "actions" }, file, button), output);
}

async function draftPanel(apply, notice) {
  const environments = await api("/environments");
  const select = h("select", { "aria-label": "Taslak ortamı" }, environments.map((e) => h("option", { value: e.id }, e.name)));
  const last = localStorage.getItem("runEnvironment");
  if (environments.some((e) => String(e.id) === last)) select.value = last;
  const sentence = h("textarea", { class: "sentence", "aria-label": "Ne test etmek istiyorsun?",
    placeholder: "Adımları yazın, ör.\nGiriş'e tıkla\nKullanıcı adını yaz\n'Hoş geldiniz' yazısını gör\n(Ctrl+Enter ile üretilir)" });
  const button = h("button", { type: "button", class: "primary" }, "Taslak üret");
  sentence.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !button.disabled) button.click();
  });
  button.addEventListener("click", async () => {
    button.disabled = true;
    notice.textContent = "";
    localStorage.setItem("runEnvironment", select.value);
    const started = Date.now();
    const tick = () => { button.textContent = `Üretiliyor… ${Math.round((Date.now() - started) / 1000)} sn`; };
    tick();
    const timer = setInterval(tick, 1000);
    try {
      apply(await api("/drafts", "POST", { sentence: sentence.value, environment_id: Number(select.value) }));
      notice.textContent = "Taslak hazır. İlk tıklamadan sonraki adımlar sayfada doğrulanamaz; kaydedip koşarak kontrol edin.";
    } catch (error) { notice.textContent = error.message; }
    clearInterval(timer);
    button.disabled = false;
    button.textContent = "Taslak üret";
  });
  return panel("Yapay zekâ ile taslak",
    sentence, h("div", { class: "actions" }, select, button),
    h("p", { class: "muted" }, "Cümle ve sayfanın yapısı seçili sağlayıcıya gönderilir. Taslağı inceleyip siz kaydedersiniz."),
    requirementDrafts(select, notice));
}

async function blocksPage(id) {
  const blocks = await api("/blocks");
  const current = blocks.find((b) => String(b.id) === id);
  const steps = current ? structuredClone(current.steps) : [];
  const notice = h("p", { class: "notice", role: "alert" });
  const name = h("input", { value: current?.name, placeholder: "ör. Giriş yap" });
  const save = action(notice, async () => {
    await api(current ? `/blocks/${current.id}` : "/blocks", current ? "PUT" : "POST", { name: name.value, steps });
    if (location.hash === "#/blocks") render(); else location.hash = "#/blocks";
  });
  return [
    head("Ortak adımlar"),
    h("p", { class: "muted" }, "Sık tekrarlanan adımları bir kez yazın; senaryolarda \"Ortak adım kullan\" ile çağırın. Bloğu değiştirince kullanan tüm senaryolar güncellenir."),
    notice,
    panel(null, table(["Blok", ...teamHead(), "Adım sayısı"],
      blocks.map((b) => [h("a", { href: `#/blocks/${b.id}` }, b.name), ...teamCell(b.team_id), b.steps.length]), "Henüz blok yok.")),
    can("designer") && panel(current ? `Bloğu düzenle: ${current.name}` : "Yeni blok",
      field("Blok adı", name), stepsEditor(steps, [], false),
      h("p", {}, h("button", { class: "primary", onclick: save }, "Bloğu kaydet"))),
  ];
}
