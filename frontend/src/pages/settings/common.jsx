import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { Card } from "../../components/sections.jsx";
import { bar, DataTable, FormPanel } from "../../components/ui.jsx";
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
    } catch (error) {
      setNotice([problemKind(error), error.message]);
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

// Her bölüm aynı kalıptadır: üstte açılır form, altta tablo; satırdaki "Düzenle" kaydı forma getirir.
export const Input = ({ label, value, onChange, ...rest }) => (
  <TextField size="small" label={label} value={value} onChange={(e) => onChange(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} sx={{ flex: "1 1 220px" }} {...rest} />
);
export const fields = { display: "flex", flexWrap: "wrap", gap: 2, alignItems: "flex-start" };
export const rowActions = { display: "flex", gap: 1, justifyContent: "flex-end" };

export function useList(initial, path, api) {
  const [items, setItems] = useState(initial);
  return [items, async () => setItems(await api(path))];
}

export function Editor({ title, editing, onCancel, label, ready, onSave, children }) {
  return (
    <FormPanel title={title} collapsed={!editing} submit={
      <Box sx={bar}>
        <Button variant="contained" disabled={!ready} onClick={onSave}>{label}</Button>
        {editing && <Button onClick={onCancel}>Vazgeç</Button>}
      </Box>}>
      <Box sx={fields}>{children}</Box>
    </FormPanel>
  );
}

export const Edit = ({ label, onClick }) => <Button size="small" variant="outlined" aria-label={`${label} düzenle`} onClick={onClick}>Düzenle</Button>;
export const Remove = ({ label, onClick }) => <Button size="small" color="error" aria-label={label} onClick={onClick}>Sil</Button>;

export const Listing = ({ title, hint, ...table }) => (
  <Card title={title}>
    {hint}
    <DataTable actions {...table} />
  </Card>
);
