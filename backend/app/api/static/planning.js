// Set, plan ve toplu koşum sayfaları. Ortak yardımcılar app.js içindedir.
const field = (label, control) => h("label", { class: "field" }, h("span", {}, label), control);
const unique = (values) => [...new Set(values)].filter(Boolean).sort((a, b) => a.localeCompare(b, "tr"));
const options = (items, empty) => [empty != null && h("option", { value: "" }, empty),
  ...items.map(([value, label]) => h("option", { value }, label))];

function checklist(items, selected) {
  const boxes = items.map(([id, label]) => {
    const box = h("input", { type: "checkbox", value: id });
    box.checked = selected.includes(id);
    return { box, row: h("label", { class: "check" }, box, label) };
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
    values: () => boxes.filter((b) => b.box.checked).map((b) => Number(b.box.value)),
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
  const [plans, suites, environments, batches, projects] = await Promise.all(
    [api("/plans"), api("/suites"), api("/environments"), api("/batches"), api("/projects")]);
  const current = plans.find((p) => String(p.id) === id);
  const target = await targetSelect(current?.target);
  const notice = h("p", { class: "notice", role: "alert" });
  const name = h("input", { value: current?.name });
  const environment = h("select", {}, options(environments.map((e) => [e.id, e.name])));
  if (current) environment.value = current.environment_id;
  const picks = checklist(suites.map((s) => [s.id, `${s.name} (${s.count} test)`]), current?.suite_ids || []);
  const runTime = h("input", { type: "time", value: current?.run_time });
  const runDays = checklist(DAYS.map((d, i) => [i, d]), current?.run_days.length ? current.run_days : [0, 1, 2, 3, 4]);
  const body = () => ({ name: name.value, environment_id: Number(environment.value), suite_ids: picks.values(),
    run_time: runTime.value, run_days: runDays.values(), target: target.value });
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
            removeButton(notice, `/plans/${p.id}`, p.name))]),
        plans.length ? "Süzgece uyan plan yok." : "Henüz plan yok."));
  };
  fill();
  const form = h("div", { class: "form" }, field("Plan adı", name), field("Plan ortamı", environment), picks.node,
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
