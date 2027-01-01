import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useRef, useState } from "react";
import DataGrid from "../../components/DataGrid.jsx";
import { Card } from "../../components/sections.jsx";
import { DataTable, FormPanel, Header, Input, useAttempt } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";

export default function DataPage({ tables, current, api, teamColumn, sorting, compare, canDesign, canRun, onSave, onDeleted }) {
  const [name, setName] = useState(current?.name || "");
  const rows = useRef(current?.rows || null);
  const [filled, setFilled] = useState(Boolean(current));
  const [error, attempt] = useAttempt();
  const close = () => {
    if (current) { location.hash = "#/data"; return; }
    setName(""); rows.current = null; setFilled(false);
  };
  const remove = async () => {
    if (!await confirm(`"${current.name}" tablosu silinsin mi?`)) return;
    await api(`/data-tables/${current.id}`, "DELETE");
    onDeleted();
  };
  const list = tables.map((t) => ({
    key: t.id,
    cells: [
      { text: t.name, node: <Link href={`#/data/${t.id}`} underline="hover">{t.name}</Link> },
      ...(teamColumn ? [{ text: t.team }] : []),
      { text: t.rows.length },
    ],
  }));
  return (
    <>
      <Header title="Veri tabloları">
        {current && canRun && !canDesign && <Button color="error" variant="outlined" onClick={attempt(remove)}>Tabloyu sil</Button>}
        {canDesign && (
          <FormPanel add="Yeni tablo" title={`Tabloyu düzenle: ${current?.name}`} editing={current} onClose={close} width={1000} noEnter
            label="Tabloyu kaydet"
            extra={current && canRun && <Button color="error" onClick={attempt(remove)}>Tabloyu sil</Button>} invalid={filled ? null : "En az bir satır doldurun."} onSave={attempt(() => onSave(name, rows.current))}>
            <Input required label="Tablo adı" placeholder="ör. Deneme kullanıcıları" value={name} disabled={Boolean(current)} onChange={setName} />
            <DataGrid rows={current?.rows} onChange={(value) => { rows.current = value; setFilled(Boolean(value)); }} />
          </FormPanel>
        )}
      </Header>
      <Typography color="text.secondary">
        Aynı verileri birden çok testte kullanmak için: tabloyu bir kez yazın, testin "Test verisi" sekmesinden seçin. Tabloyu değiştirince kullanan testler yeni veriyle koşar (çift onay açıksa yeniden onaylanınca).
      </Typography>
      {error}
      <Card title="Tablolar">
        <DataTable id="data" columns={["Tablo", ...(teamColumn ? ["Ekip"] : []), "Satır sayısı"]} rows={list} sorting={sorting} compare={compare} empty="Henüz tablo yok." />
      </Card>
    </>
  );
}
