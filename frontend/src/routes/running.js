// Test setleri ve planlar.
import { api } from "../lib/api.js";
import { confirm } from "../lib/dialogs.jsx";
import { batchLine, when } from "../lib/format.js";
import { teamName } from "../lib/session.js";
import PlansPage from "../pages/running/PlansPage.jsx";
import SuitesPage from "../pages/running/SuitesPage.jsx";
import { goTo, saveItem, screen } from "./common.js";

const openRun = async (path, body) => {
  const batch = await api(path, "POST", body);
  location.hash = `#/batches/${batch.id}`;
};

const remove = (page, refresh) => async (item) => {
  if (!await confirm(`"${item.name}" silinsin mi? Geçmiş koşumlar kalır.`)) return;
  await api(`/${page}/${item.id}`, "DELETE");
  goTo(`#/${page}`, refresh);
};

export async function suites({ id, refresh }) {
  const [found, tests, environments, projects, targets] = await Promise.all(
    [api("/suites"), api("/tests"), api("/environments"), api("/projects"), api("/targets")]);
  const current = found.find((s) => String(s.id) === id);
  return screen(SuitesPage, {
    suites: found.map((s) => ({ ...s, team: teamName(s.team_id) })), tests, environments, projects, targets, current,
    onSave: saveItem(api, "suites", current, refresh),
    onRun: (suite, environment, target, browser) => openRun(`/suites/${suite}/runs`, { environment_id: environment, target, browser }),
    onRemove: remove("suites", refresh),
  });
}

export async function plans({ id, refresh }) {
  const [found, suiteList, environments, batches, projects, tests, targets] = await Promise.all(
    [api("/plans"), api("/suites"), api("/environments"), api("/batches"), api("/projects"), api("/tests"), api("/targets")]);
  const current = found.find((p) => String(p.id) === id);
  return screen(PlansPage, {
    plans: found.map((p) => ({ ...p, team: teamName(p.team_id) })), suites: suiteList, environments, projects, tests, targets, current,
    batches: batches.map((b) => ({ ...b, result: batchLine(b), when: when(b.created_at) })),
    onSave: saveItem(api, "plans", current, refresh),
    onRun: (plan) => openRun(`/plans/${plan}/runs`),
    onRemove: remove("plans", refresh),
  });
}
