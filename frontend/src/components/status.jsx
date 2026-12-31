import Chip from "@mui/material/Chip";

const STATUS = {
  passed: ["Geçti", "success"], failed: ["Kaldı", "error"], error: ["Hata", "error"],
  queued: ["Sırada", "default"], running: ["Koşuyor", "warning"], cancelling: ["İptal ediliyor", "warning"], cancelled: ["İptal", "default"],
};

// review: yedek seçiciyle geçti, henüz kimse onaylamadı
export const statusText = (status, review) => (review ? "Geçti · kontrol edilmeli" : STATUS[status]?.[0] || status);
export const StatusChip = ({ status, review, ...rest }) => (
  <Chip size="small" variant="outlined" color={review ? "warning" : STATUS[status]?.[1] || "default"} label={statusText(status, review)} {...rest} />
);
