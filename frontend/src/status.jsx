import Chip from "@mui/material/Chip";

const STATUS = {
  passed: ["Geçti", "success"], failed: ["Kaldı", "error"], error: ["Hata", "error"],
  queued: ["Sırada", "default"], running: ["Koşuyor", "warning"], cancelled: ["İptal", "default"],
};

export const statusText = (status) => STATUS[status]?.[0] || status;
export const StatusChip = ({ status, ...rest }) => (
  <Chip size="small" variant="outlined" color={STATUS[status]?.[1] || "default"} label={statusText(status)} {...rest} />
);
