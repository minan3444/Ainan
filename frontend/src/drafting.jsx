// Test düzenleyicinin yardımcı kartları: yapay zekâ taslağı ve kuru koşum.
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import TextField from "@mui/material/TextField";
import { useEffect, useState } from "react";
import { Card, Muted } from "./sections.jsx";
import { Choice, DataTable, bar, useAttempt } from "./ui.jsx";

const environmentOptions = (environments) => environments.map((e) => [String(e.id), e.name]);
export const lastEnvironment = (environments) => {
  const last = localStorage.getItem("runEnvironment");
  return String(environments.find((e) => String(e.id) === last)?.id ?? environments[0]?.id ?? "");
};

// Gereksinim metninden birden fazla taslak; her biri kullanıcı "Kaydet" derse kaydedilir.
function Draft({ draft, readable, api }) {
  const [saved, setSaved] = useState(false);
  const [error, attempt] = useAttempt();
  if (draft.error) return <Alert severity="error">{`${draft.sentence} — üretilemedi: ${draft.error}`}</Alert>;
  return (
    <details>
      <summary>{draft.sentence}</summary>
      <ol>{draft.case.steps.map((s, i) => <li key={i}>{readable(s)}</li>)}</ol>
      <details><summary>YAML</summary><pre>{draft.source}</pre></details>
      <Box sx={bar}>
        <Button size="small" variant="outlined" disabled={saved} onClick={attempt(async () => { await api("/tests", "POST", { source: draft.source }); setSaved(true); })}>Kaydet</Button>
        {saved && <Muted>Kaydedildi</Muted>}
      </Box>
      {error}
    </details>
  );
}

function RequirementDrafts({ environment, readable, api }) {
  const [text, setText] = useState("");
  const [drafts, setDrafts] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, attempt] = useAttempt();
  const load = async (e) => { if (e.target.files[0]) setText((await e.target.files[0].text()).slice(0, 8000)); };
  const produce = async () => {
    setBusy(true);
    await attempt(async () => setDrafts((await api("/drafts/scenarios", "POST", { text, environment_id: Number(environment) })).drafts))();
    setBusy(false);
  };
  return (
    <details>
      <summary>Gereksinim metninden birden fazla taslak</summary>
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, mt: 1 }}>
        <TextField multiline minRows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder="Gereksinimi veya kontrol listesini yapıştırın"
          slotProps={{ htmlInput: { "aria-label": "Gereksinim metni" } }} />
        <Box sx={bar}>
          <input type="file" accept=".txt,.md,.csv" aria-label="Gereksinim dosyası" onChange={load} />
          <Button variant="outlined" disabled={busy} onClick={produce}>{busy ? "Üretiliyor…" : "Metinden taslaklar üret"}</Button>
        </Box>
        {error}
        {drafts.map((d, i) => <Draft key={`${i}-${d.sentence}`} draft={d} readable={readable} api={api} />)}
      </Box>
    </details>
  );
}

export function DraftPanel({ environments, readable, api, onDraft }) {
  const [environment, setEnvironment] = useState(() => lastEnvironment(environments));
  const [sentence, setSentence] = useState("");
  const [started, setStarted] = useState(null);
  const [seconds, setSeconds] = useState(0);
  const [done, setDone] = useState(false);
  const [error, attempt] = useAttempt();
  useEffect(() => {
    if (!started) return undefined;
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [started]);
  const produce = async () => {
    if (started) return;
    localStorage.setItem("runEnvironment", environment);
    setSeconds(0);
    setDone(false);
    setStarted(Date.now());
    await attempt(async () => {
      onDraft(await api("/drafts", "POST", { sentence, environment_id: Number(environment) }));
      setDone(true);
    })();
    setStarted(null);
  };
  return (
    <Card title="Yapay zekâ ile taslak">
      <TextField multiline minRows={3} value={sentence} onChange={(e) => setSentence(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) produce(); }}
        placeholder={"Adımları yazın, ör.\nGiriş'e tıkla\nKullanıcı adını yaz\n'Hoş geldiniz' yazısını gör\n(Ctrl+Enter ile üretilir)"}
        slotProps={{ htmlInput: { "aria-label": "Ne test etmek istiyorsun?" } }} />
      <Box sx={bar}>
        <Choice label="Taslak ortamı" value={environment} onChange={setEnvironment} options={environmentOptions(environments)} />
        <Button variant="contained" disabled={Boolean(started)} onClick={produce}>{started ? `Üretiliyor… ${seconds} sn` : "Taslak üret"}</Button>
      </Box>
      {error}
      {done && <Alert severity="success" role="status">Taslak hazır. İlk tıklamadan sonraki adımlar sayfada doğrulanamaz; kaydedip koşarak kontrol edin.</Alert>}
      <Muted>Cümle ve sayfanın yapısı seçili sağlayıcıya gönderilir. Taslağı inceleyip siz kaydedersiniz.</Muted>
      <RequirementDrafts environment={environment} readable={readable} api={api} />
    </Card>
  );
}

const CHECK = { found: ["Bulundu", "success"], missing: ["Bulunamadı", "error"], skipped: ["Denenemedi", "default"] };

// Kaydetmeden deneme: hiçbir şey yazılmaz / tıklanmaz; sonuç bilgi amaçlıdır.
export function DryRun({ environments, source, readable, api, sorting, compare }) {
  const [environment, setEnvironment] = useState(String(environments[0]?.id ?? ""));
  const [steps, setSteps] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, attempt] = useAttempt();
  const check = async () => {
    setBusy(true);
    await attempt(async () => setSteps((await api("/drafts/check", "POST", { source: await source(), environment_id: Number(environment) })).steps))();
    setBusy(false);
  };
  return (
    <Card title="Kuru koşum (değiştirmeden dene)">
      <Box sx={bar}>
        <Choice label="Deneme ortamı" value={environment} onChange={setEnvironment} options={environmentOptions(environments)} />
        <Button variant="outlined" disabled={busy} onClick={check}>Senaryoyu dene</Button>
      </Box>
      <Muted>Sayfa açılır ve öğeler aranır; yazılmaz, tıklanmaz. İlk tıklamadan sonraki adımlar denenemez.</Muted>
      {error}
      {steps && (
        <DataTable id="dry-run" columns={["#", "Adım", "Sonuç"]} sorting={sorting} compare={compare} empty="Adım yok."
          rows={steps.map((s) => ({ key: s.number, cells: [{ text: s.number }, { text: readable(s.description) },
            { text: CHECK[s.state][0], node: <Chip size="small" variant="outlined" color={CHECK[s.state][1]} label={CHECK[s.state][0]} /> }] }))} />
      )}
    </Card>
  );
}
