// Kaydedilmemiş değişiklik: açık sayfa setUnsaved ile bir denetim verir; çıkmadan önce sorulur.
import { confirm } from "./dialogs.jsx";

let check = null;
let asking = false; // soru açıkken ikinci kez "geri" denirse yeni kutu açılmaz

export const setUnsaved = (fn) => { check = fn; };
export const isAsking = () => asking;
const unsaved = () => Boolean(check?.());

export async function mayLeave() {
  if (unsaved()) {
    asking = true;
    const yes = await confirm("Kaydedilmemiş değişiklikler var. Sayfadan çıkılsın mı? Kaydetmediğiniz adımlar kaybolur.");
    asking = false;
    if (!yes) return false;
  }
  check = null;
  return true;
}
window.addEventListener("beforeunload", (event) => { if (unsaved()) event.preventDefault(); });
