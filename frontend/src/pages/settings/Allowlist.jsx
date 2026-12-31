import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import TableCell from "@mui/material/TableCell";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { Card, Muted } from "../../components/sections.jsx";
import { bar, Choice, FormPanel, Pager } from "../../components/ui.jsx";
import { Message } from "../../components/messages.jsx";
import { confirm } from "../../lib/dialogs.jsx";
import { Field, Plain, fields } from "./common.jsx";

const HOST_KINDS = { test: "Test edilen site", integration: "Entegrasyon sunucusu" };
const PER_PAGE = 10;

// Adres sayısı artsa da ekran uzamaz: arama, tür süzgeci ve 10'arlı sayfalar.
export default function Allowlist({ allowlist, api }) {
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
    if (!await confirm(`${item.host} listeden silinsin mi?`)) return;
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
