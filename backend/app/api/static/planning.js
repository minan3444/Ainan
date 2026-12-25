// Set, plan ve toplu koşum sayfaları. Ortak yardımcılar app.js içindedir.
const field = (label, control) => h("label", { class: "field" }, h("span", {}, label), control);
const unique = (values) => [...new Set(values)].filter(Boolean).sort((a, b) => a.localeCompare(b, "tr"));
const options = (items, empty) => [empty != null && h("option", { value: "" }, empty),
  ...items.map(([value, label]) => h("option", { value }, label))];

function checklist(items, selected) {
  const boxes = items.map(([id, label]) => {
    const box = h("input", { type: "checkbox", value: id });
    box.checked = selected.includes(id);
    return { id, box, row: h("label", { class: "check" }, box, label) };
  });
  const list = h("div", { class: "checklist" }, boxes.map((b) => b.row));
  let node = list;
  if (items.length > 8) { // uzun listelerde arama ve toplu seçim
    const search = h("input", { "aria-label": "Listede ara", placeholder: "Listede ara" });
    search.addEventListener("input", () => {
      const words = search.value.toLocaleLowerCase("tr");
      boxes.forEach((b) => { b.row.hidden = !b.row.textContent.toLocaleLowerCase("tr").includes(words); });
    });
    const mark = (value) => () => boxes.filter((b) => !b.row.hidden).forEach((b) => { b.box.checked = value; });
    node = h("div", { class: "picker" }, h("div", { class: "actions" }, search,
      h("button", { type: "button", onclick: mark(true) }, "Görünenleri seç"),
      h("button", { type: "button", onclick: mark(false) }, "Görünenleri bırak")), list);
  }
  return {
    node,
    values: () => boxes.filter((b) => b.box.checked).map((b) => b.id),
  };
}

// Kaydet / çalıştır düğmelerinin ortak hata gösterimi
function action(notice, task) {
  return async () => {
    notice.textContent = "";
    try { await task(); } catch (error) {
      notice.textContent = error.message;
      notice.scrollIntoView({ block: "nearest" });  // sayfa kaydırılmışsa hata gözden kaçmasın
    }
  };
}

// Proje ve ekran süzgeci. rows: { project_ids, screens }; ekran listesi seçili projeye göre daralır.
function projectFilter(projects, rows, changed) {
  const project = h("select", { "aria-label": "Proje süzgeci" }, options(projects.map((p) => [p.id, p.name]), "Tüm projeler"));
  const screen = h("select", { "aria-label": "Ekran" });
  const fill = () => {
    const inProject = rows.filter((r) => !project.value || r.project_ids.includes(Number(project.value)));
    screen.replaceChildren(...options(unique(inProject.flatMap((r) => r.screens)).map((s) => [s, s]), "Tüm ekranlar").filter(Boolean));
    screen.value = listFilters.screen;
    if (screen.selectedIndex < 0) screen.value = "";
  };
  project.value = listFilters.project;
  if (project.selectedIndex < 0) project.value = "";
  fill();
  project.addEventListener("change", () => { listFilters.project = project.value; fill(); listFilters.screen = screen.value; changed(); });
  screen.addEventListener("change", () => { listFilters.screen = screen.value; changed(); });
  const matches = (ids, screens) => (!project.value || ids.includes(Number(project.value)))
    && (!screen.value || screens.includes(screen.value));
  return { project, screen, matches };
}

// Liste solda, form sağda; sayfa kaymaz, uzun içerik kendi panelinde kayar.
const split = (left, right) => h("div", { class: right ? "split" : "split single" }, left, right);
const sidePanel = (title, body, ...foot) => h("section", { class: "panel" }, h("h2", {}, title),
  h("div", { class: "scroll" }, body), foot.length > 0 && h("div", { class: "actions foot" }, foot));

async function projectsPage(id) {
  const projects = await api("/projects");
  const current = projects.find((p) => String(p.id) === id);
  const notice = h("p", { class: "notice", role: "alert" });
  const name = h("input", { value: current?.name, placeholder: "ör. Mobil Bankacılık", maxlength: 100 });
  const search = h("input", { class: "grow", "aria-label": "Proje ara", placeholder: "Proje adı ile ara" });
  const list = h("div", { class: "scroll" });
  const fill = () => {
    const words = search.value.toLocaleLowerCase("tr");
    list.replaceChildren(table(["Proje", ...teamHead(), "Test", "Ekranlar", ""],
      projects.filter((p) => p.name.toLocaleLowerCase("tr").includes(words)).map((p) => [
        h("a", { href: `#/projects/${p.id}` }, p.name), ...teamCell(p.team_id), p.tests, p.screens.join(", "),
        h("div", { class: "actions" },
          can("designer") && h("button", { onclick: () => { location.hash = `#/projects/${p.id}`; } }, "Düzenle"),
          removeButton(notice, `/projects/${p.id}`, p.name))]),
      "Proje bulunamadı."));
  };
  search.addEventListener("input", fill);
  fill();
  const body = () => ({ name: name.value });
  const save = action(notice, async () => {
    await api(current ? `/projects/${current.id}` : "/projects", current ? "PUT" : "POST", body());
    if (location.hash === "#/projects") render(); else location.hash = "#/projects";
  });
  const form = h("div", { class: "form" }, field("Proje adı", name));
  const submit = saveButton(form, body, save, "Projeyi kaydet");
  name.addEventListener("keydown", (event) => { if (event.key === "Enter" && !submit.disabled) save(); });
  return [
    head("Projeler"),
    notice,
    split(h("section", { class: "panel" }, h("div", { class: "actions" }, search), list),
      can("designer") && sidePanel(current ? `Projeyi düzenle: ${current.name}` : "Yeni proje",
        form, submit)),
  ];
}

// Koşumun yapılacağı makine veya grup; boş = sunucu ya da boştaki herhangi bir makine
async function targetSelect(current) {
  const targets = await api("/targets");
  const node = h("select", { "aria-label": "Makine" }, options(targets.map((t) => [t, t]), "Herhangi biri"));
  node.value = current || "";
  return node;
}

// Silme geri alınamaz; geçmiş koşumlar silinmez.
const removeButton = (notice, path, name) => can("designer") && h("button", {
  onclick: action(notice, async () => {
    if (!window.confirm(`"${name}" silinsin mi? Geçmiş koşumlar kalır.`)) return;
    await api(path, "DELETE");
    if (location.hash.split("/")[2]) location.hash = `#/${location.hash.split("/")[1]}`; else render();
  }),
}, "Sil");

// Kaydet düğmesi, formda bir şey değişene kadar pasif; eski haline dönülürse yine pasif.
function saveButton(form, body, save, label) {
  const button = h("button", { class: "primary", onclick: save }, label);
  const initial = JSON.stringify(body());
  const check = () => { button.disabled = JSON.stringify(body()) === initial; };
  for (const event of ["input", "change", "click"]) form.addEventListener(event, check);
  check();
  return button;
}

const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
const schedule = (p) => (p.run_time ? `${p.run_days.map((d) => DAYS[d]).join(", ")} ${p.run_time}` : "elle");
const batchLine = (b) => `${b.passed} geçti · ${b.failed} kaldı · ${b.error} hata · ${b.queued + b.running} bekliyor`;

async function suitesPage(id) {
  const [suites, tests, environments, projects] = await Promise.all(
    [api("/suites"), api("/tests"), api("/environments"), api("/projects")]);
  const current = suites.find((s) => String(s.id) === id);
  const target = await targetSelect();
  const notice = h("p", { class: "notice", role: "alert" });
  const environment = h("select", { "aria-label": "Ortam" }, options(environments.map((e) => [e.id, e.name])));
  const name = h("input", { value: current?.name });
  const screen = h("select", {}, options(unique(tests.map((t) => t.screen)).map((s) => [s, s]), "—"));
  const tag = h("select", {}, options(unique(tests.flatMap((t) => t.tags)).map((t) => [t, t]), "—"));
  screen.value = current?.screen || "";
  tag.value = current?.tag || "";
  const picks = checklist(tests.map((t) => [t.id, [t.project, t.screen, t.name].filter(Boolean).join(" / ")]), current?.test_ids || []);
  const body = () => ({ name: name.value, screen: screen.value, tag: tag.value, test_ids: picks.values() });
  const save = action(notice, async () => {
    await api(current ? `/suites/${current.id}` : "/suites", current ? "PUT" : "POST", body());
    if (location.hash === "#/suites") render(); else location.hash = "#/suites";
  });
  const run = (suite) => action(notice, async () => {
    const batch = await api(`/suites/${suite.id}/runs`, "POST", { environment_id: Number(environment.value), target: target.value });
    location.hash = `#/batches/${batch.id}`;
  });
  const list = h("div", { class: "scroll" });
  const by = projectFilter(projects, suites, () => fill());
  const fill = () => list.replaceChildren(table(["Set", ...teamHead(), "Kural", "Test", ""],
    suites.filter((s) => by.matches(s.project_ids, s.screens)).map((s) => [h("a", { href: `#/suites/${s.id}` }, s.name), ...teamCell(s.team_id),
      [s.screen && `ekran: ${s.screen}`, s.tag && `etiket: ${s.tag}`].filter(Boolean).join(", ") || "elle seçim",
      s.count, h("div", { class: "actions" }, can("runner") && h("button", { onclick: run(s) }, "Çalıştır"),
        removeButton(notice, `/suites/${s.id}`, s.name))]),
    suites.length ? "Süzgece uyan set yok." : "Henüz set yok."));
  fill();
  const form = h("div", { class: "form" }, field("Set adı", name),
    field("Ekrandaki tüm testler", screen), field("Etiketi taşıyan testler", tag),
    h("span", { class: "muted" }, "Ayrıca elle ekle:"), picks.node);
  return [
    head("Setler", h("span", { class: "muted" }, "Ortam"), environment, h("span", { class: "muted" }, "Makine"), target,
      current && h("a", { href: "#/suites" }, h("button", {}, "Yeni set"))),
    notice,
    split(h("section", { class: "panel" }, h("div", { class: "actions" }, by.project, by.screen), list),
      can("designer") && sidePanel(current ? `Seti düzenle: ${current.name}` : "Yeni set",
        form, saveButton(form, body, save, "Seti kaydet"))),
  ];
}

async function plansPage(id) {
  const [plans, suites, environments, batches, projects, tests] = await Promise.all(
    [api("/plans"), api("/suites"), api("/environments"), api("/batches"), api("/projects"), api("/tests")]);
  const current = plans.find((p) => String(p.id) === id);
  const target = await targetSelect(current?.target);
  const notice = h("p", { class: "notice", role: "alert" });
  const name = h("input", { value: current?.name });
  const environment = h("select", {}, options(environments.map((e) => [e.id, e.name])));
  if (current) environment.value = current.environment_id;
  const picks = checklist(suites.map((s) => [s.id, `${s.name} (${s.count} test)`]), current?.suite_ids || []);
  const priorities = checklist([["P1", "P1 · kritik"], ["P2", "P2 · normal"], ["P3", "P3 · düşük"]], current?.priorities?.split(",") || []);
  const preview = h("div", { class: "preview" });
  const showPreview = () => {
    const ids = new Set(suites.filter((s) => picks.values().includes(s.id)).flatMap((s) => s.member_ids));
    const members = tests.filter((t) => ids.has(t.id));
    const wanted = priorities.values();
    const shown = members.filter((t) => !wanted.length || wanted.includes(t.priority))
      .sort((a, b) => a.priority.localeCompare(b.priority) || a.id - b.id);
    const counts = ["P1", "P2", "P3"].map((p) => [p, shown.filter((t) => t.priority === p).length])
      .filter(([, n]) => n).map(([p, n]) => `${p}: ${n}`).join(", ");
    const left = members.length - shown.length;
    preview.replaceChildren(
      h("p", { role: "status" }, h("b", {}, `Koşulacak testler: ${shown.length}`), counts && ` (${counts})`,
        left > 0 && h("span", { class: "muted" }, ` · öncelik seçimi dışında: ${left}`)),
      !ids.size ? h("p", { class: "muted" }, "Listeyi görmek için set seçin.")
        : h("div", { class: "preview-list" }, table(["ID", "Test", "Öncelik"],
          shown.map((t) => [h("span", { class: "nowrap" }, t.code),
            h("span", {}, h("a", { href: `#/tests/${t.id}` }, t.name), t.approval === "pending" && h("span", { class: "badge queued" }, "Onay bekliyor")), t.priority]),
          "Seçilen önceliklerde test yok.")));
  };
  const runTime = h("input", { type: "time", value: current?.run_time });
  const runDays = checklist(DAYS.map((d, i) => [i, d]), current?.run_days.length ? current.run_days : [0, 1, 2, 3, 4]);
  const body = () => ({ name: name.value, environment_id: Number(environment.value), suite_ids: picks.values(),
    run_time: runTime.value, run_days: runDays.values(), target: target.value, priorities: priorities.values().sort().join(",") });
  const save = action(notice, async () => {
    await api(current ? `/plans/${current.id}` : "/plans", current ? "PUT" : "POST", body());
    if (location.hash === "#/plans") render(); else location.hash = "#/plans";
  });
  const run = (plan) => action(notice, async () => {
    const batch = await api(`/plans/${plan.id}/runs`, "POST");
    location.hash = `#/batches/${batch.id}`;
  });
  const names = (ids) => suites.filter((s) => ids.includes(s.id)).map((s) => s.name).join(", ");
  const list = h("div", { class: "scroll" });
  const by = projectFilter(projects, plans, () => fill());
  let shownBatches = false;
  const tab = (label, value) => h("button", { type: "button", role: "tab", onclick: () => { shownBatches = value; fill(); } }, label);
  const buttons = [tab("Planlar", false), tab("Son toplu koşumlar", true)];
  const filtersRow = h("div", { class: "actions" }, by.project, by.screen);
  const fill = () => {
    buttons.forEach((b, i) => b.setAttribute("aria-selected", String((i === 1) === shownBatches)));
    filtersRow.hidden = shownBatches;
    list.replaceChildren(shownBatches
      ? table(["Başlık", "Sonuç", "Başlatan", "Zaman"],
        batches.map((b) => [h("a", { href: `#/batches/${b.id}` }, b.title), batchLine(b), b.requested_by, when(b.created_at)]),
        "Henüz toplu koşum yok.")
      : table(["Plan", ...teamHead(), "Setler", "Ortam", "Zamanlama", ""],
        plans.filter((p) => by.matches(p.project_ids, p.screens)).map((p) => [h("a", { href: `#/plans/${p.id}` }, p.name), ...teamCell(p.team_id), names(p.suite_ids),
          environments.find((e) => e.id === p.environment_id)?.name, schedule(p),
          h("div", { class: "actions" }, can("runner") && h("button", { onclick: run(p) }, "Planı çalıştır"),
            h("a", { href: `#/history/${p.id}` }, h("button", {}, "Geçmiş")),
            removeButton(notice, `/plans/${p.id}`, p.name))]),
        plans.length ? "Süzgece uyan plan yok." : "Henüz plan yok."));
  };
  fill();
  [picks.node, priorities.node].forEach((node) => node.addEventListener("change", showPreview));
  showPreview();
  const form = h("div", { class: "form" }, field("Plan adı", name), field("Plan ortamı", environment), picks.node,
    h("div", {}, h("span", { class: "muted" }, "Öncelik (hiçbiri işaretli değilse hepsi koşar)"), h("div", { class: "days" }, priorities.node)),
    preview,
    field("Makine", target), field("Otomatik koşum saati (boş: yalnız elle)", runTime),
    h("div", { class: "days" }, runDays.node));
  return [
    head("Planlar", current && h("a", { href: "#/plans" }, h("button", {}, "Yeni plan"))),
    notice,
    split(h("section", { class: "panel" }, h("div", { class: "tabs", role: "tablist" }, buttons), filtersRow, list),
      can("designer") && sidePanel(current ? `Planı düzenle: ${current.name}` : "Yeni plan",
        form, saveButton(form, body, save, "Planı kaydet"))),
  ];
}

async function batchPage(id) {
  const batch = await api(`/batches/${id}`);
  if (batch.queued + batch.running) timer = setTimeout(render, 2000);
  return [
    head(batch.title, h("a", { href: `/api/batches/${id}/report.html`, download: "" }, "Raporu indir"),
      h("a", { href: `/api/batches/${id}/junit.xml`, download: "" }, "JUnit indir"),
      h("button", { onclick: () => window.print() }, "Yazdır / PDF")),
    h("p", { class: "muted" }, `${batch.total} test · ${batchLine(batch)}`),
    panel("Koşumlar", runTable(batch.runs)),
  ];
}

const RESULTS = [["passed", "Geçti"], ["failed", "Kaldı"], ["running", "Sürüyor"]];
const PERIODS = [["30", "Son 30 gün"], ["7", "Son 7 gün"], ["90", "Son 90 gün"]];

// Bütün koşumlar: plan koşumları ve tek tek test koşumları; süzme ve sayfalama sunucuda.
async function historyPage(planId) {
  const plans = await api("/plans");
  const notice = h("p", { class: "notice", role: "alert" });
  const plan = h("select", { "aria-label": "Plan süzgeci" }, options(plans.map((p) => [p.id, p.name]), "Tüm planlar ve setler"));
  plan.value = planId || "";
  const search = h("input", { class: "grow", "aria-label": "Koşumlarda test ara", placeholder: "Test adı veya TC-00001" });
  const result = h("select", { "aria-label": "Sonuç süzgeci" }, options(RESULTS, "Tüm sonuçlar"));
  const period = h("select", { "aria-label": "Tarih süzgeci" }, options(PERIODS, "Tüm tarihler"));
  const list = h("div", { class: "scroll" });
  const pager = h("div", { class: "actions" });
  let single = false, page = 1, wanted = 0;
  const report = (kind, id) => h("a", { href: `/api/${kind}/${id}/report.html`, download: "" }, "İndir");
  const load = async () => {
    const mine = ++wanted;
    const query = new URLSearchParams({ result: result.value, days: period.value || "0", page });
    if (single) query.set("q", search.value);
    else query.set("plan", plan.value || "0");
    const data = await api(`/history/${single ? "runs" : "batches"}?${query}`);
    if (mine !== wanted) return; // daha yeni bir süzme istendi
    page = data.page;
    buttons.forEach((b, i) => b.setAttribute("aria-selected", String((i === 1) === single)));
    plan.hidden = single;
    search.hidden = !single;
    list.replaceChildren(single
      ? table(["Durum", "Test", "Öncelik", "Ortam", "Başlatan", "Zaman", "Süre", "Rapor"],
        data.items.map((r) => [h("span", {}, badge(r.status), r.precondition && h("span", { class: "badge queued" }, "ön koşul")), h("a", { href: `#/runs/${r.id}` }, `${r.code} ${r.test} (v${r.version})${r.row ? ` · satır ${r.row}` : ""}`),
          r.priority, r.environment, r.requested_by, when(r.created_at), r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn`, report("runs", r.id)]),
        "Bu süzgece uyan koşum yok.")
      : table(["Plan / set", "Sonuç", "Başlatan", "Zaman", "Rapor"],
        data.items.map((b) => [h("a", { href: `#/batches/${b.id}` }, b.title), batchLine(b), b.requested_by, when(b.created_at), report("batches", b.id)]),
        "Bu süzgece uyan toplu koşum yok."));
    const step = (label, to, off) => {
      const button = h("button", { type: "button", onclick: () => { page = to; refresh(); } }, label);
      button.disabled = off;
      return button;
    };
    pager.replaceChildren(step("‹ Önceki", data.page - 1, data.page <= 1),
      h("span", { class: "muted" }, `Sayfa ${data.page} / ${data.pages} · ${data.total} kayıt`),
      step("Sonraki ›", data.page + 1, data.page >= data.pages));
  };
  const refresh = action(notice, load);
  const filter = () => { page = 1; refresh(); };
  const tab = (label, value) => h("button", { type: "button", role: "tab", onclick: () => { single = value; filter(); } }, label);
  const buttons = [tab("Plan ve set koşumları", false), tab("Test koşumları", true)];
  [plan, result, period].forEach((box) => box.addEventListener("change", filter));
  search.addEventListener("input", filter);
  await load();
  return [
    head("Koşum geçmişi"),
    notice,
    h("section", { class: "panel" }, h("div", { class: "tabs", role: "tablist" }, buttons),
      h("div", { class: "actions" }, plan, search, result, period), list, pager),
  ];
}
