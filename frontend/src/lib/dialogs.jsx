// "Emin misiniz?" penceresi: const yes = await confirm("...").
import { createRoot } from "react-dom/client";
import { Themed } from "../app/theme.jsx";
import { ConfirmDialog } from "../components/messages.jsx";

export function confirm(message) {
  return new Promise((resolve) => {
    const host = document.body.appendChild(document.createElement("div"));
    const root = createRoot(host);
    const close = (answer) => { root.unmount(); host.remove(); resolve(answer); };
    root.render(<Themed><ConfirmDialog message={message} onClose={close} /></Themed>);
  });
}
