import ListItem from "@mui/material/ListItem";
import List from "@mui/material/List";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";
import { DeviceSteps } from "../../components/parts.jsx";
import { Card, Muted } from "../../components/sections.jsx";
import { Choice, Header, bar, useAttempt } from "../../components/ui.jsx";

const Named = ({ label, value, onChange, grow, placeholder }) => (
  <TextField size="small" value={value} placeholder={placeholder || label} onChange={(e) => onChange(e.target.value)}
    slotProps={{ htmlInput: { "aria-label": label } }} sx={grow ? { flex: 1, minWidth: 220 } : null} />
);

// Cihaz ekranına tıklayarak adım toplanır: solda adımlar ve seçenekler, sağda cihaz.
function MobileStage({ session, secrets, api, act, openInEditor, refresh }) {
  const base = `/record/mobile/${session.id}`;
  const [screen, setScreen] = useState({ steps: session.steps, stamp: Date.now() });
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState("tap");
  const [value, setValue] = useState("");
  const [secret, setSecret] = useState("");
  const [name, setName] = useState("Kaydedilen mobil senaryo");
  const send = async (body) => {
    if (busy) return;
    setBusy(true);
    // Görüntü saklanmaz; her işlemden sonra cihazdan yeniden istenir.
    await act(async () => { const data = await api(`${base}/act`, "POST", body); setScreen({ steps: data.steps, stamp: Date.now() }); })();
    setBusy(false);
  };
  const tap = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const hidden = mode === "type" && secret;
    send({ kind: mode, x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height,
      value: mode === "tap" || hidden ? "" : value, secret: mode === "type" ? secret : "" });
  };
  const button = (text, body) => <Button size="small" variant="outlined" onClick={() => send(body)}>{text}</Button>;
  return (
    <Card title="Cihaz">
      <Muted>Ekrana tıklayın: seçili işlem cihazda uygulanır ve adım eklenir. Yalnız test verisi kullanın.</Muted>
      <Box sx={{ display: "flex", gap: 2, alignItems: "flex-start", flexWrap: "wrap-reverse" }}>
        <Box sx={{ flex: 1, minWidth: 260, display: "flex", flexDirection: "column", gap: 1.5 }}>
          <Box sx={bar}>
            <Choice label="Ekrana tıklayınca" value={mode} onChange={setMode} options={[["tap", "Tıkla"], ["type", "Yaz"], ["assert", "Doğrula"]]} />
            <Named label="Değer" placeholder="Yazılacak / beklenen metin" value={value} onChange={setValue} />
            <Choice label="Gizli değer" value={secret} onChange={setSecret} empty="Gizli değer yok" options={secrets.map((s) => [s, s])} />
          </Box>
          <Box sx={bar}>
            {button("Yukarı kaydır", { kind: "swipe", value: "up" })}{button("Aşağı kaydır", { kind: "swipe", value: "down" })}
            {button("Geri", { kind: "back" })}{button("Ekranı yenile", { kind: "refresh" })}{button("Son adımı sil", { kind: "undo" })}
          </Box>
          <List component="ol" className="steps" dense sx={{ listStyle: "decimal", pl: 3 }}>
            {screen.steps.map((s, index) => <ListItem key={index} sx={{ display: "list-item", py: 0, px: 0.5 }}>{`${s.text} ${s.target ? Object.values(s.target).join(" ") : ""} ${s.value || ""}`}</ListItem>)}
          </List>
          <Box sx={bar}>
            <Named label="Senaryo adı" value={name} onChange={setName} grow />
            <Button variant="contained" onClick={act(async () => openInEditor((await api(`${base}/finish`, "POST", { name })).case))}>Bitir ve düzenleyicide aç</Button>
            <Button onClick={act(async () => { await api(base, "DELETE"); refresh(); })}>İptal</Button>
          </Box>
        </Box>
        <Box component="img" className={busy ? "phone busy" : "phone"} alt="Cihaz ekranı" src={`/api${base}/screen?t=${screen.stamp}`} onClick={tap} />
      </Box>
    </Card>
  );
}

export default function RecordPage({ environments, projects, teamColumn, agents, local, devices, secrets, deviceNames, actions, canAdmin, api, openInEditor, refresh }) {
  const machines = [...(local ? [["", "Bu bilgisayar"]] : []), ...agents.map((a) => [a, a])];
  const [environment, setEnvironment] = useState(String(environments[0]?.id ?? ""));
  // Kaydedilen test bu projeyle açılır; son seçilen proje hazır gelir.
  const [project, setProject] = useState(() => String(projects.find((p) => p.name === localStorage.getItem("lastProject"))?.id ?? ""));
  const pickProject = (value) => {
    setProject(value);
    localStorage.setItem("lastProject", projects.find((p) => String(p.id) === value)?.name || "");
  };
  const projectName = () => projects.find((p) => String(p.id) === project)?.name || "";
  const startedFor = useRef(""); // kayıt başlarken seçili proje; sonradan değişse de o kullanılır
  const [url, setUrl] = useState("{{base_url}}");
  const [machine, setMachine] = useState(machines[0]?.[0] ?? "");
  const [device, setDevice] = useState(devices[0]?.name ?? "");
  const [recording, setRecording] = useState(null);
  const [session, setSession] = useState(null);
  const [connecting, setConnecting] = useState(false);
  const [error, act] = useAttempt();
  const here = useRef(null);

  // Açılan tarayıcıdaki kayıt bitene kadar sorulur; sayfadan ayrılınca sorulmaz.
  useEffect(() => {
    if (!recording) return undefined;
    let timer;
    const poll = async () => {
      if (!here.current?.isConnected) return;
      await act(async () => {
        const job = await api(`/record/web/${recording}`);
        if (job.status === "done") openInEditor(job.case, startedFor.current);
        else if (job.status === "failed") throw new Error(job.error);
        else timer = setTimeout(poll, 1500);
      })();
    };
    poll();
    return () => clearTimeout(timer);
  }, [recording]);

  const startWeb = act(async () => {
    setSession(null);
    startedFor.current = projectName();
    setRecording((await api("/record/web", "POST", { url, environment_id: Number(environment), target: machine })).id);
  });
  const connect = async () => {
    setConnecting(true);
    await act(async () => {
      const found = await api("/record/mobile", "POST", { device, environment_id: Number(environment) });
      setRecording(null);
      setSession({ ...found, steps: found.steps.map((s) => ({ ...s, text: actions[s.action] })) });
    })();
    setConnecting(false);
  };
  // Sunucu yalnız eylem kodunu döndürür; okunur adı burada eklenir.
  const named = async (path, method, body) => {
    const data = await api(path, method, body);
    return data?.steps ? { ...data, steps: data.steps.map((s) => ({ ...s, text: actions[s.action] })) } : data;
  };

  return (
    <Box ref={here} className="desk">
      <Header title="Kayıt ile senaryo">
        <Choice label="Ortam" value={environment} onChange={setEnvironment} options={environments.map((e) => [String(e.id), e.name])} />
      </Header>
      {error}
      <Card title="Web">
        <Box sx={bar}>
          <Choice visible label="Proje" value={project} onChange={pickProject} empty="— proje yok —"
            options={projects.map((p) => [String(p.id), teamColumn ? `${p.name} (${p.team})` : p.name])} />
          <Named label="Başlangıç adresi" value={url} onChange={setUrl} grow />
          <Choice label="Tarayıcının açılacağı makine" value={machine} onChange={setMachine} empty={local ? "Bu bilgisayar" : undefined} options={agents.map((a) => [a, a])} />
        </Box>
        <Box sx={{ ...bar, justifyContent: "space-between" }}>
          <Box sx={{ overflowWrap: "anywhere", minWidth: 0 }}>
            {url.includes("{{base_url}}") && <Muted>{"{{base_url}} = "}<b>{environments.find((e) => String(e.id) === environment)?.variables?.base_url || "tanımlı değil"}</b></Muted>}
          </Box>
          <Button variant="contained" disableElevation sx={{ ml: "auto" }} disabled={!machines.length} onClick={startWeb}>Tarayıcıyı aç ve kaydet</Button>
        </Box>
        {!machines.length && <Muted>Sunucudan başka bir bilgisayardasınız. Kendi bilgisayarınızda `tap agent --record` çalıştırın.</Muted>}
      </Card>
      <Card title="Android / iOS">
        {devices.length > 0 && (
          <Box sx={bar}>
            <Choice label="Cihaz" value={device} onChange={setDevice} options={devices.map((d) => [d.name, deviceNames[d.name]])} />
            <Button variant="contained" disabled={connecting} onClick={connect}>Cihazı bağla</Button>
          </Box>
        )}
        {!devices.length && (
          <Box>
            <Typography>Henüz cihaz yok. {canAdmin ? <Link href="#/devices">Cihaz ekle</Link> : "Yöneticiden cihaz eklemesini isteyin."}</Typography>
            <DeviceSteps />
          </Box>
        )}
      </Card>
      {recording && (
        <Card title="Kayıt sürüyor">
          <Alert severity="info">Açılan tarayıcıda işlemleri yapın; doğrulama için Alt + tıklayın. Bitince tarayıcı penceresini kapatın.</Alert>
          <Box><Button variant="outlined" onClick={act(async () => { await api(`/record/web/${recording}`, "DELETE"); refresh(); })}>İptal</Button></Box>
        </Card>
      )}
      {session && <MobileStage session={session} secrets={secrets} api={named} act={act} openInEditor={(testCase) => openInEditor(testCase, projectName())} refresh={refresh} />}
    </Box>
  );
}
