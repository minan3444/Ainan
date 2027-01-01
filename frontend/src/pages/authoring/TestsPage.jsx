import InputAdornment from "@mui/material/InputAdornment";
import SearchIcon from "@mui/icons-material/Search";
import AddIcon from "@mui/icons-material/Add";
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
import { useEffect, useRef, useState } from "react";
import { bar, BrowserChoice, Choice, usePages, Header } from "../../components/ui.jsx";
import { Message } from "../../components/messages.jsx";
import { BulkDraftDialog } from "../../components/drafting.jsx";
import { confirm } from "../../lib/dialogs.jsx";

const KINDS = [["", "Tümü"], ["web", "Web"], ["api", "API"], ["mobile", "Mobil"]];
const family = (test) => (["android", "ios"].includes(test.platform) ? "mobile" : test.platform);
const lower = (text) => text.toLocaleLowerCase("tr");

// Dar ekranda ikincil sütunlar gizlenir; "Çalıştır" sağda sabit kalır.
const below = (width) => ({ [`@media (max-width:${width}px)`]: { display: "none" } });
const HIDE = { "Sürüm": below(1400), "Son değiştiren": below(1400), "Tarih": below(1400), "Etiketler": below(1100), "Ekip": below(1100), "Tür": below(1100) };
// Satır rengi opaktır; sabit sütun rengi satırdan alır, üzerine gelince ve seçilince ayrışmaz.
const table = {
  "& .MuiTableCell-head": { fontSize: 12, textTransform: "none", letterSpacing: 0, whiteSpace: "nowrap", bgcolor: "background.default" },
  "& .MuiTableCell-body": { height: 56 },
  "& .MuiTableCell-root:not(.MuiTableCell-paddingCheckbox)": { px: 1.25 },
  "& .MuiTableBody-root .MuiTableRow-root": { bgcolor: "background.paper" },
  "& .MuiTableBody-root .MuiTableRow-root:hover": { bgcolor: "background.default" },
  "& .MuiTableBody-root .MuiTableRow-root.Mui-selected": { bgcolor: (theme) => `color-mix(in srgb, ${theme.palette.primary.main} 10%, ${theme.palette.background.paper})` },
  "& .MuiTableBody-root td:last-child": { background: "inherit" },
};
const badge = (light, dark) => ({ ml: 1, border: 0, fontWeight: 600, color: (theme) => (theme.palette.mode === "dark" ? dark : light),
  bgcolor: (theme) => (theme.palette.mode === "dark" ? "rgba(255,255,255,0.08)" : `${light}1a`) });
const Dot = () => <Box component="span" aria-hidden="true" sx={{ width: 6, height: 6, borderRadius: "50%", bgcolor: "currentColor", ml: "8px !important" }} />;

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
    ["Proje / Ekran", (t) => `${t.project || ""} ${t.screen || ""}`], ["Etiketler", (t) => t.tags.join(", ")],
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
  // Tablo yana kayıyorsa sabit sütunun soluna gölge düşer.
  const scroller = useRef(null);
  const [more, setMore] = useState(false);
  const measure = () => { const box = scroller.current; if (box) setMore(box.scrollWidth - box.clientWidth - box.scrollLeft > 1); };
  useEffect(() => { measure(); addEventListener("resize", measure); return () => removeEventListener("resize", measure); });
  const step = (text) => <Typography sx={{ fontSize: 11, fontWeight: 600 }} color="text.secondary">{text}</Typography>;
  const line = <Box aria-hidden="true" sx={{ width: "1px", height: 28, bgcolor: "divider", mx: 0.5 }} />;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, flex: 1, minHeight: 0 }}>
      <Header title="Testler">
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
          {canDesign && line}
          {canDesign && <Button variant="outlined" onClick={() => { location.hash = "#/record"; }}>Kayıt ile oluştur</Button>}
          {ai && <Button variant="outlined" title="Gereksinim metninden birden fazla taslak" onClick={() => setBulk(true)}>Toplu taslak</Button>}
          {canDesign && <Button variant="contained" disableElevation startIcon={<AddIcon />} onClick={() => { location.hash = "#/tests/new"; }}>Yeni test</Button>}
      </Header>
      {error && <Message key={error} kind="error" text={error} />}
      {bulk && <BulkDraftDialog environment={environment} environmentName={environments.find((e) => String(e.id) === environment)?.name} project={projects.find((p) => String(p.id) === filters.project)} readable={readable} api={api}
        onClose={(saved) => { setBulk(false); if (saved) refresh(); }} />}
      <Paper variant="outlined" sx={{ flex: 1, minHeight: 320, display: "flex", flexDirection: "column", borderRadius: 1.5, overflow: "hidden" }}>
        <Tabs value={filters.kind} onChange={(_, value) => keep("kind", value)} aria-label="Test türü" sx={{ borderBottom: 1, borderColor: "divider", px: 1.5, flexShrink: 0 }}>
          {KINDS.map(([value, label]) => {
            const count = tests.filter((t) => !value || family(t) === value).length;
            return <Tab key={value} value={value} aria-label={`${label} (${count})`}
              label={<Box sx={{ display: "flex", gap: 0.75, alignItems: "center" }}>{label}<Chip size="small" label={count} sx={{ height: 18, fontSize: 11 }} /></Box>} />;
          })}
        </Tabs>
        <Box sx={{ ...bar, gap: 1.25, px: 2, py: 1.5, borderBottom: 1, borderColor: "divider" }}>
          <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Ara: ID, ad, proje, ekran veya etiket"
            slotProps={{ htmlInput: { "aria-label": "Test ara" }, input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }}
            sx={{ flex: "1 1 240px", maxWidth: 360 }} />
          <Choice label="Proje süzgeci" value={project} onChange={(v) => keep("project", v)} empty="Tüm projeler" options={projects.map((p) => [String(p.id), p.name])} />
          <Choice label="Ekran" value={screen} onChange={(v) => keep("screen", v)} empty="Tüm ekranlar" options={screens.map((s) => [s, s])} />
          <Choice label="Öncelik süzgeci" value={priority} onChange={setPriority} empty="Tüm öncelikler" options={["P1", "P2", "P3"].map((p) => [p, p])} />
          <Typography variant="body2" color="text.secondary" aria-live="polite" sx={{ ml: "auto" }}>{`${shown.length} / ${tests.length} test`}</Typography>
        </Box>
        {canDesign && !chosen.size && (
          <Typography variant="body2" color="text.secondary" sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: "divider" }}>Testleri işaretleyin: set oluşturabilir ya da hemen koşabilirsiniz.</Typography>
        )}
        {chosen.size > 0 && (
          <Box sx={{ ...bar, gap: 1.25, px: 2, py: 1.25, bgcolor: "action.selected", borderBottom: 1, borderColor: "divider" }}>
            <Typography variant="subtitle2">{`${chosen.size} seçili`}</Typography>
            {canDesign && (<>
              {step("1 · SET")}
              <TextField size="small" value={setName} onChange={(e) => setSetName(e.target.value)} placeholder="Set adı (ör. Regresyon)"
                slotProps={{ htmlInput: { "aria-label": "Yeni set adı" } }} sx={{ width: 200, bgcolor: "background.paper" }} />
              <Button variant="outlined" onClick={attempt(() => onCreateSet(setName, [...chosen]))}>Yalnız set oluştur</Button>
              {canRun && (
                <>
                  {line}
                  {step("2 · KOŞ")}
                  <Choice label="Plan" value={plan} onChange={setPlan} empty="Yeni plan (set adıyla)" options={plans.map((p) => [String(p.id), `Plan: ${p.name}`])} sx={{ bgcolor: "background.paper" }} />
                  <Button variant="contained" disableElevation onClick={attempt(() => onQuickRun({ name: setName, test_ids: [...chosen],
                    environment_id: Number(environment), plan_id: Number(plan) || null, target, browser }))}>Sete ekle ve koş</Button>
                  {plannedOn && <Typography variant="body2" color="text.secondary">{`Planın ortamında koşar: ${plannedOn.name}`}</Typography>}
                </>
              )}
            </>)}
            {canDelete && <Button variant="outlined" color="error" sx={{ ml: "auto" }} onClick={erase}>{`Seçilenleri sil (${chosen.size})`}</Button>}
          </Box>
        )}
        {!rows.length ? <Typography color="text.secondary" sx={{ p: 2 }}>{tests.length ? "Test bulunamadı." : "Henüz test yok. Sağ üstteki “Yeni test” veya “Kayıt ile oluştur” ile başlayın."}</Typography> : (
          <TableContainer ref={scroller} onScroll={measure} sx={{ flex: 1, minHeight: 0, ...(more ? { "& td:last-child, & th:last-child": { boxShadow: "-8px 0 8px -6px rgba(16,24,40,.18)" } } : {}) }}>
            <Table size="small" stickyHeader sx={table}>
              <TableHead>
                <TableRow>
                  {canDelete && (
                    <TableCell padding="checkbox">
                      <Checkbox size="small" checked={every} indeterminate={!every && shown.some((t) => chosen.has(t.id))} onChange={(e) => mark(shown.map((t) => t.id), e.target.checked)}
                        slotProps={{ input: { "aria-label": "Görünen testlerin hepsini seç" } }} />
                    </TableCell>
                  )}
                  {columns.map(([name]) => (
                    <TableCell key={name} sx={{ whiteSpace: "nowrap", ...HIDE[name] }}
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
                      <TableCell key={name} sx={{ whiteSpace: ["ID", "Tarih"].includes(name) ? "nowrap" : undefined, minWidth: name === "Test" ? 160 : undefined,
                        color: name === "ID" ? "text.secondary" : undefined, ...HIDE[name] }}>
                        {name === "Test" ? (
                          <>
                            <Link href={`#/tests/${t.id}`} underline="hover" sx={{ fontWeight: 600 }}>{t.name}</Link>
                            {t.approval === "pending" && <Chip size="small" icon={<Dot />} label="Onay bekliyor" sx={badge("#8a5300", "#f0b45a")} />}
                            {t.quarantined && <Chip size="small" icon={<Dot />} label="Karantinada" sx={badge("#5b3aa8", "#c3aef5")} />}
                          </>
                        ) : name === "Öncelik" ? (
                          <Chip size="small" variant="outlined" color={t.priority === "P1" ? "error" : "default"} label={t.priority} sx={{ borderRadius: 1, fontWeight: 600 }} />
                        ) : name === "Proje / Ekran" ? (
                          <>{t.project}<Typography variant="caption" display="block" color="text.secondary">{t.screen}</Typography></>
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
