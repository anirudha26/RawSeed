(() => {
  // Manga Inkroom UI helpers (ZERO backend or state-binding changes):
  // 1. Photo Color-Accuracy Matte toggle (Neutral #7A7A7A / Charcoal #1C1C1C / Paper #F7F6F2)
  // 2. Mirrors AI busy spinner state onto #ai-chat-form.is-busy for manga speed-line animation.

  const MATTE_MODES = [
    { key: "neutral", label: "NEUTRAL MATTE" },
    { key: "charcoal", label: "CHARCOAL MATTE" },
    { key: "paper", label: "PAPER MATTE" },
  ];
  const STORAGE_KEY = "rawseed_matte_mode";

  const viewer = document.getElementById("viewer");
  const matteBtn = document.getElementById("matte-toggle-btn");
  const matteLabel = document.getElementById("matte-toggle-label");

  let modeIdx = 0;
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    const hit = MATTE_MODES.findIndex((m) => m.key === saved);
    if (hit >= 0) modeIdx = hit;
  } catch (_) {}

  function applyMatte() {
    const cur = MATTE_MODES[modeIdx];
    if (viewer) viewer.dataset.matte = cur.key;
    if (matteLabel) matteLabel.textContent = cur.label;
    if (matteBtn) matteBtn.dataset.matte = cur.key;
  }

  applyMatte();
  if (matteBtn) {
    matteBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      modeIdx = (modeIdx + 1) % MATTE_MODES.length;
      try { localStorage.setItem(STORAGE_KEY, MATTE_MODES[modeIdx].key); } catch (_) {}
      applyMatte();
    });
  }

  // Observe #ai-send-spinner visibility so speed-line animation runs automatically during Gemini requests.
  const aiForm = document.getElementById("ai-chat-form");
  const aiSpinner = document.getElementById("ai-send-spinner");
  if (aiForm && aiSpinner && typeof MutationObserver !== "undefined") {
    const syncBusy = () => aiForm.classList.toggle("is-busy", !aiSpinner.hidden);
    syncBusy();
    new MutationObserver(syncBusy).observe(aiSpinner, { attributes: true, attributeFilter: ["hidden"] });
  }
})();
