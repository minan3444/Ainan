import MoreVertIcon from "@mui/icons-material/MoreVert";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import { useContext, useEffect, useReducer, useRef, useState } from "react";
import StepsEditor from "../../components/StepsEditor.jsx";
import { DraftDialog, DryRun, lastEnvironment } from "../../components/drafting.jsx";
import DataGrid from "../../components/DataGrid.jsx";
import { useRecordFill } from "../../components/recording.jsx";
import { Message } from "../../components/messages.jsx";
import { Muted } from "../../components/sections.jsx";
import { bar, BROWSER_OPTIONS, CardTitle, Choice, Header, TeamSlot, unique, useAttempt } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";
import { setUnsaved } from "../../lib/guard.js";

const PLATFORMS = [["web", "Web"], ["api", "API (tarayıcısız)"], ["android", "Android"], ["ios", "iOS"]];
const PRIORITIES = [["P1", "P1 · kritik"], ["P2", "P2 · normal"], ["P3", "P3 · düşük"]];
const NEW_PROJECT = "\u0000yeni";
const NEW_SCREEN = "\u0000ekran";
const list = (text) => text.split(",").map((t) => t.trim()).filter(Boolean);

const ZONES = [
  ["setup", "Ön koşul", "Testten önce hazır olması gerekenler (ör. giriş). Burada kalınırsa sonuç \"ön koşul sağlanamadı\" olur."],
  ["steps", "Test adımları", "Asıl akış. Adımlar hatasız biterse test geçer; sonucu da denetlemek için doğrulama adımı ekleyin."],
  ["teardown", "Bitince", "Temizlik adımları (ör. çıkış). Test kalsa da çalışır, sonucu değiştirmez."],
];

// Teste özel tablo ya da "Veri tabloları" ekranındaki ortak tablo; ikisi birden olmaz.
const drafts = new WeakMap(); // test nesnesi -> sekme değişince kaybolmaması gereken tablo hâli

function TestData({ data, readOnly, tables }) {
  const [shared, setShared] = useState(data.data_table || "");
  if (!drafts.has(data)) drafts.set(data, {});
  const memory = drafts.get(data);
  if (memory.saved !== data.data && !data.data_table) Object.assign(memory, { grid: null, rows: data.data, saved: data.data });
  const keep = (rows) => { Object.assign(memory, { rows, saved: rows || undefined }); if (rows) data.data = rows; else delete data.data; };
  const pick = (name) => {
    setShared(name);
    if (name) { data.data_table = name; delete data.data; } else { delete data.data_table; keep(memory.rows); }
  };
  const names = unique([...tables.map((t) => t.name), ...(shared ? [shared] : [])]);
  const table = tables.find((t) => t.name === shared);
  return (
    <>
      <Box sx={bar}>
        <Choice visible label="Veri kaynağı" value={shared} onChange={pick} empty="Bu teste özel tablo" disabled={readOnly}
          options={names.map((n) => [n, `Ortak tablo: ${n}`])} sx={{ minWidth: 260 }} />
        <Button size="small" href="#/data">Ortak tabloları yönet</Button>
      </Box>
      {shared
        ? (table ? <DataGrid key={shared} rows={table.rows} onChange={() => {}} readOnly /> : <Muted>Bu adda bir ortak tablo bulunamadı.</Muted>)
        : <DataGrid rows={memory.rows} onChange={keep} readOnly={readOnly} memory={memory} />}
    </>
  );
}

function Quarantine({ mayDiscard, id, quarantine: q, api, refresh, attempt }) {
  const [reason, setReason] = useState("");
  const [days, setDays] = useState(String(Math.min(7, q.allowed_days)));
  const set = (value) => attempt(async () => { if (!await mayDiscard()) return; await api(`/tests/${id}/quarantine`, "PUT", { days: value, reason }); refresh(); });
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      <Divider />
      <CardTitle>Karantina</CardTitle>
      {q.until ? (
        <>
          <Typography>{`${q.until} gününe kadar karantinada: ${q.reason}. Kalması pipeline'ı düşürmez.`}</Typography>
          <Box><Button variant="outlined" onClick={set(0)}>Karantinadan çıkar</Button></Box>
        </>
      ) : (
        <>
          <Muted>Kararsız bir testi süreli olarak kapının dışında tutar; koşmaya ve raporda görünmeye devam eder.</Muted>
          <Box sx={bar}>
            <TextField size="small" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Gerekçe (ör. üçüncü taraf servis kararsız)"
              slotProps={{ htmlInput: { "aria-label": "Karantina gerekçesi" } }} sx={{ flex: 1, minWidth: 260 }} />
            <TextField size="small" type="number" value={days} onChange={(e) => setDays(e.target.value)} sx={{ width: 110 }}
              slotProps={{ htmlInput: { "aria-label": "Karantina günü", min: 1, max: q.allowed_days } }} />
            <Button variant="outlined" onClick={set(Number(days))}>Karantinaya al</Button>
          </Box>
        </>
      )}
    </Box>
  );
}

export default function EditorPage({ tables = [], id, test, blocks, projects, environments, readOnly, canRun, canAdmin, ai, canRecord, unsavedStart, team, initialProject, loaded,
  kit, newCase, readable, api, refresh, sorting, compare }) {
  const data = useRef(test.case); // form doğrudan bu nesneyi değiştirir
  const [version, reload] = useReducer((n) => n + 1, 0); // veri tümden değişince form baştan kurulur
  const [, redraw] = useReducer((n) => n + 1, 0);
  const [yaml, setYaml] = useState(null); // YAML görünümündeyken metin
  const [project, setProject] = useState(initialProject);
  const [newProject, setNewProject] = useState(false);
  const [newScreen, setNewScreen] = useState(false);
  const [tab, setTab] = useState("steps");
  const [menu, setMenu] = useState(null);
  const [drafting, setDrafting] = useState(false);
  const [continuing, setContinuing] = useState(false);
  const [drafted, setDrafted] = useState(false);
  const [environment, setEnvironment] = useState(() => lastEnvironment(environments));
  const pickEnvironment = (value) => { localStorage.setItem("runEnvironment", value); setEnvironment(value); };
  const [browser, setBrowser] = useState("");
  // Testler listesindeki "Koşum ayarları" ile aynı seçim.
  const [show, setShow] = useState(() => localStorage.getItem("showBrowser") === "1");
  const pickShow = (on) => { localStorage.setItem("showBrowser", on ? "1" : "0"); setShow(on); };
  const [error, attempt] = useAttempt();
  const top = useRef(null);
  useEffect(() => { if (error) top.current?.scrollIntoView({ block: "nearest" }); }, [error]);

  const d = data.current;
  d.setup = d.setup || [];
  d.steps = d.steps || [];
  d.teardown = d.teardown || [];
  const convert = async (body) => api("/convert", "POST", body);
  const source = async () => (yaml != null ? yaml : (await convert({ case: data.current })).source);
  const replace = (next) => { data.current = next; setYaml(null); setNewScreen(false); reload(); };
  const toggle = attempt(async () => {
    const untouched = !dirty();
    const converted = await convert(yaml != null ? { source: yaml } : { case: data.current });
    rebase.current = untouched;
    if (yaml != null) replace(converted.case);
    else setYaml(converted.source);
  });
  const store = (text) => api(id === "new" ? "/tests" : `/tests/${id}`, id === "new" ? "POST" : "PUT", { source: text, project });
  const save = attempt(async () => { await store(await source()); settled(); location.hash = "#/tests"; });
  // Listeye dönmeden çalıştırma; değişiklik varsa önce kaydeder (yoksa yeni sürüm açılmaz).
  const run = attempt(async () => {
    let testId = id;
    const text = readOnly ? loaded : await source();
    if (!readOnly && (text !== loaded || project !== initialProject)) testId = (await store(text)).id || id;
    settled();
    // Yeni test kaydedildiyse sayfanın adresi de kaydın olur: "geri" boş şablona değil bu teste döner.
    if (id === "new" && testId !== "new") history.replaceState(null, "", `#/tests/${testId}`);
    const started = await api("/runs", "POST", { test_id: Number(testId), environment_id: Number(environment), browser,
      show_browser: localStorage.getItem("showBrowser") === "1" });
    location.hash = started.batch_id ? `#/batches/${started.batch_id}` : `#/runs/${started.id}`;
  });
  const copy = attempt(async () => {
    const text = (await convert({ case: { ...data.current, name: `${data.current.name} (kopya)` } })).source;
    const saved = await api("/tests", "POST", { source: text, project });
    settled();
    location.hash = `#/tests/${saved.id}`;
  });
  const approve = attempt(async () => { if (!await mayDiscard()) return; await api(`/tests/${id}/approve`, "POST", { version: test.version, content: test.content }); refresh(); });

  const field = (label, value, onInput, hint) => (
    <TextField size="small" label={label} defaultValue={value ?? ""} placeholder={hint} disabled={readOnly} onChange={(e) => onInput(e.target.value)}
      slotProps={{ inputLabel: { shrink: true } }} />
  );
  const platform = (value) => {
    d.platform = value;
    // Dokunulmamış yeni senaryo API'ye çevrilirse hazır adımlar da API adımı olur.
    if (value === "api" && JSON.stringify(d.steps) === JSON.stringify(newCase.steps)) d.steps = [kit.newStep("assert_response", blocks)];
    redraw();
  };
  const known = projects.map((p) => p.name);
  const names = unique(project && !newProject && !known.includes(project) ? [...known, project] : known);
  // Aynı adlı proje başka ekipte de olabilir: testin (veya seçili) ekibininki alınır.
  const productNamed = (name) => projects.find((p) => p.name === name && (!team || p.team_id === team));
  const product = productNamed(project.trim()); // elle yazılan ad mevcut projeye bağlanır
  const pickProject = (value) => {
    setNewProject(value === NEW_PROJECT);
    setProject(value === NEW_PROJECT ? "" : value);
    if (value === NEW_PROJECT) return;
    localStorage.setItem("lastProject", value);
    // Ekran listesi projeye daralır: yeni projede olmayan ekran kalmaz, tek ekran kendisi yazılır.
    const own = productNamed(value)?.screens || [];
    if (value && !own.includes(d.screen)) d.screen = own.length === 1 ? own[0] : "";
    setNewScreen(false);
  };
  const teamPicker = useContext(TeamSlot);
  const address = environments.find((x) => String(x.id) === environment)?.variables.base_url;
  const onPage = !["android", "ios"].includes(d.platform);
  // Ekran, seçili projenin listesinden gelir; serbest yazım yalnız "Yeni ekran" ile.
  const screens = unique([...projects.filter((p) => !newProject && p.name === project).flatMap((p) => p.screens),
    ...(d.screen && !newScreen ? [d.screen] : [])]);
  const pickScreen = (value) => {
    setNewScreen(value === NEW_SCREEN);
    d.screen = value === NEW_SCREEN ? "" : value;
    redraw();
  };
  // Kayıttan gelen adımlar: dokunulmamış yeni testin hazır adımlarının yerine, değilse sonuna.
  const recording = useRecordFill({ environment, api, here: top, onSteps: (recorded) => {
    const current = data.current;
    const untouched = id === "new" && JSON.stringify(current.steps) === JSON.stringify(newCase.steps);
    replace({ ...current, steps: untouched ? recorded : [...current.steps, ...recorded] });
    setTab("steps");
  } });
  const q = test.quarantine;

  // Ekrandaki hâl, açıldığı (veya kaydedildiği) hâlden farklıysa sayfadan çıkarken sorulur.
  const snapshot = () => JSON.stringify([data.current, project, yaml]);
  const clean = useRef(null);
  const rebase = useRef(false); // görünüm değişimi tek başına değişiklik sayılmaz
  const dirty = () => !readOnly && clean.current != null && snapshot() !== clean.current;
  const settled = () => { clean.current = snapshot(); setUnsaved(null); };
  const mayDiscard = async () => !dirty() || confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam edilsin mi?");
  useEffect(() => { clean.current = unsavedStart ? "" : snapshot(); }, []);
  useEffect(() => {
    if (rebase.current) { rebase.current = false; clean.current = snapshot(); }
    setUnsaved(() => Boolean(top.current?.isConnected) && (dirty() || recording.busy)); // ekrandan kalkan editör sormaz
  });

  return (
    <>
      <Box ref={top} />
      <Box sx={{ position: "sticky", top: 0, zIndex: 3, bgcolor: "background.default", py: 0.5, flexShrink: 0 }}>
      <Header title={test.code ? `${test.code} · ${test.name}` : test.name} noTeam={canRun || !readOnly}>
        {test.approval === "pending" && <Chip color="warning" variant="outlined" label="Onay bekliyor" />}
        {!readOnly && test.approval === "pending" && <Button variant="outlined" disabled={recording.busy} onClick={approve}>Onayla</Button>}
        {canRun && <FormControlLabel title="Pencere, testi koşan bilgisayarın ekranında açılır" label="Tarayıcıyı göster" sx={{ m: 0 }}
          control={<Checkbox size="small" checked={show} onChange={(x) => pickShow(x.target.checked)} />} />}
        {canRun && <Button variant="outlined" title="Değişiklik varsa önce kaydeder" disabled={recording.busy} onClick={run}>Çalıştır</Button>}
        {!readOnly && <Button variant="contained" disabled={recording.busy} onClick={save}>Kaydet</Button>}
        <IconButton aria-label="Diğer işlemler" onClick={(e) => setMenu(e.currentTarget)}><MoreVertIcon /></IconButton>
        <Menu anchorEl={menu} open={Boolean(menu)} onClose={() => setMenu(null)}>
          <MenuItem disabled={recording.busy} onClick={() => { setMenu(null); toggle(); }}>{yaml != null ? "Form görünümü" : "YAML görünümü"}</MenuItem>
          {!readOnly && id !== "new" && <MenuItem disabled={recording.busy} onClick={() => { setMenu(null); copy(); }}>Kopyala</MenuItem>}
        </Menu>
      </Header>
      </Box>
      {(canRun || !readOnly) && onPage && (
        <Paper variant="outlined" sx={{ ...bar, gap: 1.5, px: 2, py: 1.5, borderRadius: 1.5, flexShrink: 0 }}>
          {teamPicker}
          <Choice visible label="Ortam" value={environment} onChange={pickEnvironment} options={environments.map((e) => [String(e.id), e.name])} />
          {canRun && <Choice visible label="Tarayıcı" value={browser} onChange={setBrowser} empty="Ortama göre" options={BROWSER_OPTIONS} />}
          <Typography variant="body2" color="text.secondary" sx={{ ml: "auto", overflowWrap: "anywhere", minWidth: 0 }}>
            Koşulacak adres: <Box component="b">{address || "tanımlı değil"}</Box>
          </Typography>
        </Paper>
      )}
      {error}
      {recording.notice}
      {drafted && <Message kind={drafted.skipped?.length || drafted.unchecked || drafted.emptied ? "warning" : "success"} onClose={() => setDrafted(false)}
        text={<>
          Taslak hazır. İlk tıklamadan sonraki adımlar sayfada doğrulanamaz; kaydedip koşarak kontrol edin.
          {drafted.unchecked && <Box component="p">Her cümlenizin adıma dönüp dönmediği denetlenemedi; adımları cümlelerinizle karşılaştırın.</Box>}
          {drafted.emptied && <Box component="p"><Box component="b">Değeri boş bırakılan alanlar (cümlede yazmıyordu, siz yazın):</Box> {drafted.emptied.join(", ")}</Box>}
          {drafted.skipped?.length > 0 && <>
            <Box component="p"><Box component="b">Adıma dönüşmeyen cümleler ({drafted.skipped.length}):</Box></Box>
            {drafted.skipped.map((line) => <Box key={line}>{line}</Box>)}
          </>}
        </>} />}
      {drafting && <DraftDialog environment={environment} api={api} onClose={() => setDrafting(false)}
        onDraft={(result) => { replace(result.case); setTab("steps"); setDrafting(false); setDrafted(result); }} />}
      {continuing && <DraftDialog environment={environment} api={api} onClose={() => setContinuing(false)}
        after={async () => (await convert({ case: { ...data.current, name: data.current.name || "devam" } })).source}
        onDraft={(result) => {
          replace({ ...data.current, steps: [...data.current.steps, ...result.case.steps] });
          setContinuing(false); setDrafted(result);
        }} />}
      {yaml == null && (
        <Paper key={`details-${version}`} sx={{ p: 2, display: "grid", gap: 2, flexShrink: 0, alignItems: "start", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
          <Box sx={{ gridColumn: "1 / -1", display: "grid" }}>{field("Senaryo adı", d.name, (v) => (d.name = v))}</Box>
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
            <Choice visible label="Proje" value={newProject ? NEW_PROJECT : project} onChange={pickProject} empty="— proje seçin —" disabled={readOnly}
              options={[...names.map((n) => [n, n]), ...(readOnly ? [] : [[NEW_PROJECT, "+ Yeni proje…"]])]} />
            {newProject && (
              <TextField size="small" autoFocus value={project} onChange={(e) => setProject(e.target.value)} placeholder="Yeni proje adı"
                slotProps={{ htmlInput: { "aria-label": "Yeni proje adı", maxLength: 100 } }} />
            )}
          </Box>
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
            <Choice visible label="Ekran / modül" value={newScreen ? NEW_SCREEN : d.screen || ""} onChange={pickScreen} empty="— ekran seçin —" disabled={readOnly}
              options={[...screens.map((s) => [s, s]), ...(readOnly ? [] : [[NEW_SCREEN, "+ Yeni ekran…"]])]} />
            {newScreen && (
              <TextField size="small" autoFocus defaultValue={d.screen || ""} onChange={(e) => (d.screen = e.target.value)} placeholder="Yeni ekran adı"
                slotProps={{ htmlInput: { "aria-label": "Yeni ekran adı", maxLength: 100 } }} />
            )}
          </Box>
          <Choice visible label="Tür" value={d.platform || "web"} onChange={platform} options={PLATFORMS} disabled={readOnly || recording.busy} />
          <Choice visible label="Öncelik" value={d.priority || "P2"} onChange={(v) => { d.priority = v; redraw(); }} options={PRIORITIES} disabled={readOnly} />
        </Paper>
      )}
      <Paper sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1.5, flexShrink: 0 }}>
        {yaml != null ? (
          <>
            <CardTitle>Adımlar (YAML)</CardTitle>
            <TextField multiline minRows={18} value={yaml} onChange={(e) => setYaml(e.target.value)}
              slotProps={{ htmlInput: { "aria-label": "Test tanımı (YAML)", spellCheck: false, readOnly, style: { fontFamily: '"Cascadia Mono", Consolas, monospace' } } }} />
          </>
        ) : (
          <Box key={version} sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
            <Tabs value={tab} onChange={(_, value) => setTab(value)} aria-label="Test bölümleri" sx={{ borderBottom: 1, borderColor: "divider" }}>
              <Tab value="steps" label="Adımlar" />
              <Tab value="data" label="Test verisi" />
              <Tab value="extra" label="Ek bilgiler" />
            </Tabs>
            {tab === "steps" && (
              <>
                {!readOnly && (
                  <DryRun web={(d.platform || "web") === "web"} environment={environment} source={source} readable={readable} api={api} sorting={sorting} compare={compare}>
                    {canRecord && (d.platform || "web") === "web" && <Button size="small" variant="outlined" disabled={recording.busy}
                      title="Seçili ortamın adresinde yaptıklarınız adım olur" onClick={recording.start}>⏺ Kayıt ile doldur</Button>}
                    {ai && <Button size="small" variant="outlined" onClick={() => setDrafting(true)}>✨ Yapay zekâ ile doldur</Button>}
                  </DryRun>
                )}
                {ZONES.map(([key, title, hint]) => (
                  <Box key={key} component="section">
                    <CardTitle>{title}</CardTitle>
                    <Box sx={{ mb: 1 }}><Muted>{hint}</Muted></Box>
                    <StepsEditor steps={d[key]} blocks={blocks} readOnly={readOnly} shareable apiOnly={d.platform === "api"} home={environments.find((x) => String(x.id) === environment)?.name} kit={kit} api={api}
                      extra={key === "steps" && ai && (d.platform || "web") === "web" && d.steps.length > 0 && (
                        <Button size="small" variant="outlined" title="Mevcut adımları çalıştırır, sonrasını yazar"
                          disabled={recording.busy} onClick={() => setContinuing(true)}>✨ Devamını üret</Button>
                      )} />
                  </Box>
                ))}
              </>
            )}
            {tab === "data" && <TestData data={d} readOnly={readOnly} tables={tables.filter((t) => !team || t.team_id === team)} />}
            {tab === "extra" && (
              <>
                <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))" }}>
                  {field("Etiketler", (d.tags || []).join(", "), (v) => (d.tags = list(v)), "smoke, regresyon")}
                  {field("Gereksinimler", (d.requirements || []).join(", "), (v) => (d.requirements = list(v)), "ör. KRD-12, KRD-15")}
                  {field("Test hesabı havuzu", d.account, (v) => (d.account = v), "boş: kullanılmaz")}
                </Box>
                {q && canAdmin && (q.allowed_days || q.until) && <Quarantine mayDiscard={mayDiscard} id={id} quarantine={q} api={api} refresh={refresh} attempt={attempt} />}
              </>
            )}
          </Box>
        )}
      </Paper>
    </>
  );
}
