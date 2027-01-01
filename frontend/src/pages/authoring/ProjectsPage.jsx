import ListItem from "@mui/material/ListItem";
import List from "@mui/material/List";
import AddIcon from "@mui/icons-material/Add";
import CheckIcon from "@mui/icons-material/Check";
import CloseIcon from "@mui/icons-material/Close";
import FolderIcon from "@mui/icons-material/CreateNewFolderOutlined";
import ExpandIcon from "@mui/icons-material/KeyboardArrowDown";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Choice, DataTable, FormPanel, Header, ListPanel, useAttempt, useMissing } from "../../components/ui.jsx";

const lower = (text) => text.toLocaleLowerCase("tr");

// Listede yalnız sayı görünür; tıklanınca ekranlar alt alta açılır.
function Screens({ names }) {
  const [open, setOpen] = useState(false);
  if (!names.length) return "—";
  return (
    <>
      <Button size="small" aria-expanded={open} onClick={() => setOpen(!open)}>{`${names.length} ekran ${open ? "▴" : "▾"}`}</Button>
      {open && <Box component="ul" sx={{ m: 0, pl: 2.5 }}>{names.map((s) => <ListItem key={s} sx={{ display: "list-item", py: 0, px: 0.5 }}>{s}</ListItem>)}</Box>}
    </>
  );
}

const ADD_TEAM = "ekip-ekle";
const label = { display: "block", mb: 0.75, fontSize: 14, fontWeight: 600, color: "text.primary" };

// Açılır liste formu itmez, üstünde açılır; klavye, dışarı tıklama ve ok dönüşü bileşenden gelir.
function TeamSelect({ value, onChange, teams, disabled, hint, canAdd }) {
  const missing = useMissing(!disabled, value);
  const pick = (next) => { if (next === ADD_TEAM) location.hash = "#/settings/teams"; else onChange(next); };
  return (
    <Box>
      <FormLabel id="project-team-label" required sx={label}>Ekip</FormLabel>
      <Select fullWidth size="small" displayEmpty required value={value} disabled={disabled} error={missing} IconComponent={ExpandIcon} sx={disabled ? { "& .MuiSelect-icon": { display: "none" } } : undefined}
        onChange={(e) => pick(e.target.value)} SelectDisplayProps={{ "aria-labelledby": "project-team-label" }}
        renderValue={(id) => teams.find((x) => String(x.id) === id)?.name || <Box component="span" sx={{ color: "text.secondary" }}>Ekip seçin</Box>}>
        {teams.map((x) => (
          <MenuItem key={x.id} value={String(x.id)} sx={{ justifyContent: "space-between", gap: 2 }}>
            {x.name}{String(x.id) === value && <CheckIcon fontSize="small" color="primary" />}
          </MenuItem>
        ))}
        {canAdd && <MenuItem value={ADD_TEAM} divider={false} sx={{ borderTop: 1, borderColor: "divider", color: "primary.main", gap: 1 }}><AddIcon fontSize="small" />Ekip ekle</MenuItem>}
      </Select>
      {(missing || hint) && <FormHelperText error={missing}>{missing ? "Bu alan zorunludur." : hint}</FormHelperText>}
    </Box>
  );
}

function NameField({ value, onChange }) {
  const missing = useMissing(true, value);
  return (
    <Box>
      <FormLabel htmlFor="project-name" required sx={label}>Proje adı</FormLabel>
      <TextField id="project-name" fullWidth size="small" required value={value} error={missing} helperText={missing ? "Bu alan zorunludur." : undefined}
        placeholder="ör. Mobil Bankacılık" onChange={(e) => onChange(e.target.value)} slotProps={{ htmlInput: { maxLength: 100, pattern: ".*\\S.*" } }} />
    </Box>
  );
}

function Section({ title, description, action, onAction, children }) {
  return (
    <Box component="section" aria-label={title} sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, p: 2, display: "flex", flexDirection: "column", gap: 1.5 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1.5 }}>
        <Box>
          <Typography component="h3" sx={{ fontSize: 14, fontWeight: 600, m: 0 }}>{title}</Typography>
          <Typography variant="body2" color="text.secondary">{description}</Typography>
        </Box>
        {onAction && <Button variant="outlined" size="small" startIcon={<AddIcon />} onClick={onAction} sx={{ flexShrink: 0 }}>{action}</Button>}
      </Box>
      {children}
    </Box>
  );
}

export default function ProjectsPage({ projects, environments, canAdmin, current, teamColumn, sorting, compare, canDesign, teams, team, onSave, onRemove }) {
  const [search, setSearch] = useState("");
  const [name, setName] = useState(current?.name || "");
  // old: kayıtlı ad (yeni satırda boş); ad değişince testler ve setler de güncellenir.
  const [screens, setScreens] = useState(() => (current?.screens || []).map((s) => ({ old: s, name: s })));
  const [draft, setDraft] = useState(null); // yazılmakta olan yeni ekran; null: kutu kapalı
  const [renaming, setRenaming] = useState(-1);
  // Enter'a basılmadan kaydedilirse yazılan ekran kaybolmaz.
  const names = [...new Set([...screens.map((s) => s.name.trim()), (draft || "").trim()].filter(Boolean))];
  const addScreen = () => {
    const value = (draft || "").trim();
    if (value && !screens.some((s) => s.name.trim() === value)) setScreens([...screens, { old: "", name: value }]);
    setDraft("");
  };
  const onEnter = (task) => (e) => { if (e.key === "Enter") { e.preventDefault(); task(); } };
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
  const save = attempt(() => onSave({ name, team_id: current ? null : Number(chosen), screens: names, ...(canAdmin && moved ? { addresses } : {}),
    renames: Object.fromEntries(screens.filter((s) => s.old && s.name.trim() && s.name.trim() !== s.old).map((s) => [s.old, s.name.trim()])) }));
  const close = () => {
    if (current) { location.hash = "#/projects"; return; }
    setName(""); setScreens([]); setDraft(null); setRenaming(-1); setLinks([]); setChosen(String(team || ""));
  };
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
      <Header title="Projeler">
        {canDesign && (
        <FormPanel add="Yeni proje" title={`Projeyi düzenle: ${current?.name}`} editing={current} onClose={close} width={600}
          icon={<FolderIcon />} subtitle="Testlerinizi gruplayacağınız projeyi tanımlayın." label="Projeyi kaydet" changed={changed} onSave={save}>
          <NameField value={name} onChange={setName} />
          <TeamSelect value={chosen} onChange={setChosen} teams={teams} disabled={Boolean(current || team)} canAdd={canAdmin}
            hint={current ? "Ekip sonradan değiştirilemez." : team ? "Sağ üstte seçili ekipten gelir." : ""} />
          {(canAdmin || links.length > 0) && (
            <Section title="Projeye özel adres" action="Adres ekle"
              description={canAdmin ? "İsteğe bağlı. Boşsa ortamın adresi kullanılır." : "Yalnız yönetici değiştirir."}
              onAction={canAdmin && free.length > 0 ? () => setLinks([...links, { env: String(free[0].id), url: "" }]) : null}>
              {links.map((link, i) => (
                <Box key={i} sx={{ display: "flex", gap: 1, alignItems: "center" }}>
                  <Choice label={`${i + 1}. adresin ortamı`} value={link.env} disabled={!canAdmin} onChange={(env) => relink(i, { env })}
                    options={environments.filter((e) => String(e.id) === link.env || free.includes(e)).map((e) => [String(e.id), e.name])} />
                  <TextField size="small" value={link.url} placeholder="https://" disabled={!canAdmin} sx={{ flex: 1 }}
                    onChange={(e) => relink(i, { url: e.target.value })}
                    slotProps={{ htmlInput: { maxLength: 500, "aria-label": `${i + 1}. adres` } }} />
                  {canAdmin && <IconButton size="small" aria-label={`${i + 1}. adresi sil`} onClick={() => setLinks(links.filter((_, n) => n !== i))}><CloseIcon fontSize="small" /></IconButton>}
                </Box>
              ))}
            </Section>
          )}
          <Section title="Ekranlar" description="Testler bu ekranlara göre gruplanır." action="Ekran ekle" onAction={() => { addScreen(); }}>
            {draft !== null && (
              <TextField size="small" autoFocus value={draft} placeholder="Ekran adı yazıp Enter'a basın" onChange={(e) => setDraft(e.target.value)}
                onKeyDown={onEnter(addScreen)} slotProps={{ htmlInput: { maxLength: 100, "aria-label": "Ekran adı" } }} />
            )}
            {screens.length > 0 && (
              <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
                {screens.map((screen, i) => (renaming === i ? (
                  <TextField key={i} size="small" autoFocus value={screen.name} onChange={(e) => edit(i, e.target.value)} onBlur={() => setRenaming(-1)}
                    onKeyDown={onEnter(() => setRenaming(-1))} slotProps={{ htmlInput: { maxLength: 100, "aria-label": `Ekran ${i + 1}` } }} />
                ) : (
                  <Box key={i} sx={{ display: "flex", alignItems: "center", border: 1, borderColor: "divider", borderRadius: 1 }}>
                    <Button size="small" color="inherit" title="Adını değiştir" onClick={() => setRenaming(i)}>{screen.name || "(adsız)"}</Button>
                    <IconButton size="small" aria-label={`${i + 1}. ekranı sil`} onClick={() => { setScreens(screens.filter((_, n) => n !== i)); setRenaming(-1); }}>
                      <CloseIcon sx={{ fontSize: 16 }} />
                    </IconButton>
                  </Box>
                )))}
              </Box>
            )}
          </Section>
        </FormPanel>
        )}
      </Header>
      {error}
      <ListPanel>
          <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Proje veya ekran adı ile ara"
            slotProps={{ htmlInput: { "aria-label": "Proje ara" } }} />
          <DataTable id="projects" search={false} columns={["Proje", ...(teamColumn ? ["Ekip"] : []), "Test", "Ekranlar", "Özel adres"]} rows={rows} actions
            sorting={sorting} compare={compare} empty="Proje bulunamadı." />
      </ListPanel>
    </>
  );
}
