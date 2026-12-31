import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { StatusChip, statusText } from "../components/status.jsx";
import { DataTable, Header, useAttempt } from "../components/ui.jsx";

const tag = (label) => <Chip key={label} size="small" color="warning" variant="outlined" label={label} sx={{ ml: 0.5 }} />;

export default function BatchPage({ id, batch, summary, sorting, compare, canRun, api, refresh }) {
  const [cancelError, attempt] = useAttempt();
  const open = batch.queued + batch.running;
  const cancel = attempt(async () => {
    if (!await window.AinanUI.confirm(`Kalan ${open} koşum durdurulsun mu? Sıradakiler koşulmaz, süren koşumlar durdurulur.`)) return;
    await api(`/batches/${id}/cancel`, "POST");
    refresh();
  });
  const rows = batch.runs.map((r) => ({
    key: r.id,
    cells: [
      { text: statusText(r.status, r.review), node: (<><StatusChip status={r.status} review={r.review} />{r.healed && tag("iyileştirildi")}{r.quarantined && tag("karantina")}
        {r.precondition && tag("ön koşul")}{r.tries > 1 && tag(`${r.tries}. deneme`)}</>) },
      { text: r.code, node: <Link href={`#/runs/${r.id}`} underline="hover">{`${r.code} ${r.test} (v${r.version})${r.row ? ` · satır ${r.row}` : ""}`}</Link> },
      { text: r.priority }, { text: r.environment }, { text: r.requested_by }, { text: r.when },
      { text: r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn` },
    ],
  }));
  return (
    <>
      <Header title={batch.title}>
        {canRun && open > 0 && <Button variant="outlined" color="error" onClick={cancel}>Kalanları durdur</Button>}
        <Button variant="outlined" href={`/api/batches/${id}/report.html`} download="">Raporu indir</Button>
        <Button variant="outlined" href={`/api/batches/${id}/junit.xml`} download="">JUnit indir</Button>
        <Button variant="outlined" onClick={() => window.print()}>Yazdır / PDF</Button>
      </Header>
      <Typography color="text.secondary">{summary}</Typography>
      {cancelError}
      <Paper sx={{ p: 2, display: "flex", flexDirection: "column", flex: 1, minHeight: 320 }}>
        <DataTable id="batch" columns={["Durum", "Test", "Öncelik", "Ortam", "Başlatan", "Zaman", "Süre"]} rows={rows}
          sorting={sorting} compare={compare} empty="Henüz koşum yok. Testler sayfasından bir test çalıştırın." />
      </Paper>
    </>
  );
}
