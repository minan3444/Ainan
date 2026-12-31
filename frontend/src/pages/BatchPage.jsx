import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";
import { StatusChip, statusText } from "../components/status.jsx";
import { Choice, DataTable, Header, Pager, bar, useAttempt } from "../components/ui.jsx";

const RESULTS = [["passed", "Geçti"], ["failed", "Kaldı"], ["running", "Sürüyor"], ["cancelled", "İptal"]];
const tag = (label) => <Chip key={label} size="small" color="warning" variant="outlined" label={label} sx={{ ml: 0.5 }} />;
let last = {}; // koşuma girip geri dönünce aynı sayfa ve süzgeç açılır

export default function BatchPage({ id, api, when, line, sorting, compare, canRun }) {
  const [view, setView] = useState(last.id === id ? last : { id, page: 1, result: "", search: "" });
  const [batch, setBatch] = useState(null);
  const [reload, setReload] = useState(0);
  const [error, attempt] = useAttempt();
  const [cancelError, attemptCancel] = useAttempt();
  const box = useRef(null);
  last = view;

  useEffect(() => {
    let stale = false, timer; // daha yeni bir istek varsa eski cevap yazılmaz
    const load = attempt(async () => {
      const query = new URLSearchParams({ page: view.page, result: view.result, q: view.search });
      const found = await api(`/batches/${id}?${query}`);
      if (stale) return;
      setBatch(found);
      // Süren koşum varken yenilenir; başka sayfaya geçilince durur.
      if (found.queued + found.running + found.cancelling) {
        timer = setTimeout(() => { if (box.current?.isConnected) load(); }, 2000);
      }
    });
    load();
    return () => { stale = true; clearTimeout(timer); };
  }, [id, view, reload]);

  const filter = (name) => (value) => setView({ ...view, [name]: value, page: 1 });
  const open = batch ? batch.queued + batch.running : 0;
  const cancel = attemptCancel(async () => {
    if (!await window.AinanUI.confirm(`Kalan ${open} koşum durdurulsun mu? Sıradakiler koşulmaz, süren koşumlar durdurulur.`)) return;
    await api(`/batches/${id}/cancel`, "POST");
    setReload((n) => n + 1);
  });
  const rows = (batch?.runs || []).map((r) => ({
    key: r.id,
    cells: [
      { text: statusText(r.status, r.review), node: (<><StatusChip status={r.status} review={r.review} />{r.healed && tag("iyileştirildi")}{r.quarantined && tag("karantina")}
        {r.precondition && tag("ön koşul")}{r.tries > 1 && tag(`${r.tries}. deneme`)}</>) },
      { text: r.code, node: <Link href={`#/runs/${r.id}`} underline="hover">{`${r.code} ${r.test} (v${r.version})${r.row ? ` · satır ${r.row}` : ""}`}</Link> },
      { text: r.priority }, { text: r.environment }, { text: r.requested_by }, { text: when(r.created_at) },
      { text: r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn` },
    ],
  }));
  return (
    <Box ref={box} sx={{ display: "contents" }}>
      <Header title={batch ? batch.title : "Toplu koşum"}>
        {canRun && open > 0 && <Button variant="outlined" color="error" onClick={cancel}>Kalanları durdur</Button>}
        <Button variant="outlined" href={`/api/batches/${id}/report.html`} download="">Raporu indir</Button>
        <Button variant="outlined" href={`/api/batches/${id}/junit.xml`} download="">JUnit indir</Button>
        <Button variant="outlined" onClick={() => window.print()}>Yazdır / PDF</Button>
      </Header>
      {batch && <Typography color="text.secondary">{`${batch.total} test · ${line(batch)}`}</Typography>}
      {error}
      {cancelError}
      {(batch?.runs || []).some((r) => r.status === "queued" && r.browser) && <Typography color="text.secondary">Tarayıcı seçili koşumlar, o tarayıcının kurulu olduğu bir makineyi bekler.</Typography>}
      <Paper sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1.5, flex: 1, minHeight: 320 }}>
        <Box sx={bar}>
          <TextField size="small" value={view.search} onChange={(e) => filter("search")(e.target.value)} placeholder="Test adı veya TC-00001"
            slotProps={{ htmlInput: { "aria-label": "Koşumlarda test ara" } }} sx={{ flex: 1, minWidth: 200 }} />
          <Choice label="Sonuç süzgeci" value={view.result} onChange={filter("result")} empty="Tüm sonuçlar" options={RESULTS} />
        </Box>
        {batch && (
          <DataTable search={false} id="batch" columns={["Durum", "Test", "Öncelik", "Ortam", "Başlatan", "Zaman", "Süre"]} rows={rows}
            sorting={sorting} compare={compare} empty={view.result || view.search ? "Bu süzgece uyan koşum yok." : "Bu grupta koşum yok."} />
        )}
        {batch && <Pager count={batch.found} page={batch.page - 1} onChange={(page) => setView({ ...view, page: page + 1 })} />}
      </Paper>
    </Box>
  );
}
