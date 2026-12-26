import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import FiberManualRecordIcon from "@mui/icons-material/FiberManualRecord";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import WarningIcon from "@mui/icons-material/Warning";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { StatusChip } from "../components/status.jsx";
import { Choice, Header } from "../components/ui.jsx";
import { Message } from "../components/messages.jsx";

// Kart: başlık sabit, uzun içerik kartın içinde kayar.
function Panel({ title, children, sx }) {
  return (
    <Paper component="section" aria-label={title} elevation={1}
      sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1.5, minHeight: 0, minWidth: 0, ...sx }}>
      <Typography component="h2" variant="subtitle2" color="text.secondary">{title}</Typography>
      {children}
    </Paper>
  );
}

function Row({ icon, title, note, action }) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, border: 1, borderColor: "divider", borderRadius: 1, px: 1.5, py: 1 }}>
      {icon}
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography variant="body2" noWrap title={title}>{title}</Typography>
        <Typography variant="caption" color="text.secondary" noWrap component="div">{note}</Typography>
      </Box>
      {action}
    </Box>
  );
}

const open = (runId, label = "Aç") => <Button size="small" variant="outlined" href={`#/runs/${runId}`}>{label}</Button>;

function Attention({ failing, flaky }) {
  const count = failing.length;
  return (
    <Panel title={`Kalan testler (${count})`} sx={{ minHeight: 240 }}>
      <Stack spacing={1} sx={{ overflow: "auto", minHeight: 0 }}>
        {failing.map((f) => (
          <Row key={`${f.runId}`} icon={<ErrorIcon color="error" fontSize="small" />} title={f.row ? `${f.test} · satır ${f.row}` : f.test}
            note={[f.cause && `Olası neden: ${f.cause}`, f.environment, f.isNew ? "yeni kaldı" : "hâlâ kalıyor"].filter(Boolean).join(" · ")}
            action={open(f.runId)} />
        ))}
        {flaky.map((f) => (
          <Row key={`k${f.runId}`} icon={<WarningIcon color="warning" fontSize="small" />} title={f.test}
            note={`Kararsız: ${f.passed} geçti, ${f.failed} kaldı`} action={open(f.runId, "İncele")} />
        ))}
        {!count && !flaky.length && (
          <Row icon={<CheckCircleIcon color="success" fontSize="small" />} title="İlgilenmeniz gereken bir şey yok"
            note="Seçili dönemde kalan veya kararsız test bulunmuyor." />
        )}
      </Stack>
    </Panel>
  );
}

function QuickStart({ items, canRun, onRun }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const start = async (item) => {
    setBusy(item.key);
    setError("");
    try {
      await onRun(item);
    } catch (problem) {
      setError(problem.message);
    }
    setBusy("");
  };
  return (
    <Panel title="Hızlı başlat" sx={{ flex: 1 }}>
      {error && <Message kind="error" text={error} />}
      <Stack spacing={1} sx={{ overflow: "auto", minHeight: 0 }}>
        {items.map((item) => (
          <Row key={item.key} icon={<PlayArrowIcon color="primary" fontSize="small" />} title={item.name} note={item.note}
            action={canRun && (
              <Button size="small" variant="outlined" disabled={Boolean(busy)} aria-label={`Koş: ${item.name}`} onClick={() => start(item)}>
                {busy === item.key ? "Başlıyor…" : "Koş"}
              </Button>
            )} />
        ))}
        {!items.length && <Typography variant="body2" color="text.secondary">Henüz set veya plan yok. Testler sayfasında test seçip “Sete ekle ve koş” deyin.</Typography>}
      </Stack>
    </Panel>
  );
}

function Recent({ runs }) {
  return (
    <Panel title="Son koşumlar" sx={{ flex: 1, minHeight: 220 }}>
      <TableContainer sx={{ flex: 1, minHeight: 0 }}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>{["Test", "Sonuç", "Ortam", "Zaman", "Süre", "Başlatan"].map((h) => <TableCell key={h}>{h}</TableCell>)}</TableRow>
          </TableHead>
          <TableBody>
            {runs.map((r) => {
              return (
                <TableRow key={r.id} hover>
                  <TableCell><Link href={`#/runs/${r.id}`} underline="hover">{`${r.code} ${r.test}${r.row ? ` · satır ${r.row}` : ""}`}</Link></TableCell>
                  <TableCell><StatusChip status={r.status} /></TableCell>
                  <TableCell>{r.environment}</TableCell>
                  <TableCell sx={{ whiteSpace: "nowrap" }}>{new Date(r.created_at).toLocaleString("tr-TR")}</TableCell>
                  <TableCell sx={{ whiteSpace: "nowrap" }}>{r.seconds == null ? "—" : `${r.seconds.toFixed(1)} sn`}</TableCell>
                  <TableCell>{r.requested_by}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </TableContainer>
      {!runs.length && <Typography variant="body2" color="text.secondary">Henüz koşum yok. Testler sayfasından bir test çalıştırın.</Typography>}
    </Panel>
  );
}

const PERIODS = [["7", "Son 7 gün"], ["14", "Son 14 gün"], ["30", "Son 30 gün"], ["90", "Son 90 gün"]];

export default function Desk({ failing, flaky, quick, recent, canRun, canDesign, canRecord, onRun,
  period, environments, teams, team, alarm, onFilter, onTeam }) {
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, flex: 1, minHeight: 0 }}>
      <Header title="Bugün ilgilenmen gerekenler">
        {teams.length > 0 && <Choice label="Ekip süzgeci" value={team} onChange={onTeam} empty={teams.length > 1 ? "Tüm ekiplerim" : null}
          options={teams.map((t) => [String(t.id), t.name])} />}
        <Choice label="Dönem" value={period.days} onChange={(v) => onFilter("days", v)} options={PERIODS} />
        <Choice label="Ortam süzgeci" value={period.environment} onChange={(v) => onFilter("environment", v)} empty="Tüm ortamlar"
          options={environments.map((e) => [String(e.id), e.name])} />
      </Header>
      {alarm && <Alert severity="warning">{`Koşumların %${alarm.percent} kadarı yedek seçiciyle tamamlandı (eşik %${alarm.limit}). Senaryoları güncelleyin.`}</Alert>}
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "minmax(0, 1.4fr) minmax(0, 1fr)" }, flex: { md: 1 }, minHeight: 0, gridTemplateRows: { md: "minmax(0, 1fr)" } }}>
        <Attention failing={failing} flaky={flaky} />
        <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, minHeight: 0 }}>
          <QuickStart items={quick} canRun={canRun} onRun={onRun} />
          {canDesign && (
            <Panel title="Yeni test">
              <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: "wrap" }}>
                {canRecord && <Button variant="outlined" startIcon={<FiberManualRecordIcon />} href="#/record">Kayıt ile oluştur</Button>}
                <Button variant="contained" startIcon={<AutoAwesomeIcon />} href="#/tests/new">Yeni test</Button>
              </Stack>
            </Panel>
          )}
        </Box>
      </Box>
      <Recent runs={recent} />
    </Box>
  );
}
