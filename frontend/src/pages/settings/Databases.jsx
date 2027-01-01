import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { Muted } from "../../components/sections.jsx";
import { Choice } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";
import { Input, rowActions, useList, SectionHead, Editor, Edit, Remove, Listing } from "./common.jsx";

// 10'larca bağlantı, birkaç kullanıcı: parola bir kez kullanıcıya girilir, bağlantılar onu seçer.
const DB_KINDS = { mssql: "SQL Server", postgresql: "PostgreSQL" };
const NO_CONNECTION = { name: "", kind: "mssql", host: "", port: "", database: "", account_id: "", verify: true, all: true, teams: [] };

export default function Databases({ "data-sources": initial, teams, api, act, sorting, compare }) {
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
    if (!await confirm(question)) return;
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
      <SectionHead title="Veritabanları" description="Önce veritabanı kullanıcısını, sonra bağlantıyı ekleyin.">
      <Editor add="1. Veritabanı kullanıcısı ekle" title={`Veritabanı kullanıcısını düzenle: ${account?.name}`} editing={account} onClose={() => pickUser(null)}
        label={account ? "Kullanıcıyı kaydet" : "Veritabanı kullanıcısı ekle"} onSave={saveUser}>
        <Input required label="Kullanıcı tanım adı" placeholder="ör. Test okuyucu" value={user.name} onChange={setField("name")} autoComplete="off" />
        <Input required label="Veritabanı kullanıcı adı" value={user.username} onChange={setField("username")} autoComplete="off" />
        <Input required={!account} label={account ? "Veritabanı parolası (boş: değişmez)" : "Veritabanı parolası"} type="password" autoComplete="new-password" value={user.password} onChange={setField("password")} />
        <Box sx={{ flexBasis: "100%" }}><Muted>Yalnız okuma yetkisi olan bir kullanıcı verin. Parola şifreli saklanır ve bir daha gösterilmez.</Muted></Box>
      </Editor>
      <Editor add="2. Bağlantı ekle" title={`Bağlantıyı düzenle: ${editing?.name}`} editing={editing} onClose={() => pick(null)}
        label={editing ? "Bağlantıyı kaydet" : "Bağlantı ekle"} invalid={!form.all && !form.teams.length ? "En az bir ekip seçin." : null} onSave={save}>
        <Input required label="Bağlantı adı" placeholder="ör. Kredi Test" value={form.name} onChange={set("name")} />
        <Choice visible label="Tür" value={form.kind} onChange={set("kind")} options={Object.entries(DB_KINDS)} />
        <Input required label="Sunucu" placeholder="ör. dbtest.kurum.local" value={form.host} onChange={set("host")} />
        <Input label="Port (isteğe bağlı)" value={form.port} onChange={set("port")} />
        <Input required label="Veritabanı" value={form.database} onChange={set("database")} />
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
      </SectionHead>
      <Listing title="Bağlantılar" id="connections" columns={["Bağlantı", "Tür", "Sunucu / veritabanı", "Kullanıcı", "Ekipler"]} rows={connections} sorting={sorting} compare={compare} empty="Bağlantı yok." />
      <Listing title="Veritabanı kullanıcıları" id="db-accounts" columns={["Tanım adı", "Kullanıcı adı"]} rows={users} sorting={sorting} compare={compare} empty="Veritabanı kullanıcısı yok." />
    </>
  );
}
