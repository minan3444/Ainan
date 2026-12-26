import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Box } from "@mui/material";
import { Checklist, Choice, DataTable, FormPanel, Header, ListPanel, bar, unique, useAttempt, useProjectFilter } from "../components/ui.jsx";

export default function SuitesPage({ suites, tests, environments, projects, targets, current, teamColumn, filters, sorting, compare,
  canDesign, canRun, onSave, onRun, onRemove }) {
  const [environment, setEnvironment] = useState(String(environments[0]?.id ?? ""));
  const [target, setTarget] = useState("");
  const [name, setName] = useState(current?.name || "");
  const [screen, setScreen] = useState(current?.screen || "");
  const [tag, setTag] = useState(current?.tag || "");
  const [picks, setPicks] = useState(current?.test_ids || []);
  const body = { name, screen, tag, test_ids: [...picks].sort((a, b) => a - b) };
  const [initial] = useState(() => JSON.stringify(body));
  const [error, attempt] = useAttempt();
  const by = useProjectFilter(filters, projects, suites);

  const rows = suites.filter(by.matches).map((s) => ({
    key: s.id,
    cells: [
      { text: s.name, node: <Link href={`#/suites/${s.id}`} underline="hover">{s.name}</Link> },
      ...(teamColumn ? [{ text: s.team }] : []),
      { text: [s.screen && `ekran: ${s.screen}`, s.tag && `etiket: ${s.tag}`].filter(Boolean).join(", ") || "elle seçim" },
      { text: s.count },
    ],
    actions: (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        {canRun && <Button size="small" variant="outlined" onClick={attempt(() => onRun(s.id, Number(environment), target))}>Çalıştır</Button>}
        {canDesign && <Button size="small" color="error" onClick={attempt(() => onRemove(s))}>Sil</Button>}
      </Box>
    ),
  }));

  return (
    <>
      <Header title="Test setleri">
        <Typography variant="body2" color="text.secondary">Ortam</Typography>
        <Choice label="Ortam" value={environment} onChange={setEnvironment} options={environments.map((e) => [String(e.id), e.name])} />
        <Typography variant="body2" color="text.secondary">Makine</Typography>
        <Choice label="Makine" value={target} onChange={setTarget} empty="Herhangi biri" options={targets.map((t) => [t, t])} />
        {current && <Button variant="outlined" href="#/suites">Yeni set</Button>}
      </Header>
      {error}
      {canDesign && (
        <FormPanel title={current ? `Seti düzenle: ${current.name}` : "Yeni set"}
          submit={<Button variant="contained" disabled={JSON.stringify(body) === initial} onClick={attempt(() => onSave(body))}>Seti kaydet</Button>}>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", alignItems: "start" }}>
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <TextField size="small" label="Set adı" value={name} onChange={(e) => setName(e.target.value)} />
              <Choice visible label="Ekrandaki tüm testler" value={screen} onChange={setScreen} empty="—" options={unique(tests.map((t) => t.screen)).map((s) => [s, s])} />
              <Choice visible label="Etiketi taşıyan testler" value={tag} onChange={setTag} empty="—" options={unique(tests.flatMap((t) => t.tags)).map((t) => [t, t])} />
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Ayrıca elle ekle:</Typography>
              {tests.length ? <Checklist items={tests.map((t) => [t.id, [t.project, t.screen, t.name].filter(Boolean).join(" / ")])} chosen={picks} onChange={setPicks} />
                : <Typography variant="body2">Henüz test yok. Önce Testler sayfasında test oluşturun.</Typography>}
            </Box>
          </Box>
        </FormPanel>
      )}
      <ListPanel>
        <Box sx={bar}>{by.controls}</Box>
        <DataTable id="suites" columns={["Set", ...(teamColumn ? ["Ekip"] : []), "Kural", "Test"]} rows={rows} actions
          sorting={sorting} compare={compare} empty={suites.length ? "Süzgece uyan set yok." : "Henüz set yok."} />
      </ListPanel>
    </>
  );
}
