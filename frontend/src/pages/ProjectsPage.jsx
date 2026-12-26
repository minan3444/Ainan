import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { DataTable, Header, Split, useAttempt } from "../components/ui.jsx";

const lower = (text) => text.toLocaleLowerCase("tr");

export default function ProjectsPage({ projects, current, teamColumn, sorting, compare, canDesign, onSave, onRemove }) {
  const [search, setSearch] = useState("");
  const [name, setName] = useState(current?.name || "");
  const [error, attempt] = useAttempt();
  const changed = name !== (current?.name || "");
  const save = attempt(() => onSave({ name }));
  const rows = projects.filter((p) => lower(p.name).includes(lower(search))).map((p) => ({
    key: p.id,
    cells: [
      { text: p.name, node: <Link href={`#/projects/${p.id}`} underline="hover">{p.name}</Link> },
      ...(teamColumn ? [{ text: p.team }] : []),
      { text: p.tests },
      { text: p.screens.join(", ") },
    ],
    actions: canDesign && (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        <Button size="small" variant="outlined" onClick={() => { location.hash = `#/projects/${p.id}`; }}>Düzenle</Button>
        <Button size="small" color="error" onClick={attempt(() => onRemove(p))}>Sil</Button>
      </Box>
    ),
  }));
  return (
    <>
      <Header title="Projeler" />
      {error}
      <Split
        left={(
          <>
            <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Proje adı ile ara"
              slotProps={{ htmlInput: { "aria-label": "Proje ara" } }} />
            <DataTable id="projects" columns={["Proje", ...(teamColumn ? ["Ekip"] : []), "Test", "Ekranlar"]} rows={rows} actions
              sorting={sorting} compare={compare} empty="Proje bulunamadı." />
          </>
        )}
        title={canDesign && (current ? `Projeyi düzenle: ${current.name}` : "Yeni proje")}
        form={(
          <TextField size="small" label="Proje adı" placeholder="ör. Mobil Bankacılık" value={name} onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && changed) save(); }} slotProps={{ htmlInput: { maxLength: 100 }, inputLabel: { shrink: true } }} />
        )}
        submit={<Button variant="contained" disabled={!changed} onClick={save}>Projeyi kaydet</Button>}
      />
    </>
  );
}
