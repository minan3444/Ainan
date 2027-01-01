import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import SvgIcon from "@mui/material/SvgIcon";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Fold } from "../../components/parts.jsx";
import { StatusChip, statusText } from "../../components/status.jsx";
import { capabilities, CardTitle, Choice, DataTable, Header } from "../../components/ui.jsx";

const PERIODS = [["7", "Son 7 gün"], ["14", "Son 14 gün"], ["30", "Son 30 gün"], ["90", "Son 90 gün"]];
const CHANGES = { new: ["Yeni kaldı", "error"], still: ["Hâlâ kalıyor", "warning"], fixed: ["Düzeldi", "success"] };
const share = (s) => (s.passed + s.failed ? Math.round((100 * s.passed) / (s.passed + s.failed)) : 0);
const runLink = (id, text) => <Link href={`#/runs/${id}`} underline="hover">{text}</Link>;
const tag = (label, color = "warning") => <Chip key={label} size="small" variant="outlined" color={color} label={label} sx={{ ml: 0.5 }} />;
const number = (value, color) => ({ text: value, node: <Box component="span" sx={{ color }}>{value}</Box> });
const card = { borderRadius: "12px" };
const Title = ({ children }) => <CardTitle sx={{ mb: 1 }}>{children}</CardTitle>;
const Meter = ({ value, color = "success", title }) => <LinearProgress variant="determinate" value={value} color={color} title={title} aria-label={title} sx={{ height: 6, borderRadius: 3, minWidth: 80 }} />;
const Note = ({ color = "text.secondary", children }) => <Typography variant="caption" sx={{ display: "block", color }}>{children}</Typography>;

function Change({ now, before, unit = "", lessIsBetter }) {
  if (now == null || before == null) return <Note>önceki dönem yok</Note>;
  const diff = now - before;
  if (!diff) return <Note>değişmedi</Note>;
  const good = lessIsBetter ? diff < 0 : diff > 0;
  return <Note color={good ? "success.main" : "error.main"}>{`${diff > 0 ? "▲" : "▼"} ${Math.abs(diff)}${unit} önceki döneme göre`}</Note>;
}

const Card = ({ icon, label, value, tone, children }) => (
  <Paper className={`card ${tone || ""}`} sx={card}>
    <SvgIcon className="icon"><path d={icon} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></SvgIcon>
    <Box sx={{ flex: 1, minWidth: 0 }}>
      <Typography variant="caption" noWrap sx={{ display: "block" }}>{label}</Typography>
      <Typography component="b" sx={{ display: "block", fontSize: 22, fontWeight: 700, lineHeight: 1.3 }}>{value}</Typography>
      {children}
    </Box>
  </Paper>
);

// Sonuç dağılımı halkası; sayılar yanındaki listede de yazılır (renk tek bilgi değil).
function Donut({ parts, centre }) {
  const total = parts.reduce((sum, p) => sum + p.value, 0);
  let offset = 25; // tepeden başla
  return (
    <svg viewBox="0 0 42 42" className="donut" role="img" aria-label={`Başarı oranı: ${centre}`}>
      <circle cx="21" cy="21" r="15.9" className="track" />
      {parts.filter((p) => p.value).map((p) => {
        const part = (100 * p.value) / total;
        const at = offset;
        offset -= part;
        return <circle key={p.kind} cx="21" cy="21" r="15.9" className={p.kind}
          strokeDasharray={`${Math.max(part - (part < 100 ? 0.8 : 0), 0.5)} ${100 - part + 0.8}`} strokeDashoffset={at} />;
      })}
      <text x="21" y="22.5">{centre}</text>
    </svg>
  );
}

function Recent({ runs, onlyFailed, setOnlyFailed, sorting, compare }) {
  const [failed, setFailed] = useState(onlyFailed);
  const shown = failed ? runs.filter((r) => r.status === "failed" || r.status === "error") : runs;
  const rows = shown.map((r) => ({
    key: r.id,
    cells: [
      { text: statusText(r.status, r.review), node: (<><StatusChip status={r.status} review={r.review} />{r.healed && tag("iyileştirildi")}{r.quarantined && tag("karantina")}
        {r.precondition && tag("ön koşul")}{r.tries > 1 && tag(`${r.tries}. deneme`)}</>) },
      { text: r.code, node: <Link href={`#/runs/${r.id}`} title={`Başlatan: ${r.requested_by}`} underline="hover">{`${r.code} ${r.test} (v${r.version})${r.row ? ` · satır ${r.row}` : ""}`}</Link> },
      { text: r.environment }, { text: r.when }, { text: r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn` },
    ],
  }));
  return (
    <Paper component="section" className="panel recent" sx={card}>
      <Box className="panel-head">
        <Title>Son koşumlar</Title>
        <FormControlLabel label="Yalnız kalanlar" sx={{ m: 0 }} control={<Checkbox size="small" sx={{ py: 0 }} checked={failed}
          onChange={(e) => { setFailed(e.target.checked); setOnlyFailed(e.target.checked); }} />} />
      </Box>
      <Box className="scroll">
        <DataTable id="recent" columns={["Durum", "Test", "Ortam", "Zaman", "Süre"]} rows={rows} sorting={sorting} compare={compare}
          empty={failed ? "Son koşumlarda kalan yok." : "Henüz koşum yok. Testler sayfasından bir test çalıştırın."} />
      </Box>
    </Paper>
  );
}

function lists(d, sorting, compare) {
  const environment = (id) => d.environments.find((e) => e.id === id)?.name || "";
  const table = (id, columns, rows, empty) => <DataTable id={`report-${id}`} columns={columns} rows={rows} empty={empty} sorting={sorting} compare={compare} />;
  const named = (item, cells, key = item.last_run) => ({ key, cells: [{ text: item.test, node: <Link href={`#/runs/${item.last_run}`} title="Son koşumu aç" underline="hover">{item.test}</Link> }, ...cells] });
  const broken = d.changes.filter((c) => c.kind === "new").length;
  const items = [
    [broken ? `Değişenler (${broken} yeni)` : "Değişenler", table("changes", ["Değişim", "Test", "Ortam"], d.changes.map((c, index) => ({
      key: index,
      cells: [{ text: CHANGES[c.kind][0], node: tag(CHANGES[c.kind][0], CHANGES[c.kind][1]) },
        { text: c.test, node: runLink(c.last_run, c.row ? `${c.test} · satır ${c.row}` : c.test) }, { text: environment(c.environment_id) }],
    })), "Bu dönemde yeni kalan, kalmaya devam eden veya düzelen test yok.")],
    ["Ekranlar", table("screens", ["Ekran", "Başarı", "Geçti", "Kaldı"], d.screens.map((s) => ({
      key: s.screen,
      cells: [{ text: s.screen }, { text: share(s), node: <Meter value={share(s)} title={`%${share(s)} geçti`} /> },
        { text: s.passed }, number(s.failed, s.failed ? "error.main" : undefined)],
    })), "Koşum olunca ekran bazlı sonuçlar burada görünür.")],
    ["Kapsam", table("coverage", ["Ekran", "Test", "Hiç koşmayan", "Son koşum"], d.coverage.map((c) => ({
      key: c.screen,
      cells: [{ text: c.screen }, { text: c.tests }, number(c.never, c.never ? "error.main" : undefined),
        number(c.days_ago == null ? "hiç" : c.days_ago === 0 ? "bugün" : `${c.days_ago} gün önce`, c.days_ago == null || c.days_ago >= 7 ? "warning.main" : undefined)],
    })), "Henüz test yok.")],
    ["Gereksinimler", table("requirements", ["Gereksinim", "Test", "Son sonuç"], d.requirements.map((r) => ({
      key: r.requirement,
      cells: [{ text: r.requirement }, { text: r.tests },
        number([r.passed && `${r.passed} geçti`, r.failed && `${r.failed} kaldı`, r.never && `${r.never} koşulmadı`].filter(Boolean).join(" · "),
          r.failed ? "error.main" : r.never ? "warning.main" : "success.main")],
    })), "Senaryolara gereksinim numarası yazınca kapsam burada görünür.")],
    ["En çok kalan", table("failing", ["Test", "Kalan"], d.top_failing.map((t) => named(t, [number(`${t.failed} / ${t.runs}`, "error.main")])), "Bu dönemde kalan test yok.")],
    ["Kararsız", table("flaky", ["Test", "Geçti / kaldı"], d.flaky.map((t) => named(t, [{ text: `${t.passed} / ${t.failed}` }])), "Aynı sürümü hem geçip hem kalan test yok.")],
    ["En yavaş", table("slowest", ["Test", "Ortalama"], d.slowest.map((t) => named(t, [{ text: `${t.seconds} sn` }])), "Süre bilgisi yeni koşumlarla oluşur.")],
  ];
  if (d.machines.length) {
    items.push(["Makineler", table("machines", ["Makine", "Grup", "Platform", "Durum"], d.machines.map((m) => ({
      key: m.name,
      cells: [{ text: m.name }, { text: m.group || "—" }, { text: capabilities(m.platforms) },
        { text: m.online ? "Çevrimiçi" : "Çevrimdışı", node: tag(m.online ? "Çevrimiçi" : "Çevrimdışı", m.online ? "success" : "error") }],
    })))]);
  }
  return items;
}

export default function ReportsPage({ data: d, icons, trend, period, teams, team, tab, onlyFailed, sorting, compare,
  canDesign, canRecord, onFilter, onTeam, onRefresh, onTab, onOnlyFailed }) {
  const [shownTab, setShownTab] = useState(tab);
  const max = Math.max(1, ...trend.map((t) => t.passed + t.failed));
  const past = d.previous;
  const other = d.runs - d.passed - d.failed;
  const mostCauses = Math.max(1, ...d.causes.map((c) => c.count));
  const items = lists(d, sorting, compare);
  const index = Math.min(shownTab, items.length - 1);
  const bar = (kind, count) => count > 0 && <Box className={`bar ${kind}`} style={{ height: `${(count / max) * 100}%` }} />;

  return (
    <Box className="dash">
      <Header title="Raporlar">
        {teams.length > 0 && <Choice label="Ekip süzgeci" value={team} onChange={onTeam} empty={teams.length > 1 ? "Tüm ekiplerim" : null}
          options={teams.map((t) => [String(t.id), t.name])} />}
        <Choice label="Dönem" value={period.days} onChange={(v) => onFilter("days", v)} options={PERIODS} />
        <Choice label="Ortam süzgeci" value={period.environment} onChange={(v) => onFilter("environment", v)} empty="Tüm ortamlar"
          options={d.environments.map((e) => [String(e.id), e.name])} />
        <Choice label="Ekran süzgeci" value={period.screen} onChange={(v) => onFilter("screen", v)} empty="Tüm ekranlar" options={d.screen_names.map((s) => [s, s])} />
        <Button variant="outlined" onClick={onRefresh} title="Verileri yenile">Yenile</Button>
        {canRecord && <Button variant="outlined" onClick={() => { location.hash = "#/record"; }}>Kayıt ile oluştur</Button>}
        {canDesign && <Button variant="contained" onClick={() => { location.hash = "#/tests/new"; }}>Yeni test</Button>}
      </Header>
      {d.healing_alarm && (
        <Alert severity="warning">{`Koşumların %${d.healing_alarm.percent} kadarı yedek seçiciyle tamamlandı (eşik %${d.healing_alarm.limit}). Senaryoları güncelleyin.`}</Alert>
      )}
      <Box className="cards">
        <Card icon={icons.tests} label="Test sayısı" value={d.tests} />
        <Card icon={icons.play} label={`Koşum (${d.days} gün)`} value={d.runs}><Change now={d.runs} before={past.runs || null} /></Card>
        <Card icon={icons.check} label="Başarı oranı" value={d.pass_rate == null ? "—" : `%${d.pass_rate}`} tone="good">
          <Change now={d.pass_rate} before={past.pass_rate} unit=" puan" />
        </Card>
        <Card icon={icons.alert} label="Kalan / hatalı" value={d.failed} tone={d.failed ? "bad" : ""}>
          <Change now={d.failed} before={past.runs ? past.failed : null} lessIsBetter />
        </Card>
        <Card icon={icons.audit} label="Ortalama süre" value={d.avg_seconds == null ? "—" : `${d.avg_seconds} sn`} />
        <Card icon={icons.plans} label="Kuyrukta / koşuyor" value={`${d.queued} / ${d.running}`} />
      </Box>
      <Box className="insights">
        <Paper component="section" className="panel trend" sx={card}>
          <Box className="panel-head">
            <Title>{`Koşum eğilimi · son ${d.days} gün`}</Title>
            <Box className="legend"><Box component="span">Geçti</Box><Box component="span" className="bad">Kaldı / hata</Box></Box>
          </Box>
          <Box className="plot">
            <Box className="axis"><Box component="span">{max}</Box><Box component="span">{max > 1 ? Math.round(max / 2) : ""}</Box><Box component="span">0</Box></Box>
            <Box className="chart">
              {trend.map((t) => (
                <Box key={t.name} className="day" title={`${t.name}: ${t.passed} geçti, ${t.failed} kaldı`}>
                  <Box className="stack">{bar("failed", t.failed)}{bar("passed", t.passed)}</Box>
                  <Box component="small">{t.label}</Box>
                </Box>
              ))}
            </Box>
          </Box>
          <Fold title="Tablo olarak göster">
            <DataTable id="trend" columns={["Dönem", "Geçti", "Kaldı"]} sorting={sorting} compare={compare}
              rows={trend.map((t) => ({ key: t.name, cells: [{ text: t.name }, { text: t.passed }, { text: t.failed }] }))} />
          </Fold>
        </Paper>
        <Paper component="section" className="panel" sx={card}>
          <Title>Sonuç dağılımı</Title>
          <Box className="ring">
            <Donut parts={[{ kind: "passed", value: d.passed }, { kind: "failed", value: d.failed }, { kind: "queued", value: other }]}
              centre={d.pass_rate == null ? "—" : `%${d.pass_rate}`} />
            <List dense className="keys" disablePadding>
              {[["passed", "Geçti", d.passed], ["failed", "Kaldı / hata", d.failed], ["queued", "Bekleyen", other], ["queued", "Kararsız test", d.flaky.length]].map(([kind, label, value]) => (
                <ListItem key={label} className={kind} disableGutters sx={{ py: 0, justifyContent: "space-between", gap: 2 }}><Box component="span">{label}</Box><Box component="b">{value}</Box></ListItem>
              ))}
            </List>
          </Box>
        </Paper>
        <Paper component="section" className="panel" sx={card}>
          <Title>Kalma nedenleri (öneri)</Title>
          {d.causes.length ? (
            <List dense disablePadding>
              {d.causes.map((c) => (
                <ListItem key={c.cause} disableGutters sx={{ display: "block", py: 0.5 }}>
                  <Stack direction="row" sx={{ justifyContent: "space-between" }}><Box component="span">{c.cause}</Box><Box component="b">{c.count}</Box></Stack>
                  <Meter value={(100 * c.count) / mostCauses} color="error" title={c.cause} />
                </ListItem>
              ))}
            </List>
          ) : <Typography variant="body2" color="text.secondary">Bu dönemde kalan koşum yok.</Typography>}
        </Paper>
      </Box>
      <Box className="details">
        <Recent runs={d.recent} onlyFailed={onlyFailed} setOnlyFailed={onOnlyFailed} sorting={sorting} compare={compare} />
        <Paper component="section" className="panel tabbed" sx={card}>
          <Tabs value={index} onChange={(_, value) => { setShownTab(value); onTab(value); }} variant="scrollable" scrollButtons="auto"
            sx={{ borderBottom: 1, borderColor: "divider", flex: "none", minHeight: 40 }}>
            {items.map(([label], i) => <Tab key={i} label={label} sx={{ minHeight: 40, minWidth: 0 }} />)}
          </Tabs>
          <Box className="scroll" role="tabpanel">{items[index][1]}</Box>
        </Paper>
      </Box>
    </Box>
  );
}
