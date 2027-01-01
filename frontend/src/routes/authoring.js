// Projeler, testler, test düzenleyici, ortak adımlar, veri tabloları ve kayıt.
import { DEVICE_STATES, PLATFORM_NAMES, TEST_KINDS } from "../domain/devices.js";
import { ACTIONS, NEW_CASE, readableStep, STEP_KIT } from "../domain/steps.js";
import { api } from "../lib/api.js";
import { confirm } from "../lib/dialogs.jsx";
import { compareCells, when } from "../lib/format.js";
import { allTeams, can, has, me, selectedTeam, teamName } from "../lib/session.js";
import { listFilters, sorting } from "../lib/viewState.js";
import BlocksPage from "../pages/authoring/BlocksPage.jsx";
import DataPage from "../pages/authoring/DataPage.jsx";
import EditorPage from "../pages/authoring/EditorPage.jsx";
import ProjectsPage from "../pages/authoring/ProjectsPage.jsx";
import RecordPage from "../pages/authoring/RecordPage.jsx";
import TestsPage from "../pages/authoring/TestsPage.jsx";
import { goTo, saveItem, screen } from "./common.js";

let recorded = null; // kayıt ekranından düzenleyiciye taşınan senaryo

function openInEditor(testCase, project) {
  recorded = { case: testCase, project }; // project: kayıtta seçilen ad, "" = proje yok
  location.hash = "#/tests/new";
}

export async function projects({ id, refresh }) {
  const [found, environments] = await Promise.all([api("/projects"), api("/environments")]);
  const current = found.find((p) => String(p.id) === id);
  return screen(ProjectsPage, {
    projects: found.map((p) => ({ ...p, team: teamName(p.team_id) })), current,
    environments, canAdmin: can("admin"), teams: me.teams, team: selectedTeam(), onSave: saveItem(api, "projects", current, refresh),
    onRemove: async (project) => {
      if (!await confirm(`"${project.name}" silinsin mi? Geçmiş koşumlar kalır.`)) return;
      await api(`/projects/${project.id}`, "DELETE");
      goTo("#/projects", refresh);
    },
  });
}

async function testList({ refresh }) {
  const [tests, environments, found, plans, targets] = await Promise.all(
    [api("/tests"), api("/environments"), api("/projects"), api("/plans"), api("/targets")]);
  const teams = allTeams();
  const openBatch = (batch) => { location.hash = `#/batches/${batch.id}`; };
  return { Page: TestsPage, props: {
    tests: tests.map((t) => ({ ...t, kind: TEST_KINDS[t.platform], updated: when(t.updated_at),
      team: teams ? me.teams.find((team) => team.id === t.team_id)?.name || "—" : "" })),
    environments, projects: found, plans, targets, teamColumn: teams, filters: listFilters, sorting, compare: compareCells,
    canDesign: can("designer"), canRun: can("runner"), canDelete: can("runner"),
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
    ai: can("designer") && has("ai"), api, readable: readableStep, refresh,
  } };
}

// Yeni testte proje hazır gelir: listede süzülen, yoksa en son seçilen, yoksa ekibin tek projesi.
// Projenin tek ekranı varsa o da yazılır.
function startProject(all, testCase) {
  const team = selectedTeam();
  const own = all.filter((p) => !team || String(p.team_id) === team);
  const found = own.find((p) => String(p.id) === listFilters.project)
    || own.find((p) => p.name === localStorage.getItem("lastProject"))
    || (own.length === 1 ? own[0] : null);
  if (!found) return "";
  if (!testCase.screen && found.screens.length === 1) testCase.screen = found.screens[0];
  return found.name;
}

async function editor({ id, refresh }) {
  const sources = can("designer") ? await api("/data-sources/names") : [];
  // Test önce okunur: onay parmak izi, ekranda gösterilen blok ve tablolardan yeni olamaz.
  const test = id === "new" ? { name: "Yeni test", case: recorded?.case || NEW_CASE() } : await api(`/tests/${id}`);
  const [blocks, found, environments, tables] = await Promise.all([
    api("/blocks"), api("/projects"), api("/environments"), api("/data-tables")]);
  // Kayıttan gelen senaryoda tahmin yok: adımlar hangi projenin adresiyle kaydedildiyse o.
  const project = test.project || (id === "new" && (recorded ? recorded.project : startProject(found, test.case))) || "";
  const unsavedStart = id === "new" && Boolean(recorded?.case); // kayıttan gelen adımlar henüz kaydedilmedi
  if (id === "new") recorded = null; // kayıttan gelen senaryo bir kez açılır
  const readOnly = !can("designer");
  // Kayıtlı hâlin metni: değişmemiş senaryo çalıştırılırken yeni sürüm açılmaz.
  const loaded = id === "new" || !can("runner") ? null : (await api("/convert", "POST", { case: test.case })).source;
  return screen(EditorPage, {
    id, test, blocks, projects: found, environments, tables, readOnly, loaded, initialProject: project,
    canAdmin: can("admin"), ai: !readOnly && has("ai"), canRecord: !readOnly && has("recording"), unsavedStart,
    team: test.team_id || Number(selectedTeam()) || null,
    kit: { ...STEP_KIT, sources }, newCase: NEW_CASE(), readable: readableStep, api, refresh,
  });
}

export const tests = (context) => (context.id ? editor(context) : testList(context));

export async function blocks({ id, refresh }) {
  const found = await api("/blocks");
  const sources = can("designer") ? await api("/data-sources/names") : [];
  const current = found.find((b) => String(b.id) === id);
  return screen(BlocksPage, {
    blocks: found.map((b) => ({ ...b, team: teamName(b.team_id) })), current,
    steps: current ? structuredClone(current.steps) : [], kit: { ...STEP_KIT, sources }, api,
    onSave: (name, steps) => saveItem(api, "blocks", current, refresh)({ name, steps }),
  });
}

export async function data({ id, refresh }) {
  const tables = await api("/data-tables");
  const current = tables.find((t) => String(t.id) === id);
  const list = () => goTo("#/data", refresh);
  return screen(DataPage, {
    tables: tables.map((t) => ({ ...t, team: teamName(t.team_id) })), current, api,
    onSave: async (name, rows) => { await api(current ? `/data-tables/${current.id}` : "/data-tables", current ? "PUT" : "POST", { name, rows }); list(); },
    onDeleted: list,
  });
}

// Web kaydını başlatır veya mobil cihaz ekranı üzerinde tıklayarak adım toplar.
export async function record({ refresh }) {
  const [found, environments, all] = await Promise.all(
    [api("/record/options"), api("/environments"), api("/projects")]);
  const names = found.devices.map((d) => [d.name, `${d.name} (${PLATFORM_NAMES[d.platform]}) · ${DEVICE_STATES[d.state][1]}`]);
  return screen(RecordPage, {
    environments, projects: all.map((p) => ({ ...p, team: teamName(p.team_id) })), agents: found.agents, local: found.local, devices: found.devices, secrets: found.secrets,
    deviceNames: Object.fromEntries(names), actions: ACTIONS, canAdmin: can("admin"),
    api, openInEditor, refresh,
  });
}
