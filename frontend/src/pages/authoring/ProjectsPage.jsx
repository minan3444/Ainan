import AddIcon from "@mui/icons-material/Add";
import CheckIcon from "@mui/icons-material/Check";
import CloseIcon from "@mui/icons-material/Close";
import FolderIcon from "@mui/icons-material/CreateNewFolderOutlined";
import DeleteIcon from "@mui/icons-material/DeleteOutlined";
import EditIcon from "@mui/icons-material/EditOutlined";
import ExpandIcon from "@mui/icons-material/KeyboardArrowDown";
import SearchIcon from "@mui/icons-material/Search";
import InputAdornment from "@mui/material/InputAdornment";
import Paper from "@mui/material/Paper";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import ListItemText from "@mui/material/ListItemText";
import Popover from "@mui/material/Popover";
import Alert from "@mui/material/Alert";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { DataTable, FormPanel, Header, SEARCH_FROM, useAttempt, useMissing } from "../../components/ui.jsx";
import { confirm } from "../../lib/dialogs.jsx";

const lower = (text) => text.toLocaleLowerCase("tr");

const has = (text, query) => lower(text).includes(lower(query));

// Aranan parçayı işaretler.
function Marked({ text, query }) {
  const at = query ? lower(text).indexOf(lower(query)) : -1;
  if (at < 0) return text;
  return <>{text.slice(0, at)}<Box component="mark" sx={{ bgcolor: "action.selected", color: "inherit", borderRadius: 0.5 }}>{text.slice(at, at + query.length)}</Box>{text.slice(at + query.length)}</>;
}

function ScreenSearch({ value, onChange, label: name, placeholder, autoFocus }) {
  // Esc önce aramayı temizler; boşken üstteki pencereye geçer.
  const clear = (e) => { if (e.key === "Escape" && value) { e.stopPropagation(); onChange(""); } if (e.key === "Enter") e.preventDefault(); };
  return <TextField fullWidth size="small" autoFocus={autoFocus} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} onKeyDown={clear}
    slotProps={{ htmlInput: { "aria-label": name }, input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />;
}

// Listede yalnız sayı görünür; ekranlar satırı büyütmeden, üstte açılan pencerede listelenir.
function Screens({ project, names }) {
  const [anchor, setAnchor] = useState(null);
  const [query, setQuery] = useState("");
  if (!names.length) return "—";
  const found = names.filter((s) => has(s, query));
  const close = () => { setAnchor(null); setQuery(""); };
  return (
    <>
      <Button size="small" variant="outlined" aria-haspopup="dialog" aria-expanded={Boolean(anchor)} endIcon={<ExpandIcon />}
        onClick={(e) => setAnchor(e.currentTarget)} sx={{ borderRadius: 999, borderColor: "divider", whiteSpace: "nowrap" }}>{`${names.length} ekran`}</Button>
      <Popover open={Boolean(anchor)} anchorEl={anchor} onClose={close} anchorOrigin={{ vertical: "bottom", horizontal: "left" }}
        slotProps={{ paper: { role: "dialog", "aria-label": `${project} ekranları`, sx: { width: 300, mt: 0.75 } } }}>
        <Box sx={{ px: 1.5, py: 1.25, borderBottom: 1, borderColor: "divider", display: "flex", flexDirection: "column", gap: 0.75 }}>
          <Typography variant="subtitle2">{`${project} · ${query ? `${found.length} / ` : ""}${names.length} ekran`}</Typography>
          {names.length >= SEARCH_FROM && <ScreenSearch autoFocus value={query} onChange={setQuery} label="Ekran ara" placeholder="Ekran ara" />}
        </Box>
        <List dense sx={{ maxHeight: 264, overflow: "auto" }}>
          {found.map((s) => <ListItem key={s}><ListItemText primary={<Marked text={s} query={query} />} /></ListItem>)}
          {!found.length && <ListItem><ListItemText secondary="Ekran bulunamadı." /></ListItem>}
        </List>
      </Popover>
    </>
  );
}

let added = 0; // yeni eklenen satırların anahtarı (randomUUID yalnız https'te çalışır)

// Paneldeki ekran listesi: ekle, ada tıklayıp değiştir, sil ve geri al.
function ScreenEditor({ screens, setScreens, draft, setDraft }) {
  const [query, setQuery] = useState("");
  const [renaming, setRenaming] = useState(null);
  const [removed, setRemoved] = useState(null);
  const [duplicate, setDuplicate] = useState(false);
  const add = () => {
    const value = draft.trim();
    if (!value) return;
    if (screens.some((s) => lower(s.name.trim()) === lower(value))) { setDuplicate(true); return; }
    setScreens([{ key: `yeni-${(added += 1)}`, old: "", name: value }, ...screens]);
    setDraft(""); setQuery("");
  };
  const remove = (screen, at) => { setRemoved({ screen, at }); setScreens(screens.filter((s) => s.key !== screen.key)); };
  const undo = () => { setScreens([...screens.slice(0, removed.at), removed.screen, ...screens.slice(removed.at)]); setRemoved(null); };
  const filter = screens.length >= SEARCH_FROM ? query : "";
  // Adı değiştirilen satır, arama dışına düşse de yazarken kaybolmaz.
  const shown = screens.map((s, i) => ({ ...s, i })).filter((s) => s.key === renaming || has(s.name, filter));
  const done = (e) => { if (e.key === "Enter" || e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setRenaming(null); } };
  return (
    <Box component="section" aria-label="Ekranlar" sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, overflow: "hidden" }}>
      <Box sx={{ px: 2.5, py: 2, display: "flex", flexDirection: "column", gap: 1.5, borderBottom: screens.length ? 1 : 0, borderColor: "divider" }}>
        <Box>
          <Typography component="h3" sx={{ fontSize: 14, fontWeight: 600, m: 0 }}>{`Ekranlar (${filter ? `${shown.length} / ` : ""}${screens.length})`}</Typography>
          <Typography variant="body2" color="text.secondary">Testler bu ekranlara göre gruplanır.</Typography>
        </Box>
        <Box sx={{ display: "flex", gap: 1, alignItems: "flex-start" }}>
          <TextField fullWidth size="small" value={draft} placeholder="Yeni ekran adı yazıp Enter'a basın" error={duplicate} helperText={duplicate ? "Bu ekran zaten ekli." : undefined}
            onChange={(e) => { setDraft(e.target.value); setDuplicate(false); }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
            slotProps={{ htmlInput: { maxLength: 100, "aria-label": "Ekran adı" } }} />
          <Button variant="outlined" startIcon={<AddIcon />} onClick={add} sx={{ flexShrink: 0, height: 40 }}>Ekran ekle</Button>
        </Box>
        {screens.length >= SEARCH_FROM && <ScreenSearch value={query} onChange={setQuery} label="Eklenmiş ekranlarda ara" placeholder="Eklenmiş ekranlarda ara" />}
      </Box>
      {screens.length > 0 && (
        <List dense disablePadding sx={{ maxHeight: 320, overflow: "auto" }}>
          {shown.map((screen) => (
            <ListItem key={screen.key} divider sx={{ gap: 1 }}>
              {renaming === screen.key ? (
                <TextField fullWidth size="small" autoFocus value={screen.name} onBlur={() => setRenaming(null)} onKeyDown={done}
                  onChange={(e) => setScreens(screens.map((s) => (s.key === screen.key ? { ...s, name: e.target.value } : s)))}
                  slotProps={{ htmlInput: { maxLength: 100, "aria-label": `Ekran ${screen.i + 1}` } }} />
              ) : (
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Button size="small" color="inherit" title="Adını değiştir" onClick={() => setRenaming(screen.key)} sx={{ textAlign: "left" }}>
                    {screen.name ? <Marked text={screen.name} query={filter} /> : "(adsız)"}
                  </Button>
                </Box>
              )}
              <IconButton size="small" aria-label={`${screen.name || "adsız"} ekranını kaldır`} onClick={() => remove(screen, screen.i)}>
                <CloseIcon sx={{ fontSize: 16 }} />
              </IconButton>
            </ListItem>
          ))}
          {!shown.length && <ListItem><ListItemText secondary="Ekran bulunamadı." /></ListItem>}
        </List>
      )}
      {removed && (
        <Alert severity="info" icon={false} action={<Button color="inherit" size="small" onClick={undo}>Geri al</Button>} sx={{ borderRadius: 0 }}>
          {`“${removed.screen.name}” kaldırıldı.`}
        </Alert>
      )}
    </Box>
  );
}

// Kart içeriği kadar yer kaplar; uzun listede tablo kendi içinde kayar.
const card = {
  display: "flex", flexDirection: "column", minHeight: 0, borderRadius: 1.5, overflow: "hidden",
  "& .MuiTableCell-root": { px: 2.5, py: 1.5 },
  "& .MuiTableCell-head": { py: 1.25, fontSize: 12, textTransform: "none", letterSpacing: 0, bgcolor: "background.default", borderTop: 1, borderColor: "divider" },
  "& .MuiTableCell-body": { height: 60 },
  "& .MuiTableBody-root .MuiTableRow-root:hover": { bgcolor: "background.default" },
  "& .MuiTableBody-root .MuiTableRow-root:last-of-type .MuiTableCell-root": { borderBottom: 0 },
};
const rowButton = (hover) => ({ color: "text.primary", borderColor: "divider", "&:hover": hover });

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

export default function ProjectsPage({ projects, canAdmin, current, teamColumn, sorting, compare, canDesign, teams, team, onSave, onRemove }) {
  const [search, setSearch] = useState("");
  const [name, setName] = useState(current?.name || "");
  // old: kayıtlı ad (yeni satırda boş); ad değişince testler ve setler de güncellenir.
  const saved = () => (current?.screens || []).map((s) => ({ key: s, old: s, name: s }));
  const [screens, setScreens] = useState(saved);
  const [draft, setDraft] = useState(""); // yazılmakta olan yeni ekran
  // Enter'a basılmadan kaydedilirse yazılan ekran kaybolmaz.
  const names = [...new Set([draft.trim(), ...screens.map((s) => s.name.trim())].filter(Boolean))];
  // Üstte bir ekip seçiliyse proje ona eklenir; "Tüm ekiplerim"de burada seçilir.
  const [chosen, setChosen] = useState(String(current?.team_id || team || ""));
  const [error, attempt] = useAttempt();
  const changed = name !== (current?.name || "") || names.join("\n") !== (current?.screens || []).join("\n");
  const save = attempt(() => onSave({ name, team_id: current ? null : Number(chosen), screens: names,
    renames: Object.fromEntries(screens.filter((s) => s.old && s.name.trim() && s.name.trim() !== s.old).map((s) => [s.old, s.name.trim()])) }));
  const close = () => {
    if (current) { location.hash = "#/projects"; return; }
    setName(""); setScreens([]); setDraft(""); setChosen(String(team || ""));
  };
  // Esc: kaydedilmemiş yazı varsa sorar.
  const escape = async (closePanel) => {
    if (!changed || await confirm("Kaydedilmemiş değişiklikler silinsin ve panel kapatılsın mı?")) closePanel();
  };
  const matches = (p) => [p.name, ...p.screens].some((text) => lower(text).includes(lower(search)));
  const rows = projects.filter(matches).map((p) => ({
    key: p.id,
    cells: [
      { text: p.name, node: <Link href={`#/projects/${p.id}`} underline="hover" sx={{ fontWeight: 600 }}>{p.name}</Link> },
      ...(teamColumn ? [{ text: p.team }] : []),
      { text: p.tests },
      { text: p.screens.length, node: <Screens project={p.name} names={p.screens} /> },
    ],
    actions: canDesign && (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        <Button size="small" variant="outlined" color="inherit" startIcon={<EditIcon />} onClick={() => { location.hash = `#/projects/${p.id}`; }}
          sx={rowButton({ color: "primary.main", borderColor: "primary.main", bgcolor: "action.selected" })}>Düzenle</Button>
        <Button size="small" variant="outlined" color="inherit" startIcon={<DeleteIcon />} onClick={attempt(() => onRemove(p))}
          sx={{ ...rowButton({ color: "error.main", borderColor: "error.light", bgcolor: "rgba(194, 47, 58, 0.08)" }), color: "text.secondary" }}>Sil</Button>
      </Box>
    ),
  }));
  return (
    <Box sx={{ width: "100%", maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2, minHeight: 0, flex: 1 }}>
      <Header title="Projeler">
        {canDesign && (
        <FormPanel add="Yeni proje" title={`Projeyi düzenle: ${current?.name}`} editing={current} onClose={close} width={600}
          icon={<FolderIcon />} subtitle="Testlerinizi gruplayacağınız projeyi tanımlayın." label="Projeyi kaydet" changed={changed} onSave={save} onEscape={escape}>
          <NameField value={name} onChange={setName} />
          <TeamSelect value={chosen} onChange={setChosen} teams={teams} disabled={Boolean(current || team)} canAdd={canAdmin}
            hint={current ? "Ekip sonradan değiştirilemez." : team ? "Sağ üstte seçili ekipten gelir." : ""} />
          <ScreenEditor screens={screens} setScreens={setScreens} draft={draft} setDraft={setDraft} />
        </FormPanel>
        )}
      </Header>
      {error}
      <Paper component="section" aria-label="Proje listesi" variant="outlined" sx={card}>
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1.5, px: 2.5, py: 2 }}>
          <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Proje veya ekran adı ile ara" sx={{ width: "100%", maxWidth: 360 }}
            slotProps={{ htmlInput: { "aria-label": "Proje ara" }, input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />
          <Typography variant="body2" color="text.secondary" aria-live="polite">{`${rows.length} proje`}</Typography>
        </Box>
        <DataTable id="projects" search={false} columns={["Proje", ...(teamColumn ? ["Ekip"] : []), "Test", "Ekranlar"]} rows={rows} actions
          sorting={sorting} compare={compare} empty="Proje bulunamadı." />
      </Paper>
    </Box>
  );
}
