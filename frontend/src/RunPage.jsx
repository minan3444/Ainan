import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { StatusChip } from "./status.jsx";
import { Dom, Header } from "./ui.jsx";

// Yapay zekâ ve onay düğmeleri app.js tarafında üretilir (extras); burada yerine konur.
export default function RunPage({ id, run, meta, waiting, cause, explain, extras }) {
  return (
    <>
      <Header title={`${run.test} (v${run.version})`}>
        <StatusChip status={run.status} className="badge" />
        <Button variant="outlined" href={`/api/runs/${id}/report.html`} download="">Raporu indir</Button>
      </Header>
      <Typography color="text.secondary">{meta}</Typography>
      {run.error && <Alert severity="error">{run.error}</Alert>}
      <Dom node={cause} />
      <Dom node={explain} />
      {waiting && <Typography color="text.secondary">{waiting}</Typography>}
      {run.tries > 1 && <Typography color="text.secondary">{`Test ${run.tries} kez denendi; aşağıdaki adımlar son denemenindir.`}</Typography>}
      <Paper sx={{ p: 2, flex: "none" }}>
        <Typography component="h2" sx={{ fontWeight: 650, mb: 1.5 }}>Adımlar</Typography>
        {run.steps.length ? (
          <ol className="steps">
            {run.steps.map((s, index) => (
              <li key={s.number} className={s.passed ? "passed" : "failed"}>
                <span title={s.description}>{`${s.passed ? "✓" : "✗"} ${s.number}. ${s.text}`}</span>
                {s.error && <Alert severity="error" sx={{ my: 1 }}>{s.error}</Alert>}
                <Dom node={extras[index].baseline} />
                {s.healed && <Box className="queued">{`Asıl hedef bulunamadı, yedek seçici kullanıldı: ${s.healed}. Senaryoyu güncelleyin.`}</Box>}
                <Dom node={extras[index].suggest} />
                {s.evidence && <details><summary>Konsol ve ağ hataları</summary><pre>{s.evidence}</pre></details>}
                {s.screenshot && <img src={`/api/runs/${id}/steps/${s.number}/screenshot`} alt={`Adım ${s.number} ekran görüntüsü`} />}
              </li>
            ))}
          </ol>
        ) : <Typography color="text.secondary">Sonuç bekleniyor…</Typography>}
      </Paper>
    </>
  );
}
