(() => {
  // Flagship Darkroom Ergonomics:
  // 1. A/B/C Look Snapshot Bar (SNAP A | SNAP B | SNAP C)
  // 2. AgX Filmic Highlight Roll-Off slider (0–100%)
  // 3. Eye-Icon Category Bypass Toggle on tool section headers
  // 4. Safe Shift+Wheel (or focused slider wheel) ±0.1 nudge + double-click reset
  // 5. Live cursor coordinates + RGB / CIE L*a*b* telemetry readout

  const EYE_OPEN_SVG = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
  const EYE_OFF_SVG = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="m3 3 18 18M10.6 10.6a2.5 2.5 0 0 0 3.5 3.5M9.9 5.2A10.7 10.7 0 0 1 12 5c6.5 0 10 7 10 7a16.8 16.8 0 0 1-3.1 4.1M6.6 6.6A17 17 0 0 0 2 12s3.5 7 10 7c1.6 0 3-.4 4.3-1"/></svg>';

  // ---- 1. AgX Filmic Highlight Roll-Off Control ----
  let agxValue = 0;
  window.RawSeedAgx = {
    getValue: () => agxValue,
    setValue: (v) => {
      agxValue = Math.max(0, Math.min(100, Number(v) || 0));
      const sl = document.getElementById("agx-rolloff-slider");
      const out = document.getElementById("agx-rolloff-value");
      if (sl) sl.value = String(agxValue);
      if (out) out.textContent = `${Math.round(agxValue)}%`;
    },
  };

  function mountAgxStrip() {
    const tray = document.getElementById("editor-tray");
    if (!tray || document.getElementById("agx-strip")) return;
    const strip = document.createElement("div");
    strip.id = "agx-strip";
    strip.className = "agx-strip";
    strip.innerHTML = `
      <div class="slider-header">
        <span class="brush-label" title="AgX linear highlight compression toward neutral white before sRGB gamma">AgX Highlight Roll-Off</span>
        <span id="agx-rolloff-value" class="slider-value">0%</span>
      </div>
      <input id="agx-rolloff-slider" class="range-slider compact" type="range" min="0" max="100" step="1" value="0" data-default="0" />
    `;
    const anchor = tray.querySelector(".control-panel");
    if (anchor) anchor.parentNode.insertBefore(strip, anchor);
    else tray.prepend(strip);

    const sl = strip.querySelector("#agx-rolloff-slider");
    const valEl = strip.querySelector("#agx-rolloff-value");
    sl.addEventListener("input", () => {
      agxValue = parseFloat(sl.value) || 0;
      valEl.textContent = `${Math.round(agxValue)}%`;
      window.RawSeedBridge?.scheduleRender?.(false);
    });
    sl.addEventListener("change", () => {
      window.RawSeedBridge?.scheduleRender?.(true);
    });
  }

  // ---- 2. A/B/C Look Snapshots ----
  const snaps = { A: null, B: null, C: null };
  let activeSnap = null;
  const snapBar = document.getElementById("snap-bar");
  const snapBtns = Array.from(document.querySelectorAll(".snap-btn"));

  function syncSnapUI() {
    snapBtns.forEach((btn) => {
      const slot = btn.dataset.snapSlot;
      btn.classList.toggle("filled", Boolean(snaps[slot]));
      btn.classList.toggle("active", activeSnap === slot);
    });
  }

  snapBtns.forEach((btn) => {
    const slot = btn.dataset.snapSlot;
    btn.addEventListener("click", (e) => {
      const bridge = window.RawSeedPresetBridge;
      if (!bridge) return;
      if (!snaps[slot] || e.shiftKey) {
        const cap = bridge.capture();
        if (!cap) return;
        cap.agxValue = agxValue;
        snaps[slot] = cap;
        activeSnap = slot;
        syncSnapUI();
      } else {
        bridge.apply(snaps[slot]);
        window.RawSeedAgx.setValue(snaps[slot].agxValue || 0);
        activeSnap = slot;
        syncSnapUI();
      }
    });
    btn.addEventListener("dblclick", () => {
      const cap = window.RawSeedPresetBridge?.capture?.();
      if (!cap) return;
      cap.agxValue = agxValue;
      snaps[slot] = cap;
      activeSnap = slot;
      syncSnapUI();
    });
  });

  // Show snap bar once an image loads.
  const imgStage = document.getElementById("image-stage");
  if (imgStage && snapBar && typeof MutationObserver !== "undefined") {
    const syncVis = () => { snapBar.hidden = imgStage.hidden; };
    syncVis();
    new MutationObserver(syncVis).observe(imgStage, { attributes: true, attributeFilter: ["hidden"] });
  }

  // ---- 3. Eye-Icon Category Bypass Toggles on Section Headers ----
  function decorateSectionHeaders() {
    document.querySelectorAll(".drawer-section-title, .outside-group-head").forEach((head) => {
      if (head.querySelector(".group-eye-btn")) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "group-eye-btn";
      btn.title = "Bypass / restore this tool group";
      btn.setAttribute("aria-pressed", "true");
      btn.innerHTML = EYE_OPEN_SVG;
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const nextGrid = head.nextElementSibling;
        const bypassed = btn.classList.toggle("is-bypassed");
        btn.setAttribute("aria-pressed", String(!bypassed));
        btn.innerHTML = bypassed ? EYE_OFF_SVG : EYE_OPEN_SVG;
        if (nextGrid) nextGrid.classList.toggle("is-group-bypassed", bypassed);
      });
      head.appendChild(btn);
    });
  }

  // ---- 4. Safe Shift+Wheel Micro-Nudge (±0.1) & Double-Click Reset ----
  document.addEventListener("wheel", (e) => {
    const el = e.target;
    if (!el || el.tagName !== "INPUT" || el.type !== "range") return;
    const isFocused = document.activeElement === el;
    if (!e.shiftKey && !isFocused) return; // Never alter sliders while scrolling the drawer!
    e.preventDefault();
    const min = parseFloat(el.min || "0");
    const max = parseFloat(el.max || "100");
    const cur = parseFloat(el.value || "0");
    const delta = e.deltaY < 0 ? 0.1 : -0.1;
    const next = Math.max(min, Math.min(max, Math.round((cur + delta) * 10) / 10));
    el.value = String(next);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }, { passive: false });

  document.addEventListener("dblclick", (e) => {
    const el = e.target;
    if (!el || el.tagName !== "INPUT" || el.type !== "range") return;
    const min = parseFloat(el.min || "0");
    const max = parseFloat(el.max || "100");
    const def = el.dataset.default !== undefined ? parseFloat(el.dataset.default) : (min < 0 && max > 0 ? 0 : min);
    el.value = String(def);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  });

  // ---- 5. Live Cursor Coordinates + RGB / CIE L*a*b* Telemetry ----
  const labEl = document.getElementById("cursor-lab-readout");
  const previewImg = document.getElementById("preview-img");
  const pxCanvas = document.createElement("canvas");
  pxCanvas.width = 1;
  pxCanvas.height = 1;
  const pxCtx = pxCanvas.getContext("2d", { willReadFrequently: true });

  function srgbToLab(r8, g8, b8) {
    const lin = (v) => {
      const c = v / 255;
      return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    };
    const r = lin(r8), g = lin(g8), b = lin(b8);
    // D65 sRGB -> XYZ
    const x = (r * 0.4124564 + g * 0.3575761 + b * 0.1804375) / 0.95047;
    const y = (r * 0.2126729 + g * 0.7151522 + b * 0.0721750) / 1.0;
    const z = (r * 0.0193339 + g * 0.1191920 + b * 0.9503041) / 1.08883;
    const f = (t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
    const fx = f(x), fy = f(y), fz = f(z);
    return [
      Math.round(116 * fy - 16),
      Math.round(500 * (fx - fy)),
      Math.round(200 * (fy - fz)),
    ];
  }

  if (imgStage && previewImg && labEl && pxCtx) {
    imgStage.addEventListener("pointermove", (e) => {
      if (!previewImg.naturalWidth || !previewImg.naturalHeight) return;
      const r = imgStage.getBoundingClientRect();
      const nx = Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
      const ny = Math.max(0, Math.min(1, (e.clientY - r.top) / Math.max(1, r.height)));
      const sx = Math.min(previewImg.naturalWidth - 1, Math.floor(nx * previewImg.naturalWidth));
      const sy = Math.min(previewImg.naturalHeight - 1, Math.floor(ny * previewImg.naturalHeight));
      try {
        pxCtx.drawImage(previewImg, sx, sy, 1, 1, 0, 0, 1, 1);
        const [r8, g8, b8] = pxCtx.getImageData(0, 0, 1, 1).data;
        const [L, a, b] = srgbToLab(r8, g8, b8);
        const sa = a > 0 ? `+${a}` : String(a);
        const sb = b > 0 ? `+${b}` : String(b);
        labEl.textContent = `X:${sx} Y:${sy} · RGB(${r8},${g8},${b8}) · L*${L} a*${sa} b*${sb}`;
      } catch (_) {}
    });
  }

  function init() {
    mountAgxStrip();
    decorateSectionHeaders();
    if (typeof MutationObserver !== "undefined") {
      new MutationObserver(decorateSectionHeaders).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
