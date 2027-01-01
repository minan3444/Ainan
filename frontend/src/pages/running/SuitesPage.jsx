import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Box } from "@mui/material";
import { bar, BrowserChoice, Checklist, Choice, DataTable, FormPanel, Header, Input, ListPanel, unique, useAttempt, useProjectFilter } from "../../components/ui.jsx";

export default function SuitesPage({ suites, tests, environments, projects, targets, current, teamColumn, filters, sorting, compare,
  canDesign, canRun, onSave, onRun, onRemove }) {
  const [environment, setEnvironment] = useState(String(environments[0]?.id ?? ""));
  const [target, setTarget] = useState("");
  const [browser, setBrowser] = useState("");
  const [name, setName] = useState(current?.name || "");
  const [screen, setScreen] = useState(current?.screen || "");
  const [tag, setTag] = useState(current?.tag || "");
  const [picks, setPicks] = useState(current?.test_ids || []);
  const [product, setProduct] = useState(current?.product_id ?? null);
  const body = { name, screen, product_id: screen ? product : null, tag, test_ids: [...picks].sort((a, b) => a - b) };
  // Ekran kuralı "proje + ekran" çiftidir; aynı adlı ekranlar karışmaz.
  const key = (id, s) => (s ? JSON.stringify([id, s]) : "");
  const label = (id, s) => `${projects.find((p) => p.id === id)?.name ?? "Tüm projeler"} / ${s}`;
  const rules = new Map(tests.filter((t) => t.screen).map((t) => [key(t.project_id, t.screen), label(t.project_id, t.screen)]));
  if (screen) rules.set(key(product, screen), label(product, screen));
  const pickRule = (value) => {
    const [id, s] = value ? JSON.parse(value) : [null, ""];
    setProduct(id);
    setScreen(s);
  };
  const [initial] = useState(() => JSON.stringify(body));
  const [error, attempt] = useAttempt();
  const close = () => {
    if (current) { location.hash = "#/suites"; return; }
    setName(""); setScreen(""); setTag(""); setPicks([]); setProduct(null);
  };
  const by = useProjectFilter(filters, projects, suites);

  const rows = suites.filter(by.matches).map((s) => ({
    key: s.id,
    cells: [
      { text: s.name, node: <Link href={`#/suites/${s.id}`} underline="hover">{s.name}</Link> },
      ...(teamColumn ? [{ text: s.team }] : []),
      { text: [s.screen && `ekran: ${label(s.product_id, s.screen)}`, s.tag && `etiket: ${s.tag}`].filter(Boolean).join(", ") || "elle seçim" },
      { text: s.count },
    ],
    actions: (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        {canRun && <Button size="small" variant="outlined" onClick={attempt(() => onRun(s.id, Number(environment), target, browser))}>Çalıştır</Button>}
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
        <BrowserChoice value={browser} onChange={setBrowser} />
        {canDesign && (
        <FormPanel add="Yeni set" title={`Seti düzenle: ${current?.name}`} editing={current} onClose={close} width={760} noEnter
          label="Seti kaydet" changed={JSON.stringify(body) !== initial} onSave={attempt(() => onSave(body))}>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", alignItems: "start" }}>
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Input required label="Set adı" value={name} onChange={setName} />
              <Choice visible label="Ekrandaki tüm testler" value={key(product, screen)} onChange={pickRule} empty="—"
                options={[...rules].sort((a, b) => a[1].localeCompare(b[1], "tr"))} />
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
      </Header>
      {error}
      <ListPanel>
        <Box sx={bar}>{by.controls}</Box>
        <DataTable id="suites" columns={["Set", ...(teamColumn ? ["Ekip"] : []), "Kural", "Test"]} rows={rows} actions
          sorting={sorting} compare={compare} empty={suites.length ? "Süzgece uyan set yok." : "Henüz set yok."} />
      </ListPanel>
    </>
  );
}
