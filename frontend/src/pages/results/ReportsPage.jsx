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
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import { BarChart } from "@mui/x-charts/BarChart";
import { PieChart } from "@mui/x-charts/PieChart";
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

const Card = ({ label, value, children }) => (
  <Paper className="card" sx={{ ...card, px: 2, py: 1.5, minWidth: 0 }}>
    <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>{label}</Typography>
    <Typography component="b" sx={{ display: "block", fontSize: 28, fontWeight: 700, lineHeight: 1.3, whiteSpace: "nowrap" }}>{value}</Typography>
    {children}
  </Paper>
);

// Günlük geçen / kalan koşumlar; aynı sayılar "Tablo olarak göster" altında da vardır.
function Trend({ trend }) {
  const { palette } = useTheme();
  if (!trend.some((t) => t.passed + t.failed)) {
    return <Typography variant="body2" color="text.secondary" sx={{ py: 5, textAlign: "center" }}>Bu dönemde koşum yok.</Typography>;
  }
  return (
    <Box className="plot">
      <BarChart skipAnimation height={220} margin={{ left: 0, right: 8 }} grid={{ horizontal: true }} borderRadius={3}
        xAxis={[{ scaleType: "band", data: trend.map((t) => t.label), valueFormatter: (v, where) => (where.location === "tooltip" ? trend.find((t) => t.label === v)?.name ?? v : v) }]}
        yAxis={[{ tickMinStep: 1, width: 32 }]}
        series={[{ data: trend.map((t) => t.passed), label: "Geçti", stack: "runs", color: palette.success.main },
          { data: trend.map((t) => t.failed), label: "Kaldı / hata", stack: "runs", color: palette.error.main }]} />
    </Box>
  );
}

// Sonuç dağılımı halkası; sayılar yanındaki listede de yazılır (renk tek bilgi değil).
function Donut({ parts, centre }) {
  const { palette } = useTheme();
  const shown = parts.filter((p) => p.value);
  return (
    <Box role="img" aria-label={`Başarı oranı: ${centre}`} sx={{ position: "relative", width: 120, height: 120, flex: "none" }}>
      <PieChart width={120} height={120} margin={0} hideLegend skipAnimation
        slotProps={shown.length ? undefined : { tooltip: { trigger: "none" } }}
        series={[{ innerRadius: 42, outerRadius: 58, paddingAngle: shown.length > 1 ? 1 : 0,
          data: shown.length ? shown.map((p) => ({ id: p.kind, label: p.label, value: p.value, color: p.color })) : [{ id: "none", value: 1, color: palette.divider }] }]} />
      <Box sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", pointerEvents: "none", fontSize: 20, fontWeight: 700 }}>{centre}</Box>
    </Box>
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

export default function ReportsPage({ data: d, trend, period, tab, onlyFailed, sorting, compare,
  onFilter, onRefresh, onTab, onOnlyFailed }) {
  const [shownTab, setShownTab] = useState(tab);
  const { palette } = useTheme();
  const past = d.previous;
  const other = d.runs - d.passed - d.failed;
  const mostCauses = Math.max(1, ...d.causes.map((c) => c.count));
  const items = lists(d, sorting, compare);
  const index = Math.min(shownTab, items.length - 1);

  return (
    <Box className="dash">
      <Header title="Raporlar">
        <Choice label="Dönem" value={period.days} onChange={(v) => onFilter("days", v)} options={PERIODS} />
        <Choice label="Ortam süzgeci" value={period.environment} onChange={(v) => onFilter("environment", v)} empty="Tüm ortamlar"
          options={d.environments.map((e) => [String(e.id), e.name])} />
        <Choice label="Ekran süzgeci" value={period.screen} onChange={(v) => onFilter("screen", v)} empty="Tüm ekranlar" options={d.screen_names.map((s) => [s, s])} />
        <Button variant="outlined" onClick={onRefresh} title="Verileri yenile">Yenile</Button>
      </Header>
      {d.healing_alarm && (
        <Alert severity="warning">{`Koşumların %${d.healing_alarm.percent} kadarı yedek seçiciyle tamamlandı (eşik %${d.healing_alarm.limit}). Senaryoları güncelleyin.`}</Alert>
      )}
      <Box className="cards">
        <Card label="Başarı oranı" value={d.pass_rate == null ? "—" : `%${d.pass_rate}`}>
          <Change now={d.pass_rate} before={past.pass_rate} unit=" puan" />
        </Card>
        <Card label={`Koşum (${d.days} gün)`} value={d.runs}><Change now={d.runs} before={past.runs || null} /></Card>
        <Card label="Kalan / hatalı" value={d.failed}>
          <Change now={d.failed} before={past.runs ? past.failed : null} lessIsBetter />
        </Card>
        <Card label="Ortalama süre" value={d.avg_seconds == null ? "—" : `${d.avg_seconds} sn`} />
        <Card label="Test sayısı" value={d.tests} />
        {(d.queued > 0 || d.running > 0) && <Card label="Kuyrukta / koşuyor" value={`${d.queued} / ${d.running}`} />}
      </Box>
      <Box className="insights">
        <Paper component="section" className="panel trend" sx={card}>
          <Title>{`Koşum eğilimi · son ${d.days} gün`}</Title>
          <Trend trend={trend} />
          <Fold title="Tablo olarak göster">
            <DataTable id="trend" columns={["Dönem", "Geçti", "Kaldı"]} sorting={sorting} compare={compare}
              rows={trend.map((t) => ({ key: t.name, cells: [{ text: t.name }, { text: t.passed }, { text: t.failed }] }))} />
          </Fold>
        </Paper>
        <Paper component="section" className="panel" sx={card}>
          <Title>Sonuç dağılımı</Title>
          <Box className="ring">
            <Donut parts={[{ kind: "passed", label: "Geçti", value: d.passed, color: palette.success.main },
              { kind: "failed", label: "Kaldı / hata", value: d.failed, color: palette.error.main },
              { kind: "queued", label: "Bekleyen", value: other, color: palette.warning.main }]}
              centre={d.pass_rate == null ? "—" : `%${d.pass_rate}`} />
            <List dense className="keys" disablePadding>
              {[["Geçti", d.passed, "success.main"], ["Kaldı / hata", d.failed, "error.main"], ["Bekleyen", other, "warning.main"], ["Kararsız test", d.flaky.length]].map(([label, value, color]) => (
                // Renkli nokta halkadaki dilimi gösterir; "Kararsız test" koşum değil test sayısıdır, dilimi yoktur.
                <ListItem key={label} disableGutters sx={{ py: 0.25, gap: 1, ...(!color && { borderTop: 1, borderColor: "divider", mt: 0.5, pt: 0.75 }) }}>
                  {color && <Box component="span" sx={{ width: 9, height: 9, borderRadius: "3px", bgcolor: color, flex: "none" }} />}
                  <Box component="span" sx={{ flex: 1, color: "text.secondary" }}>{label}</Box><Box component="b">{value}</Box>
                </ListItem>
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
