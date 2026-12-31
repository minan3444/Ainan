// "Kayıt ile doldur": tarayıcıda yapılanlar açık testin adımlarına eklenir (kayıt ekranının web kaydıyla aynı uç).
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import { useEffect, useRef, useState } from "react";
import { useAttempt } from "./ui.jsx";

export function useRecordFill({ environment, projectId, api, onSteps, here }) {
  const [key, setKey] = useState(null); // süren kayıt
  const [starting, setStarting] = useState(false);
  const [error, attempt] = useAttempt();
  const done = useRef(onSteps);
  done.current = onSteps;

  // Pencere kapanana kadar sorulur. Editörden çıkılır veya vazgeçilirse sunucudaki kayıt da bırakılır;
  // yoksa yeni kayıt "süren bir kayıt var" diye başlamaz.
  useEffect(() => {
    if (!key) return undefined;
    let timer;
    let alive = true;
    let finished = false;
    const poll = attempt(async () => {
      if (!here.current?.isConnected) return setKey(null); // başka ekrana geçildi (editör bellekte kalır)
      let job;
      try {
        job = await api(`/record/web/${key}`);
      } catch (problem) {
        if (!alive) return undefined;
        if (problem.status && problem.status < 500) { finished = true; setKey(null); throw problem; }
        timer = setTimeout(poll, 3000); // bağlantı anlık kesildi: kayıt sürüyor
        return undefined;
      }
      if (!alive) return undefined;
      if (job.status === "done" || job.status === "failed") {
        finished = true;
        setKey(null);
        if (job.status === "failed") throw new Error(job.error);
        if (here.current?.isConnected) done.current(job.case.steps);
      } else timer = setTimeout(poll, 1500);
      return undefined;
    });
    poll();
    return () => {
      alive = false;
      clearTimeout(timer);
      if (!finished) api(`/record/web/${key}`, "DELETE").catch(() => {});
    };
  }, [key]);

  const begin = attempt(async () => {
    const found = await api("/record/options");
    const target = found.local ? "" : found.agents[0];
    if (target === undefined) throw new Error("Sunucudan başka bir bilgisayardasınız. Kendi bilgisayarınızda `tap agent --record` çalıştırın.");
    setKey((await api("/record/web", "POST", { url: "{{base_url}}", environment_id: Number(environment), target, project_id: projectId })).id);
  });
  const start = async () => {
    setStarting(true);
    await begin();
    setStarting(false);
  };

  return {
    busy: starting || Boolean(key),
    start,
    notice: <>
      {error}
      {key && <Alert severity="info" action={<Button color="inherit" size="small" onClick={() => setKey(null)}>Vazgeç</Button>}>
        Tarayıcı açıldı. Testi orada yapın (Alt + tık: o yazıyı veya rakamı kontrol et), bitince o pencereyi kapatın; adımlar buraya eklenir. Vazgeçerseniz pencereyi de kapatın.
      </Alert>}
    </>,
  };
}
