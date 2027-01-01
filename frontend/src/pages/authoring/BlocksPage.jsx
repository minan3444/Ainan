import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import StepsEditor from "../../components/StepsEditor.jsx";
import { Card } from "../../components/sections.jsx";
import { DataTable, FormPanel, Header, Input, useAttempt } from "../../components/ui.jsx";

// Adım düzenleyicisi test düzenleyiciyle ortaktır.
export default function BlocksPage({ blocks, current, steps, kit, api, teamColumn, sorting, compare, canDesign, onSave }) {
  const [name, setName] = useState(current?.name || "");
  const [error, attempt] = useAttempt();
  const close = () => {
    if (current) { location.hash = "#/blocks"; return; }
    setName(""); steps.splice(0);
  };
  const rows = blocks.map((b) => ({
    key: b.id,
    cells: [
      { text: b.name, node: <Link href={`#/blocks/${b.id}`} underline="hover">{b.name}</Link> },
      ...(teamColumn ? [{ text: b.team }] : []),
      { text: b.steps.length },
    ],
  }));
  return (
    <>
      <Header title="Ortak adımlar">
        {canDesign && (
          <FormPanel add="Yeni blok" title={`Bloğu düzenle: ${current?.name}`} editing={current} onClose={close} width={1000} noEnter
            label="Bloğu kaydet" onSave={attempt(() => onSave(name, steps))}>
            <Input required label="Blok adı" placeholder="ör. Giriş yap" value={name} onChange={setName} />
            <StepsEditor steps={steps} blocks={[]} readOnly={false} kit={kit} api={api} />
          </FormPanel>
        )}
      </Header>
      <Typography color="text.secondary">
        Sık tekrarlanan adımları bir kez yazın; senaryolarda "Ortak adım kullan" ile çağırın. Bloğu değiştirince kullanan tüm senaryolar güncellenir.
      </Typography>
      {error}
      <Card title="Bloklar">
        <DataTable id="blocks" columns={["Blok", ...(teamColumn ? ["Ekip"] : []), "Adım sayısı"]} rows={rows} sorting={sorting} compare={compare} empty="Henüz blok yok." />
      </Card>
    </>
  );
}
