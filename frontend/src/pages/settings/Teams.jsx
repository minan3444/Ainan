import { useState } from "react";
import { Muted } from "../../components/sections.jsx";
import { Input, Editor, Edit, Listing } from "./common.jsx";

export default function Teams({ teams, api, act, onTeamAdded, sorting, compare }) {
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
