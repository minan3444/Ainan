import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Popover from "@mui/material/Popover";
import Tab from "@mui/material/Tab";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TableSortLabel from "@mui/material/TableSortLabel";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { bar, BrowserChoice, Choice, usePages } from "../../components/ui.jsx";
import { Message } from "../../components/messages.jsx";
import { BulkDraftDialog } from "../../components/drafting.jsx";
import { confirm } from "../../lib/dialogs.jsx";

const KINDS = [["", "Tümü"], ["web", "Web"], ["api", "API"], ["mobile", "Mobil"]];
const family = (test) => (["android", "ios"].includes(test.platform) ? "mobile" : test.platform);
const lower = (text) => text.toLocaleLowerCase("tr");

export default function TestsPage({ tests, environments, projects, plans, targets, teamColumn, filters, sorting, compare,
  canDesign, canRun, canDelete, showBrowser, onShowBrowser, onRun, onCreateSet, onQuickRun, ai, api, readable, refresh }) {
  const [, redraw] = useState(0);
  const [search, setSearch] = useState("");
  const [priority, setPriority] = useState("");
  const [environment, setEnvironment] = useState(String(environments[0]?.id ?? ""));
  const [target, setTarget] = useState("");
  const [browser, setBrowser] = useState("");
  const [show, setShow] = useState(showBrowser);
  const [settings, setSettings] = useState(null); // koşum ayarları penceresinin açıldığı buton
  const changed = target || browser || show; // gizli ayar varsayılandan farklıysa buton bunu belli eder
  const [chosen, setChosen] = useState(() => new Set()); // süzgeç değişse de seçim korunur
  const [setName, setSetName] = useState("");
  const [plan, setPlan] = useState("");
  const [error, setError] = useState("");
  const [bulk, setBulk] = useState(false);

  // Süzgeçler setler ve planlar sayfalarıyla ortaktır; bu yüzden ortak nesneye de yazılır.
  const keep = (key, value) => { filters[key] = value; redraw((n) => n + 1); };
  const inProject = tests.filter((t) => !filters.project || String(t.project_id) === String(filters.project));
  const screens = [...new Set(inProject.map((t) => t.screen).filter(Boolean))].sort((a, b) => a.localeCompare(b, "tr"));
  const screen = screens.includes(filters.screen) ? filters.screen : "";
  const project = projects.some((p) => String(p.id) === String(filters.project)) ? filters.project : "";
  const shown = inProject.filter((t) => (!screen || t.screen === screen)
    && (!priority || t.priority === priority)
    && (!filters.kind || family(t) === filters.kind)
    && lower([t.code, t.name, t.project, t.screen, ...t.tags].join(" ")).includes(lower(search)));

  const columns = [
    ["ID", (t) => t.code], ["Test", (t) => t.name], ["Öncelik", (t) => t.priority], ["Tür", (t) => t.kind],
    ...(teamColumn ? [["Ekip", (t) => t.team]] : []),
    ["Proje", (t) => t.project], ["Ekran", (t) => t.screen], ["Etiketler", (t) => t.tags.join(", ")],
    ["Sürüm", (t) => `v${t.version}`], ["Son değiştiren", (t) => t.updated_by], ["Tarih", (t) => t.updated],
  ];
  const order = sorting.get("tests");
  const read = order && columns.find(([name]) => name === order.column)?.[1];
  const rows = read ? [...shown].sort((a, b) => order.direction * compare(String(read(a)), String(read(b)))) : shown;
  const sortBy = (column) => {
    sorting.set("tests", { column, direction: order?.column === column ? -order.direction : 1 });
    redraw((n) => n + 1);
  };
  const [visible, pager] = usePages(rows, [search, priority, filters.kind, project, screen].join("|"));
  const mark = (ids, on) => setChosen((old) => {
    const next = new Set(old);
    ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
    return next;
  });
  const attempt = (task) => async () => {
    setError("");
    try {
      await task();
    } catch (problem) {
      setError(problem.message);
    }
  };
  const planned = plans.find((p) => String(p.id) === plan);
  const plannedOn = planned && environments.find((e) => e.id === planned.environment_id);
  const erase = attempt(async () => {
    if (!await confirm(`Seçilen ${chosen.size} test silinsin mi? Koşum geçmişi ve ekran görüntüleri de silinir; bu işlem geri alınamaz.`)) return;
    await api("/tests/delete", "POST", { test_ids: [...chosen] });
    setChosen(new Set());
    refresh();
  });
  const every = shown.length > 0 && shown.every((t) => chosen.has(t.id));

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, flex: 1, minHeight: 0 }}>
      <Box sx={{ ...bar, justifyContent: "space-between" }}>
        <Typography component="h1" sx={{ fontSize: 22, fontWeight: 650 }}>Testler</Typography>
        <Box sx={bar}>
          <Typography variant="body2" color="text.secondary">Ortam</Typography>
          <Choice label="Ortam" value={environment} onChange={setEnvironment} options={environments.map((e) => [String(e.id), e.name])} />
          <Button color="inherit" onClick={(e) => setSettings(e.currentTarget)}>Koşum ayarları{changed ? " •" : ""}</Button>
          <Popover open={Boolean(settings)} anchorEl={settings} onClose={() => setSettings(null)}
            anchorOrigin={{ vertical: "bottom", horizontal: "left" }}>
            <Box sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
              {targets.length > 0 && (
                <Box sx={bar}>
                  <Typography variant="body2" color="text.secondary">Makine</Typography>
                  <Choice label="Makine" value={target} onChange={setTarget} empty="Herhangi biri" options={targets.map((t) => [t, t])} />
                </Box>
              )}
              <Box sx={bar}><BrowserChoice value={browser} onChange={setBrowser} /></Box>
              {canRun && (
                <FormControlLabel title="Pencere, testi koşan bilgisayarın ekranında açılır" label="Tarayıcıyı göster"
                  control={<Checkbox size="small" checked={show} onChange={(e) => { setShow(e.target.checked); onShowBrowser(e.target.checked); }} />} />
              )}
            </Box>
          </Popover>
          {canDesign && <Button variant="outlined" onClick={() => { location.hash = "#/record"; }}>Kayıt ile oluştur</Button>}
          {ai && <Button variant="outlined" title="Gereksinim metninden birden fazla taslak" onClick={() => setBulk(true)}>Toplu taslak</Button>}
          {canDesign && <Button variant="contained" onClick={() => { location.hash = "#/tests/new"; }}>Yeni test</Button>}
        </Box>
      </Box>
      {error && <Message key={error} kind="error" text={error} />}
      {bulk && <BulkDraftDialog environment={environment} project={projects.find((p) => String(p.id) === filters.project)} readable={readable} api={api}
        onClose={(saved) => { setBulk(false); if (saved) refresh(); }} />}
      <Tabs value={filters.kind} onChange={(_, value) => keep("kind", value)} aria-label="Test türü" sx={{ borderBottom: 1, borderColor: "divider" }}>
        {KINDS.map(([value, label]) => (
          <Tab key={value} value={value} label={`${label} (${tests.filter((t) => !value || family(t) === value).length})`} />
        ))}
      </Tabs>
      <Box sx={bar}>
        <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Ara: ad, proje, ekran veya etiket"
          slotProps={{ htmlInput: { "aria-label": "Test ara" } }} sx={{ flex: 1, minWidth: 200 }} />
        <Choice label="Proje süzgeci" value={project} onChange={(v) => keep("project", v)} empty="Tüm projeler" options={projects.map((p) => [String(p.id), p.name])} />
        <Choice label="Ekran" value={screen} onChange={(v) => keep("screen", v)} empty="Tüm ekranlar" options={screens.map((s) => [s, s])} />
        <Choice label="Öncelik süzgeci" value={priority} onChange={setPriority} empty="Tüm öncelikler" options={["P1", "P2", "P3"].map((p) => [p, p])} />
        <Typography variant="body2" color="text.secondary">{`${shown.length} / ${tests.length} test`}</Typography>
      </Box>
      {canDesign && !chosen.size && (
        <Typography variant="body2" color="text.secondary">Birlikte koşmak istediğiniz testleri işaretleyin: set, plan ve koşum tek butonla yapılır.</Typography>
      )}
      {chosen.size > 0 && (
        <Paper sx={{ ...bar, p: 1.5 }}>
          <Typography variant="subtitle2">{`${chosen.size} seçili`}</Typography>
          {canDesign && (<>
          <TextField size="small" value={setName} onChange={(e) => setSetName(e.target.value)} placeholder="Set adı (ör. Regresyon)"
            slotProps={{ htmlInput: { "aria-label": "Yeni set adı" } }} />
          <Button variant="outlined" onClick={attempt(() => onCreateSet(setName, [...chosen]))}>Seçilenlerden set oluştur</Button>
          {canRun && (
            <>
              <Choice label="Plan" value={plan} onChange={setPlan} empty="Yeni plan (set adıyla)" options={plans.map((p) => [String(p.id), `Plan: ${p.name}`])} />
              <Button variant="contained" onClick={attempt(() => onQuickRun({ name: setName, test_ids: [...chosen],
                environment_id: Number(environment), plan_id: Number(plan) || null, target, browser }))}>Sete ekle ve koş</Button>
              {plannedOn && <Typography variant="body2" color="text.secondary">{`Planın ortamında koşar: ${plannedOn.name}`}</Typography>}
            </>
          )}
          </>)}
          {canDelete && <Button variant="outlined" color="error" sx={{ ml: "auto" }} onClick={erase}>{`Seçilenleri sil (${chosen.size})`}</Button>}
        </Paper>
      )}
      <Paper sx={{ flex: 1, minHeight: 240, display: "flex", flexDirection: "column" }}>
        {!rows.length ? <Typography color="text.secondary" sx={{ p: 2 }}>{tests.length ? "Test bulunamadı." : "Henüz test yok. Sağ üstteki “Yeni test” veya “Kayıt ile oluştur” ile başlayın."}</Typography> : (
          <TableContainer sx={{ flex: 1, minHeight: 0 }}>
            <Table size="small" stickyHeader sx={{ "& .MuiTableCell-root:not(.MuiTableCell-paddingCheckbox)": { px: 0.75 } }}>
              <TableHead>
                <TableRow>
                  {canDelete && (
                    <TableCell padding="checkbox">
                      <Checkbox size="small" checked={every} onChange={(e) => mark(shown.map((t) => t.id), e.target.checked)}
                        slotProps={{ input: { "aria-label": "Görünen testlerin hepsini seç" } }} />
                    </TableCell>
                  )}
                  {columns.map(([name]) => (
                    <TableCell key={name} sx={{ whiteSpace: "nowrap" }}
                      aria-sort={order?.column === name ? (order.direction > 0 ? "ascending" : "descending") : undefined}>
                      <TableSortLabel active={order?.column === name} direction={order?.direction < 0 ? "desc" : "asc"} onClick={() => sortBy(name)}>{name}</TableSortLabel>
                    </TableCell>
                  ))}
                  <TableCell />
                </TableRow>
              </TableHead>
              <TableBody>
                {visible.map((t) => (
                  <TableRow key={t.id} hover selected={chosen.has(t.id)}>
                    {canDelete && (
                      <TableCell padding="checkbox">
                        <Checkbox size="small" checked={chosen.has(t.id)} onChange={(e) => mark([t.id], e.target.checked)}
                          slotProps={{ input: { "aria-label": `${t.name} seç` } }} />
                      </TableCell>
                    )}
                    {columns.map(([name, value]) => (
                      <TableCell key={name} sx={{ whiteSpace: ["ID", "Tarih"].includes(name) ? "nowrap" : undefined, minWidth: name === "Test" ? 140 : undefined }}>
                        {name === "Test" ? (
                          <>
                            <Link href={`#/tests/${t.id}`} underline="hover">{t.name}</Link>
                            {t.approval === "pending" && <Chip size="small" color="warning" variant="outlined" label="Onay bekliyor" sx={{ ml: 1 }} />}
                            {t.quarantined && <Chip size="small" color="warning" variant="outlined" label="Karantinada" sx={{ ml: 1 }} />}
                          </>
                        ) : value(t)}
                      </TableCell>
                    ))}
                    <TableCell align="right" sx={{ position: "sticky", right: 0 }}>
                      {canRun && (
                        <Button size="small" variant="outlined"
                          onClick={attempt(() => onRun({ test_id: t.id, environment_id: Number(environment), target, browser, show_browser: show }))}>Çalıştır</Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        )}
        {pager}
      </Paper>
    </Box>
  );
}
