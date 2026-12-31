import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Choice, DataTable, FormPanel, Header, bar, useAttempt } from "../../components/ui.jsx";
import { Message } from "../../components/messages.jsx";

const STATES = { ready: ["Hazır", "success"], busy: ["Dolu", "warning"], offline: ["Kapalı", "error"], disabled: ["Devre dışı", "default"] };
const PLATFORMS = { android: "Android", ios: "iOS" };
const EMPTY = { name: "", platform: "android", server: "", udid: "", app: "", activity: "", screenshots: false, active: true };
const FIELDS = [["server", "Appium adresi", "http://127.0.0.1:4723"], ["udid", "Cihaz kimliği (udid)", "ör. emulator-5554"],
  ["app", "Uygulama kimliği", "ör. com.kurum.mobil"], ["activity", "Açılış ekranı (Android)", "ör. .MainActivity"]];
const paper = { p: 2, display: "flex", flexDirection: "column", gap: 1.5, flex: "none" };

const Steps = () => (
  <Box sx={{ color: "text.secondary" }}>
    <Typography>Henüz cihaz yok.</Typography>
    <ol>
      <li>Cihazı hazırlayın: USB ile telefon takın (geliştirici modu açık) veya emülatör / simülatör başlatın.</li>
      <li>Aynı makinede Appium sunucusunu başlatın (varsayılan adres http://127.0.0.1:4723).</li>
      <li>Cihazlar ekranından ekleyin ve "Bağlantıyı dene" ile doğrulayın. Ayrıntı: docs/KURULUM.md, Mobil.</li>
    </ol>
  </Box>
);

export default function DevicesPage({ devices, sorting, compare, onSave, onTest, onRemove }) {
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [info, setInfo] = useState("");
  const [error, attempt] = useAttempt();
  const set = (key) => (value) => setForm((old) => ({ ...old, [key]: value }));
  const edit = (d) => {
    setEditing(d);
    setForm({ ...EMPTY, ...Object.fromEntries(Object.keys(EMPTY).map((k) => [k, d[k] ?? EMPTY[k]])) });
  };
  const test = (d) => async () => {
    setInfo(`${d.name}: deneniyor…`);
    await attempt(async () => {
      await onTest(d.name);
      setInfo(`${d.name}: bağlantı başarılı.`);
    })();
    setInfo((text) => (text.endsWith("deneniyor…") ? "" : text));
  };

  const rows = devices.map((d) => ({
    key: d.name,
    cells: [
      { text: d.name }, { text: PLATFORMS[d.platform] },
      { text: STATES[d.state][0], node: <Chip size="small" variant="outlined" color={STATES[d.state][1]} label={STATES[d.state][0]} /> },
      { text: d.server },
    ],
    actions: (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end", alignItems: "center", whiteSpace: "nowrap" }}>
        {d.state !== "disabled" && <Button size="small" variant="outlined" onClick={test(d)}>Bağlantıyı dene</Button>}
        {d.id ? <Button size="small" onClick={() => edit(d)}>Düzenle</Button> : <Typography variant="body2" color="text.secondary">ayar dosyasından</Typography>}
        {d.id && <Button size="small" color="error" onClick={attempt(() => onRemove(d))}>Kaldır</Button>}
      </Box>
    ),
  }));

  const tick = (key, label, text) => (
    <FormControlLabel label={text} control={<Checkbox size="small" checked={form[key]} onChange={(e) => set(key)(e.target.checked)}
      slotProps={{ input: { "aria-label": label } }} />} />
  );

  return (
    <>
      <Header title="Cihazlar">{editing && <Button variant="outlined" onClick={() => { setEditing(null); setForm(EMPTY); }}>Yeni cihaz</Button>}</Header>
      {error}
      {info && <Message key={info} text={info} />}
      <FormPanel title={editing ? `Cihazı düzenle: ${editing.name}` : "Yeni cihaz"}
        submit={<Button variant="contained" disabled={!form.name.trim()} onClick={attempt(() => onSave(editing?.id, form))}>Cihazı kaydet</Button>}>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", md: "repeat(3, 1fr)" } }}>
          <TextField size="small" label="Cihaz adı" placeholder="ör. Pixel 8 emülatör" value={form.name} onChange={(e) => set("name")(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
          <Choice visible label="Platform" value={form.platform} onChange={set("platform")} options={Object.entries(PLATFORMS)} />
          {FIELDS.map(([key, label, hint]) => (
            <TextField key={key} size="small" label={label} placeholder={hint} value={form[key]} onChange={(e) => set(key)(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
          ))}
        </Box>
        <Box sx={{ ...bar, mt: 1 }}>
          {tick("screenshots", "Hata görüntüsü al", "Hata görüntüsü al (girilen değerler maskelenemez)")}
          {tick("active", "Etkin", "Etkin")}
        </Box>
      </FormPanel>
      <Paper sx={paper}>
        {devices.length ? <DataTable id="devices" columns={["Cihaz", "Platform", "Durum", "Appium adresi"]} rows={rows} actions sorting={sorting} compare={compare} /> : <Steps />}
        <Typography variant="body2" color="text.secondary">"Hazır": Appium yanıt veriyor. Cihazın gerçekten bağlı olduğunu "Bağlantıyı dene" doğrular.</Typography>
      </Paper>
    </>
  );
}
