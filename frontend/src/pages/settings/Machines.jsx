import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import { useState } from "react";
import { Card } from "../../components/sections.jsx";
import { capabilities, Choice } from "../../components/ui.jsx";
import { Input, useList, SectionHead, Editor, Edit, Listing } from "./common.jsx";

const KINDS = { agent: "Koşum makinesi", pipeline: "Pipeline anahtarı" };

// Ajan boştayken birkaç saniyede bir iş ister; koşum sırasında da kalp atışı yollar.
const online = (m) => m.active && m.last_seen && Date.now() - new Date(m.last_seen) < 60000;

// Anahtar yalnız oluşturulduğu anda gösterilir.
export default function Machines({ agents, teams, api, act, sorting, compare }) {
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
      <SectionHead title="Koşum makineleri" description="Testleri koşan uzak makineler ve pipeline anahtarları.">
      <Editor add="Yeni makine veya pipeline anahtarı" title={`Makineyi düzenle: ${editing?.name}`} editing={editing} onClose={() => pick(null)}
        label={editing ? "Kaydet" : "Anahtar oluştur"} onSave={save}>
        {!editing && <Choice visible label="Tür" value={kind} onChange={setKind} options={Object.entries(KINDS)} />}
        {!editing && <Input required label="Makine adı" placeholder="ör. vm01" value={name} onChange={setName} />}
        {agent ? <Input label="Grup (isteğe bağlı)" value={group} onChange={setGroup} />
          : !editing && <Choice visible label="Anahtar ekibi" value={team} onChange={setTeam} options={teams.map((t) => [String(t.id), t.name])} />}
        {editing && <FormControlLabel label="Etkin" control={<Checkbox size="small" checked={active} onChange={(e) => setActive(e.target.checked)} />} />}
      </Editor>
      </SectionHead>
      {created && (
        <Card title="Yeni anahtar">
          <Box role="status">
            <Typography>Anahtar yalnız şimdi gösteriliyor. Kopyalayın; sayfadan ayrılınca bir daha görülemez.</Typography>
            <Box component="pre">{created}</Box>
          </Box>
        </Card>
      )}
      <Listing id="machines" columns={["Ad", "Tür", "Durum", "Yapabildikleri", "Grup", "Son görülme", "Etkin"]}
        rows={rows} sorting={sorting} compare={compare} empty="Henüz uzak makine yok; testler sunucuda koşar." />
    </>
  );
}
