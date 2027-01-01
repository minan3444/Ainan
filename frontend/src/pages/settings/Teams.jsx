import { useState } from "react";
import { Input, SectionHead, Editor, Edit, Listing } from "./common.jsx";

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
      <SectionHead title="Ekipler" description="Her ekip yalnız kendi senaryo, set, plan ve sonuçlarını görür. Yönetici hepsini görür.">
      <Editor add="Yeni ekip" title={`Ekibi düzenle: ${editing?.name}`} editing={editing} onClose={() => pick(null)}
        label={editing ? "Adı değiştir" : "Ekip ekle"} changed={name !== editing?.name} onSave={save}>
        <Input required label="Ekip adı" placeholder="ör. Krediler" value={name} onChange={setName} />
      </Editor>
      </SectionHead>
      <Listing id="teams" columns={["Ekip"]} rows={rows} sorting={sorting} compare={compare} empty="Ekip yok." />
    </>
  );
}
