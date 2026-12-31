import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import FormControlLabel from "@mui/material/FormControlLabel";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import { useState } from "react";
import { Card, Muted } from "../../components/sections.jsx";
import { bar } from "../../components/ui.jsx";
import { Field } from "./common.jsx";

export const Appearance = ({ theme, onTheme }) => (
  <Card title="Görünüm">
    <Muted>Seçim bu tarayıcıda saklanır. Giriş sayfası her zaman koyudur.</Muted>
    <RadioGroup row name="theme" value={theme} onChange={(e) => onTheme(e.target.value)}>
      <FormControlLabel value="dark" control={<Radio />} label="Karanlık tema" />
      <FormControlLabel value="light" control={<Radio />} label="Aydınlık tema" />
    </RadioGroup>
  </Card>
);

export function Password({ api, act }) {
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const change = act(async () => {
    await api("/password", "POST", { old, new: next });
    setOld("");
    setNext("");
  }, "Parola değiştirildi");
  return (
    <Card title="Parolamı değiştir">
      <Box sx={bar}>
        <Field label="Mevcut parola" type="password" value={old} onChange={setOld} />
        <Field label="Yeni parola (en az 12 karakter)" type="password" value={next} onChange={setNext} grow />
        <Button variant="contained" onClick={change}>Parolayı değiştir</Button>
      </Box>
    </Card>
  );
}
