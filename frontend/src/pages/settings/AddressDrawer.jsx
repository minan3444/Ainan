// Sağdan açılan panel: ekleme ve düzenleme aynı form, tek adres.
import CloseIcon from "@mui/icons-material/Close";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";

export const KINDS = { test: "Test edilen site", integration: "Entegrasyon sunucusu" };

export default function AddressDrawer({ item, busy, setBusy, onClose, onSave }) {
  const [address, setAddress] = useState(item.host || "");
  const [kind, setKind] = useState(item.kind || ""); // yeni kayıtta bilerek boş: kullanıcı seçer
  const [note, setNote] = useState(item.note || "");
  const [error, setError] = useState("");
  const [tried, setTried] = useState(false);
  const editing = Boolean(item.id);
  const addressProblem = !address.trim() ? "Adres zorunludur." : /\s/.test(address.trim()) ? "Adreste boşluk olamaz." : "";
  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setTried(true);
    if (addressProblem || !kind) return;
    setBusy(true);
    try {
      await onSave({ id: item.id, kind, address: address.trim(), note: note.trim() }); // adres kurallarını sunucu denetler
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Box component="form" onSubmit={submit} noValidate sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1, p: 3, pb: 2, borderBottom: "1px solid var(--line)" }}>
        <Box sx={{ flex: 1 }}>
          <Typography component="h2" sx={{ fontSize: 18, fontWeight: 650, m: 0 }}>{editing ? "Adresi düzenle" : "Yeni adres ekle"}</Typography>
          <Typography variant="body2" color="text.secondary">{editing ? "Değişiklik hemen geçerli olur." : "Eklediğiniz adres hemen kullanılabilir olur."}</Typography>
        </Box>
        <IconButton aria-label="Kapat" disabled={busy} onClick={onClose}><CloseIcon fontSize="small" /></IconButton>
      </Box>
      <Box sx={{ flex: 1, overflow: "auto", p: 3, display: "flex", flexDirection: "column", gap: 3 }}>
        {error && <Alert severity="error">{error}</Alert>}
        <TextField autoFocus fullWidth required size="small" label="Adres" placeholder="test.kurum.local" value={address}
          onChange={(e) => setAddress(e.target.value)} error={tried && Boolean(addressProblem)} helperText={tried ? addressProblem : ""} />
        <TextField select fullWidth required size="small" label="Tür" value={kind} onChange={(e) => setKind(e.target.value)}
          error={tried && !kind} helperText={tried && !kind ? "Tür seçin." : ""}>
          {Object.entries(KINDS).map(([key, label]) => <MenuItem key={key} value={key}>{label}</MenuItem>)}
        </TextField>
        <TextField fullWidth size="small" label="Açıklama" value={note} onChange={(e) => setNote(e.target.value)}
          slotProps={{ htmlInput: { maxLength: 200 } }} />
      </Box>
      <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1, p: 2, borderTop: "1px solid var(--line)" }}>
        <Button disabled={busy} onClick={onClose}>Vazgeç</Button>
        <Button type="submit" variant="contained" disableElevation disabled={busy}>
          {editing ? "Değişikliği kaydet" : "Adres ekle"}
        </Button>
      </Box>
    </Box>
  );
}
