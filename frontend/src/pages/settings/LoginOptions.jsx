import FormControlLabel from "@mui/material/FormControlLabel";
import Switch from "@mui/material/Switch";
import { useState } from "react";
import { Card, Muted } from "../../components/sections.jsx";

export default function LoginOptions({ "login-options": saved, api, act }) {
  const [remember, setRemember] = useState(saved.remember);
  const change = (on) => act(async () => {
    await api("/login-options", "PUT", { remember: on });
    setRemember(on);
  }, on ? '"Beni hatırla" açıldı.' : '"Beni hatırla" kapatıldı.')();
  return (
    <Card title="Giriş ekranı">
      <FormControlLabel label={'"Beni hatırla" seçeneği'}
        control={<Switch checked={remember} onChange={(e) => change(e.target.checked)} />} />
      <Muted>Açıkken kullanıcı isterse kullanıcı adı dolu gelir ve tarayıcı kapansa da en çok 8 saat oturumu açık kalır. Parola saklanmaz.</Muted>
    </Card>
  );
}
