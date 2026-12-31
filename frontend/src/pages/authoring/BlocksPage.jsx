import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import StepsEditor from "../../components/StepsEditor.jsx";
import { Card } from "../../components/sections.jsx";
import { DataTable, FormPanel, Header, useAttempt } from "../../components/ui.jsx";

// Adım düzenleyicisi test düzenleyiciyle ortaktır.
export default function BlocksPage({ blocks, current, steps, kit, api, teamColumn, sorting, compare, canDesign, onSave }) {
  const [name, setName] = useState(current?.name || "");
  const [error, attempt] = useAttempt();
  const rows = blocks.map((b) => ({
    key: b.id,
    cells: [
      { text: b.name, node: <Link href={`#/blocks/${b.id}`} underline="hover">{b.name}</Link> },
      ...(teamColumn ? [{ text: b.team }] : []),
      { text: b.steps.length },
    ],
  }));
  return (
    <>
      <Header title="Ortak adımlar">{current && <Button variant="outlined" href="#/blocks">Yeni blok</Button>}</Header>
      <Typography color="text.secondary">
        Sık tekrarlanan adımları bir kez yazın; senaryolarda "Ortak adım kullan" ile çağırın. Bloğu değiştirince kullanan tüm senaryolar güncellenir.
      </Typography>
      {error}
      {canDesign && (
        <FormPanel title={current ? `Bloğu düzenle: ${current.name}` : "Yeni blok"}
          submit={<Button variant="contained" disabled={!name.trim()} onClick={attempt(() => onSave(name, steps))}>Bloğu kaydet</Button>}>
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "stretch" }}>
            <TextField size="small" label="Blok adı" placeholder="ör. Giriş yap" value={name} onChange={(e) => setName(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
            <StepsEditor steps={steps} blocks={[]} readOnly={false} kit={kit} api={api} />
          </Box>
        </FormPanel>
      )}
      <Card title="Bloklar">
        <DataTable id="blocks" columns={["Blok", ...(teamColumn ? ["Ekip"] : []), "Adım sayısı"]} rows={rows} sorting={sorting} compare={compare} empty="Henüz blok yok." />
      </Card>
    </>
  );
}
