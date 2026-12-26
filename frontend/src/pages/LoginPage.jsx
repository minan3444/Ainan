// Giriş formu; arkadaki uzay sahnesini app.js çizer.
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useAttempt } from "../components/ui.jsx";

export default function LoginPage({ api, onSignedIn }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, attempt] = useAttempt();
  const submit = (event) => {
    event.preventDefault();
    attempt(async () => { await api("/login", "POST", { username, password }); onSignedIn(); })();
  };
  const input = (label, name, value, onChange, type, autoComplete) => (
    <TextField size="small" required name={name} type={type} autoComplete={autoComplete} placeholder={label} value={value}
      onChange={(e) => onChange(e.target.value)} slotProps={{ htmlInput: { "aria-label": label } }} />
  );
  return (
    <Paper component="form" className="login" onSubmit={submit}
      sx={{ bgcolor: "var(--panel)", backgroundImage: "none", border: "1px solid var(--line)", borderRadius: "20px" }}>
      <h1><img src="logo.jpg" alt="Ainan: Automation in Adaptive Navigation" /></h1>
      <Typography variant="body2" color="text.secondary">Test otomasyon platformu</Typography>
      {input("Kullanıcı adı", "username", username, setUsername, "text", "username")}
      {input("Parola", "password", password, setPassword, "password", "current-password")}
      <Button type="submit" variant="contained" size="large">Giriş yap</Button>
      {error}
    </Paper>
  );
}
