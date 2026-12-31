import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Choice, DataTable, FormPanel, Header, ListPanel, useAttempt } from "../../components/ui.jsx";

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
  // Yalnız yazılan adresler satır olur; ortam sayısı arttıkça form büyümez.
  const [links, setLinks] = useState(() => Object.entries(current?.addresses || {}).map(([env, url]) => ({ env, url })));
  const addresses = Object.fromEntries(links.filter((l) => l.url.trim()).map((l) => [l.env, l.url]));
  const free = environments.filter((e) => !links.some((l) => l.env === String(e.id)));
  const relink = (index, part) => setLinks(links.map((l, i) => (i === index ? { ...l, ...part } : l)));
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
      { text: environments.filter((e) => p.addresses[e.id]).length, node: environments.some((e) => p.addresses[e.id]) ? (
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5 }}>
          {environments.filter((e) => p.addresses[e.id]).map((e) => (
            <Chip key={e.id} size="small" variant="outlined" title={p.addresses[e.id]} label={e.name} />
          ))}
        </Box>
      ) : "—" },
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
          {(canAdmin || links.length > 0) && (
            <>
              <Typography variant="body2" color="text.secondary" sx={{ mt: 2, mb: 1 }}>
                Projeye özel adres (isteğe bağlı{canAdmin ? "" : "; yalnız yönetici değiştirir"})
              </Typography>
              {links.map((link, i) => (
                <Box key={i} sx={{ display: "flex", gap: 1, alignItems: "center", mb: 1 }}>
                  <Choice label={`${i + 1}. adresin ortamı`} value={link.env} disabled={!canAdmin} onChange={(env) => relink(i, { env })}
                    options={environments.filter((e) => String(e.id) === link.env || free.includes(e)).map((e) => [String(e.id), e.name])} />
                  <TextField size="small" value={link.url} placeholder="https://" disabled={!canAdmin} sx={{ flex: 1, maxWidth: 520 }}
                    onChange={(e) => relink(i, { url: e.target.value })} onKeyDown={enter}
                    slotProps={{ htmlInput: { maxLength: 500, "aria-label": `${i + 1}. adres` } }} />
                  {canAdmin && <IconButton size="small" aria-label={`${i + 1}. adresi sil`} onClick={() => setLinks(links.filter((_, n) => n !== i))}>✕</IconButton>}
                </Box>
              ))}
              {canAdmin && free.length > 0 && <Button size="small" onClick={() => setLinks([...links, { env: String(free[0].id), url: "" }])}>+ Adres ekle</Button>}
            </>
          )}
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
          <DataTable id="projects" search={false} columns={["Proje", ...(teamColumn ? ["Ekip"] : []), "Test", "Ekranlar", "Özel adres"]} rows={rows} actions
            sorting={sorting} compare={compare} empty="Proje bulunamadı." />
      </ListPanel>
    </>
  );
}
