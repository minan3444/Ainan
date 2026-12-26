import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { Choice, DataTable, Header, useAttempt } from "../components/ui.jsx";

const lower = (text) => text.toLocaleLowerCase("tr");

export default function ProjectsPage({ projects, current, teamColumn, sorting, compare, canDesign, teams, team, onSave, onRemove }) {
  const [search, setSearch] = useState("");
  const [name, setName] = useState(current?.name || "");
  const [screens, setScreens] = useState((current?.defined || []).join(", "));
  // Üstte bir ekip seçiliyse proje ona eklenir; "Tüm ekiplerim"de burada seçilir.
  const [chosen, setChosen] = useState(String(current?.team_id || team || ""));
  const [error, attempt] = useAttempt();
  const changed = name !== (current?.name || "") || screens !== (current?.defined || []).join(", ");
  const ready = changed && name.trim() && (current || chosen);
  const save = attempt(() => onSave({ name, team_id: current ? null : Number(chosen), screens: screens.split(",") }));
  const enter = (e) => { if (e.key === "Enter" && ready) save(); };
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
      {canDesign && (
        <Accordion defaultExpanded disableGutters variant="outlined" sx={{ flexShrink: 0 }}>
          <AccordionSummary expandIcon={<span aria-hidden="true">▾</span>}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>{current ? `Projeyi düzenle: ${current.name}` : "Yeni proje"}</h2>
          </AccordionSummary>
          <AccordionDetails>
            <Box sx={{ display: "flex", flexWrap: "wrap", gap: 2, alignItems: "flex-start" }}>
              <TextField size="small" label="Proje adı" placeholder="ör. Mobil Bankacılık" value={name} onChange={(e) => setName(e.target.value)}
                onKeyDown={enter} slotProps={{ htmlInput: { maxLength: 100 }, inputLabel: { shrink: true } }} sx={{ flex: "1 1 220px" }} />
              <Choice label="Ekip" visible value={chosen} onChange={setChosen} disabled={Boolean(current || team)} empty="— ekip seçin —"
                options={teams.map((t) => [String(t.id), t.name])} sx={{ flex: "1 1 180px" }} />
              <TextField size="small" label="Ekranlar" placeholder="ör. Giriş, Kredi Başvurusu" value={screens} onChange={(e) => setScreens(e.target.value)}
                onKeyDown={enter} helperText="Virgülle ayırın. Testlerde yazılan ekranlar listede ayrıca görünür." slotProps={{ inputLabel: { shrink: true } }}
                sx={{ flex: "2 1 320px" }} />
              <Button variant="contained" disabled={!ready} onClick={save} sx={{ mt: 0.25 }}>Projeyi kaydet</Button>
            </Box>
          </AccordionDetails>
        </Accordion>
      )}
      <div className="split single">
        <Paper component="section" className="panel">
          <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Proje adı ile ara"
            slotProps={{ htmlInput: { "aria-label": "Proje ara" } }} />
          <DataTable id="projects" search={false} columns={["Proje", ...(teamColumn ? ["Ekip"] : []), "Test", "Ekranlar"]} rows={rows} actions
            sorting={sorting} compare={compare} empty="Proje bulunamadı." />
        </Paper>
      </div>
    </>
  );
}
