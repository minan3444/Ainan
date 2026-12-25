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
    try { await task(); } catch (error) { notice.textContent = error.message; }
  };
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

const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
const schedule = (p) => (p.run_time ? `${p.run_days.map((d) => DAYS[d]).join(", ")} ${p.run_time}` : "elle");
const batchLine = (b) => `${b.passed} geçti · ${b.failed} kaldı · ${b.error} hata · ${b.queued + b.running} bekliyor`;

async function suitesPage(id) {
  const [suites, tests, environments] = await Promise.all([api("/suites"), api("/tests"), api("/environments")]);
  const current = suites.find((s) => String(s.id) === id);
  const target = await targetSelect();
  const notice = h("p", { class: "notice", role: "alert" });
  const environment = h("select", { "aria-label": "Ortam" }, options(environments.map((e) => [e.id, e.name])));
  const name = h("input", { value: current?.name });
  const screen = h("select", {}, options(unique(tests.map((t) => t.screen)).map((s) => [s, s]), "—"));
  const tag = h("select", {}, options(unique(tests.flatMap((t) => t.tags)).map((t) => [t, t]), "—"));
  screen.value = current?.screen || "";
  tag.value = current?.tag || "";
  const picks = checklist(tests.map((t) => [t.id, `${t.screen ? t.screen + " / " : ""}${t.name}`]), current?.test_ids || []);
  const save = action(notice, async () => {
    await api(current ? `/suites/${current.id}` : "/suites", current ? "PUT" : "POST",
      { name: name.value, screen: screen.value, tag: tag.value, test_ids: picks.values() });
    if (location.hash === "#/suites") render(); else location.hash = "#/suites";
  });
  const run = (suite) => action(notice, async () => {
    const batch = await api(`/suites/${suite.id}/runs`, "POST", { environment_id: Number(environment.value), target: target.value });
    location.hash = `#/batches/${batch.id}`;
  });
  return [
    head("Setler", h("span", { class: "muted" }, "Ortam"), environment, h("span", { class: "muted" }, "Makine"), target),
    notice,
    panel(null, table(["Set", ...teamHead(), "Kural", "Test", ""],
      suites.map((s) => [h("a", { href: `#/suites/${s.id}` }, s.name), ...teamCell(s.team_id),
        [s.screen && `ekran: ${s.screen}`, s.tag && `etiket: ${s.tag}`].filter(Boolean).join(", ") || "elle seçim",
        s.count, h("div", { class: "actions" }, can("runner") && h("button", { onclick: run(s) }, "Çalıştır"),
          removeButton(notice, `/suites/${s.id}`, s.name))]),
      "Henüz set yok.")),
    can("designer") && panel(current ? `Seti düzenle: ${current.name}` : "Yeni set",
      h("div", { class: "form" }, field("Set adı", name),
        field("Ekrandaki tüm testler", screen), field("Etiketi taşıyan testler", tag),
        h("span", { class: "muted" }, "Ayrıca elle ekle:"), picks.node,
        h("div", { class: "actions" }, h("button", { class: "primary", onclick: save }, "Seti kaydet")))),
  ];
}

async function plansPage(id) {
  const [plans, suites, environments, batches] = await Promise.all(
    [api("/plans"), api("/suites"), api("/environments"), api("/batches")]);
  const current = plans.find((p) => String(p.id) === id);
  const target = await targetSelect(current?.target);
  const notice = h("p", { class: "notice", role: "alert" });
  const name = h("input", { value: current?.name });
  const environment = h("select", {}, options(environments.map((e) => [e.id, e.name])));
  if (current) environment.value = current.environment_id;
  const picks = checklist(suites.map((s) => [s.id, `${s.name} (${s.count} test)`]), current?.suite_ids || []);
  const runTime = h("input", { type: "time", value: current?.run_time });
  const runDays = checklist(DAYS.map((d, i) => [i, d]), current?.run_days.length ? current.run_days : [0, 1, 2, 3, 4]);
  const save = action(notice, async () => {
    await api(current ? `/plans/${current.id}` : "/plans", current ? "PUT" : "POST",
      { name: name.value, environment_id: Number(environment.value), suite_ids: picks.values(),
        run_time: runTime.value, run_days: runDays.values(), target: target.value });
    if (location.hash === "#/plans") render(); else location.hash = "#/plans";
  });
  const run = (plan) => action(notice, async () => {
    const batch = await api(`/plans/${plan.id}/runs`, "POST");
    location.hash = `#/batches/${batch.id}`;
  });
  const names = (ids) => suites.filter((s) => ids.includes(s.id)).map((s) => s.name).join(", ");
  return [
    head("Planlar"),
    notice,
    panel(null, table(["Plan", ...teamHead(), "Setler", "Ortam", "Zamanlama", ""],
      plans.map((p) => [h("a", { href: `#/plans/${p.id}` }, p.name), ...teamCell(p.team_id), names(p.suite_ids),
        environments.find((e) => e.id === p.environment_id)?.name, schedule(p),
        h("div", { class: "actions" }, can("runner") && h("button", { onclick: run(p) }, "Planı çalıştır"),
          removeButton(notice, `/plans/${p.id}`, p.name))]),
      "Henüz plan yok.")),
    panel("Son toplu koşumlar", table(["Başlık", "Sonuç", "Başlatan", "Zaman"],
      batches.map((b) => [h("a", { href: `#/batches/${b.id}` }, b.title), batchLine(b), b.requested_by, when(b.created_at)]),
      "Henüz toplu koşum yok.")),
    can("designer") && panel(current ? `Planı düzenle: ${current.name}` : "Yeni plan",
      h("div", { class: "form" }, field("Plan adı", name), field("Plan ortamı", environment), picks.node,
        field("Makine", target), field("Otomatik koşum saati (boş: yalnız elle)", runTime),
        h("div", { class: "days" }, runDays.node),
        h("div", { class: "actions" }, h("button", { class: "primary", onclick: save }, "Planı kaydet")))),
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
