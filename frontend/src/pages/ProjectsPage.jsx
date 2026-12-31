import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Choice, DataTable, FormPanel, Header, ListPanel, useAttempt } from "../components/ui.jsx";

const lower = (text) => text.toLocaleLowerCase("tr");

// Listede yalnız sayı görünür; tıklanınca ekranlar alt alta açılır.
function Screens({ names }) {
  const [open, setOpen] = useState(false);
  if (!names.length) return "—";
  return (
    <>
      <Button size="small" aria-expanded={open} onClick={() => setOpen(!open)}>{`${names.length} ekran ${open ? "▴" : "▾"}`}</Button>
      {open && <Box component="ul" sx={{ m: 0, pl: 2.5 }}>{names.map((s) => <li key={s}>{s}</li>)}</Box>}
    </>
  );
}

export default function ProjectsPage({ projects, environments, canAdmin, current, teamColumn, sorting, compare, canDesign, teams, team, onSave, onRemove }) {
  const [search, setSearch] = useState("");
  const [name, setName] = useState(current?.name || "");
  // old: kayıtlı ad (yeni satırda boş); ad değişince testler ve setler de güncellenir.
  const [screens, setScreens] = useState(() => (current?.screens || []).map((s) => ({ old: s, name: s })));
  const names = screens.map((s) => s.name.trim()).filter(Boolean);
  const edit = (index, value) => setScreens(screens.map((s, i) => (i === index ? { ...s, name: value } : s)));
  // Üstte bir ekip seçiliyse proje ona eklenir; "Tüm ekiplerim"de burada seçilir.
  const [chosen, setChosen] = useState(String(current?.team_id || team || ""));
  const [error, attempt] = useAttempt();
  const [addresses, setAddresses] = useState(() => ({ ...current?.addresses }));
  const moved = environments.some((e) => (addresses[e.id] || "").trim() !== (current?.addresses?.[e.id] || ""));
  const changed = moved || name !== (current?.name || "") || names.join("\n") !== (current?.screens || []).join("\n");
  const ready = changed && name.trim() && (current || chosen);
  const save = attempt(() => onSave({ name, team_id: current ? null : Number(chosen), screens: names, ...(canAdmin && moved ? { addresses } : {}),
    renames: Object.fromEntries(screens.filter((s) => s.old && s.name.trim() && s.name.trim() !== s.old).map((s) => [s.old, s.name.trim()])) }));
  const enter = (e) => { if (e.key === "Enter" && ready) save(); };
  const matches = (p) => [p.name, ...p.screens].some((text) => lower(text).includes(lower(search)));
  const rows = projects.filter(matches).map((p) => ({
    key: p.id,
    cells: [
      { text: p.name, node: <Link href={`#/projects/${p.id}`} underline="hover">{p.name}</Link> },
      ...(teamColumn ? [{ text: p.team }] : []),
      { text: p.tests },
      { text: p.screens.length, node: <Screens names={p.screens} /> },
      { text: environments.filter((e) => p.addresses[e.id]).length, node: (
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5 }}>
          {environments.map((e) => (
            <Chip key={e.id} size="small" variant="outlined" color={p.addresses[e.id] ? "success" : "warning"}
              title={p.addresses[e.id] || "Adres yazılmadı: ortamın kendi adresi kullanılır"}
              label={`${e.name} ${p.addresses[e.id] ? "✓" : "yok"}`} />
          ))}
        </Box>
      ) },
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
      <Header title="Projeler">{current && <Button variant="outlined" href="#/projects">Yeni proje</Button>}</Header>
      {error}
      {canDesign && (
        <FormPanel title={current ? `Projeyi düzenle: ${current.name}` : "Yeni proje"}
          submit={<Button variant="contained" disabled={!ready} onClick={save}>Projeyi kaydet</Button>}>
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 2, alignItems: "flex-start" }}>
              <Choice label="Ekip" visible value={chosen} onChange={setChosen} disabled={Boolean(current || team)} empty="— ekip seçin —"
                options={teams.map((t) => [String(t.id), t.name])} sx={{ flex: "1 1 180px" }} />
              <TextField size="small" label="Proje adı" placeholder="ör. Mobil Bankacılık" value={name} onChange={(e) => setName(e.target.value)}
                onKeyDown={enter} slotProps={{ htmlInput: { maxLength: 100 }, inputLabel: { shrink: true } }} sx={{ flex: "1 1 220px" }} />
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 2, mb: 1 }}>
            Adresler (boş bırakılan ortamda ortamın kendi adresi kullanılır{canAdmin ? "" : "; yalnız yönetici değiştirir"})
          </Typography>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))" }}>
            {environments.map((e) => (
              <TextField key={e.id} size="small" label={`${e.name} adresi`} value={addresses[e.id] || ""} placeholder={e.variables.base_url} disabled={!canAdmin}
                onChange={(event) => setAddresses({ ...addresses, [e.id]: event.target.value })} onKeyDown={enter}
                slotProps={{ htmlInput: { maxLength: 500 }, inputLabel: { shrink: true } }} />
            ))}
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 2, mb: 1 }}>Ekranlar</Typography>
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1.5, alignItems: "center" }}>
            {screens.map((screen, i) => (
              <Box key={i} sx={{ display: "flex", alignItems: "center" }}>
                <TextField size="small" value={screen.name} placeholder="ör. Kredi Başvurusu" onChange={(e) => edit(i, e.target.value)}
                  onKeyDown={enter} slotProps={{ htmlInput: { maxLength: 100, "aria-label": `Ekran ${i + 1}` } }} />
                <IconButton size="small" aria-label={`${i + 1}. ekranı sil`} onClick={() => setScreens(screens.filter((_, n) => n !== i))}>✕</IconButton>
              </Box>
            ))}
            <Button size="small" onClick={() => setScreens([...screens, { old: "", name: "" }])}>+ Ekran ekle</Button>
          </Box>
        </FormPanel>
      )}
      <ListPanel>
          <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Proje veya ekran adı ile ara"
            slotProps={{ htmlInput: { "aria-label": "Proje ara" } }} />
          <DataTable id="projects" search={false} columns={["Proje", ...(teamColumn ? ["Ekip"] : []), "Test", "Ekranlar", "Adresler"]} rows={rows} actions
            sorting={sorting} compare={compare} empty="Proje bulunamadı." />
      </ListPanel>
    </>
  );
}
