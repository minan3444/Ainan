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

async function projectsPage(id) {
  const projects = await api("/projects");
  const current = projects.find((p) => String(p.id) === id);
  return mountPage("projects", {
    projects: projects.map((p) => ({ ...p, team: teamName(p.team_id) })), current,
    onSave: saveItem("projects", current),
    onRemove: (project) => removeItem(`/projects/${project.id}`, project.name),
  });
}

const batchLine = (b) => `${b.passed} geçti · ${b.failed} kaldı · ${b.error} hata · ${b.queued + b.running} bekliyor`;

// Setler ve planlar Material UI ile çizilir (frontend/src); veriyi ve işlemleri burası verir.
const teamName = (id) => me.teams.find((t) => t.id === id)?.name || "—";

async function removeItem(path, name) {
  if (!window.confirm(`"${name}" silinsin mi? Geçmiş koşumlar kalır.`)) return;
  await api(path, "DELETE");
  if (location.hash.split("/")[2]) location.hash = `#/${location.hash.split("/")[1]}`; else render();
}

// Kaydedilince liste sayfasına döner; zaten oradaysa yeniden çizer.
const saveItem = (page, current) => async (body) => {
  await api(current ? `/${page}/${current.id}` : `/${page}`, current ? "PUT" : "POST", body);
  if (location.hash === `#/${page}`) render(); else location.hash = `#/${page}`;
};

const openRun = async (path, body) => {
  const batch = await api(path, "POST", body);
  location.hash = `#/batches/${batch.id}`;
};

const mountPage = (name, props) => [h("div", { class: "desk-page" }, window.AinanUI.show(name, {
  ...props, teamColumn: allTeams(), filters: listFilters, sorting, compare: compareCells,
  canDesign: can("designer"), canRun: can("runner"),
}, generation))];

async function suitesPage(id) {
  const [suites, tests, environments, projects, targets] = await Promise.all(
    [api("/suites"), api("/tests"), api("/environments"), api("/projects"), api("/targets")]);
  const current = suites.find((s) => String(s.id) === id);
  return mountPage("suites", {
    suites: suites.map((s) => ({ ...s, team: teamName(s.team_id) })), tests, environments, projects, targets, current,
    onSave: saveItem("suites", current),
    onRun: (suite, environment, target) => openRun(`/suites/${suite}/runs`, { environment_id: environment, target }),
    onRemove: (suite) => removeItem(`/suites/${suite.id}`, suite.name),
  });
}

async function plansPage(id) {
  const [plans, suites, environments, batches, projects, tests, targets] = await Promise.all(
    [api("/plans"), api("/suites"), api("/environments"), api("/batches"), api("/projects"), api("/tests"), api("/targets")]);
  const current = plans.find((p) => String(p.id) === id);
  return mountPage("plans", {
    plans: plans.map((p) => ({ ...p, team: teamName(p.team_id) })), suites, environments, projects, tests, targets, current,
    batches: batches.map((b) => ({ ...b, result: batchLine(b), when: when(b.created_at) })),
    onSave: saveItem("plans", current),
    onRun: (plan) => openRun(`/plans/${plan}/runs`),
    onRemove: (plan) => removeItem(`/plans/${plan.id}`, plan.name),
  });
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

async function historyPage(planId) {
  const plans = await api("/plans");
  return mountPage("history", {
    plans, planId,
    load: async (kind, query) => {
      const data = await api(`/history/${kind}?${query}`);
      return { ...data, items: data.items.map((item) => ({ ...item, when: when(item.created_at), result: kind === "batches" ? batchLine(item) : "" })) };
    },
  });
}
