import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { StatusChip, statusText } from "../components/status.jsx";
import { Choice, DataTable, Header, bar, useAttempt } from "../components/ui.jsx";

const RESULTS = [["passed", "Geçti"], ["failed", "Kaldı"], ["running", "Sürüyor"]];
const PERIODS = [["30", "Son 30 gün"], ["7", "Son 7 gün"], ["90", "Son 90 gün"]];
const report = (kind, id) => ({ text: "", node: <Link href={`/api/${kind}/${id}/report.html`} download="">İndir</Link> });

// Bütün koşumlar: plan koşumları ve tek tek test koşumları; süzme ve sayfalama sunucuda.
export default function HistoryPage({ plans, planId, sorting, compare, load, remove }) {
  const [single, setSingle] = useState(false);
  const [plan, setPlan] = useState(planId || "");
  const [search, setSearch] = useState("");
  const [result, setResult] = useState("");
  const [period, setPeriod] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [removed, setRemoved] = useState(0); // silince liste yeniden istenir
  const [chosen, setChosen] = useState(new Set());
  const [error, attempt] = useAttempt();
  const [deleteError, attemptDelete] = useAttempt();

  useEffect(() => {
    let stale = false; // daha yeni bir süzme istendiyse eski cevap yazılmaz
    setChosen(new Set()); // görünmeyen satır seçili kalıp silinmesin
    attempt(async () => {
      const query = new URLSearchParams({ result, days: period || "0", page });
      if (single) query.set("q", search);
      else query.set("plan", plan || "0");
      const found = await load(single ? "runs" : "batches", query);
      if (!stale) setData({ ...found, single });
    })();
    return () => { stale = true; };
  }, [single, plan, search, result, period, page, removed]);

  const filter = (set) => (value) => { set(value); setPage(1); };
  const erase = (kind, item, name) => attempt(async () => {
    if (!await window.AinanUI.confirm(`"${name}" koşumu silinsin mi? Sonuçları ve ekran görüntüleri de silinir; bu işlem geri alınamaz.`)) return;
    await remove(kind, item.id);
    setRemoved((n) => n + 1);
  });
  const mark = (keys, on) => setChosen((old) => {
    const next = new Set(old);
    keys.forEach((key) => (on ? next.add(key) : next.delete(key)));
    return next;
  });
  // Tek tek silinir: biri reddedilirse (ör. süren koşum) durulur ve liste yenilenir.
  const eraseChosen = attemptDelete(async () => {
    if (!await window.AinanUI.confirm(`Seçilen ${chosen.size} kayıt silinsin mi? Sonuçları ve ekran görüntüleri de silinir; bu işlem geri alınamaz.`)) return;
    try {
      for (const id of chosen) await remove(data.single ? "runs" : "batches", id);
    } finally {
      setRemoved((n) => n + 1);
    }
  });
  const action = (kind, item, name) => remove && <Button size="small" color="error" aria-label={`${name} koşumunu sil`} onClick={erase(kind, item, name)}>Sil</Button>;
  const rows = !data ? [] : data.items.map((item) => (data.single ? {
    key: item.id,
    label: `${item.code} ${item.test}`,
    actions: action("runs", item, `${item.code} ${item.test}`),
    cells: [
      { text: statusText(item.status), node: <><StatusChip status={item.status} />{item.precondition && <Chip size="small" color="warning" variant="outlined" label="ön koşul" sx={{ ml: 0.5 }} />}</> },
      { text: item.code, node: <Link href={`#/runs/${item.id}`} underline="hover">{`${item.code} ${item.test} (v${item.version})${item.row ? ` · satır ${item.row}` : ""}`}</Link> },
      { text: item.priority }, { text: item.environment }, { text: item.requested_by }, { text: item.when },
      { text: item.seconds == null ? "—" : `${item.seconds.toFixed(1)} sn` }, report("runs", item.id),
    ],
  } : {
    key: item.id,
    label: item.title,
    actions: action("batches", item, item.title),
    cells: [
      { text: item.title, node: <Link href={`#/batches/${item.id}`} underline="hover">{item.title}</Link> },
      { text: item.result }, { text: item.requested_by }, { text: item.when }, report("batches", item.id),
    ],
  }));

  return (
    <>
      <Header title="Koşum geçmişi" />
      {error}
      {deleteError}
      <Paper sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1.5, flex: 1, minHeight: 320 }}>
        <Tabs value={single ? 1 : 0} onChange={(_, value) => { setSingle(value === 1); setPage(1); }} sx={{ borderBottom: 1, borderColor: "divider", flex: "none" }}>
          <Tab label="Plan ve set koşumları" />
          <Tab label="Test koşumları" />
        </Tabs>
        <Box sx={bar}>
          {single ? (
            <TextField size="small" value={search} onChange={(e) => filter(setSearch)(e.target.value)} placeholder="Test adı veya TC-00001"
              slotProps={{ htmlInput: { "aria-label": "Koşumlarda test ara" } }} sx={{ flex: 1, minWidth: 200 }} />
          ) : <Choice label="Plan süzgeci" value={plan} onChange={filter(setPlan)} empty="Tüm planlar ve setler" options={plans.map((p) => [String(p.id), p.name])} />}
          <Choice label="Sonuç süzgeci" value={result} onChange={filter(setResult)} empty="Tüm sonuçlar" options={RESULTS} />
          <Choice label="Tarih süzgeci" value={period} onChange={filter(setPeriod)} empty="Tüm tarihler" options={PERIODS} />
          {chosen.size > 0 && <Button size="small" variant="contained" color="error" onClick={eraseChosen}>{`Seçilenleri sil (${chosen.size})`}</Button>}
        </Box>
        {data && (
          <DataTable key={String(data.single)} search={false} id={data.single ? "history-runs" : "history-batches"} sorting={sorting} compare={compare}
            columns={data.single ? ["Durum", "Test", "Öncelik", "Ortam", "Başlatan", "Zaman", "Süre", "Rapor"] : ["Plan / set", "Sonuç", "Başlatan", "Zaman", "Rapor"]}
            actions={Boolean(remove)} select={remove && { chosen, mark }} rows={rows} empty={data.single ? "Bu süzgece uyan koşum yok." : "Bu süzgece uyan toplu koşum yok."} />
        )}
        {data && (
          <Box sx={{ ...bar, mt: "auto" }}>
            <Button size="small" variant="outlined" disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>‹ Önceki</Button>
            <Typography variant="body2" color="text.secondary">{`Sayfa ${data.page} / ${data.pages} · ${data.total} kayıt`}</Typography>
            <Button size="small" variant="outlined" disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Sonraki ›</Button>
          </Box>
        )}
      </Paper>
    </>
  );
}
