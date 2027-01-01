import DeleteIcon from "@mui/icons-material/DeleteOutlined";
import EditIcon from "@mui/icons-material/EditOutlined";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { CardTitle, DataTable } from "../../components/ui.jsx";
export { FormPanel as Editor, Input } from "../../components/ui.jsx";
import { Message, problemKind } from "../../components/messages.jsx";

// Görünür etiketi olmayan giriş kutusu: adı ekran okuyucuya aria-label ile verilir.
export const Field = ({ label, value, onChange, placeholder, type, grow }) => (
  <TextField size="small" type={type || "text"} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder || label}
    autoComplete={type === "password" ? "new-password" : "off"} slotProps={{ htmlInput: { "aria-label": label } }} sx={grow ? { flex: 1, minWidth: 220 } : null} />
);

// Sayfanın tek bildirim alanı: başarı iletisi ya da sunucunun hata metni.
export function useNotice() {
  const [notice, setNotice] = useState(null);
  const act = (task, success) => async () => {
    setNotice(null);
    try {
      await task();
      if (success) setNotice(["success", success]);
      return true;
    } catch (error) {
      setNotice([problemKind(error), error.message]);
      return false; // form paneli açık kalır
    }
  };
  return [notice && <Message kind={notice[0]} text={notice[1]} onClose={() => setNotice(null)} />, act];
}

export function Plain({ columns, children }) {
  return (
    <Table size="small">
      <TableHead><TableRow>{columns.map((c, i) => <TableCell key={i}>{c}</TableCell>)}</TableRow></TableHead>
      <TableBody>{children}</TableBody>
    </Table>
  );
}

// Her bölüm aynı kalıptadır: başlık ve ekle düğmesi, altta tablo; form sağdan açılan paneldedir.
export const fields = { display: "flex", flexWrap: "wrap", gap: 2, alignItems: "flex-start" };
export const rowActions = { display: "flex", gap: 1, justifyContent: "flex-end" };

export function useList(initial, path, api) {
  const [items, setItems] = useState(initial);
  return [items, async () => setItems(await api(path))];
}

export function SectionHead({ title, description, children }) {
  return (
    <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
      <Box sx={{ flex: "1 1 300px" }}>
        <Typography component="h2" sx={{ fontSize: 20, fontWeight: 650, m: 0 }}>{title}</Typography>
        <Typography variant="body2" color="text.secondary">{description}</Typography>
      </Box>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>{children}</Box>
    </Box>
  );
}

export const Edit = ({ label, onClick }) => (
  <Tooltip title="Düzenle"><IconButton size="small" aria-label={`${label} düzenle`} onClick={onClick}><EditIcon fontSize="small" /></IconButton></Tooltip>
);
export const Remove = ({ label, onClick }) => (
  <Tooltip title="Sil"><IconButton size="small" aria-label={label} onClick={onClick} sx={{ "&:hover": { color: "error.main" } }}><DeleteIcon fontSize="small" /></IconButton></Tooltip>
);

const surface = { p: 2, display: "flex", flexDirection: "column", gap: 1.5, flexShrink: 0, overflow: "auto", border: "1px solid var(--line)", borderRadius: "14px", boxShadow: "none" };
const columnHeads = { "& th": { fontSize: 12, textTransform: "none", letterSpacing: 0 } };

// title yalnız bir bölümde birden çok liste varsa verilir; tek listede bölüm başlığı yeter.
export const Listing = ({ title, hint, ...table }) => (
  <Paper sx={{ ...surface, ...columnHeads }}>
    {title && <CardTitle>{title}</CardTitle>}
    {hint}
    <DataTable actions {...table} />
  </Paper>
);
