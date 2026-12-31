import Typography from "@mui/material/Typography";
import Autocomplete from "@mui/material/Autocomplete";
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
import { bar, capabilities, Choice, DataTable, FormPanel, Pager } from "../components/ui.jsx";
import { Message, problemKind } from "../components/messages.jsx";

const ROLES = [["viewer", "İzleyici"], ["runner", "Koşucu"], ["designer", "Tasarımcı"], ["admin", "Yönetici"]];
const ROLE_HELP = {
  viewer: "Yalnız görür.",
  runner: "Görür ve test, set, plan çalıştırır.",
  designer: "Test, proje, set ve plan hazırlar, onaylar, çalıştırır.",
  admin: "Her şeyi yapar: kullanıcı, ekip, ayar ve entegrasyon yönetimi dahil.",
};
const KINDS = { agent: "Koşum makinesi", pipeline: "Pipeline anahtarı" };
const BROWSERS = [["", "Varsayılan"], ["chrome", "Chrome"], ["msedge", "Edge"], ["chromium", "Chromium (makine ayarı)"], ["firefox", "Firefox"], ["webkit", "Safari (WebKit)"]];
const HOST_KINDS = { test: "Test edilen site", integration: "Entegrasyon sunucusu" };
const PER_PAGE = 10;

// Görünür etiketi olmayan giriş kutusu: adı ekran okuyucuya aria-label ile verilir.
const Field = ({ label, value, onChange, placeholder, type, grow }) => (
  <TextField size="small" type={type || "text"} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder || label}
    autoComplete={type === "password" ? "new-password" : "off"} slotProps={{ htmlInput: { "aria-label": label } }} sx={grow ? { flex: 1, minWidth: 220 } : null} />
);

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

// Her bölüm aynı kalıptadır: üstte açılır form, altta tablo; satırdaki "Düzenle" kaydı forma getirir.
const Input = ({ label, value, onChange, ...rest }) => (
  <TextField size="small" label={label} value={value} onChange={(e) => onChange(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} sx={{ flex: "1 1 220px" }} {...rest} />
);
const fields = { display: "flex", flexWrap: "wrap", gap: 2, alignItems: "flex-start" };
const rowActions = { display: "flex", gap: 1, justifyContent: "flex-end" };

function useList(initial, path, api) {
  const [items, setItems] = useState(initial);
  return [items, async () => setItems(await api(path))];
}

function Editor({ title, editing, onCancel, label, ready, onSave, children }) {
  return (
    <FormPanel title={title} collapsed={!editing} submit={
      <Box sx={bar}>
        <Button variant="contained" disabled={!ready} onClick={onSave}>{label}</Button>
        {editing && <Button onClick={onCancel}>Vazgeç</Button>}
      </Box>}>
      <Box sx={fields}>{children}</Box>
    </FormPanel>
  );
}

const Edit = ({ label, onClick }) => <Button size="small" variant="outlined" aria-label={`${label} düzenle`} onClick={onClick}>Düzenle</Button>;
const Remove = ({ label, onClick }) => <Button size="small" color="error" aria-label={label} onClick={onClick}>Sil</Button>;

const Listing = ({ title, hint, ...table }) => (
  <Card title={title}>
    {hint}
    <DataTable actions {...table} />
  </Card>
);

function Environments({ environments, api, act, refresh, sorting, compare }) {
  const [editing, setEditing] = useState(null);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [browser, setBrowser] = useState("");
  const pick = (e) => { setEditing(e); setName(e?.name || ""); setUrl(e?.variables.base_url || ""); setBrowser(e?.variables.browser || ""); };
  const save = act(async () => {
    const variables = { ...editing?.variables, base_url: url, browser };
    if (!browser) delete variables.browser;
    await api(editing ? `/environments/${editing.id}` : "/environments", editing ? "PUT" : "POST", { name, variables });
    refresh();
  });
  const remove = (e) => act(async () => {
    if (!await window.AinanUI.confirm(`"${e.name}" ortamı silinsin mi? Bu işlem geri alınamaz.`)) return;
    await api(`/environments/${e.id}`, "DELETE");
    refresh();
  });
  const rows = environments.map((e) => ({
    key: e.id,
    cells: [{ text: e.name }, { text: e.variables.base_url || "" }, { text: BROWSERS.find(([v]) => v === (e.variables.browser || ""))?.[1] || e.variables.browser }],
    actions: <Box sx={rowActions}><Edit label={e.name} onClick={() => pick(e)} /><Remove label={`${e.name} ortamını sil`} onClick={remove(e)} /></Box>,
  }));
  return (
    <>
      <Editor title={editing ? `Ortamı düzenle: ${editing.name}` : "Yeni ortam"} editing={editing} onCancel={() => pick(null)}
        label={editing ? "Kaydet" : "Ortam ekle"} ready={name.trim() && url.trim()} onSave={save}>
        <Input label="Ortam adı" placeholder="ör. Krediler Test" value={name} onChange={setName} disabled={Boolean(editing)} />
        <Input label="Başlangıç adresi" placeholder="https://uygulama.kurum.local" value={url} onChange={setUrl} />
        <Choice visible label="Tarayıcı" value={browser} onChange={setBrowser} options={BROWSERS} />
      </Editor>
      <Listing title="Ortamlar" id="environments" columns={["Ortam", "Başlangıç adresi", "Tarayıcı"]} rows={rows} sorting={sorting} compare={compare} empty="Ortam yok."
        hint={<Muted>Testlerin bu adrese gidebilmesi için sunucusu ayrıca izinli olmalıdır: <Link href="#/settings/allowlist">İzin verilen siteler</Link>.</Muted>} />
    </>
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
      {data.editable && (
        <FormPanel title="Adres ekle" collapsed submit={<Button variant="contained" disabled={!addresses.trim()} onClick={add}>Ekle</Button>}>
          <Box sx={fields}>
            <TextField multiline minRows={3} value={addresses} onChange={(e) => setAddresses(e.target.value)} sx={{ flex: "1 1 320px" }}
              placeholder={"Her satıra bir adres, isterseniz açıklama:\ntest.kurum.local Kredi test ortamı\nqa.kurum.local:8443"}
              slotProps={{ htmlInput: { "aria-label": "Eklenecek adresler" } }} />
            <Choice label="Eklenecek tür" value={target} onChange={setTarget} options={Object.entries(HOST_KINDS)} />
          </Box>
        </FormPanel>
      )}
      <Card title="İzin verilen siteler">
        {!data.editable && <Muted>Bu kurulumda liste yalnız config/tap.yaml dosyasından değiştirilir. Arayüzden eklemek için dosyada allowlist_editable: true yapıp uygulamayı yeniden başlatın.</Muted>}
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
    </>
  );
}

function Teams({ teams, api, act, onTeamAdded, sorting, compare }) {
  const [editing, setEditing] = useState(null);
  const [name, setName] = useState("");
  const pick = (team) => { setEditing(team); setName(team?.name || ""); };
  const save = act(async () => {
    await api(editing ? `/teams/${editing.id}` : "/teams", editing ? "PUT" : "POST", { name });
    onTeamAdded();
  });
  const rows = teams.map((t) => ({ key: t.id, cells: [{ text: t.name }], actions: <Edit label={t.name} onClick={() => pick(t)} /> }));
  return (
    <>
      <Editor title={editing ? `Ekibi düzenle: ${editing.name}` : "Yeni ekip"} editing={editing} onCancel={() => pick(null)}
        label={editing ? "Adı değiştir" : "Ekip ekle"} ready={name.trim().length > 1 && name !== editing?.name} onSave={save}>
        <Input label="Ekip adı" placeholder="ör. Krediler" value={name} onChange={setName} />
      </Editor>
      <Listing title="Ekipler" id="teams" columns={["Ekip"]} rows={rows} sorting={sorting} compare={compare} empty="Ekip yok."
        hint={<Muted>Her ekip yalnız kendi senaryo, set, plan ve sonuçlarını görür. Yönetici hepsini görür.</Muted>} />
    </>
  );
}

function Users({ users, teams, api, act, sorting, compare }) {
  const [list, reload] = useList(users, "/users", api);
  const [editing, setEditing] = useState(null);
  const blank = { username: "", password: "", role: "designer", active: true, members: teams.length === 1 ? [teams[0].id] : [] };
  const [form, setForm] = useState(blank);
  const set = (key) => (value) => setForm((old) => ({ ...old, [key]: value }));
  const pick = (u) => { setEditing(u); setForm(u ? { username: u.username, password: "", role: u.role, active: u.active, members: u.team_ids } : blank); };
  const ldap = editing?.source === "ldap";
  const changed = editing && (form.password || form.role !== editing.role || form.active !== editing.active
    || [...form.members].sort().join() !== [...editing.team_ids].sort().join());
  const save = act(async () => {
    const { username, password, role, active, members } = form;
    if (editing) await api(`/users/${editing.id}`, "PUT", { role, active, password, team_ids: members });
    else await api("/users", "POST", { username, password, role, team_ids: members });
    pick(null);
    await reload();
  }, editing ? "Kullanıcı güncellendi" : "Kullanıcı eklendi");
  const rows = list.map((u) => {
    const names = teams.filter((t) => u.team_ids.includes(t.id)).map((t) => t.name);
    return {
      key: u.id,
      cells: [
        { text: ldap_label(u) },
        { text: ROLES.find(([v]) => v === u.role)?.[1] || u.role },
        { text: names.join(", "), node: <span title={names.join(", ")}>{names.length > 2 ? `${names.slice(0, 2).join(", ")} +${names.length - 2}` : names.join(", ")}</span> },
        { text: u.active ? "Etkin" : "Devre dışı" },
      ],
      actions: <Edit label={u.username} onClick={() => pick(u)} />,
    };
  });
  return (
    <>
      <Editor title={editing ? `Kullanıcıyı düzenle: ${editing.username}` : "Yeni kullanıcı"} editing={editing} onCancel={() => pick(null)}
        label={editing ? "Kaydet" : "Kullanıcı ekle"} ready={editing ? changed : form.username.trim() && form.password} onSave={save}>
        {!editing && <Input label="Yeni kullanıcı adı" value={form.username} onChange={set("username")} autoComplete="off" />}
        {!ldap && <Input label={editing ? "Yeni parola (boş: değişmez)" : "İlk parola"} type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />}
        <Choice visible label="Rol" value={form.role} onChange={set("role")} options={ROLES} disabled={ldap} />
        <Autocomplete multiple disableCloseOnSelect size="small" limitTags={4} options={teams} noOptionsText="Ekip yok" disabled={ldap}
          value={teams.filter((t) => form.members.includes(t.id))} getOptionLabel={(t) => t.name} isOptionEqualToValue={(a, b) => a.id === b.id}
          onChange={(_, picked) => set("members")(picked.map((t) => t.id))} sx={{ flex: "2 1 320px" }}
          renderInput={(params) => <TextField {...params} label="Ekipler" />} />
        {editing && <FormControlLabel label="Etkin" control={<Checkbox size="small" checked={form.active} onChange={(e) => set("active")(e.target.checked)} />} />}
        <Box sx={{ flexBasis: "100%" }}>
          <Muted>{ldap ? "Rol ve ekipler LDAP grubundan gelir." : ROLE_HELP[form.role]}</Muted>
        </Box>
      </Editor>
      <Listing title="Kullanıcılar" id="users" columns={["Kullanıcı", "Rol", "Ekipler", "Durum"]} rows={rows} sorting={sorting} compare={compare} empty="Kullanıcı yok." />
    </>
  );
}
const ldap_label = (u) => (u.source === "ldap" ? `${u.username} (LDAP)` : u.username);

// Ajan boştayken birkaç saniyede bir iş ister; koşum sırasında da kalp atışı yollar.
const online = (m) => m.active && m.last_seen && Date.now() - new Date(m.last_seen) < 60000;

// Anahtar yalnız oluşturulduğu anda gösterilir.
function Machines({ agents, teams, api, act, sorting, compare }) {
  const [list, reload] = useList(agents, "/agents", api);
  const [editing, setEditing] = useState(null);
  const [kind, setKind] = useState("agent");
  const [name, setName] = useState("");
  const [group, setGroup] = useState("");
  const [team, setTeam] = useState(String(teams[0]?.id ?? ""));
  const [active, setActive] = useState(true);
  const [created, setCreated] = useState(null);
  const agent = (editing?.kind || kind) === "agent";
  const pick = (m) => { setEditing(m); setName(""); setGroup(m?.group || ""); setActive(m ? m.active : true); };
  const save = act(async () => {
    if (editing) {
      await api(`/agents/${editing.id}`, "PUT", { group, active });
    } else {
      const reply = await api("/agents", "POST", { name, kind, group: agent ? group : "", team_id: agent ? null : Number(team) });
      const command = agent ? `tap agent --server ${location.origin}` : `tap plan "<plan adı>" --server ${location.origin} --junit sonuc.xml`;
      setCreated(`${agent ? "TAP_AGENT_TOKEN" : "TAP_PIPELINE_TOKEN"}=${reply.token}\n${command}`);
    }
    pick(null);
    await reload();
  }, editing ? "Makine güncellendi" : null);
  const rows = list.map((m) => {
    const state = m.kind === "pipeline" ? "—" : online(m) ? "Açık" : "Kapalı";
    return {
      key: m.id,
      cells: [
        { text: m.name },
        { text: KINDS[m.kind] },
        { text: state, node: state === "—" ? state : <Chip size="small" variant="outlined" color={online(m) ? "success" : "error"} label={state} /> },
        { text: capabilities(m.platforms) },
        { text: m.group || "" },
        { text: m.last_seen ? new Date(m.last_seen).toLocaleString("tr-TR") : "hiç" },
        { text: m.active ? "Evet" : "Hayır" },
      ],
      actions: <Edit label={m.name} onClick={() => pick(m)} />,
    };
  });
  return (
    <>
      <Editor title={editing ? `Makineyi düzenle: ${editing.name}` : "Yeni makine veya pipeline anahtarı"} editing={editing} onCancel={() => pick(null)}
        label={editing ? "Kaydet" : "Anahtar oluştur"} ready={editing || name.trim()} onSave={save}>
        {!editing && <Choice visible label="Tür" value={kind} onChange={setKind} options={Object.entries(KINDS)} />}
        {!editing && <Input label="Makine adı" placeholder="ör. vm01" value={name} onChange={setName} />}
        {agent ? <Input label="Grup (isteğe bağlı)" value={group} onChange={setGroup} />
          : !editing && <Choice visible label="Anahtar ekibi" value={team} onChange={setTeam} options={teams.map((t) => [String(t.id), t.name])} />}
        {editing && <FormControlLabel label="Etkin" control={<Checkbox size="small" checked={active} onChange={(e) => setActive(e.target.checked)} />} />}
      </Editor>
      {created && (
        <Card title="Yeni anahtar">
          <div role="status">
            <Typography>Anahtar yalnız şimdi gösteriliyor. Kopyalayın; sayfadan ayrılınca bir daha görülemez.</Typography>
            <pre>{created}</pre>
          </div>
        </Card>
      )}
      <Listing title="Koşum makineleri ve pipeline anahtarları" id="machines" columns={["Ad", "Tür", "Durum", "Yapabildikleri", "Grup", "Son görülme", "Etkin"]}
        rows={rows} sorting={sorting} compare={compare} empty="Henüz uzak makine yok; testler sunucuda koşar." />
    </>
  );
}

// 10'larca bağlantı, birkaç kullanıcı: parola bir kez kullanıcıya girilir, bağlantılar onu seçer.
const DB_KINDS = { mssql: "SQL Server", postgresql: "PostgreSQL" };
const NO_CONNECTION = { name: "", kind: "mssql", host: "", port: "", database: "", account_id: "", verify: true, all: true, teams: [] };

function Databases({ "data-sources": initial, teams, api, act, sorting, compare }) {
  const [data, reload] = useList(initial, "/data-sources", api);
  const [account, setAccount] = useState(null); // düzenlenen kullanıcı
  const blank = { name: "", username: "", password: "" };
  const [user, setUser] = useState(blank);
  const [editing, setEditing] = useState(null); // düzenlenen bağlantı
  const [form, setForm] = useState(NO_CONNECTION);
  const set = (key) => (value) => setForm((old) => ({ ...old, [key]: value }));
  const setField = (key) => (value) => setUser((old) => ({ ...old, [key]: value }));

  const pickUser = (a) => { setAccount(a); setUser(a ? { name: a.name, username: a.username, password: "" } : blank); };
  const saveUser = act(async () => {
    await api(account ? `/data-sources/accounts/${account.id}` : "/data-sources/accounts", account ? "PUT" : "POST", user);
    pickUser(null);
    await reload();
  }, "Veritabanı kullanıcısı kaydedildi");
  const pick = (c) => {
    setEditing(c);
    setForm(c ? { ...c, port: c.port ?? "", account_id: c.account_id ?? "", all: c.teams === null, teams: c.teams || [] } : NO_CONNECTION);
  };
  const save = act(async () => {
    const { name, kind, host, port, database, account_id, verify, all } = form;
    await api(editing ? `/data-sources/connections/${editing.id}` : "/data-sources/connections", editing ? "PUT" : "POST", {
      name, kind, host, database, verify, port: port ? Number(port) : null,
      account_id: account_id ? Number(account_id) : null, teams: all ? null : form.teams });
    pick(null);
    await reload();
  }, "Bağlantı kaydedildi");
  const remove = (path, question) => act(async () => {
    if (!await window.AinanUI.confirm(question)) return;
    await api(path, "DELETE");
    await reload();
  });
  const test = (c) => act(async () => { await api(`/data-sources/connections/${c.id}/test`, "POST"); }, `${c.name}: bağlantı başarılı`);

  const userName = (id) => data.accounts.find((a) => a.id === id)?.name || "Windows kimliği";
  const teamNames = (ids) => (ids === null ? "Tüm ekipler" : teams.filter((t) => ids.includes(t.id)).map((t) => t.name).join(", "));
  const connections = data.connections.map((c) => ({
    key: c.id,
    cells: [{ text: c.name }, { text: DB_KINDS[c.kind] }, { text: `${c.host} / ${c.database}` }, { text: userName(c.account_id) }, { text: teamNames(c.teams) }],
    actions: <Box sx={rowActions}>
      <Button size="small" onClick={test(c)} aria-label={`${c.name} bağlantısını dene`}>Dene</Button>
      <Edit label={c.name} onClick={() => pick(c)} />
      <Remove label={`${c.name} bağlantısını sil`} onClick={remove(`/data-sources/connections/${c.id}`, `"${c.name}" bağlantısı silinsin mi? Bunu kullanan testler çalışmaz.`)} />
    </Box>,
  }));
  const users = data.accounts.map((a) => ({
    key: a.id,
    cells: [{ text: a.name }, { text: a.username }],
    actions: <Box sx={rowActions}>
      <Edit label={a.name} onClick={() => pickUser(a)} />
      <Remove label={`${a.name} kullanıcısını sil`} onClick={remove(`/data-sources/accounts/${a.id}`, `"${a.name}" silinsin mi?`)} />
    </Box>,
  }));

  return (
    <>
      <Editor title={account ? `Veritabanı kullanıcısını düzenle: ${account.name}` : "1. Veritabanı kullanıcısı ekle"} editing={account} onCancel={() => pickUser(null)}
        label={account ? "Kullanıcıyı kaydet" : "Veritabanı kullanıcısı ekle"} ready={user.name.trim() && user.username.trim() && (account || user.password)} onSave={saveUser}>
        <Input label="Kullanıcı tanım adı" placeholder="ör. Test okuyucu" value={user.name} onChange={setField("name")} autoComplete="off" />
        <Input label="Veritabanı kullanıcı adı" value={user.username} onChange={setField("username")} autoComplete="off" />
        <Input label={account ? "Veritabanı parolası (boş: değişmez)" : "Veritabanı parolası"} type="password" autoComplete="new-password" value={user.password} onChange={setField("password")} />
        <Box sx={{ flexBasis: "100%" }}><Muted>Yalnız okuma yetkisi olan bir kullanıcı verin. Parola şifreli saklanır ve bir daha gösterilmez.</Muted></Box>
      </Editor>
      <Editor title={editing ? `Bağlantıyı düzenle: ${editing.name}` : "2. Bağlantı ekle"} editing={editing} onCancel={() => pick(null)}
        label={editing ? "Bağlantıyı kaydet" : "Bağlantı ekle"} ready={form.name.trim() && form.host.trim() && form.database.trim() && (form.all || form.teams.length)} onSave={save}>
        <Input label="Bağlantı adı" placeholder="ör. Kredi Test" value={form.name} onChange={set("name")} />
        <Choice visible label="Tür" value={form.kind} onChange={set("kind")} options={Object.entries(DB_KINDS)} />
        <Input label="Sunucu" placeholder="ör. dbtest.kurum.local" value={form.host} onChange={set("host")} />
        <Input label="Port (isteğe bağlı)" value={form.port} onChange={set("port")} />
        <Input label="Veritabanı" value={form.database} onChange={set("database")} />
        <Choice visible label="Veritabanı kullanıcısı" value={String(form.account_id)} onChange={set("account_id")}
          options={data.accounts.map((a) => [String(a.id), a.name])} empty={form.kind === "mssql" ? "Windows kimliği" : "Seçin"} />
        <FormControlLabel label="Sunucu sertifikasını doğrula" control={<Checkbox size="small" checked={form.verify} onChange={(e) => set("verify")(e.target.checked)} />} />
        <FormControlLabel label="Tüm ekipler" control={<Checkbox size="small" checked={form.all} onChange={(e) => set("all")(e.target.checked)} />} />
        {!form.all && (
          <Autocomplete multiple disableCloseOnSelect size="small" limitTags={4} options={teams} noOptionsText="Ekip yok"
            value={teams.filter((t) => form.teams.includes(t.id))} getOptionLabel={(t) => t.name} isOptionEqualToValue={(a, b) => a.id === b.id}
            onChange={(_, picked) => set("teams")(picked.map((t) => t.id))} sx={{ flex: "2 1 320px" }}
            renderInput={(params) => <TextField {...params} label="Bu bağlantıyı kullanabilecek ekipler" />} />
        )}
      </Editor>
      <Listing title="Bağlantılar" id="connections" columns={["Bağlantı", "Tür", "Sunucu / veritabanı", "Kullanıcı", "Ekipler"]} rows={connections} sorting={sorting} compare={compare} empty="Bağlantı yok." />
      <Listing title="Veritabanı kullanıcıları" id="db-accounts" columns={["Tanım adı", "Kullanıcı adı"]} rows={users} sorting={sorting} compare={compare} empty="Veritabanı kullanıcısı yok." />
    </>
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

const CONTENT = { environments: Environments, allowlist: Allowlist, teams: Teams, users: Users, databases: Databases, machines: Machines, appearance: Appearance, password: Password };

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
