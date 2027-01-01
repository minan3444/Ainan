// Sayfaların ortak parçaları: başlık, yerel seçim kutusu, sıralanabilir tablo, işaret listesi, iki sütun.
import MenuItem from "@mui/material/MenuItem";
import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Drawer from "@mui/material/Drawer";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TablePagination from "@mui/material/TablePagination";
import TableRow from "@mui/material/TableRow";
import TableSortLabel from "@mui/material/TableSortLabel";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { createContext, useContext, useState } from "react";
import { Message, problemKind } from "./messages.jsx";

export const bar = { display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" };
export const byName = (a, b) => a.localeCompare(b, "tr");
export const unique = (values) => [...new Set(values.filter(Boolean))].sort(byName);
const lower = (text) => text.toLocaleLowerCase("tr");

// Ekip seçimi her sayfada başlık satırında, sayfanın düğmeleriyle yan yana ve aynı boydadır.
export const TeamSlot = createContext(null);
const oneHeight = { "& .MuiButton-root, & .MuiInputBase-root": { height: 40 } };

// noTeam: ekip seçimi sayfanın kendi koşum şeridinde gösterilecekse.
export function Header({ title, noTeam, children }) {
  const team = useContext(TeamSlot);
  return (
    <Box className="head" sx={{ ...bar, justifyContent: "space-between", m: 0, flexShrink: 0 }}>
      {title ? <Typography component="h1" sx={{ fontSize: 22, fontWeight: 650 }}>{title}</Typography> : <span />}
      <Box sx={{ ...bar, gap: 1.25, ml: "auto", ...oneHeight }}>{noTeam ? null : team}{children}</Box>
    </Box>
  );
}

// Bütün ekranlarda kart / panel başlığı aynı boydadır.
export const CardTitle = ({ children, sx }) => <Typography component="h2" sx={{ fontSize: 15, fontWeight: 650, ...sx }}>{children}</Typography>;

// Yeni kayıt ve düzenleme formu her ekranda aynıdır: "ekle" düğmesi ve sağdan açılan panel.
// Zorunlu alanlar yıldızlıdır; boş gönderilirse kızarır.
const Tried = createContext(false);

export function useMissing(required, value) {
  const tried = useContext(Tried);
  return Boolean(required && tried && !String(value ?? "").trim());
}

export function Input({ label, value, onChange, required, slotProps, ...rest }) {
  const missing = useMissing(required, value);
  return (
    <TextField size="small" label={label} value={value} required={required} error={missing} helperText={missing ? "Bu alan zorunludur." : undefined}
      onChange={(e) => onChange(e.target.value)} {...rest}
      slotProps={{ ...slotProps, inputLabel: { shrink: true }, htmlInput: { pattern: required ? ".*\\S.*" : undefined, ...slotProps?.htmlInput } }} />
  );
}

// add: düğmenin ve yeni kayıt panelinin adı. editing doluysa panel kendiliğinden açılır; changed değilse kaydedilemez.
// invalid: kutu olmayan zorunlu seçimler (liste, tablo) için hata metni. onSave false dönerse panel açık kalır.
export function FormPanel({ add, title, editing, onClose, label, changed = true, invalid, onSave, width = 480, noEnter, extra, icon, subtitle, onEscape, children }) {
  const [adding, setAdding] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const close = () => { setAdding(false); setTried(false); onClose?.(); };
  const submit = async (e) => {
    e.preventDefault();
    setTried(true);
    const form = e.currentTarget;
    // Zorunlu olmayan kutudaki geçersiz değer (ör. yarım saat) sessiz kalmasın.
    form.querySelector("input:invalid:not([required])")?.reportValidity();
    if (busy || !form.checkValidity() || invalid) return;
    setBusy(true);
    const saved = await onSave();
    setBusy(false);
    if (saved !== false) { setAdding(false); setTried(false); }
  };
  const keys = (e) => { if (noEnter && e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); };
  return (
    <>
      <Button variant="contained" disableElevation startIcon={<AddIcon />} onClick={() => { close(); setAdding(true); }}>{add}</Button>
      <Drawer anchor="right" open={adding || Boolean(editing)}
        onClose={(_, reason) => { if (reason === "escapeKeyDown" && onEscape && !busy) onEscape(close); }} slotProps={{ paper: { sx: { width, maxWidth: "100%" } } }}>
        <Box component="form" noValidate onSubmit={submit} onKeyDown={keys} sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.75, px: 3, py: 2.25, borderBottom: "1px solid var(--line)" }}>
            {icon && <Box aria-hidden="true" sx={{ width: 40, height: 40, borderRadius: 1, bgcolor: "action.selected", color: "primary.main", display: "flex", alignItems: "center", justifyContent: "center" }}>{icon}</Box>}
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography component="h2" sx={{ fontSize: 18, fontWeight: 650, m: 0 }}>{editing ? title : add}</Typography>
              {subtitle && <Typography variant="body2" color="text.secondary">{subtitle}</Typography>}
            </Box>
            <IconButton aria-label="Kapat" disabled={busy} onClick={close}><CloseIcon fontSize="small" /></IconButton>
          </Box>
          <Box sx={{ flex: 1, overflow: "auto", p: 3, display: "flex", flexDirection: "column", gap: 2.5, "& > *": { flex: "0 0 auto !important" } }}>
            <Tried.Provider value={tried}>{children}</Tried.Provider>
            {tried && invalid && <Alert severity="error">{invalid}</Alert>}
          </Box>
          <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1, p: 2, borderTop: "1px solid var(--line)" }}>
            {extra && <Box sx={{ mr: "auto" }}>{extra}</Box>}
            <Button disabled={busy} onClick={close}>Vazgeç</Button>
            <Button type="submit" variant="contained" disableElevation disabled={busy || (Boolean(editing) && !changed)}>{label}</Button>
          </Box>
        </Box>
      </Drawer>
    </>
  );
}

// Formun altındaki liste: kalan yüksekliği kaplar, kendi içinde kayar.
export const ListPanel = ({ children }) => (
  <Box className="split single"><Paper component="section" className="panel">{children}</Paper></Box>
);

// Açılır liste (Material UI Select). Değerler metindir; görünür etiket yoksa ad ekran okuyucuya verilir.
export function Choice({ label, value, onChange, options, empty, visible, sx, disabled, required }) {
  const missing = useMissing(required, value);
  return (
    <TextField select size="small" value={String(value ?? "")} disabled={disabled} label={visible ? label : undefined} required={required} error={missing}
      helperText={missing ? "Bu alan zorunludur." : undefined} onChange={(e) => onChange(e.target.value)} sx={{ minWidth: 140, ...sx }}
      slotProps={{ select: { displayEmpty: empty != null, SelectDisplayProps: { "aria-label": label, "aria-labelledby": undefined } },
        input: visible ? { notched: true } : undefined, inputLabel: { shrink: true } }}>
      {empty != null && <MenuItem value="">{empty}</MenuItem>}
      {options.map(([v, text]) => <MenuItem key={v} value={String(v)}>{text}</MenuItem>)}
    </TextField>
  );
}

// Makinelerin bildirdiği yetenekler: "web,chrome" -> "Web, Chrome"
const CAPABILITIES = { web: "Web", android: "Android", ios: "iOS", record: "Kayıt", chrome: "Chrome", msedge: "Edge" };
export const capabilities = (platforms) => (platforms || "").split(",").map((p) => CAPABILITIES[p]).filter(Boolean).join(", ") || "—";

// Boş seçim: ortamın, o da boşsa koşan makinenin tarayıcısı.
export const BROWSER_OPTIONS = [["chrome", "Chrome"], ["msedge", "Edge"]];
export const BrowserChoice = ({ value, onChange }) => (
  <>
    <Typography variant="body2" color="text.secondary">Tarayıcı</Typography>
    <Choice label="Tarayıcı" value={value} onChange={onChange} empty="Ortama göre" options={BROWSER_OPTIONS} />
  </>
);

// Proje ve ekran süzgeci setler, planlar ve testlerde ortaktır (filters nesnesi app.js'tedir).
export function useProjectFilter(filters, projects, rows) {
  const [, redraw] = useState(0);
  const keep = (key, value) => { filters[key] = value; redraw((n) => n + 1); };
  const project = projects.some((p) => String(p.id) === String(filters.project)) ? String(filters.project) : "";
  const screens = unique(rows.filter((r) => !project || r.project_ids.includes(Number(project))).flatMap((r) => r.screens));
  const screen = screens.includes(filters.screen) ? filters.screen : "";
  const matches = (row) => (!project || row.project_ids.includes(Number(project))) && (!screen || row.screens.includes(screen));
  const controls = (
    <>
      <Choice label="Proje süzgeci" value={project} onChange={(v) => keep("project", v)} empty="Tüm projeler" options={projects.map((p) => [String(p.id), p.name])} />
      <Choice label="Ekran" value={screen} onChange={(v) => keep("screen", v)} empty="Tüm ekranlar" options={screens.map((s) => [s, s])} />
    </>
  );
  return { matches, controls };
}

export const PAGE_ROWS = 25; // sunucudaki sayfa boyu ile aynı
export const SEARCH_FROM = 10; // bundan kısa listede arama kutusu yer kaplamasın

// Bütün listelerin sayfalaması buradan çizilir; tek sayfalık listede görünmez.
export function Pager({ count, page, onChange, perPage = PAGE_ROWS }) {
  return count > perPage && (
    <TablePagination component="div" count={count} page={page} rowsPerPage={perPage} rowsPerPageOptions={[]}
      onPageChange={(_, next) => onChange(next)} labelDisplayedRows={({ from, to, count: total }) => `${from}–${to} / ${total}`}
      getItemAriaLabel={(type) => (type === "next" ? "Sonraki sayfa" : "Önceki sayfa")} sx={{ flexShrink: 0 }} />
  );
}

// Tarayıcıdaki sayfalama; "of" (süzgeç) değişince ilk sayfaya döner.
export function usePages(rows, of = "") {
  const [at, setAt] = useState({ of, page: 0 });
  const page = Math.min(at.of === of ? at.page : 0, Math.max(0, Math.ceil(rows.length / PAGE_ROWS) - 1));
  const pager = <Pager count={rows.length} page={page} onChange={(next) => setAt({ of, page: next })} />;
  return [rows.slice(page * PAGE_ROWS, (page + 1) * PAGE_ROWS), pager];
}

// columns: başlık adları; rows: { key, cells: [{ text, node }] }. Sıralama seçimi sayfa yenilense de kalır.
// search={false}: sayfanın kendi arama kutusu varsa.
export function DataTable({ id, columns, rows, empty, sorting, compare, actions, select, search = true }) {
  const [, redraw] = useState(0);
  const [wanted, setWanted] = useState("");
  const order = sorting.get(id);
  const column = order ? columns.indexOf(order.column) : -1;
  const searchable = search && rows.length > SEARCH_FROM;
  const found = searchable && wanted.trim()
    ? rows.filter((r) => lower(r.cells.map((c) => c.text).join(" ")).includes(lower(wanted.trim()))) : rows;
  const sorted = column < 0 ? found : [...found].sort((a, b) => order.direction * compare(String(a.cells[column].text), String(b.cells[column].text)));
  const sortBy = (name) => {
    sorting.set(id, { column: name, direction: order?.column === name ? -order.direction : 1 });
    redraw((n) => n + 1);
  };
  const [shown, pager] = usePages(sorted, wanted);
  if (!rows.length) return <Typography color="text.secondary" sx={{ p: 1 }}>{empty}</Typography>;
  return (
    <>
    {searchable && (
      <TextField size="small" value={wanted} onChange={(e) => setWanted(e.target.value)} placeholder="Tabloda ara"
        slotProps={{ htmlInput: { "aria-label": "Tabloda ara" } }} sx={{ flexShrink: 0 }} />
    )}
    {!found.length && <Typography color="text.secondary" sx={{ p: 1 }}>Aramaya uyan kayıt yok.</Typography>}
    <TableContainer sx={{ flex: 1, minHeight: 0 }}>
      <Table size="small" stickyHeader>
        <TableHead>
          <TableRow>
            {select && (
              <TableCell padding="checkbox">
                <Checkbox size="small" checked={found.length > 0 && found.every((r) => select.chosen.has(r.key))}
                  indeterminate={found.some((r) => select.chosen.has(r.key)) && !found.every((r) => select.chosen.has(r.key))}
                  onChange={(e) => select.mark(found.map((r) => r.key), e.target.checked)}
                  slotProps={{ input: { "aria-label": "Tümünü seç" } }} />
              </TableCell>
            )}
            {columns.map((name) => (
              <TableCell key={name} sx={{ whiteSpace: "nowrap" }}
                aria-sort={order?.column === name ? (order.direction > 0 ? "ascending" : "descending") : undefined}>
                <TableSortLabel active={order?.column === name} direction={order?.direction < 0 ? "desc" : "asc"} onClick={() => sortBy(name)}>{name}</TableSortLabel>
              </TableCell>
            ))}
            {actions && <TableCell />}
          </TableRow>
        </TableHead>
        <TableBody>
          {shown.map((row) => (
            <TableRow key={row.key} hover selected={Boolean(select?.chosen.has(row.key))}>
              {select && (
                <TableCell padding="checkbox">
                  <Checkbox size="small" checked={select.chosen.has(row.key)} onChange={(e) => select.mark([row.key], e.target.checked)}
                    slotProps={{ input: { "aria-label": `Seç: ${row.label}` } }} />
                </TableCell>
              )}
              {row.cells.map((cell, index) => <TableCell key={columns[index]}>{cell.node ?? cell.text}</TableCell>)}
              {actions && <TableCell align="right" sx={{ position: "sticky", right: 0 }}>{row.actions}</TableCell>}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
    {pager}
    </>
  );
}

// İşaret listesi; 8'den uzunsa arama ve toplu seçim çıkar.
export function Checklist({ items, chosen, onChange, row }) {
  const [search, setSearch] = useState("");
  const shown = items.filter(([, label]) => lower(label).includes(lower(search)));
  const mark = (ids, on) => onChange(on ? [...new Set([...chosen, ...ids])] : chosen.filter((c) => !ids.includes(c)));
  return (
    <Box>
      {items.length > 8 && (
        <Box sx={{ ...bar, mb: 1 }}>
          <TextField size="small" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Listede ara"
            slotProps={{ htmlInput: { "aria-label": "Listede ara" } }} />
          <Button size="small" onClick={() => mark(shown.map(([id]) => id), true)}>Görünenleri seç</Button>
          <Button size="small" onClick={() => mark(shown.map(([id]) => id), false)}>Görünenleri bırak</Button>
        </Box>
      )}
      <Box className="checklist" sx={row ? { flexDirection: "row !important", flexWrap: "wrap" } : null}>
        {shown.map(([id, label]) => (
          <FormControlLabel key={id} label={label} sx={{ m: 0 }}
            control={<Checkbox size="small" sx={{ py: 0.25 }} checked={chosen.includes(id)} onChange={(e) => mark([id], e.target.checked)} />} />
        ))}
      </Box>
    </Box>
  );
}

export function useAttempt() {
  const [problem, setProblem] = useState(null);
  const attempt = (task) => async () => {
    setProblem(null);
    try {
      await task();
      return true;
    } catch (caught) {
      setProblem(caught);
      return false;
    }
  };
  return [problem && <Message kind={problemKind(problem)} text={problem.message} onClose={() => setProblem(null)} />, attempt];
}
