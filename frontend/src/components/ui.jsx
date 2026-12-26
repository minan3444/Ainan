// Sayfaların ortak parçaları: başlık, yerel seçim kutusu, sıralanabilir tablo, işaret listesi, iki sütun.
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TableSortLabel from "@mui/material/TableSortLabel";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Message, problemKind } from "./messages.jsx";

export const bar = { display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" };
export const byName = (a, b) => a.localeCompare(b, "tr");
export const unique = (values) => [...new Set(values.filter(Boolean))].sort(byName);
const lower = (text) => text.toLocaleLowerCase("tr");

export function Header({ title, children }) {
  return (
    <Box className="head" sx={{ ...bar, justifyContent: "space-between", m: 0 }}>
      <Typography component="h1" sx={{ fontSize: 22, fontWeight: 650 }}>{title}</Typography>
      <Box sx={bar}>{children}</Box>
    </Box>
  );
}

// Yerel <select>: klavye, telefon ve ekran okuyucu davranışı tarayıcınınki olur.
export function Choice({ label, value, onChange, options, empty, visible, sx, disabled }) {
  return (
    <TextField select size="small" value={value} disabled={disabled} label={visible ? label : undefined} onChange={(e) => onChange(e.target.value)}
      slotProps={{ select: { native: true }, htmlInput: { "aria-label": label }, inputLabel: { shrink: true } }} sx={{ minWidth: 140, ...sx }}>
      {empty != null && <option value="">{empty}</option>}
      {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
    </TextField>
  );
}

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

// columns: başlık adları; rows: { key, cells: [{ text, node }] }. Sıralama seçimi sayfa yenilense de kalır.
export function DataTable({ id, columns, rows, empty, sorting, compare, actions, select }) {
  const [, redraw] = useState(0);
  const order = sorting.get(id);
  const column = order ? columns.indexOf(order.column) : -1;
  const sorted = column < 0 ? rows : [...rows].sort((a, b) => order.direction * compare(String(a.cells[column].text), String(b.cells[column].text)));
  const sortBy = (name) => {
    sorting.set(id, { column: name, direction: order?.column === name ? -order.direction : 1 });
    redraw((n) => n + 1);
  };
  if (!rows.length) return <Typography color="text.secondary" sx={{ p: 1 }}>{empty}</Typography>;
  return (
    <TableContainer sx={{ flex: 1, minHeight: 0 }}>
      <Table size="small" stickyHeader>
        <TableHead>
          <TableRow>
            {select && (
              <TableCell padding="checkbox">
                <Checkbox size="small" checked={rows.every((r) => select.chosen.has(r.key))}
                  indeterminate={rows.some((r) => select.chosen.has(r.key)) && !rows.every((r) => select.chosen.has(r.key))}
                  onChange={(e) => select.mark(rows.map((r) => r.key), e.target.checked)}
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
          {sorted.map((row) => (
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
    } catch (caught) {
      setProblem(caught);
    }
  };
  return [problem && <Message kind={problemKind(problem)} text={problem.message} onClose={() => setProblem(null)} />, attempt];
}

// Liste solda, form sağda; sayfa kaymaz, uzun içerik kendi panelinde kayar.
export function Split({ left, title, form, submit }) {
  return (
    <div className={title ? "split" : "split single"}>
      <Paper component="section" className="panel">{left}</Paper>
      {title && (
        <Paper component="section" className="panel">
          <h2>{title}</h2>
          <div className="scroll"><Box sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 1 }}>{form}</Box></div>
          <div className="actions foot">{submit}</div>
        </Paper>
      )}
    </div>
  );
}
