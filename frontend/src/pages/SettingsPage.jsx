import Typography from "@mui/material/Typography";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import Sections, { Card, Muted } from "../components/sections.jsx";
import { Checklist, Choice, bar, Pager } from "../components/ui.jsx";
import { Message, problemKind } from "../components/messages.jsx";

const ROLES = [["viewer", "İzleyici"], ["runner", "Koşucu"], ["designer", "Tasarımcı"], ["admin", "Yönetici"]];
const KINDS = { agent: "Koşum makinesi", pipeline: "Pipeline anahtarı" };
const CAPABILITIES = { web: "Web", android: "Android", ios: "iOS", record: "Kayıt" };
const BROWSERS = [["", "Varsayılan"], ["chromium", "Chrome / Edge"], ["firefox", "Firefox"], ["webkit", "Safari (WebKit)"]];
const HOST_KINDS = { test: "Test edilen site", integration: "Entegrasyon sunucusu" };
const PER_PAGE = 10;

// Görünür etiketi olmayan giriş kutusu: adı ekran okuyucuya aria-label ile verilir.
const Field = ({ label, value, onChange, placeholder, type, grow }) => (
  <TextField size="small" type={type || "text"} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder || label}
    autoComplete={type === "password" ? "new-password" : "off"} slotProps={{ htmlInput: { "aria-label": label } }} sx={grow ? { flex: 1, minWidth: 220 } : null} />
);
const Tick = ({ label, checked, onChange }) => <Checkbox size="small" checked={checked} onChange={(e) => onChange(e.target.checked)} slotProps={{ input: { "aria-label": label } }} />;

// Sayfanın tek bildirim alanı: başarı iletisi ya da sunucunun hata metni.
function useNotice() {
  const [notice, setNotice] = useState(null);
  const act = (task, success) => async () => {
    setNotice(null);
    try {
      await task();
      if (success) setNotice(["success", success]);
    } catch (error) {
      setNotice([problemKind(error), error.message]);
    }
  };
  return [notice && <Message kind={notice[0]} text={notice[1]} onClose={() => setNotice(null)} />, act];
}

function Plain({ columns, children }) {
  return (
    <Table size="small">
      <TableHead><TableRow>{columns.map((c, i) => <TableCell key={i}>{c}</TableCell>)}</TableRow></TableHead>
      <TableBody>{children}</TableBody>
    </Table>
  );
}

function Environment({ environment: e, api, act, refresh }) {
  const [url, setUrl] = useState(e.variables.base_url || "");
  const [browser, setBrowser] = useState(e.variables.browser || "");
  const save = act(async () => {
    const variables = { ...e.variables, base_url: url, browser };
    if (!browser) delete variables.browser;
    await api(`/environments/${e.id}`, "PUT", { name: e.name, variables });
  }, "Ortam kaydedildi");
  const remove = act(async () => {
    if (!await window.AinanUI.confirm(`"${e.name}" ortamı silinsin mi? Bu işlem geri alınamaz.`)) return;
    await api(`/environments/${e.id}`, "DELETE");
    refresh();
  });
  return (
    <TableRow>
      <TableCell>{e.name}</TableCell>
      <TableCell sx={{ width: "100%" }}><TextField size="small" fullWidth value={url} onChange={(event) => setUrl(event.target.value)} slotProps={{ htmlInput: { "aria-label": `${e.name} adresi` } }} /></TableCell>
      <TableCell><Choice label={`${e.name} tarayıcısı`} value={browser} onChange={setBrowser} options={BROWSERS} /></TableCell>
      <TableCell><Button size="small" variant="outlined" onClick={save}>Kaydet</Button></TableCell>
      <TableCell><Button size="small" color="error" aria-label={`${e.name} ortamını sil`} onClick={remove}>Sil</Button></TableCell>
    </TableRow>
  );
}

function Environments({ environments, api, act, refresh }) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const add = act(async () => {
    await api("/environments", "POST", { name, variables: { base_url: url } });
    refresh();
  });
  return (
    <Card title="Ortamlar">
      <Muted>Testlerin bu adrese gidebilmesi için sunucusu ayrıca izinli olmalıdır: <Link href="#/settings/allowlist">İzin verilen siteler</Link>.</Muted>
      {environments.length ? (
        <Plain columns={["Ortam", "Başlangıç adresi", "Tarayıcı", "", ""]}>
          {environments.map((e) => <Environment key={e.id} environment={e} api={api} act={act} refresh={refresh} />)}
        </Plain>
      ) : <Muted>Ortam yok.</Muted>}
      <Box sx={bar}>
        <Field label="Ortam adı" placeholder="Ortam adı (ör. test)" value={name} onChange={setName} />
        <Field label="Başlangıç adresi" placeholder="https://uygulama.kurum.local" value={url} onChange={setUrl} grow />
        <Button variant="contained" onClick={add}>Ortam ekle</Button>
      </Box>
    </Card>
  );
}

// Adres sayısı artsa da ekran uzamaz: arama, tür süzgeci ve 10'arlı sayfalar.
function Allowlist({ allowlist, api }) {
  const [data, setData] = useState(allowlist);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("");
  const [page, setPage] = useState(0);
  const [addresses, setAddresses] = useState("");
  const [target, setTarget] = useState("test");
  const [notice, setNotice] = useState("");
  const wanted = search.trim().toLowerCase();
  const found = data.items.filter((i) => (!kind || i.kind === kind) && `${i.host} ${i.note}`.toLowerCase().includes(wanted));
  const pages = Math.max(1, Math.ceil(found.length / PER_PAGE));
  const current = Math.min(page, pages - 1);
  const attempt = (task) => async () => {
    try {
      setNotice(await task());
      setData(await api("/allowlist"));
    } catch (error) { setNotice(error.message); }
  };
  const remove = (item) => async () => {
    if (!await window.AinanUI.confirm(`${item.host} listeden silinsin mi?`)) return;
    attempt(async () => { await api(`/allowlist/${item.id}`, "DELETE"); return `${item.host} silindi`; })();
  };
  const add = attempt(async () => {
    const reply = await api("/allowlist", "POST", { kind: target, text: addresses });
    setAddresses("");
    return `${reply.added} adres eklendi`;
  });
  return (
    <>
      <Card title="İzin verilen siteler">
        <Muted>Testler yalnız bu sitelere gider; Jira, e-posta ve LDAP yalnız izinli sunuculara bağlanır.</Muted>
        <Box sx={bar}>
          <Field label="Adres ara" placeholder="Adres veya açıklama ara" value={search} onChange={(v) => { setSearch(v); setPage(0); }} />
          <Choice label="Tür süzgeci" value={kind} onChange={(v) => { setKind(v); setPage(0); }} empty="Tüm türler" options={Object.entries(HOST_KINDS)} />
        </Box>
        <Plain columns={["Adres", "Tür", "Açıklama", "Ekleyen", ""]}>
          {found.slice(current * PER_PAGE, (current + 1) * PER_PAGE).map((item) => (
            <TableRow key={`${item.kind}-${item.host}`}>
              <TableCell>{item.host}</TableCell>
              <TableCell>{HOST_KINDS[item.kind]}</TableCell>
              <TableCell>{item.note}</TableCell>
              <TableCell sx={{ color: "text.secondary" }}>{item.id ? `${item.added_by} · ${new Date(item.created_at).toLocaleDateString("tr-TR")}` : "kurulum dosyası"}</TableCell>
              <TableCell>{item.id && <Button size="small" color="error" aria-label={`${item.host} sil`} onClick={remove(item)}>Sil</Button>}</TableCell>
            </TableRow>
          ))}
        </Plain>
        <Muted>{`${found.length} adres`}</Muted>
        <Pager count={found.length} page={current} perPage={PER_PAGE} onChange={setPage} />
        {notice && <Message text={notice} onClose={() => setNotice("")} />}
      </Card>
      <Card title="Adres ekle">
        {data.editable ? (
          <>
            <TextField multiline minRows={4} value={addresses} onChange={(e) => setAddresses(e.target.value)}
              placeholder={"Her satıra bir adres, isterseniz açıklama:\ntest.kurum.local Kredi test ortamı\nqa.kurum.local:8443"}
              slotProps={{ htmlInput: { "aria-label": "Eklenecek adresler" } }} />
            <Box sx={bar}>
              <Choice label="Eklenecek tür" value={target} onChange={setTarget} options={Object.entries(HOST_KINDS)} />
              <Button variant="contained" onClick={add}>Ekle</Button>
            </Box>
          </>
        ) : (
          <Muted>Bu kurulumda liste yalnız config/tap.yaml dosyasından değiştirilir. Arayüzden eklemek için dosyada allowlist_editable: true yapıp uygulamayı yeniden başlatın.</Muted>
        )}
      </Card>
    </>
  );
}

function Teams({ teams, api, act, onTeamAdded }) {
  const [name, setName] = useState("");
  const [editing, setEditing] = useState(null); // adı değiştirilen ekip
  const pick = (team) => { setEditing(team); setName(team?.name || ""); };
  return (
    <Card title="Ekipler">
      <Muted>Her ekip yalnız kendi senaryo, set, plan ve sonuçlarını görür. Yönetici hepsini görür.</Muted>
      <Muted>Adını değiştirmek için ekibe tıklayın.</Muted>
      <Box sx={bar}>{teams.map((t) => <Chip key={t.id} label={t.name} onClick={() => pick(t)} color={editing?.id === t.id ? "primary" : "default"} />)}</Box>
      <Box sx={bar}>
        <Field label="Ekip adı" placeholder="Ekip adı (ör. Kredi)" value={name} onChange={setName} />
        <Button variant="contained" onClick={act(async () => {
          await api(editing ? `/teams/${editing.id}` : "/teams", editing ? "PUT" : "POST", { name });
          onTeamAdded();
        })}>{editing ? "Adı değiştir" : "Ekip ekle"}</Button>
        {editing && <Button onClick={() => pick(null)}>Vazgeç</Button>}
      </Box>
    </Card>
  );
}

function User({ user: u, teams, api, act }) {
  const [role, setRole] = useState(u.role);
  const [active, setActive] = useState(u.active);
  const [members, setMembers] = useState(u.team_ids);
  const [password, setPassword] = useState("");
  const ldap = u.source === "ldap";
  const save = act(async () => {
    await api(`/users/${u.id}`, "PUT", { role, active, password, team_ids: members });
    setPassword("");
  }, "Kullanıcı güncellendi");
  return (
    <TableRow>
      <TableCell>{ldap ? `${u.username} (LDAP)` : u.username}</TableCell>
      <TableCell><Choice label={`${u.username} rolü`} value={role} onChange={setRole} options={ROLES} /></TableCell>
      <TableCell><Checklist items={teams.map((t) => [t.id, t.name])} chosen={members} onChange={setMembers} /></TableCell>
      <TableCell><Tick label={`${u.username} etkin`} checked={active} onChange={setActive} /></TableCell>
      <TableCell>{ldap ? "LDAP'ta" : <Field label={`${u.username} için yeni parola`} type="password" value={password} onChange={setPassword} />}</TableCell>
      <TableCell><Button size="small" variant="outlined" onClick={save}>Güncelle</Button></TableCell>
    </TableRow>
  );
}

function Users({ users, teams, api, act, refresh }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("designer");
  const [members, setMembers] = useState(teams.length === 1 ? [teams[0].id] : []);
  const add = act(async () => {
    await api("/users", "POST", { username: name, password, role, team_ids: members });
    refresh();
  });
  return (
    <Card title="Kullanıcılar">
      <Plain columns={["Kullanıcı", "Rol", "Ekipler", "Etkin", "Parola sıfırla", ""]}>
        {users.map((u) => <User key={u.id} user={u} teams={teams} api={api} act={act} />)}
      </Plain>
      <Box sx={{ ...bar, alignItems: "flex-start" }}>
        <Field label="Yeni kullanıcı adı" placeholder="Kullanıcı adı" value={name} onChange={setName} />
        <Field label="İlk parola" type="password" value={password} onChange={setPassword} />
        <Choice label="Yeni kullanıcı rolü" value={role} onChange={setRole} options={ROLES} />
        <Checklist items={teams.map((t) => [t.id, t.name])} chosen={members} onChange={setMembers} />
        <Button variant="contained" onClick={add}>Kullanıcı ekle</Button>
      </Box>
    </Card>
  );
}

// Ajan boştayken birkaç saniyede bir iş ister; koşum sırasında da kalp atışı yollar.
const online = (m) => m.active && m.last_seen && Date.now() - new Date(m.last_seen) < 60000;

function Machine({ machine: m, api, act }) {
  const [group, setGroup] = useState(m.group || "");
  const [active, setActive] = useState(m.active);
  const skills = (m.platforms || "").split(",").map((p) => CAPABILITIES[p]).filter(Boolean).join(", ");
  return (
    <TableRow>
      <TableCell>{m.name}</TableCell>
      <TableCell>{KINDS[m.kind]}</TableCell>
      <TableCell>{m.kind === "pipeline" ? "—" : <Chip size="small" variant="outlined" color={online(m) ? "success" : "error"} label={online(m) ? "Açık" : "Kapalı"} />}</TableCell>
      <TableCell>{skills || "—"}</TableCell>
      <TableCell>{m.kind !== "pipeline" && <Field label={`${m.name} grubu`} placeholder=" " value={group} onChange={setGroup} />}</TableCell>
      <TableCell>{m.seen}</TableCell>
      <TableCell><Tick label={`${m.name} etkin`} checked={active} onChange={setActive} /></TableCell>
      <TableCell><Button size="small" variant="outlined" onClick={act(() => api(`/agents/${m.id}`, "PUT", { group, active }), "Makine güncellendi")}>Kaydet</Button></TableCell>
    </TableRow>
  );
}

// Anahtar yalnız oluşturulduğu anda gösterilir.
function Machines({ machines, teams, api, act }) {
  const [kind, setKind] = useState("agent");
  const [name, setName] = useState("");
  const [group, setGroup] = useState("");
  const [team, setTeam] = useState(String(teams[0]?.id ?? ""));
  const [created, setCreated] = useState(null);
  const agent = kind === "agent";
  const add = act(async () => {
    const reply = await api("/agents", "POST", { name, kind, group: agent ? group : "", team_id: agent ? null : Number(team) });
    const command = agent ? `tap agent --server ${location.origin}` : `tap plan "<plan adı>" --server ${location.origin} --junit sonuc.xml`;
    setCreated(`${agent ? "TAP_AGENT_TOKEN" : "TAP_PIPELINE_TOKEN"}=${reply.token}\n${command}`);
  });
  return (
    <Card title="Koşum makineleri ve pipeline anahtarları">
      {machines.length ? (
        <Plain columns={["Ad", "Tür", "Durum", "Yapabildikleri", "Grup", "Son görülme", "Etkin", ""]}>
          {machines.map((m) => <Machine key={m.id} machine={m} api={api} act={act} />)}
        </Plain>
      ) : <Muted>Henüz uzak makine yok; testler sunucuda koşar.</Muted>}
      <Box sx={bar}>
        <Choice label="Tür" value={kind} onChange={setKind} options={Object.entries(KINDS)} />
        <Field label="Makine adı" placeholder="Ad (ör. vm01)" value={name} onChange={setName} />
        {agent ? <Field label="Grup" placeholder="Grup (isteğe bağlı)" value={group} onChange={setGroup} />
          : <Choice label="Anahtar ekibi" value={team} onChange={setTeam} options={teams.map((t) => [String(t.id), t.name])} />}
        <Button variant="contained" onClick={add}>Anahtar oluştur</Button>
      </Box>
      {created && (
        <div role="status">
          <Typography>Anahtar yalnız şimdi gösteriliyor. Kopyalayın; sayfadan ayrılınca bir daha görülemez.</Typography>
          <pre>{created}</pre>
        </div>
      )}
    </Card>
  );
}

const Appearance = ({ theme, onTheme }) => (
  <Card title="Görünüm">
    <Muted>Seçim bu tarayıcıda saklanır. Giriş sayfası her zaman koyudur.</Muted>
    <RadioGroup row name="theme" value={theme} onChange={(e) => onTheme(e.target.value)}>
      <FormControlLabel value="dark" control={<Radio />} label="Karanlık tema" />
      <FormControlLabel value="light" control={<Radio />} label="Aydınlık tema" />
    </RadioGroup>
  </Card>
);

function Password({ api, act }) {
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const change = act(async () => {
    await api("/password", "POST", { old, new: next });
    setOld("");
    setNext("");
  }, "Parola değiştirildi");
  return (
    <Card title="Parolamı değiştir">
      <Box sx={bar}>
        <Field label="Mevcut parola" type="password" value={old} onChange={setOld} />
        <Field label="Yeni parola (en az 12 karakter)" type="password" value={next} onChange={setNext} grow />
        <Button variant="contained" onClick={change}>Parolayı değiştir</Button>
      </Box>
    </Card>
  );
}

const CONTENT = { environments: Environments, allowlist: Allowlist, teams: Teams, users: Users, machines: Machines, appearance: Appearance, password: Password };

export default function SettingsPage({ sections, current, ...props }) {
  const [notice, act] = useNotice();
  const Content = CONTENT[current];
  return (
    <Sections page="settings" title="Ayarlar" sections={sections} current={current}>
      {notice}
      <Content {...props} act={act} />
    </Sections>
  );
}
