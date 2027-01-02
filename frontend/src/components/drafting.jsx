// Test düzenleyicinin yardımcı kartları: yapay zekâ taslağı ve kuru koşum.
// Test taslağı ve deneme: yapay zekâ pencereleri ile kuru koşum.
import ListItem from "@mui/material/ListItem";
import CircularProgress from "@mui/material/CircularProgress";
import List from "@mui/material/List";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import IconButton from "@mui/material/IconButton";
import Typography from "@mui/material/Typography";
import CloseIcon from "@mui/icons-material/Close";
import TextField from "@mui/material/TextField";
import { useEffect, useRef, useState } from "react";
import { FilePick, Fold } from "./parts.jsx";
import { Muted } from "./sections.jsx";
import { DataTable, bar, useAttempt } from "./ui.jsx";
import { Message, useCloseOnNavigate } from "./messages.jsx";

export const lastEnvironment = (environments) => {
  const last = localStorage.getItem("runEnvironment");
  return String(environments.find((e) => String(e.id) === last)?.id ?? environments[0]?.id ?? "");
};

// Gereksinim metninden birden fazla taslak; her biri kullanıcı "Kaydet" derse kaydedilir.
function Draft({ draft, project, readable, api, onSaved }) {
  const [saved, setSaved] = useState(false);
  const [error, attempt] = useAttempt();
  if (draft.error) return <Alert severity="error">{`${draft.sentence} — üretilemedi: ${draft.error}`}</Alert>;
  return (
    <Fold title={draft.sentence}>
      <List component="ol" dense sx={{ listStyle: "decimal", pl: 3 }}>{draft.case.steps.map((s, i) => <ListItem key={i} sx={{ display: "list-item", py: 0, px: 0.5 }}>{readable(s)}</ListItem>)}</List>
      {draft.emptied && <Alert severity="warning">Değeri boş bırakılan alanlar (siz yazın): {draft.emptied.join(", ")}</Alert>}
      {draft.unchecked && <Alert severity="warning">Her cümlenin adıma dönüp dönmediği denetlenemedi; adımları cümleyle karşılaştırın.</Alert>}
      {draft.skipped?.length > 0 && <Alert severity="warning">Adıma dönüşmeyen cümleler: {draft.skipped.join(" · ")}</Alert>}
      <Box sx={bar}>
        <Button size="small" variant="outlined" disabled={saved} onClick={attempt(async () => { await api("/tests", "POST", { source: draft.source, ...(project ? { project: project.name } : {}) }); setSaved(true); onSaved(); })}>Kaydet</Button>
        {saved && <Muted>Kaydedildi</Muted>}
      </Box>
      {error}
    </Fold>
  );
}

// Gereksinim metninden toplu taslak: tek teste ait olmadığı için Testler listesinden açılır.
export function BulkDraftDialog({ environment, environmentName, project, readable, api, onClose }) {
  const [text, setText] = useState("");
  const [drafts, setDrafts] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, attempt] = useAttempt();
  const [saved, setSaved] = useState(false);
  const close = () => onClose(saved);
  useCloseOnNavigate(close);
  const [file, setFile] = useState("");
  const load = async (e) => {
    const picked = e.target.files[0];
    if (!picked) return;
    setText((await picked.text()).slice(0, 8000));
    setFile(`${picked.name} yüklendi`);
  };
  const produce = async () => {
    setBusy(true);
    await attempt(async () => setDrafts((await api("/drafts/scenarios", "POST", { text, environment_id: Number(environment) })).drafts))();
    setBusy(false);
  };
  return (
    <Dialog open onClose={close} maxWidth="md" fullWidth aria-labelledby="bulk-title">
      <DialogTitle component="div" id="bulk-head" sx={{ display: "flex", justifyContent: "space-between", gap: 1.5, borderBottom: 1, borderColor: "divider" }}>
        <Box>
          <Typography id="bulk-title" component="h2" sx={{ fontSize: 18, fontWeight: 650 }}>Toplu taslak</Typography>
          <Muted>Gereksinim metninden birden fazla test taslağı üretin.</Muted>
        </Box>
        <IconButton aria-label="Pencereyi kapat" onClick={close} sx={{ alignSelf: "flex-start" }}><CloseIcon fontSize="small" /></IconButton>
      </DialogTitle>
      <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 1.5, pt: "16px !important" }}>
        <Muted>{`Proje: ${project ? project.name : "süzülmedi (testler projesiz kaydedilir)"} · Ortam: ${environmentName || "—"}`}</Muted>
        <TextField multiline minRows={6} value={text} onChange={(e) => setText(e.target.value)} placeholder="Gereksinimi veya kontrol listesini yapıştırın"
          slotProps={{ htmlInput: { "aria-label": "Gereksinim metni" } }} sx={{ mt: 0.5 }} />
        <Muted>Metin ve sayfanın yapısı seçili sağlayıcıya gönderilir. Yalnız “Kaydet” dediğiniz taslak eklenir.</Muted>
        {error}
        {drafts.map((d, i) => <Draft key={`${i}-${d.sentence}`} draft={d} project={project} readable={readable} api={api} onSaved={() => setSaved(true)} />)}
      </DialogContent>
      <DialogActions sx={{ px: 3, py: 2, borderTop: 1, borderColor: "divider" }}>
        <FilePick label="Gereksinim dosyası" accept=".txt,.md,.csv" onChange={load}>Dosyadan yükle</FilePick>
        <Typography variant="body2" color="primary" role="status" sx={{ flex: 1 }}>{file}</Typography>
        <Button onClick={close}>Kapat</Button>
        <Button variant="contained" disableElevation disabled={busy || !text.trim()} onClick={produce}>{busy ? "Üretiliyor…" : "Metinden taslaklar üret"}</Button>
      </DialogActions>
    </Dialog>
  );
}

const RULES = [
  "Her satıra tek işlem, yapacağınız sırayla yazın.",
  "Buton, alan ve liste adlarını ekranda göründüğü gibi yazın.",
  "Sonda ne görmeyi beklediğinizi yazın.",
  "Gerçek parola veya kimlik numarası yazmayın.",
];
const EXAMPLE = "Kullanıcı adı alanına ornek.kullanici yaz\nŞehir listesinden Ankara seç\nGiriş butonuna tıkla\n'Hoş geldiniz' yazısını gör";

// Ortam sayfanın üstündeki tek kutudan gelir: taslak, deneme ve Çalıştır aynı adresi kullanır.
// after verilirse "Devamını üret": testin şimdiki hâli sunucuda çalıştırılır, yalnız yeni adımlar döner.
export function DraftDialog({ environment, api, onDraft, onClose, after }) {
  const [sentence, setSentence] = useState("");
  const [started, setStarted] = useState(null);
  const [seconds, setSeconds] = useState(0);
  const [stages, setStages] = useState([]);
  const progress = useRef("");
  const [error, attempt] = useAttempt();
  const close = () => { if (!started) onClose(); }; // üretim sürerken pencere kapanmaz
  useCloseOnNavigate(onClose);
  useEffect(() => {
    if (!started) return undefined;
    const timer = setInterval(() => {
      setSeconds(Math.round((Date.now() - started) / 1000));
      // Aşamalar sunucudan gelir; sorulamazsa üretim etkilenmez.
      api(`/drafts/progress/${progress.current}`).then(({ stages: now }) => { if (now.length) setStages(now); }).catch(() => {});
    }, 1000);
    return () => clearInterval(timer);
  }, [started, api]);
  const produce = async () => {
    if (started) return;
    setSeconds(0);
    setStages([]);
    progress.current = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`; // http'de de çalışır
    setStarted(Date.now());
    await attempt(async () => onDraft(await api("/drafts", "POST", { sentence, environment_id: Number(environment), progress: progress.current,
      ...(after ? { after: await after(), show_browser: localStorage.getItem("showBrowser") === "1" } : {}) })))();
    setStarted(null);
  };
  return (
    <Dialog open onClose={close} maxWidth="sm" fullWidth>
      <DialogTitle>{after ? "Devamını üret" : "Yapay zekâ ile taslak"}</DialogTitle>
      <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
        <Box component="ul" aria-label="Yazım kuralları" sx={{ m: 0, pl: 2.5, color: "text.secondary", typography: "body2" }}>
          {RULES.map((rule) => <ListItem key={rule} sx={{ display: "list-item", py: 0, px: 0.5 }}>{rule}</ListItem>)}
        </Box>
        {after && <Alert severity="warning">Mevcut adımlar gerçekten çalıştırılır (ör. ödeme adımı ödeme yapar). Yalnız test ortamında kullanın.</Alert>}
        <TextField autoFocus multiline minRows={5} value={sentence} onChange={(e) => setSentence(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) produce(); }}
          placeholder={after ? "Sonraki adımları yazın, ör. Log In butonuna tıklanır" : "Adımları buraya yazın (Ctrl+Enter ile üretilir)"}
          slotProps={{ htmlInput: { "aria-label": "Ne test etmek istiyorsun?" } }} sx={{ mt: 0.5 }} />
        <Muted>Cümle ve sayfanın yapısı seçili sağlayıcıya gönderilir. 10 ve daha fazla haneli numaralar gizlenerek gönderilir. Taslağı inceleyip siz kaydedersiniz.</Muted>
        {stages.length > 0 && (
          <Box component="ol" aria-label="Yapılanlar" aria-live="polite" sx={{ m: 0, p: 0, listStyle: "none", typography: "body2" }}>
            {stages.map((stage, i) => {
              const now = Boolean(started) && i === stages.length - 1;
              return (
                <Box component="li" key={`${i}-${stage}`} sx={{ display: "flex", gap: 1, alignItems: "center", py: 0.25 }}>
                  <Box sx={{ width: 16, display: "flex", justifyContent: "center" }}>
                    {now ? <CircularProgress size={12} /> : "•"}
                  </Box>
                  {stage}
                </Box>
              );
            })}
          </Box>
        )}
        {error}
      </DialogContent>
      <DialogActions>
        {!after && <Button disabled={Boolean(started) || Boolean(sentence.trim())} onClick={() => setSentence(EXAMPLE)}>Örnek ekle</Button>}
        <Box sx={{ flex: 1 }} />
        <Button disabled={Boolean(started)} onClick={onClose}>Kapat</Button>
        <Button variant="contained" disabled={Boolean(started)} onClick={produce}>{started ? `Üretiliyor… ${seconds} sn` : "Taslak üret"}</Button>
      </DialogActions>
    </Dialog>
  );
}

const CHECK = { found: ["Bulundu", "success"], missing: ["Bulunamadı", "error"], skipped: ["Denenemedi", "default"] };

// Kaydetmeden deneme: hiçbir şey yazılmaz / tıklanmaz; sonuç bilgi amaçlıdır. children: aynı satırdaki diğer düğmeler.
export function DryRun({ web, environment, source, readable, api, sorting, compare, children }) {
  const [steps, setSteps] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, attempt] = useAttempt();
  const check = async () => {
    setBusy(true);
    await attempt(async () => setSteps((await api("/drafts/check", "POST", { source: await source(), environment_id: Number(environment) })).steps))();
    setBusy(false);
  };
  return (
    <>
      <Box sx={{ ...bar, justifyContent: "flex-end" }}>
        {children}
        {web && <Button size="small" variant="outlined" disabled={busy} onClick={check}
          title="Kaydetmeden dener: öğeler aranır; yazılmaz, tıklanmaz">{busy ? "Deneniyor…" : "Dene"}</Button>}
      </Box>
      {error}
      {web && steps && (
        <Box>
          <Muted>İlk tıklamadan sonraki adımlar denenemez.</Muted>
          <DataTable id="dry-run" columns={["#", "Adım", "Sonuç"]} sorting={sorting} compare={compare} empty="Adım yok."
            rows={steps.map((s) => ({ key: s.number, cells: [{ text: s.number }, { text: readable(s.description) },
              { text: CHECK[s.state][0], node: <Chip size="small" variant="outlined" color={CHECK[s.state][1]} label={CHECK[s.state][0]} /> }] }))} />
        </Box>
      )}
    </>
  );
}
