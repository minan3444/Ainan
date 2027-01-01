import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { Muted } from "../../components/sections.jsx";
import { Choice } from "../../components/ui.jsx";
import { Input, useList, SectionHead, Editor, Edit, Listing } from "./common.jsx";

const ROLES = [["viewer", "İzleyici"], ["runner", "Koşucu"], ["designer", "Tasarımcı"], ["admin", "Yönetici"]];
const ROLE_HELP = {
  viewer: "Yalnız görür.",
  runner: "Görür ve test, set, plan çalıştırır.",
  designer: "Test, proje, set ve plan hazırlar, onaylar, çalıştırır.",
  admin: "Her şeyi yapar: kullanıcı, ekip, ayar ve entegrasyon yönetimi dahil.",
};

export default function Users({ users, teams, api, act, sorting, compare }) {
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
        { text: names.join(", "), node: <Box component="span" title={names.join(", ")}>{names.length > 2 ? `${names.slice(0, 2).join(", ")} +${names.length - 2}` : names.join(", ")}</Box> },
        { text: u.active ? "Etkin" : "Devre dışı" },
      ],
      actions: <Edit label={u.username} onClick={() => pick(u)} />,
    };
  });
  return (
    <>
      <SectionHead title="Kullanıcılar" description="Kimlerin girebileceğini, rolünü ve ekibini yönetin.">
      <Editor add="Yeni kullanıcı" title={`Kullanıcıyı düzenle: ${editing?.username}`} editing={editing} onClose={() => pick(null)}
        label={editing ? "Kaydet" : "Kullanıcı ekle"} changed={Boolean(changed)} onSave={save}>
        {!editing && <Input required label="Yeni kullanıcı adı" value={form.username} onChange={set("username")} autoComplete="off" />}
        {!ldap && <Input required={!editing} label={editing ? "Yeni parola (boş: değişmez)" : "İlk parola"} type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />}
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
      </SectionHead>
      <Listing id="users" columns={["Kullanıcı", "Rol", "Ekipler", "Durum"]} rows={rows} sorting={sorting} compare={compare} empty="Kullanıcı yok." />
    </>
  );
}
const ldap_label = (u) => (u.source === "ldap" ? `${u.username} (LDAP)` : u.username);
