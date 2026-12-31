// Genel bakış, raporlar, koşum, toplu koşum, geçmiş, öneriler ve denetim kaydı.
import { readableStep } from "../domain/steps.js";
import { api } from "../lib/api.js";
import { batchLine, buckets, when } from "../lib/format.js";
import { can, has, me, selectedTeam } from "../lib/session.js";
import { filters, reportView } from "../lib/viewState.js";
import { ICONS } from "../app/menu.js";
import AuditPage from "../pages/results/AuditPage.jsx";
import BatchPage from "../pages/results/BatchPage.jsx";
import Desk from "../pages/results/Desk.jsx";
import HistoryPage from "../pages/results/HistoryPage.jsx";
import ProposalsPage from "../pages/results/ProposalsPage.jsx";
import ReportsPage from "../pages/results/ReportsPage.jsx";
import RunPage from "../pages/results/RunPage.jsx";
import { screen } from "./common.js";

const dashboard = (extra = {}) => {
  const query = new URLSearchParams({ days: filters.days, ...extra });
  if (filters.environment) query.set("environment", filters.environment);
  return api(`/dashboard?${query}`);
};

// Genel bakış: QA çalışma masası.
export async function desk({ refresh, selectTeam }) {
  const [d, plans, suites] = await Promise.all([dashboard(), api("/plans"), api("/suites")]);
  const environmentName = (id) => d.environments.find((e) => e.id === id)?.name || "";
  const quick = [
    ...plans.map((p) => ({ key: `p${p.id}`, name: p.name, note: `Plan · ${environmentName(p.environment_id)}`, path: `/plans/${p.id}/runs` })),
    ...suites.map((s) => ({ key: `s${s.id}`, name: s.name, note: `Test seti · ${s.count} senaryo`, path: `/suites/${s.id}/runs`,
      body: { environment_id: Number(filters.environment) || d.environments[0]?.id, target: "" } })),
  ];
  return {
    Page: Desk, keep: true, poll: d.queued || d.running ? 3000 : 0, // açık kalan seçimler yenilemede korunur
    props: {
      failing: d.changes.filter((c) => c.kind !== "fixed").map((c) => ({ test: c.test, row: c.row, runId: c.last_run,
        cause: c.cause, isNew: c.kind === "new", environment: environmentName(c.environment_id) })),
      flaky: d.flaky.map((t) => ({ test: t.test, passed: t.passed, failed: t.failed, runId: t.last_run })),
      quick, recent: d.recent, period: { ...filters }, environments: d.environments, teams: me.teams, team: selectedTeam(),
      alarm: d.healing_alarm, onTeam: selectTeam, onFilter: (name, value) => { filters[name] = value; refresh(); },
      canRun: can("runner"), canDesign: can("designer"), canRecord: has("recording"),
      onRun: async (item) => {
        const batch = await api(item.path, "POST", item.body);
        location.hash = `#/batches/${batch.id}`;
      },
    },
  };
}

export async function reports({ refresh, selectTeam }) {
  const d = await dashboard(filters.screen ? { screen: filters.screen } : {});
  return screen(ReportsPage, {
    data: { ...d, recent: d.recent.map((r) => ({ ...r, when: when(r.created_at) })) },
    icons: ICONS, trend: buckets(d.trend), period: { ...filters }, teams: me.teams, team: selectedTeam(),
    tab: reportView.tab, onlyFailed: reportView.onlyFailed, canRecord: can("designer") && has("recording"),
    onFilter: (name, value) => { filters[name] = value; refresh(); },
    onTeam: selectTeam, onRefresh: () => refresh(),
    onTab: (value) => { reportView.tab = value; },
    onOnlyFailed: (value) => { reportView.onlyFailed = value; },
  }, { poll: d.queued || d.running ? 3000 : 0 });
}

// Kalma nedeni kural önerisidir; tasarımcı düzeltebilir.
export async function run({ id, refresh }) {
  const found = await api(`/runs/${id}`);
  return screen(RunPage, {
    id, run: { ...found, steps: found.steps.map((s) => ({ ...s, text: readableStep(s.description) })) },
    meta: `${found.environment} · ${found.requested_by} · ${when(found.created_at)}`,
    waiting: found.status === "queued" && ["android", "ios"].includes(found.platform)
      && `Boş bir ${found.platform === "ios" ? "iOS" : "Android"} cihazı olan makine bekleniyor (docs/KURULUM.md, Mobil).`,
    ai: has("ai"), api, refresh,
  }, { poll: ["queued", "running", "cancelling"].includes(found.status) ? 1500 : 0 });
}

// Sayfalama, süzme ve süren koşumun yenilenmesi ekranın içinde.
export const batch = async ({ id }) => screen(BatchPage, { id, api, when, line: batchLine });

export async function history({ id }) {
  const plans = await api("/plans");
  return screen(HistoryPage, {
    plans, planId: id,
    remove: can("admin") ? (kind, item) => api(`/${kind}/${item}`, "DELETE") : null,
    load: async (kind, query) => {
      const data = await api(`/history/${kind}?${query}`);
      return { ...data, items: data.items.map((item) => ({ ...item, when: when(item.created_at), result: kind === "batches" ? batchLine(item) : "" })) };
    },
  });
}

// İyileştirme önerileri: insan onaylamadan hiçbir şey değişmez.
export async function proposals({ refresh }) {
  const found = await api("/proposals");
  return screen(ProposalsPage, { proposals: found,
    onDecide: async (id, verb) => { await api(`/proposals/${id}/${verb}`, "POST"); refresh(); } });
}

export async function audit() {
  const log = await api("/audit");
  return screen(AuditPage, { intact: log.intact,
    entries: log.entries.map((e) => ({ ...e, when: when(e.at), detail: JSON.stringify(e.detail) })) });
}
