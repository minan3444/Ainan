import CloseIcon from "@mui/icons-material/Close";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { FilePick } from "./parts.jsx";
import { Muted } from "./sections.jsx";

const LABEL = "satir_adi"; // sunucudaki ROW_NAME

// İlk satır başlıklar, ilk sütun satır adı.
function toGrid(rows) {
  const names = rows.length ? Object.keys(rows[0]).filter((n) => n !== LABEL) : ["", ""];
  return [["", ...names], ...(rows.length ? rows.map((r) => [String(r[LABEL] ?? ""), ...names.map((n) => String(r[n] ?? ""))]) : [["", ...names.map(() => "")]])];
}

// Tamamen boş satır ve sütun sayılmaz. Aynı adlı sütun sessizce birleşmesin: sunucu "geçersiz ad" der.
function toRows(grid) {
  const [head, ...body] = grid;
  const filled = body.filter((row) => row.some((cell) => cell.trim()));
  const columns = head.map((name, c) => c).filter((c) => c > 0 && (head[c].trim() || filled.some((row) => row[c].trim())));
  if (!filled.length || !columns.length) return null;
  const names = columns.map((c, i) => (columns.slice(0, i).some((other) => head[other].trim() === head[c].trim()) ? `${head[c].trim()} (tekrar)` : head[c].trim()));
  const labelled = filled.some((row) => row[0].trim());
  return filled.map((row) => Object.fromEntries([...(labelled ? [[LABEL, row[0].trim()]] : []), ...columns.map((c, i) => [names[i], row[c].trim()])]));
}

const split = (text, separators = true) => {
  const lines = text.replace(/^\uFEFF/, "").replace(/\r/g, "").split("\n");
  while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
  return lines.map((line) => line.split(!separators || line.includes("\t") ? "\t" : ";"));
};

// memory: sekme değişip geri dönülünce henüz satıra dönüşmemiş hücreler (ör. yalnız başlıklar) kalsın.
export default function DataGrid({ rows, onChange, readOnly, memory }) {
  const [grid, setGrid] = useState(() => memory?.grid || toGrid(rows || []));
  const change = (next) => { if (memory) memory.grid = next; setGrid(next); onChange(toRows(next)); };
  const width = grid[0].length;

  // Excel'den birden çok hücre yapıştırma: tıklanan kutudan sağa ve aşağı doldurur.
  const paste = (r, c) => (e) => {
    const block = split(e.clipboardData.getData("text"), r === 0); // veri hücresinde ";" değerin parçasıdır
    if (block.length < 2 && (block[0]?.length || 0) < 2) return;
    e.preventDefault();
    const columns = Math.max(width, c + Math.max(...block.map((line) => line.length)));
    const next = Array.from({ length: Math.max(grid.length, r + block.length) }, (_, i) =>
      Array.from({ length: columns }, (_, j) => block[i - r]?.[j - c] ?? grid[i]?.[j] ?? ""));
    change(next);
  };

  // CSV: ilk satır sütun adları; ayraç ; , veya sekme. "satir_adi" sütunu satır adıdır.
  const load = async (e) => {
    if (!e.target.files[0]) return;
    let content = await e.target.files[0].text();
    const head = content.split("\n")[0];
    if (!head.includes(";") && !head.includes("\t")) content = content.replace(/,/g, ";"); // basit CSV (tırnaksız)
    const [names, ...values] = split(content);
    if (!names || !values.length) return;
    const at = names.findIndex((n) => n.trim() === LABEL);
    const line = (cells, label) => [label, ...names.map((_, i) => cells[i] ?? "").filter((_, i) => i !== at)];
    change([line(names, ""), ...values.map((cells) => line(cells, cells[at] ?? ""))]); // aynı adlı sütun kaybolmaz
    e.target.value = "";
  };

  const cell = (r, c, label, placeholder) => (
    <TextField size="small" value={grid[r][c]} placeholder={placeholder} onPaste={readOnly ? undefined : paste(r, c)}
      onChange={(e) => change(grid.map((row, i) => (i === r ? row.map((v, j) => (j === c ? e.target.value : v)) : row)))}
      slotProps={{ htmlInput: { "aria-label": label, spellCheck: false, readOnly } }}
      sx={{ width: 180, "& input": { fontWeight: r === 0 ? 700 : 400 } }} />
  );
  const remove = (label, task) => !readOnly && <IconButton size="small" aria-label={label} title={label} onClick={task}><CloseIcon fontSize="small" /></IconButton>;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
      <Box sx={{ maxWidth: "100%", overflow: "auto", pb: 0.5 }}>
        {grid.map((row, r) => (
          <Box key={r} sx={{ display: "flex", gap: 0.5, mb: 0.5, alignItems: "center" }}>
            {r === 0 ? <Box sx={{ width: 180, flexShrink: 0 }}><Muted>Satır adı (isteğe bağlı)</Muted></Box>
              : cell(r, 0, `${r}. satır adı`, `${r}. satır`)}
            {row.slice(1).map((_, i) => (
              <Box key={i} sx={{ display: "flex", alignItems: "center", flexShrink: 0, width: 214 }}>
                {r === 0 ? cell(0, i + 1, `${i + 1}. sütun adı`, "sütun adı") : cell(r, i + 1, `${r}. satır ${i + 1}. sütun`)}
                {r === 0 && width > 2 && remove(`${i + 1}. sütunu sil`, () => change(grid.map((line) => line.filter((v, j) => j !== i + 1))))}
              </Box>
            ))}
            {r > 0 && grid.length > 2 && remove(`${r}. satırı sil`, () => change(grid.filter((line, i) => i !== r)))}
          </Box>
        ))}
      </Box>
      {!readOnly && (
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
          <Button size="small" variant="outlined" onClick={() => change([...grid, grid[0].map(() => "")])}>+ Satır</Button>
          <Button size="small" variant="outlined" onClick={() => change(grid.map((line) => [...line, ""]))}>+ Sütun</Button>
          <FilePick label="CSV dosyası" accept=".csv,.txt" onChange={load}>CSV dosyasından yükle</FilePick>
        </Box>
      )}
      <Muted>{"Her satır ayrı koşum olur. Adımlarda {{sütun adı}} yazın. Excel'den kopyaladığınızı ilk sütun adı kutusuna yapıştırabilirsiniz. Parola yazmayın; {{secret:ad}} kullanın."}</Muted>
    </Box>
  );
}
