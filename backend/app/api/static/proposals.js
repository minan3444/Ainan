"use strict";
// İyileştirme önerileri: eski -> yeni hedef; insan onaylamadan hiçbir şey değişmez. Ekran: frontend/src/pages/ProposalsPage.jsx
async function proposalsPage() {
  const proposals = await api("/proposals");
  return mountPage("proposals", { proposals,
    onDecide: async (id, verb) => { await api(`/proposals/${id}/${verb}`, "POST"); render(); } });
}

