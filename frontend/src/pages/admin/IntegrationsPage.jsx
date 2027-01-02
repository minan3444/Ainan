import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import Sections, { Card, Muted } from "../../components/sections.jsx";
import { Choice, bar } from "../../components/ui.jsx";
import { Message, problemKind } from "../../components/messages.jsx";
import { confirm } from "../../lib/dialogs.jsx";

const Input = ({ label, value, onChange, hint, type, multiline, max }) => (
  <TextField size="small" label={label} type={type || "text"} value={value} onChange={(e) => onChange(e.target.value)} placeholder={hint}
    multiline={multiline} minRows={multiline ? 3 : undefined} autoComplete="off" slotProps={{ inputLabel: { shrink: true }, htmlInput: { maxLength: max } }} />
);
const Pick = (props) => <Choice visible {...props} />;
const Buttons = ({ children }) => <Box sx={bar}>{children}</Box>;

function useStatus() {
  const [status, setStatus] = useState(null);
  const run = (task, success) => async () => {
    setStatus(["wait"]);
    try {
      await task();
      setStatus(success ? ["success", success] : null);
    } catch (error) { setStatus([problemKind(error), error.message]); }
  };
  const shown = status && (status[0] === "wait" ? <Muted>Bekleyin…</Muted>
    : <Message kind={status[0]} text={status[1]} onClose={() => setStatus(null)} />);
  return [shown, run];
}

function AiForm({ selected, current, urls, providers, api }) {
  // Kayıtlı sağlayıcının kendi değerleri, ötekiler için varsayılanlar.
  const preset = (provider) => {
    const saved = current?.provider === provider;
    const url = saved ? current.base_url : providers[provider].url;
    return { provider, model: saved ? current.model : providers[provider].model, url: urls.includes(url) ? url : urls[0] || "",
      vision: saved ? current.vision : false,
      fullPage: saved ? current.full_page : false,
      hint: saved && current.has_key ? "Kayıtlı (değiştirmek için yenisini yazın)" : "API anahtarı" };
  };
  const [form, setForm] = useState(() => preset(selected));
  const [secret, setSecret] = useState("");
  const [status, run] = useStatus();
  const set = (key) => (value) => setForm((old) => ({ ...old, [key]: value }));
  const save = run(async () => {
    await api("/settings/ai", "PUT", { provider: form.provider, model: form.model, base_url: form.url, api_key: secret, vision: form.vision, full_page: form.fullPage });
    setSecret("");
    set("hint")("Kaydedildi (değiştirmek için yenisini yazın)");
  }, "Kaydedildi");
  return (
    <Card title="Yapay zekâ sağlayıcısı">
      <Pick label="Sağlayıcı" value={form.provider} onChange={(v) => setForm(preset(v))} options={Object.entries(providers).map(([id, p]) => [id, p.label])} />
      <Input label="Model" value={form.model} onChange={set("model")} />
      <Pick label="Adres" value={form.url} onChange={set("url")} options={urls.map((u) => [u, u])} />
      <Input label="API anahtarı" type="password" value={secret} onChange={setSecret} hint={form.hint} />
      <FormControlLabel label="Yazısı resim olan butonları görüntüden oku"
        control={<Checkbox checked={form.vision} onChange={(e) => set("vision")(e.target.checked)} />} />
      <Muted>Açıkken, metinle bulunamayan öğenin küçük resmi yapay zekâ sağlayıcısına gönderilir. Varsayılan kapalı.</Muted>
      <FormControlLabel label="Devamını üretirken sayfanın tüm metnini gönder"
        control={<Checkbox checked={form.fullPage} onChange={(e) => set("fullPage")(e.target.checked)} />} />
      <Muted>Açıkken tablolar, bakiyeler ve diğer yazılar da sağlayıcıya gider; kapalıyken yalnız buton ve alan adları. Yazdığınız değerler gönderilmez. Varsayılan kapalı.</Muted>
      <Buttons>
        <Button variant="contained" onClick={save}>Kaydet</Button>
        <Button variant="outlined" onClick={run(() => api("/settings/ai/test", "POST"), "Bağlantı başarılı")}>Bağlantıyı dene</Button>
      </Buttons>
      {status}
      <Muted>Aynı anda tek sağlayıcı kullanılır; son kaydedilen geçerlidir.</Muted>
    </Card>
  );
}

// Jira, Teams, e-posta ve LDAP: kaydet, dene, bağlantıyı kaldır.
function Connection({ name, title, state, api, refresh, body, hint, children }) {
  const [status, run] = useStatus();
  const save = run(async () => { await api(`/integrations/${name}`, "PUT", body()); refresh(); }, "Kaydedildi");
  const remove = run(async () => {
    if (!await confirm(`${title} bağlantısı kaldırılsın mı?`)) return;
    await api(`/integrations/${name}`, "DELETE");
    refresh();
  });
  return (
    <Card title={title}>
      {children}
      <Muted>{hint}</Muted>
      <Muted>
        {state.hosts.length ? `${state.hosts.length} izinli sunucu tanımlı. ` : "Henüz izinli sunucu yok. "}
        <Link href="#/settings/allowlist">İzin verilen siteler</Link>
      </Muted>
      <Buttons>
        <Button variant="contained" onClick={save}>Kaydet</Button>
        {state[name] && <Button variant="outlined" onClick={run(() => api(`/integrations/${name}/test`, "POST"), "Bağlantı başarılı")}>Bağlantıyı dene</Button>}
        {state[name] && <Button color="error" onClick={remove}>Bağlantıyı kaldır</Button>}
      </Buttons>
      {status}
    </Card>
  );
}

function useFields(initial) {
  const [values, setValues] = useState(initial);
  const bind = (key) => ({ value: values[key], onChange: (v) => setValues((old) => ({ ...old, [key]: v })) });
  return [values, bind];
}
const secretHint = (state, name, label) => (state[name]?.has_secret ? "Kayıtlı (değiştirmek için yenisini yazın)" : label);
const fromFile = (title, path) => <Card title={title}><Muted>{`Kurulum dosyasında tanımlı (config/tap.yaml → ${path}); o ayar kullanılır.`}</Muted></Card>;

function JiraForm(props) {
  const { state } = props;
  const saved = state.jira?.options || {};
  const [v, bind] = useFields({ mode: saved.mode || "server", url: state.jira?.url || "", project: state.jira?.project || "", email: saved.email || "", secret: "" });
  return (
    <Connection {...props} name="jira" title="Jira" hint="Kayda yalnız senaryo adı ve koşum numarası yazılır."
      body={() => ({ url: v.url, project: v.project, secret: v.secret, options: { mode: v.mode, email: v.email } })}>
      <Pick label="Jira türü" {...bind("mode")} options={[["server", "Server / Data Center"], ["cloud", "Cloud (e-posta ile)"]]} />
      <Input label="Jira adresi" hint="https://jira.kurum.local" {...bind("url")} />
      <Input label="Proje anahtarı" hint="ör. QA" {...bind("project")} />
      {v.mode === "cloud" && <Input label="Hesap e-postası" hint="ad.soyad@kurum.com" {...bind("email")} />}
      <Input label="Erişim anahtarı" type="password" hint={secretHint(state, "jira", "Erişim veya API anahtarı")} {...bind("secret")} />
    </Connection>
  );
}

function TeamsForm(props) {
  const { state } = props;
  const [v, bind] = useFields({ secret: "" });
  return (
    <Connection {...props} name="teams" title="Microsoft Teams" body={() => ({ secret: v.secret })}
      hint={'Mesajda yalnız test adları ve sayılar bulunur. "Bağlantıyı dene" kanala bir deneme mesajı yollar.'}>
      <Input label="Webhook adresi" type="password" hint={state.teams ? `Kayıtlı: ${state.teams.url}` : "https://…"} {...bind("secret")} />
    </Connection>
  );
}

function SmtpForm(props) {
  const { state } = props;
  const saved = state.smtp?.options || {};
  const [v, bind] = useFields({ mode: saved.mode || "starttls", host: state.smtp?.url || "", port: saved.port || "", sender: saved.sender || "",
    to: saved.to || "", user: saved.user || "", secret: "" });
  if (state.smtp_file) return fromFile("E-posta", "notify.smtp");
  return (
    <Connection {...props} name="smtp" title="E-posta" hint={'Bağlantı her iki yolda da şifrelidir. "Bağlantıyı dene" e-posta göndermez.'}
      body={() => ({ url: v.host, secret: v.secret, options: { mode: v.mode, port: v.port, sender: v.sender, to: v.to, user: v.user } })}>
      <Pick label="Güvenlik" {...bind("mode")} options={[["starttls", "STARTTLS (genellikle 587)"], ["ssl", "SSL/TLS (genellikle 465)"]]} />
      <Input label="Sunucu" hint="smtp.kurum.local" {...bind("host")} />
      <Input label="Port" hint="boş: 587 veya 465" {...bind("port")} />
      <Input label="Gönderen" hint="ainan@kurum.com" {...bind("sender")} />
      <Input label="Alıcılar" hint="qa@kurum.com, ekip@kurum.com" {...bind("to")} />
      <Input label="Kullanıcı adı" hint="boş: oturum açılmaz" {...bind("user")} />
      <Input label="Parola" type="password" hint={secretHint(state, "smtp", "Parola")} {...bind("secret")} />
    </Connection>
  );
}

const LDAP_FIELDS = {
  base_dn: ["Arama kökü (base DN)", "DC=kurum,DC=local"],
  bind_dn: ["Servis hesabı (bind DN)", "CN=svc-ainan,OU=Servis,DC=kurum,DC=local"],
  user_filter: ["Kullanıcı süzgeci", "(sAMAccountName={username})"],
  admin_group: ["Yönetici grubu (DN)", "CN=ainan-yonetici,OU=Gruplar,DC=kurum,DC=local"],
  designer_group: ["Tasarımcı grubu (DN)", "CN=ainan-tasarimci,…"],
  runner_group: ["Koşucu grubu (DN)", "CN=ainan-kosucu,…"],
  viewer_group: ["İzleyici grubu (DN)", "CN=ainan-izleyici,…"],
};

function LdapForm(props) {
  const { state } = props;
  const saved = state.ldap?.options || {};
  const [v, bind] = useFields({ mode: saved.mode || "ldaps", url: state.ldap?.url || "", team_groups: saved.team_groups || "", secret: "",
    ...Object.fromEntries(Object.keys(LDAP_FIELDS).map((key) => [key, saved[key] || ""])) });
  if (state.ldap_file) return fromFile("LDAP / Active Directory", "ldap");
  return (
    <Connection {...props} name="ldap" title="LDAP / Active Directory"
      hint="Parola şifreli bağlantı kurulmadan gönderilmez. Eşleşen grubu olmayan kullanıcı giremez; yerel yönetici hesabı çalışmaya devam eder."
      body={() => ({ url: v.url, secret: v.secret, options: { mode: v.mode, team_groups: v.team_groups,
        ...Object.fromEntries(Object.keys(LDAP_FIELDS).map((key) => [key, v[key]])) } })}>
      <Pick label="Güvenlik" {...bind("mode")} options={[["ldaps", "LDAPS (636)"], ["starttls", "STARTTLS (389)"]]} />
      <Input label="Sunucu adresi" hint={v.mode === "ldaps" ? "ldaps://dc1.kurum.local" : "ldap://dc1.kurum.local"} {...bind("url")} />
      {Object.entries(LDAP_FIELDS).map(([key, [label, hint]]) => <Input key={key} label={label} hint={hint} {...bind(key)} />)}
      <Input label="Ekip grupları" multiline hint="Her satıra: Ekip adı = CN=grup,OU=…,DC=…" {...bind("team_groups")} />
      <Input label="Servis parolası" type="password" hint={secretHint(state, "ldap", "Servis hesabı parolası")} {...bind("secret")} />
    </Connection>
  );
}

// CI/CD ve MCP: Ainan anahtar verir, karşı taraf bu anahtarla bağlanır.
function KeyForm({ title, intro, example, teams, api }) {
  const [name, setName] = useState("");
  const [team, setTeam] = useState(String(teams[0]?.id ?? ""));
  const [created, setCreated] = useState("");
  const [status, run] = useStatus();
  const add = run(async () => {
    const reply = await api("/agents", "POST", { name, kind: "pipeline", group: "", team_id: Number(team) });
    setCreated(example(reply.token));
  }, "Anahtar oluşturuldu");
  return (
    <Card title={title}>
      <Muted>{intro}</Muted>
      <Input label="Anahtar adı" hint="ör. azure-kredi" max={64} value={name} onChange={setName} />
      <Pick label="Ekip" value={team} onChange={setTeam} options={teams.map((t) => [String(t.id), t.name])} />
      <Buttons><Button variant="contained" onClick={add}>Anahtar oluştur</Button></Buttons>
      {status}
      {created && (
        <Box role="status">
          <Typography>Anahtar yalnız şimdi gösteriliyor. Kopyalayın; sayfadan ayrılınca bir daha görülemez.</Typography>
          <Box component="pre">{created}</Box>
        </Box>
      )}
    </Card>
  );
}

const pipeline = (title) => (props) => (
  <KeyForm {...props} title={title}
    intro="Pipeline'a gizli değişken olarak TAP_PIPELINE_TOKEN ekleyin ve aşağıdaki komutu bir adım olarak çalıştırın. Anahtarlar Ayarlar → Koşum makineleri listesinden kapatılır."
    example={(token) => `TAP_PIPELINE_TOKEN=${token}\ntap plan "<plan adı>" --server ${location.origin} --junit sonuc.xml`} />
);
const Mcp = (props) => (
  <KeyForm {...props} title="MCP" intro="Asistanınızın MCP ayarına aşağıdaki adresi ve başlığı yazın. Anahtar yalnız seçtiğiniz ekibi görür."
    example={(token) => `Adres: ${location.origin}/api/mcp\nAuthorization: Bearer ${token}`} />
);

const FORMS = { anthropic: AiForm, gemini: AiForm, openai_compatible: AiForm, jira: JiraForm, teams: TeamsForm,
  azure: pipeline("Azure DevOps"), jenkins: pipeline("Jenkins"), mcp: Mcp, smtp: SmtpForm, ldap: LdapForm };

export default function IntegrationsPage({ sections, category, cards, selected, connected, ...props }) {
  const Form = FORMS[selected];
  return (
    <Sections page="integrations" title="Entegrasyonlar" sections={sections} current={category}>
      <Box className="tiles">
        {cards.map(([id, title, text, letters]) => (
          <Paper key={id} component="a" className="tile" href={`#/integrations/${category}/${id}`} aria-current={id === selected ? "true" : undefined}>
            <Box component="span" className={`logo logo-${id}`} aria-hidden="true">{letters}</Box>
            <Typography component="b" sx={{ fontWeight: 650 }}>{title}</Typography>
            <Muted>{text}</Muted>
            {id in connected && <Chip size="small" variant="outlined" color={connected[id] ? "success" : "default"} label={connected[id] ? "Bağlı" : "Tanımlı değil"} />}
          </Paper>
        ))}
      </Box>
      <Form key={selected} selected={selected} {...props} />
    </Sections>
  );
}
