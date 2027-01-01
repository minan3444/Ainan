import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import { useState } from "react";
import { Muted } from "../../components/sections.jsx";
import { Choice } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";
import { Input, rowActions, SectionHead, Editor, Edit, Remove, Listing } from "./common.jsx";

const BROWSERS = [["", "Varsayılan"], ["chrome", "Chrome"], ["msedge", "Edge"], ["chromium", "Chromium (makine ayarı)"], ["firefox", "Firefox"], ["webkit", "Safari (WebKit)"]];

export default function Environments({ environments, api, act, refresh, sorting, compare }) {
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
    if (!await confirm(`"${e.name}" ortamı silinsin mi? Bu işlem geri alınamaz.`)) return;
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
      <SectionHead title="Ortamlar" description="Testlerin koşacağı adresleri yönetin.">
      <Editor add="Yeni ortam" title={`Ortamı düzenle: ${editing?.name}`} editing={editing} onClose={() => pick(null)}
        label={editing ? "Kaydet" : "Ortam ekle"} onSave={save}>
        <Input required label="Ortam adı" placeholder="ör. Krediler Test" value={name} onChange={setName} disabled={Boolean(editing)} />
        <Input required label="Başlangıç adresi" placeholder="https://uygulama.kurum.local" value={url} onChange={setUrl} />
        <Choice visible label="Tarayıcı" value={browser} onChange={setBrowser} options={BROWSERS} />
      </Editor>
      </SectionHead>
      <Listing id="environments" columns={["Ortam", "Başlangıç adresi", "Tarayıcı"]} rows={rows} sorting={sorting} compare={compare} empty="Ortam yok."
        hint={<Muted>Testlerin bu adrese gidebilmesi için sunucusu ayrıca izinli olmalıdır: <Link href="#/settings/allowlist">İzin verilen siteler</Link>.</Muted>} />
    </>
  );
}
