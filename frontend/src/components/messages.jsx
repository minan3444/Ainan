// Kullanıcıya gösterilen bütün açılır mesajlar buradan yönetilir: Tamam (bilgi) ve Evet / Hayır (onay).
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import { useState } from "react";

const KINDS = { error: "Hata", validation: "Kontrol edin", warning: "Uyarı", info: "Bilgi", success: "Başarılı" };

// onClose verilmezse pencere kendi kendine kapanır.
export function Message({ kind = "info", text, onClose }) {
  const [open, setOpen] = useState(true);
  const close = () => (onClose ? onClose() : setOpen(false));
  return (
    <Dialog open={open} onClose={close} maxWidth="xs" fullWidth>
      <DialogTitle>{KINDS[kind]}</DialogTitle>
      <DialogContent><Alert severity={kind === "validation" ? "warning" : kind} role="status">{text}</Alert></DialogContent>
      <DialogActions><Button autoFocus variant="contained" onClick={close}>Tamam</Button></DialogActions>
    </Dialog>
  );
}

// Sunucunun alan denetimi (422) "Kontrol edin", diğerleri "Hata" başlığıyla gösterilir.
export const problemKind = (problem) => (problem.status === 422 ? "validation" : "error");

// Geri alınamayan işlemlerden önce sorulur; varsayılan odak "Hayır"dadır.
export const ConfirmDialog = ({ message, onClose }) => (
  <Dialog open onClose={() => onClose(false)} maxWidth="xs" fullWidth>
    <DialogTitle>Emin misiniz?</DialogTitle>
    <DialogContent><DialogContentText>{message}</DialogContentText></DialogContent>
    <DialogActions>
      <Button autoFocus onClick={() => onClose(false)}>Hayır</Button>
      <Button variant="contained" color="error" onClick={() => onClose(true)}>Evet</Button>
    </DialogActions>
  </Dialog>
);
