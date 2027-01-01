import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { bar, BROWSER_OPTIONS, Checklist, Choice, DataTable, FormPanel, Header, Input, ListPanel, useAttempt, useProjectFilter } from "../../components/ui.jsx";

const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
const PRIORITIES = [["P1", "P1 · kritik"], ["P2", "P2 · normal"], ["P3", "P3 · düşük"]];

// Planın koşacağı testler: seçili setlerin üyeleri, öncelik seçimine göre.
function Preview({ suites, tests, picks, wanted, sorting, compare }) {
  const ids = new Set(suites.filter((s) => picks.includes(s.id)).flatMap((s) => s.member_ids));
  const members = tests.filter((t) => ids.has(t.id));
  const shown = members.filter((t) => !wanted.length || wanted.includes(t.priority))
    .sort((a, b) => a.priority.localeCompare(b.priority) || a.id - b.id);
  const counts = PRIORITIES.map(([p]) => [p, shown.filter((t) => t.priority === p).length]).filter(([, n]) => n).map(([p, n]) => `${p}: ${n}`).join(", ");
  const left = members.length - shown.length;
  return (
    <Box className="preview">
      <Typography variant="body2" role="status">
        <Box component="b">{`Koşulacak testler: ${shown.length}`}</Box>{counts && ` (${counts})`}{left > 0 && ` · öncelik seçimi dışında: ${left}`}
      </Typography>
      {!ids.size ? <Typography variant="body2" color="text.secondary">Listeyi görmek için set seçin.</Typography> : (
        <Box className="preview-list">
          <DataTable id="plan-preview" columns={["ID", "Test", "Öncelik"]} sorting={sorting} compare={compare} empty="Seçilen önceliklerde test yok."
            rows={shown.map((t) => ({ key: t.id, cells: [{ text: t.code },
              { text: t.name, node: (<><Link href={`#/tests/${t.id}`}>{t.name}</Link>{t.approval === "pending" && <Chip size="small" color="warning" variant="outlined" label="Onay bekliyor" sx={{ ml: 1 }} />}</>) },
              { text: t.priority }] }))} />
        </Box>
      )}
    </Box>
  );
}

export default function PlansPage({ plans, suites, environments, batches, projects, tests, targets, current, teamColumn, filters, sorting, compare,
  canDesign, canRun, onSave, onRun, onRemove }) {
  const [history, setHistory] = useState(false);
  const [name, setName] = useState(current?.name || "");
  const [environment, setEnvironment] = useState(String(current?.environment_id ?? environments[0]?.id ?? ""));
  const [picks, setPicks] = useState(current?.suite_ids || []);
  const [wanted, setWanted] = useState(current?.priorities ? current.priorities.split(",") : []);
  const [target, setTarget] = useState(current?.target || "");
  const [time, setTime] = useState(current?.run_time || "");
  const [browser, setBrowser] = useState(current?.browser || "");
  const [days, setDays] = useState(current?.run_days.length ? current.run_days : [0, 1, 2, 3, 4]);
  const body = { name, environment_id: Number(environment), suite_ids: [...picks].sort((a, b) => a - b),
    run_time: time, run_days: [...days].sort(), target, browser, priorities: [...wanted].sort().join(",") };
  const [initial] = useState(() => JSON.stringify(body));
  const [error, attempt] = useAttempt();
  const close = () => {
    if (current) { location.hash = "#/plans"; return; }
    setName(""); setPicks([]); setWanted([]); setTarget(""); setTime(""); setBrowser("");
    setEnvironment(String(environments[0]?.id ?? "")); setDays([0, 1, 2, 3, 4]);
  };
  const by = useProjectFilter(filters, projects, plans);
  const names = (ids) => suites.filter((s) => ids.includes(s.id)).map((s) => s.name).join(", ");

  const rows = plans.filter(by.matches).map((p) => ({
    key: p.id,
    cells: [
      { text: p.name, node: <Link href={`#/plans/${p.id}`} underline="hover">{p.name}</Link> },
      ...(teamColumn ? [{ text: p.team }] : []),
      { text: names(p.suite_ids) },
      { text: environments.find((e) => e.id === p.environment_id)?.name || "" },
      { text: p.run_time ? `${p.run_days.map((d) => DAYS[d]).join(", ")} ${p.run_time}` : "elle" },
    ],
    actions: (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        {canRun && <Button size="small" variant="outlined" sx={{ whiteSpace: "nowrap" }} onClick={attempt(() => onRun(p.id))}>Planı çalıştır</Button>}
        <Button size="small" onClick={() => { location.hash = `#/history/${p.id}`; }}>Geçmiş</Button>
        {canDesign && <Button size="small" color="error" onClick={attempt(() => onRemove(p))}>Sil</Button>}
      </Box>
    ),
  }));

  return (
    <>
      <Header title="Planlar">
        {canDesign && (
        <FormPanel add="Yeni plan" title={`Planı düzenle: ${current?.name}`} editing={current} onClose={close} width={760} noEnter
          label="Planı kaydet" invalid={picks.length ? null : "En az bir set seçin."} changed={JSON.stringify(body) !== initial} onSave={attempt(() => onSave(body))}>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", alignItems: "start" }}>
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Input required label="Plan adı" value={name} onChange={setName} />
              <Choice visible required label="Plan ortamı" value={environment} onChange={setEnvironment} options={environments.map((e) => [String(e.id), e.name])} />
              <Checklist items={suites.map((s) => [s.id, `${s.name} (${s.count} test)`])} chosen={picks} onChange={setPicks} />
              <Box>
                <Typography variant="body2" color="text.secondary">Öncelik (hiçbiri işaretli değilse hepsi koşar)</Typography>
                <Checklist row items={PRIORITIES} chosen={wanted} onChange={setWanted} />
              </Box>
            </Box>
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Choice visible label="Makine" value={target} onChange={setTarget} empty="Herhangi biri" options={targets.map((t) => [t, t])} />
              <Choice visible label="Tarayıcı" value={browser} onChange={setBrowser} empty="Ortama göre" options={BROWSER_OPTIONS} />
              <TextField size="small" type="time" label="Otomatik koşum saati (boş: yalnız elle)" value={time} onChange={(e) => setTime(e.target.value)}
                slotProps={{ inputLabel: { shrink: true } }} />
              <Checklist row items={DAYS.map((d, i) => [i, d])} chosen={days} onChange={setDays} />
            </Box>
            <Preview suites={suites} tests={tests} picks={picks} wanted={wanted} sorting={sorting} compare={compare} />
          </Box>
        </FormPanel>
        )}
      </Header>
      {error}
      <ListPanel>
        <Tabs value={history ? 1 : 0} onChange={(_, value) => setHistory(value === 1)} sx={{ borderBottom: 1, borderColor: "divider", minHeight: 40, flex: "none" }}>
          <Tab label="Planlar" />
          <Tab label="Son toplu koşumlar" />
        </Tabs>
        {!history && <Box sx={bar}>{by.controls}</Box>}
        {history ? (
          <DataTable id="batches" columns={["Başlık", "Sonuç", "Başlatan", "Zaman"]} sorting={sorting} compare={compare} empty="Henüz toplu koşum yok."
            rows={batches.map((b) => ({ key: b.id, cells: [{ text: b.title, node: <Link href={`#/batches/${b.id}`}>{b.title}</Link> },
              { text: b.result }, { text: b.requested_by }, { text: b.when }] }))} />
        ) : (
          <DataTable id="plans" columns={["Plan", ...(teamColumn ? ["Ekip"] : []), "Setler", "Ortam", "Zamanlama"]} rows={rows} actions
            sorting={sorting} compare={compare} empty={plans.length ? "Süzgece uyan plan yok." : "Henüz plan yok."} />
        )}
      </ListPanel>
    </>
  );
}
