import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Fold } from "../../components/parts.jsx";
import { Muted } from "../../components/sections.jsx";
import { StatusChip } from "../../components/status.jsx";
import { CardTitle, Choice, Header, bar, useAttempt } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";

const failedStatus = (status) => status === "failed" || status === "error";

// Kalma nedeni kuraldan gelen öneridir; tasarımcı düzeltebilir.
function Cause({ id, run, canDesign, api, refresh }) {
  const [error, attempt] = useAttempt();
  if (!run.cause) return null;
  const label = run.cause_by_user ? "Neden" : "Olası neden (öneri)";
  if (!canDesign || !failedStatus(run.status)) return <Muted>{`${label}: ${run.cause}`}</Muted>;
  const options = run.causes.includes(run.cause) ? run.causes : [...run.causes, run.cause];
  return (
    <Box sx={bar}>
      <Muted>{`${label}:`}</Muted>
      <Choice label="Kalma nedeni" value={run.cause} empty="Kural önerisine dön" options={options.map((c) => [c, c])}
        onChange={(cause) => attempt(async () => { await api(`/runs/${id}/cause`, "PUT", { cause }); refresh(); })()} />
      {error}
    </Box>
  );
}

// Bir isteği yapan düğme; sürerken "bekleyin" yazar, sonucu altında gösterir.
function Ask({ label, waiting, task, done }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, attempt] = useAttempt();
  const run = async () => {
    setBusy(true);
    await attempt(async () => setResult(await task()))();
    setBusy(false);
  };
  return (
    <Box sx={{ my: 1 }}>
      <Box sx={bar}>
        <Button size="small" variant="outlined" disabled={busy} onClick={run}>{label}</Button>
        {busy && <Muted>{waiting}</Muted>}
      </Box>
      {error}
      {result !== null && <Box role="status">{done(result)}</Box>}
    </Box>
  );
}

// Açıklama kaydedilmez ve sonucu değiştirmez; yalnız istenince üretilir.
const Explain = ({ id, api }) => (
  <Ask label="Hatayı açıkla" waiting="Üretiliyor…" task={() => api(`/runs/${id}/explanation`, "POST")} done={(reply) => (
    <>
      <Typography>{reply.explanation}</Typography>
      <Typography>{`Öneri: ${reply.suggestion}`}</Typography>
      <Muted>Yapay zekâ önerisidir; yanlış olabilir. Sonucu değiştirmez.</Muted>
    </>
  )} />
);

function Step({ id, step: s, canDesign, ai, api }) {
  const base = `/runs/${id}/steps/${s.number}`;
  return (
    <ListItem component="li" className={s.passed ? "passed" : "failed"} sx={{ display: "block" }}>
      <Box component="span" title={s.description}>{`${s.passed ? "✓" : "✗"} ${s.number}. ${s.text}`}</Box>
      {s.error && <Alert severity={s.passed ? "info" : "error"} sx={{ my: 1 }}>{s.error}</Alert>}
      {canDesign && !s.passed && s.screenshot && s.description.startsWith("assert_screenshot") && (
        <Ask label="Yeni görünümü onayla" waiting="Kaydediliyor…" task={() => api(`${base}/baseline`, "POST")}
          done={() => <Muted>Referans güncellendi. Testi yeniden koşun.</Muted>} />
      )}
      {s.healed && <Box className="queued">{`Asıl hedef bulunamadı, yedek seçici kullanıldı: ${s.healed}. Senaryoyu güncelleyin.`}</Box>}
      {s.can_suggest && ai && canDesign && (
        <Ask label="Yeni hedef öner (yapay zekâ)" waiting="Yapay zekâ bakıyor…"
          task={async () => { const reply = await api(`${base}/proposal`, "POST"); if (reply.proposal) location.hash = "#/proposals"; return reply; }}
          done={(reply) => !reply.proposal && <Muted>Model uygun bir öğe bulamadı.</Muted>} />
      )}
      {s.evidence && <Fold title="Konsol ve ağ hataları"><Box component="pre">{s.evidence}</Box></Fold>}
      {s.screenshot && <Box component="img" src={`/api${base}/screenshot`} alt={`Adım ${s.number} ekran görüntüsü`} />}
    </ListItem>
  );
}

export default function RunPage({ id, run, meta, waiting, canDesign, canRun, ai, api, refresh }) {
  const [approveError, attempt] = useAttempt();
  const approve = attempt(async () => { await api(`/runs/${id}/review`, "POST"); refresh(); });
  const [cancelError, attemptCancel] = useAttempt();
  const running = run.status === "running";
  const cancel = attemptCancel(async () => {
    if (!await confirm(running ? "Koşum durdurulsun mu? Kalan adımlar koşulmaz." : "Sıradaki koşum iptal edilsin mi?")) return;
    await api(`/runs/${id}/cancel`, "POST");
    refresh();
  });
  return (
    <>
      <Header title={`${run.code} · ${run.test} (v${run.version})`}>
        <StatusChip status={run.status} review={run.review} className="badge" />
        {canRun && (running || run.status === "queued") && <Button variant="outlined" color="error" onClick={cancel}>{running ? "Koşumu durdur" : "Koşumu iptal et"}</Button>}
        {!["queued", "running", "cancelling"].includes(run.status) && <Button variant="outlined" href={`/api/runs/${id}/report.html`} download="">Raporu indir</Button>}
      </Header>
      <Typography color="text.secondary">{meta}</Typography>
      {run.error && <Alert severity="error">{run.error}</Alert>}
      {run.review && (
        <Alert severity="warning" action={canDesign && <Button color="inherit" size="small" onClick={approve}>Kontrol ettim, onayla</Button>}>
          Bir öğe yedek seçiciyle bulundu. Aşağıdaki adımda doğru öğeye gidildiğini kontrol edin.
        </Alert>
      )}
      {run.reviewed_by && <Typography color="text.secondary">{`İyileştirmeyi ${run.reviewed_by} kontrol edip onayladı.`}</Typography>}
      {approveError}
      {cancelError}
      <Cause id={id} run={run} canDesign={canDesign} api={api} refresh={refresh} />
      {run.status === "queued" && run.browser && !run.browser_warning && <Muted>{`${run.browser === "msedge" ? "Edge" : "Chrome"} kurulu bir makine bekleniyor.`}</Muted>}
      {failedStatus(run.status) && ai && canDesign && <Explain id={id} api={api} />}
      {run.browser_warning && <Alert severity="warning">{run.browser_warning}</Alert>}
      {waiting && <Typography color="text.secondary">{waiting}</Typography>}
      {run.tries > 1 && <Typography color="text.secondary">{`Test ${run.tries} kez denendi; aşağıdaki adımlar son denemenindir.`}</Typography>}
      <Paper sx={{ p: 2, flex: "none" }}>
        <CardTitle sx={{ mb: 1.5 }}>Adımlar</CardTitle>
        {run.steps.length ? (
          <List component="ol" className="steps" disablePadding>
            {run.steps.map((s) => <Step key={s.number} id={id} step={s} canDesign={canDesign} ai={ai} api={api} />)}
          </List>
        ) : <Typography color="text.secondary">Sonuç bekleniyor…</Typography>}
      </Paper>
    </>
  );
}
