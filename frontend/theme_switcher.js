(() => {
  // Instant dual-theme switcher (DARKROOM | MANGA).
  // Purely cosmetic: never reloads the page, never touches backend/edit state bindings.

  const STORAGE_KEY = "rawseed_ui_theme";
  const VALID = new Set(["darkroom", "manga"]);
  const THEME_COLORS = { darkroom: "#111214", manga: "#F7F6F2" };

  function readSaved() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (VALID.has(saved)) return saved;
    } catch (_) {}
    return "darkroom";
  }

  function applyTheme(theme) {
    const next = VALID.has(theme) ? theme : "darkroom";
    document.documentElement.setAttribute("data-theme", next);

    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", THEME_COLORS[next]);

    document.querySelectorAll(".theme-switch-btn").forEach((btn) => {
      const active = btn.dataset.themeChoice === next;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  function setTheme(theme) {
    const next = VALID.has(theme) ? theme : "darkroom";
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch (_) {}
    applyTheme(next);
  }

  // Keep --range-pct, bipolar center-zero detent, and drag highlight synced cleanly.
  function syncRangePct(input) {
    if (!input || input.type !== "range") return;
    const min = parseFloat(input.min || "0");
    const max = parseFloat(input.max || "100");
    const val = parseFloat(input.value || "0");
    const pct = max > min ? ((val - min) / (max - min)) * 100 : 0;
    input.style.setProperty("--range-pct", `${Math.max(0, Math.min(100, pct)).toFixed(2)}%`);

    const isBipolar = min < 0 && max > 0;
    input.classList.toggle("is-bipolar", isBipolar);
    const atZero = isBipolar && Math.abs(val) < 0.001;
    input.classList.toggle("is-zero-detent", atZero);
    const wrap = input.closest(".brush-slider-col, .slider-ruler, .slider-col, .control-panel");
    if (wrap && wrap.classList.contains("brush-slider-col")) {
      wrap.classList.toggle("is-zero-detent", atZero);
    }
  }

  function clearDragHighlight() {
    document.querySelectorAll(".is-slider-dragging").forEach((el) => {
      el.classList.remove("is-slider-dragging");
    });
  }

  function markDragHighlight(input) {
    clearDragHighlight();
    if (!input || input.type !== "range") return;
    const host = input.closest(".brush-slider-col, .slider-col, .control-panel");
    if (host) host.classList.add("is-slider-dragging");
  }

  function syncAllRanges() {
    document.querySelectorAll('input[type="range"]').forEach(syncRangePct);
  }

  function bind() {
    applyTheme(readSaved());
    document.querySelectorAll(".theme-switch-btn").forEach((btn) => {
      btn.addEventListener("click", () => setTheme(btn.dataset.themeChoice));
    });

    syncAllRanges();
    document.addEventListener("pointerdown", (e) => {
      if (e.target && e.target.type === "range") markDragHighlight(e.target);
    });
    document.addEventListener("pointerup", clearDragHighlight);
    document.addEventListener("pointercancel", clearDragHighlight);
    document.addEventListener("input", (e) => {
      if (e.target && e.target.type === "range") syncRangePct(e.target);
    });
    document.addEventListener("change", (e) => {
      if (e.target && e.target.type === "range") {
        syncRangePct(e.target);
        clearDragHighlight();
      }
    });

    // Re-sync newly mounted dynamic sliders (e.g. Style tool panels, Curves/HSL).
    if (typeof MutationObserver !== "undefined") {
      let pending = false;
      new MutationObserver(() => {
        if (pending) return;
        pending = true;
        requestAnimationFrame(() => {
          pending = false;
          syncAllRanges();
        });
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();
