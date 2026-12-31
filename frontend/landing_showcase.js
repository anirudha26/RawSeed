(() => {
  // Self-contained interactive hero showcase for landing.html.
  // Clones the inline SVG scene for the graded side, drives drag/keyboard split,
  // and swaps preset grades + SVG RGB histogram + telemetry readout live.

  const PRESETS = {
    flat: {
      label: "LINEAR",
      filter: "saturate(0.86) contrast(0.94) brightness(0.96)",
      readout: "EXP +0.00 · CLARITY +0 · VIBRANCE +0",
      hist: {
        r: "M0,33 L12,30 L28,22 L44,14 L60,12 L76,18 L94,27 L120,33 Z",
        g: "M0,33 L14,29 L30,19 L46,13 L62,13 L78,20 L96,28 L120,33 Z",
        b: "M0,33 L10,27 L24,18 L42,15 L58,17 L76,22 L98,30 L120,33 Z",
      },
    },
    golden: {
      label: "GRADED",
      filter: "contrast(1.16) saturate(1.32) brightness(1.06) sepia(0.16)",
      readout: "EXP +0.65 · CLARITY +18 · VIBRANCE +22",
      hist: {
        r: "M0,33 L10,27 L24,18 L38,24 L54,12 L72,16 L88,8 L104,22 L120,33 Z",
        g: "M0,33 L14,26 L28,15 L44,21 L60,10 L76,14 L92,19 L108,26 L120,33 Z",
        b: "M0,33 L8,21 L22,9 L36,16 L50,20 L68,18 L86,24 L106,29 L120,33 Z",
      },
    },
    bw: {
      label: "B&W",
      filter: "grayscale(1) contrast(1.34) brightness(1.02)",
      readout: "EXP +0.20 · CONTRAST +34 · SILVER B&W",
      hist: {
        r: "M0,33 L8,14 L22,22 L40,19 L58,12 L76,21 L98,10 L114,24 L120,33 Z",
        g: "M0,33 L8,14 L22,22 L40,19 L58,12 L76,21 L98,10 L114,24 L120,33 Z",
        b: "M0,33 L8,14 L22,22 L40,19 L58,12 L76,21 L98,10 L114,24 L120,33 Z",
      },
    },
  };

  function init() {
    const viewport = document.getElementById("sc-viewport");
    const rawSvg = viewport?.querySelector(".sc-layer-raw .sc-scene");
    const gradedSvg = document.getElementById("sc-graded-scene");
    const gradedLayer = document.getElementById("sc-graded-layer");
    const divider = document.getElementById("sc-divider");
    const stampRight = document.getElementById("sc-right-stamp");
    const readoutEl = document.getElementById("sc-readout");
    const histR = document.getElementById("hist-r");
    const histG = document.getElementById("hist-g");
    const histB = document.getElementById("hist-b");
    const presetBtns = Array.from(document.querySelectorAll(".sc-preset-btn"));

    if (!viewport || !gradedLayer || !divider) return;

    // Mirror exact SVG scene markup into graded layer (avoid duplicate gradient IDs).
    if (rawSvg && gradedSvg) {
      gradedSvg.innerHTML = rawSvg.innerHTML
        .replace(/id="([a-z-]+)"/g, 'id="g-$1"')
        .replace(/url\(#([a-z-]+)\)/g, "url(#g-$1)");
    }

    let splitPct = 52;
    function setSplit(pct) {
      splitPct = Math.max(10, Math.min(90, pct));
      viewport.style.setProperty("--split", `${splitPct.toFixed(2)}%`);
      divider.setAttribute("aria-valuenow", String(Math.round(splitPct)));
    }

    function applyPreset(key) {
      const p = PRESETS[key] || PRESETS.golden;
      if (gradedSvg) gradedSvg.style.filter = p.filter;
      if (stampRight) stampRight.textContent = p.label;
      if (readoutEl) readoutEl.textContent = p.readout;
      if (histR) histR.setAttribute("d", p.hist.r);
      if (histG) histG.setAttribute("d", p.hist.g);
      if (histB) histB.setAttribute("d", p.hist.b);
      presetBtns.forEach((btn) => {
        const active = btn.dataset.preset === key;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-pressed", active ? "true" : "false");
      });
    }

    // Pointer drag across viewport
    let dragging = false;
    const fromClientX = (clientX) => {
      const r = viewport.getBoundingClientRect();
      if (r.width <= 0) return;
      setSplit(((clientX - r.left) / r.width) * 100);
    };
    viewport.addEventListener("pointerdown", (e) => {
      dragging = true;
      viewport.setPointerCapture(e.pointerId);
      fromClientX(e.clientX);
    });
    viewport.addEventListener("pointermove", (e) => {
      if (dragging) fromClientX(e.clientX);
    });
    viewport.addEventListener("pointerup", () => { dragging = false; });
    viewport.addEventListener("pointercancel", () => { dragging = false; });

    divider.addEventListener("keydown", (e) => {
      if (e.key === "ArrowLeft") { e.preventDefault(); setSplit(splitPct - 3); }
      if (e.key === "ArrowRight") { e.preventDefault(); setSplit(splitPct + 3); }
    });

    presetBtns.forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
    });

    setSplit(52);
    applyPreset("golden");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
