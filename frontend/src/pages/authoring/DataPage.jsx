import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useRef, useState } from "react";
import DataGrid from "../../components/DataGrid.jsx";
import { Card } from "../../components/sections.jsx";
import { DataTable, FormPanel, Header, useAttempt } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";

export default function DataPage({ tables, current, api, teamColumn, sorting, compare, canDesign, canRun, onSave, onDeleted }) {
  const [name, setName] = useState(current?.name || "");
  const rows = useRef(current?.rows || null);
  const [filled, setFilled] = useState(Boolean(current));
  const [error, attempt] = useAttempt();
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
        {current && canRun && <Button color="error" variant="outlined" onClick={attempt(remove)}>Tabloyu sil</Button>}
        {current && <Button variant="outlined" href="#/data">Yeni tablo</Button>}
      </Header>
      <Typography color="text.secondary">
        Aynı verileri birden çok testte kullanmak için: tabloyu bir kez yazın, testin "Test verisi" sekmesinden seçin. Tabloyu değiştirince kullanan testler yeni veriyle koşar (çift onay açıksa yeniden onaylanınca).
      </Typography>
      {error}
      {canDesign && (
        <FormPanel title={current ? `Tabloyu düzenle: ${current.name}` : "Yeni tablo"}
          submit={<Button variant="contained" disabled={!name.trim() || !filled} onClick={attempt(() => onSave(name, rows.current))}>Tabloyu kaydet</Button>}>
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "stretch" }}>
            <TextField size="small" label="Tablo adı" placeholder="ör. Deneme kullanıcıları" value={name} disabled={Boolean(current)}
              onChange={(e) => setName(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
            <DataGrid rows={current?.rows} onChange={(value) => { rows.current = value; setFilled(Boolean(value)); }} />
          </Box>
        </FormPanel>
      )}
      <Card title="Tablolar">
        <DataTable id="data" columns={["Tablo", ...(teamColumn ? ["Ekip"] : []), "Satır sayısı"]} rows={list} sorting={sorting} compare={compare} empty="Henüz tablo yok." />
      </Card>
    </>
  );
}
