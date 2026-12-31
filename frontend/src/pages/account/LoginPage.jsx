// Giriş formu; arkadaki uzay sahnesini app.js çizer.
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useAttempt } from "../../components/ui.jsx";

function Panel({ note, onSubmit, children }) {
  return (
    <Paper component="form" className="login" onSubmit={onSubmit}
      sx={{ bgcolor: "var(--panel)", backgroundImage: "none", border: "1px solid var(--line)", borderRadius: "20px" }}>
      <h1><img src="logo.jpg" alt="Ainan: Automation in Adaptive Navigation" /></h1>
      <Typography variant="body2" color="text.secondary">{note}</Typography>
      {children}
    </Paper>
  );
}

const input = (label, name, value, onChange, type, autoComplete) => (
  <TextField size="small" required name={name} type={type} autoComplete={autoComplete} placeholder={label} value={value}
    onChange={(e) => onChange(e.target.value)} slotProps={{ htmlInput: { "aria-label": label } }} />
);

export function NewPasswordPage({ api, onSignedIn, onLogout }) {
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, attempt] = useAttempt();
  const submit = (event) => {
    event.preventDefault();
    attempt(async () => {
      if (next !== again) throw Object.assign(new Error("Yeni parolalar aynı değil"), { status: 422 });
      await api("/password", "POST", { old, new: next });
      onSignedIn();
    })();
  };
  return (
    <Panel note="Devam etmeden önce kendi parolanızı belirleyin." onSubmit={submit}>
      {input("Mevcut parola", "old", old, setOld, "password", "current-password")}
      {input("Yeni parola (en az 12 karakter)", "new", next, setNext, "password", "new-password")}
      {input("Yeni parola (tekrar)", "again", again, setAgain, "password", "new-password")}
      <Button type="submit" variant="contained" size="large">Kaydet ve devam et</Button>
      <Button size="small" onClick={onLogout}>Çıkış</Button>
      {error}
    </Panel>
  );
}

export default function LoginPage({ api, onSignedIn }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, attempt] = useAttempt();
  const submit = (event) => {
    event.preventDefault();
    attempt(async () => { await api("/login", "POST", { username, password }); onSignedIn(); })();
  };
  return (
    <Panel note="Test otomasyon platformu" onSubmit={submit}>
      {input("Kullanıcı adı", "username", username, setUsername, "text", "username")}
      {input("Parola", "password", password, setPassword, "password", "current-password")}
      <Button type="submit" variant="contained" size="large">Giriş yap</Button>
      {error}
    </Panel>
  );
}
