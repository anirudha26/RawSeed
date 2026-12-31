(() => {
  // Layer 9 Optical & Creative STYLE Tools UI:
  // Bloom, Halation, Chromatic Aberration, Glamour Glow, Motion Blur,
  // Darkroom B&W, Drama, HDR-scape, Vintage, Retrolux, Noir, Grunge, Text Overlay.

  const TOOL_DEFS = {
    bokeh: {
      title: "Bokeh (Portrait)",
      tag: "BOKEH",
      defaults: () => ({
        enabled: true,
        blur: 0,
        focus_size: 38,
        feather: 55,
        highlight_bokeh: 50,
        mode: "portrait",
        aperture: "round",
        x: 0.5,
        y: 0.42,
      }),
      isActive: (s) => s.enabled && s.blur >= 0.5,
      summary: (s) => `${s.mode} · ${s.aperture === "heptagon" ? "7-blade" : "round"} · Blur ${Math.round(s.blur)}`,
      chipsKey: "mode",
      chips: [
        { v: "portrait", label: "Portrait Oval" },
        { v: "circle", label: "Circle" },
        { v: "tilt", label: "Tilt-Shift" },
      ],
      secondaryChipsKey: "aperture",
      secondaryChips: [
        { v: "round", label: "Round f/1.4" },
        { v: "heptagon", label: "7-Blade Iris" },
      ],
      sliders: [
        { k: "blur", label: "Blur", min: 0, max: 100, step: 1, unit: "" },
        { k: "focus_size", label: "Focus Area", min: 10, max: 85, step: 1, unit: "%" },
        { k: "feather", label: "Feather", min: 5, max: 100, step: 1, unit: "%" },
        { k: "highlight_bokeh", label: "Orbs", min: 0, max: 100, step: 1, unit: "" },
      ],
    },
    starburst: {
      title: "Starburst",
      tag: "STAR",
      defaults: () => ({ enabled: true, intensity: 0, points: 6, length: 48, threshold: 82, angle: 15 }),
      isActive: (s) => s.enabled && s.intensity >= 0.5,
      summary: (s) => `${s.points}-pt · Int ${Math.round(s.intensity)} · Len ${Math.round(s.length)}`,
      chipsKey: "points",
      chips: [
        { v: 4, label: "4-Point" },
        { v: 6, label: "6-Point" },
        { v: 8, label: "8-Point" },
      ],
      sliders: [
        { k: "intensity", label: "Intensity", min: 0, max: 100, step: 1, unit: "" },
        { k: "length", label: "Length", min: 10, max: 100, step: 1, unit: "" },
        { k: "threshold", label: "Threshold", min: 40, max: 99, step: 1, unit: "" },
        { k: "angle", label: "Angle", min: 0, max: 90, step: 1, unit: "°" },
      ],
    },
    anamorphic_flare: {
      title: "Anamorphic Flare",
      tag: "FLARE",
      defaults: () => ({ enabled: true, intensity: 0, stretch: 62, threshold: 78, angle: 0, tint: "blue" }),
      isActive: (s) => s.enabled && s.intensity >= 0.5,
      summary: (s) => `${s.tint} · Int ${Math.round(s.intensity)} · Str ${Math.round(s.stretch)}`,
      chipsKey: "tint",
      chips: [
        { v: "blue", label: "Cinema Blue" },
        { v: "amber", label: "Golden Amber" },
        { v: "neutral", label: "Silver White" },
      ],
      sliders: [
        { k: "intensity", label: "Intensity", min: 0, max: 100, step: 1, unit: "" },
        { k: "stretch", label: "Streak", min: 10, max: 100, step: 1, unit: "" },
        { k: "threshold", label: "Threshold", min: 40, max: 99, step: 1, unit: "" },
        { k: "angle", label: "Angle", min: -35, max: 35, step: 1, unit: "°" },
      ],
    },
    tilt_shift: {
      title: "Tilt-Shift Miniature",
      tag: "TILT",
      defaults: () => ({ enabled: true, blur: 0, position: 52, band: 22, feather: 45, angle: 0, miniature_pop: 0 }),
      isActive: (s) => s.enabled && (s.blur >= 0.5 || s.miniature_pop >= 0.5),
      summary: (s) => `Blur ${Math.round(s.blur)} · Band ${Math.round(s.band)}% · Pop ${Math.round(s.miniature_pop)}`,
      sliders: [
        { k: "blur", label: "Blur", min: 0, max: 100, step: 1, unit: "" },
        { k: "position", label: "Focus Y", min: 10, max: 90, step: 1, unit: "%" },
        { k: "band", label: "Band Width", min: 5, max: 55, step: 1, unit: "%" },
        { k: "feather", label: "Feather", min: 8, max: 100, step: 1, unit: "%" },
        { k: "angle", label: "Angle", min: -45, max: 45, step: 1, unit: "°" },
        { k: "miniature_pop", label: "Toy Pop", min: 0, max: 100, step: 1, unit: "" },
      ],
    },
    palette_frame: {
      title: "Palette Frame",
      tag: "PALETTE",
      defaults: () => ({ enabled: true, style: "none", width: 5, swatches: 5, show_hex: 1, caption: 0 }),
      isActive: (s) => s.enabled && s.style !== "none" && s.width >= 0.5,
      summary: (s) => `${s.style} · ${s.swatches} swatches${s.show_hex ? " · hex" : ""}`,
      chipsKey: "style",
      chips: [
        { v: "none", label: "None" },
        { v: "white", label: "Paper White" },
        { v: "black", label: "Sumi Black" },
      ],
      secondaryChipsKey: "swatches",
      secondaryChips: [
        { v: 3, label: "3 Colors" },
        { v: 5, label: "5 Colors" },
        { v: 6, label: "6 Colors" },
      ],
      sliders: [
        { k: "width", label: "Border", min: 1, max: 18, step: 0.5, unit: "%" },
        { k: "show_hex", label: "Hex Codes", min: 0, max: 1, step: 1, unit: "", toggle: true },
        { k: "caption", label: "EXIF Cap", min: 0, max: 1, step: 1, unit: "", toggle: true },
      ],
    },
    bloom: {
      title: "Bloom",
      tag: "OPTIC",
      defaults: () => ({ enabled: true, amount: 0, radius: 35, threshold: 65 }),
      isActive: (s) => s.enabled && s.amount >= 0.5,
      summary: (s) => `Amt ${Math.round(s.amount)} · Rad ${Math.round(s.radius)} · Thr ${Math.round(s.threshold)}`,
      sliders: [
        { k: "amount", label: "Amount", min: 0, max: 100, step: 1, unit: "" },
        { k: "radius", label: "Radius", min: 1, max: 100, step: 1, unit: "" },
        { k: "threshold", label: "Threshold", min: 0, max: 100, step: 1, unit: "" },
      ],
    },
    halation: {
      title: "Halation",
      tag: "OPTIC",
      defaults: () => ({ enabled: true, amount: 0, radius: 30, warmth: 75 }),
      isActive: (s) => s.enabled && s.amount >= 0.5,
      summary: (s) => `Amt ${Math.round(s.amount)} · Rad ${Math.round(s.radius)}`,
      sliders: [
        { k: "amount", label: "Amount", min: 0, max: 100, step: 1, unit: "" },
        { k: "radius", label: "Radius", min: 1, max: 100, step: 1, unit: "" },
        { k: "warmth", label: "Warmth", min: 0, max: 100, step: 1, unit: "" },
      ],
    },
    chromatic_aberration: {
      title: "Chromatic Aberration",
      tag: "LENS",
      defaults: () => ({ enabled: true, intensity: 0, mode: 0 }),
      isActive: (s) => s.enabled && Math.abs(s.intensity) >= 0.5,
      summary: (s) => `${["R/C", "B/Y", "G/M"][s.mode] || "R/C"} · ${s.intensity > 0 ? "+" : ""}${Math.round(s.intensity)}`,
      chipsKey: "mode",
      chips: [
        { v: 0, label: "Red / Cyan" },
        { v: 1, label: "Blue / Yellow" },
        { v: 2, label: "Green / Magenta" },
      ],
      sliders: [{ k: "intensity", label: "Intensity", min: -100, max: 100, step: 1, unit: "" }],
    },
    glamour_glow: {
      title: "Glamour Glow",
      tag: "OPTIC",
      defaults: () => ({ enabled: true, glow: 0, warmth: 0, saturation: 0 }),
      isActive: (s) => s.enabled && s.glow >= 0.5,
      summary: (s) => `Glow ${Math.round(s.glow)} · Warm ${Math.round(s.warmth)}`,
      sliders: [
        { k: "glow", label: "Glow", min: 0, max: 100, step: 1, unit: "" },
        { k: "warmth", label: "Warmth", min: -100, max: 100, step: 1, unit: "" },
        { k: "saturation", label: "Saturation", min: -100, max: 100, step: 1, unit: "" },
      ],
    },
    motion_blur: {
      title: "Motion Blur",
      tag: "OPTIC",
      defaults: () => ({ enabled: true, angle: 0, distance: 0 }),
      isActive: (s) => s.enabled && s.distance >= 0.5,
      summary: (s) => `${Math.round(s.angle)}° · Dist ${Math.round(s.distance)}`,
      sliders: [
        { k: "distance", label: "Distance", min: 0, max: 100, step: 1, unit: "" },
        { k: "angle", label: "Angle", min: 0, max: 180, step: 1, unit: "°" },
      ],
    },
    bw_darkroom: {
      title: "Black & White",
      tag: "MONO",
      defaults: () => ({ enabled: true, active: false, filter: "neutral", contrast: 0, grain: 0 }),
      isActive: (s) => s.enabled && Boolean(s.active),
      summary: (s) => `${s.filter} · C ${Math.round(s.contrast)} · G ${Math.round(s.grain)}`,
      activatesOnChip: true,
      chipsKey: "filter",
      chips: [
        { v: "neutral", label: "Neutral" },
        { v: "red", label: "Red" },
        { v: "orange", label: "Orange" },
        { v: "yellow", label: "Yellow" },
        { v: "green", label: "Green" },
      ],
      sliders: [
        { k: "contrast", label: "Contrast", min: -100, max: 100, step: 1, unit: "" },
        { k: "grain", label: "Grain", min: 0, max: 100, step: 1, unit: "" },
      ],
    },
    drama: {
      title: "Drama",
      tag: "LOOK",
      defaults: () => ({ enabled: true, strength: 0, saturation: -25 }),
      isActive: (s) => s.enabled && s.strength >= 0.5,
      summary: (s) => `Str ${Math.round(s.strength)} · Sat ${Math.round(s.saturation)}`,
      sliders: [
        { k: "strength", label: "Strength", min: 0, max: 100, step: 1, unit: "" },
        { k: "saturation", label: "Saturation", min: -100, max: 100, step: 1, unit: "" },
      ],
    },
    hdr_scape: {
      title: "HDR-scape",
      tag: "LOOK",
      defaults: () => ({ enabled: true, strength: 0, saturation: 15, brightness: 0 }),
      isActive: (s) => s.enabled && s.strength >= 0.5,
      summary: (s) => `Str ${Math.round(s.strength)} · Sat ${Math.round(s.saturation)}`,
      sliders: [
        { k: "strength", label: "Strength", min: 0, max: 100, step: 1, unit: "" },
        { k: "saturation", label: "Saturation", min: -100, max: 100, step: 1, unit: "" },
        { k: "brightness", label: "Brightness", min: -50, max: 50, step: 1, unit: "" },
      ],
    },
    vintage: {
      title: "Vintage",
      tag: "FILM",
      defaults: () => ({ enabled: true, style: 1, strength: 0, vignette: 25, saturation: -15 }),
      isActive: (s) => s.enabled && s.strength >= 0.5,
      summary: (s) => `Style ${s.style} · Str ${Math.round(s.strength)}`,
      chipsKey: "style",
      chips: [
        { v: 1, label: "Warm" },
        { v: 2, label: "Teal" },
        { v: 3, label: "Olive" },
        { v: 4, label: "Rose" },
        { v: 5, label: "Matte" },
      ],
      sliders: [
        { k: "strength", label: "Strength", min: 0, max: 100, step: 1, unit: "" },
        { k: "vignette", label: "Vignette", min: 0, max: 100, step: 1, unit: "" },
        { k: "saturation", label: "Saturation", min: -100, max: 100, step: 1, unit: "" },
      ],
    },
    retrolux: {
      title: "Retrolux",
      tag: "LEAK",
      defaults: () => ({ enabled: true, style: 1, leak_strength: 0, leak_angle: 35, contrast: 0, saturation: 0 }),
      isActive: (s) => s.enabled && (s.leak_strength >= 0.5 || Math.abs(s.contrast) >= 0.5 || Math.abs(s.saturation) >= 0.5),
      summary: (s) => `Leak ${s.style} · ${Math.round(s.leak_strength)}`,
      chipsKey: "style",
      chips: [
        { v: 1, label: "Solar" },
        { v: 2, label: "Crimson" },
        { v: 3, label: "Cyan/Pink" },
        { v: 4, label: "Golden" },
      ],
      sliders: [
        { k: "leak_strength", label: "Leak", min: 0, max: 100, step: 1, unit: "" },
        { k: "leak_angle", label: "Angle", min: 0, max: 360, step: 1, unit: "°" },
        { k: "contrast", label: "Contrast", min: -100, max: 100, step: 1, unit: "" },
        { k: "saturation", label: "Saturation", min: -100, max: 100, step: 1, unit: "" },
      ],
    },
    noir: {
      title: "Noir",
      tag: "NOIR",
      defaults: () => ({ enabled: true, active: false, style: 1, brightness: 0, wash: 0, vignette: 45 }),
      isActive: (s) => s.enabled && Boolean(s.active),
      summary: (s) => `Style ${s.style} · Wash ${Math.round(s.wash)}`,
      activatesOnChip: true,
      chipsKey: "style",
      chips: [
        { v: 1, label: "Silver" },
        { v: 2, label: "Warm" },
        { v: 3, label: "Slate" },
        { v: 4, label: "Selenium" },
      ],
      sliders: [
        { k: "brightness", label: "Brightness", min: -50, max: 50, step: 1, unit: "" },
        { k: "wash", label: "Wash", min: 0, max: 100, step: 1, unit: "" },
        { k: "vignette", label: "Vignette", min: 0, max: 100, step: 1, unit: "" },
      ],
    },
    grunge: {
      title: "Grunge",
      tag: "TEX",
      defaults: () => ({ enabled: true, style: 1, brightness: 0, contrast: 0, texture_strength: 0 }),
      isActive: (s) => s.enabled && s.texture_strength >= 0.5,
      summary: (s) => `Style ${s.style} · Tex ${Math.round(s.texture_strength)}`,
      chipsKey: "style",
      chips: [
        { v: 1, label: "Dusty" },
        { v: 2, label: "Scratched" },
        { v: 3, label: "Paper" },
        { v: 4, label: "Heavy" },
      ],
      sliders: [
        { k: "texture_strength", label: "Texture", min: 0, max: 100, step: 1, unit: "" },
        { k: "brightness", label: "Brightness", min: -50, max: 50, step: 1, unit: "" },
        { k: "contrast", label: "Contrast", min: -50, max: 50, step: 1, unit: "" },
      ],
    },
  };

  const TEXT_SWATCHES = ["#ffffff", "#f4f4f6", "#fde68a", "#f59e0b", "#140e02", "#fca5a5"];
  const TEXT_FONTS = [
    { v: "sans", label: "Sans" },
    { v: "serif", label: "Serif" },
    { v: "mono", label: "Mono" },
    { v: "display", label: "Display" },
  ];
  const TEXT_MODES = [
    { v: "normal", label: "Normal" },
    { v: "screen", label: "Screen" },
    { v: "overlay", label: "Overlay" },
    { v: "multiply", label: "Multiply" },
    { v: "soft_light", label: "Soft" },
  ];

  const state = {};
  let textItems = [];
  let activeTextId = null;
  let B = null;
  let panelEl = null;
  let textLayerEl = null;
  let bokehLayerEl = null;
  let sigLayerEl = null;
  let sigLibrary = [];
  let sigLibLoaded = false;
  let sigErrorMsg = "";
  let sigState = {
    enabled: true,
    signature_id: "",
    scale: 22,
    opacity: 90,
    padding: 4,
    ink: "original",
    x: 0.85,
    y: 0.88,
  };

  const SIG_INKS = [
    { v: "original", label: "Original" },
    { v: "white", label: "Pure White" },
    { v: "black", label: "Pure Black" },
    { v: "gold", label: "Warm Gold" },
  ];
  const SIG_SNAPS = [
    { v: "tl", label: "Top-Left" },
    { v: "tr", label: "Top-Right" },
    { v: "bl", label: "Bottom-Left" },
    { v: "bc", label: "Bottom-Center" },
    { v: "br", label: "Bottom-Right" },
  ];

  function isSignatureActive() {
    return sigState.enabled && Boolean(sigState.signature_id);
  }

  function initState() {
    Object.entries(TOOL_DEFS).forEach(([k, def]) => {
      state[k] = def.defaults();
    });
    textItems = [];
    activeTextId = null;
    sigState = { enabled: true, signature_id: "", scale: 22, opacity: 90, padding: 4, ink: "original", x: 0.85, y: 0.88 };
  }
  initState();

  function activeTextCount() {
    return textItems.filter((it) => it.enabled && it.text.trim().length > 0 && it.opacity >= 0.5).length;
  }

  function buildExtraLayers() {
    const out = {};
    Object.entries(TOOL_DEFS).forEach(([k, def]) => {
      const s = state[k];
      if (def.isActive(s)) {
        out[k] = { ...s };
      }
    });
    const activeTexts = textItems.filter((it) => it.enabled && it.text.trim().length > 0 && it.opacity >= 0.5);
    if (activeTexts.length > 0) {
      out.text_overlay = activeTexts.map((it) => ({ ...it }));
    }
    if (isSignatureActive()) {
      out.signature = { ...sigState };
    }
    return out;
  }

  function countActiveSteps() {
    let n = 0;
    Object.entries(TOOL_DEFS).forEach(([k, def]) => {
      if (def.isActive(state[k])) n += 1;
    });
    if (activeTextCount() > 0) n += 1;
    if (isSignatureActive()) n += 1;
    return n;
  }

  function notifyChange(immediate = false) {
    if (!B) return;
    B.updateIndicators();
    B.scheduleRender(immediate);
  }

  function renderStandardToolPanel(key) {
    const def = TOOL_DEFS[key];
    const s = state[key];
    panelEl.innerHTML = "";

    const header = document.createElement("div");
    header.className = "style-panel-header";
    const title = document.createElement("span");
    title.className = "style-panel-title";
    title.textContent = def.title;

    const actions = document.createElement("div");
    actions.className = "style-panel-actions";
    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.className = "mini-btn";
    resetBtn.textContent = "Reset";
    resetBtn.addEventListener("click", () => {
      state[key] = def.defaults();
      renderStandardToolPanel(key);
      if (key === "bokeh") renderBokehReticle();
      notifyChange(true);
    });
    const doneBtn = document.createElement("button");
    doneBtn.type = "button";
    doneBtn.className = "mini-btn primary";
    doneBtn.textContent = "Done";
    doneBtn.addEventListener("click", () => B.selectCategory("light", "exposure"));
    actions.append(resetBtn, doneBtn);
    header.append(title, actions);
    panelEl.appendChild(header);

    if (def.chips && def.chipsKey) {
      const strip = document.createElement("div");
      strip.className = "style-chip-strip";
      def.chips.forEach((chip) => {
        const btn = document.createElement("button");
        btn.type = "button";
        const isSelected = def.activatesOnChip
          ? s.active && s[def.chipsKey] === chip.v
          : s[def.chipsKey] === chip.v;
        btn.className = `tool-chip${isSelected ? " active" : ""}`;
        btn.textContent = chip.label;
        btn.addEventListener("click", () => {
          s[def.chipsKey] = chip.v;
          if (def.activatesOnChip) s.active = true;
          s.enabled = true;
          renderStandardToolPanel(key);
          if (key === "bokeh") renderBokehReticle();
          notifyChange(true);
        });
        strip.appendChild(btn);
      });
      if (def.secondaryChips && def.secondaryChipsKey) {
        def.secondaryChips.forEach((chip) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `tool-chip${s[def.secondaryChipsKey] === chip.v ? " active" : ""}`;
          btn.textContent = chip.label;
          btn.addEventListener("click", () => {
            s[def.secondaryChipsKey] = chip.v;
            s.enabled = true;
            renderStandardToolPanel(key);
            notifyChange(true);
          });
          strip.appendChild(btn);
        });
      }
      panelEl.appendChild(strip);
    }

    const grid = document.createElement("div");
    grid.className = `style-sliders-grid${def.sliders.length === 3 ? " three-col" : ""}`;
    def.sliders.forEach((sl) => {
      const col = document.createElement("div");
      col.className = "brush-slider-col";

      const row = document.createElement("div");
      row.className = "slider-header";
      const lbl = document.createElement("span");
      lbl.className = "brush-label";
      lbl.textContent = sl.label;
      const valEl = document.createElement("span");
      valEl.className = "slider-value";
      const fmtVal = (v) => sl.toggle
        ? (v >= 0.5 ? "ON" : "OFF")
        : `${v > 0 && sl.min < 0 ? "+" : ""}${sl.step < 1 ? Number(v).toFixed(1) : Math.round(v)}${sl.unit}`;
      valEl.textContent = fmtVal(s[sl.k]);
      row.append(lbl, valEl);

      const input = document.createElement("input");
      input.type = "range";
      input.className = "range-slider compact";
      input.min = String(sl.min);
      input.max = String(sl.max);
      input.step = String(sl.step);
      input.value = String(s[sl.k]);
      input.addEventListener("input", () => {
        s[sl.k] = parseFloat(input.value);
        if (def.activatesOnChip) s.active = true;
        s.enabled = true;
        valEl.textContent = fmtVal(s[sl.k]);
        if (key === "bokeh") renderBokehReticle();
        notifyChange(false);
      });
      input.addEventListener("change", () => notifyChange(true));

      col.append(row, input);
      grid.appendChild(col);
    });
    panelEl.appendChild(grid);
  }

  // ---- Interactive Text Overlay ----
  function getActiveText() {
    if (!textItems.length) return null;
    return textItems.find((it) => it.id === activeTextId) || textItems[0];
  }

  function addTextItem() {
    const id = `txt-${Date.now()}-${Math.floor(Math.random() * 999)}`;
    textItems.push({
      id,
      text: "RawSeed",
      x: 0.5,
      y: 0.5,
      scale: 10,
      opacity: 95,
      color: "#ffffff",
      font: "sans",
      blend_mode: "normal",
      rotation: 0,
      enabled: true,
    });
    activeTextId = id;
    renderTextPanel();
    renderTextDragHandles();
    notifyChange(true);
  }

  function renderTextDragHandles() {
    if (!textLayerEl) return;
    textLayerEl.innerHTML = "";
    if (!B || B.getActiveCategory() !== "text_overlay") return;

    textItems.forEach((it, idx) => {
      if (!it.enabled || !it.text.trim()) return;
      const handle = document.createElement("div");
      handle.className = `text-drag-handle${it.id === activeTextId ? " active" : ""}`;
      handle.style.left = `${(it.x * 100).toFixed(2)}%`;
      handle.style.top = `${(it.y * 100).toFixed(2)}%`;
      const preview = it.text.trim().slice(0, 14);
      handle.textContent = `${idx + 1}: ${preview}`;

      let drag = null;
      handle.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        activeTextId = it.id;
        const rect = textLayerEl.getBoundingClientRect();
        drag = { sx: e.clientX, sy: e.clientY, bx: it.x, by: it.y, rect };
        handle.setPointerCapture(e.pointerId);
      });
      handle.addEventListener("pointermove", (e) => {
        if (!drag) return;
        e.preventDefault();
        it.x = Math.max(0.02, Math.min(0.98, drag.bx + (e.clientX - drag.sx) / Math.max(1, drag.rect.width)));
        it.y = Math.max(0.02, Math.min(0.98, drag.by + (e.clientY - drag.sy) / Math.max(1, drag.rect.height)));
        handle.style.left = `${(it.x * 100).toFixed(2)}%`;
        handle.style.top = `${(it.y * 100).toFixed(2)}%`;
      });
      const finish = () => {
        if (!drag) return;
        drag = null;
        renderTextPanel();
        renderTextDragHandles();
        notifyChange(true);
      };
      handle.addEventListener("pointerup", finish);
      handle.addEventListener("pointercancel", finish);
      textLayerEl.appendChild(handle);
    });
  }

  function renderTextPanel() {
    panelEl.innerHTML = "";
    const cur = getActiveText();
    if (cur) activeTextId = cur.id;

    const header = document.createElement("div");
    header.className = "style-panel-header";
    const title = document.createElement("span");
    title.className = "style-panel-title";
    title.textContent = "Text Overlay";
    const actions = document.createElement("div");
    actions.className = "style-panel-actions";
    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "mini-btn";
    addBtn.textContent = "+ Add";
    addBtn.addEventListener("click", addTextItem);
    const doneBtn = document.createElement("button");
    doneBtn.type = "button";
    doneBtn.className = "mini-btn primary";
    doneBtn.textContent = "Done";
    doneBtn.addEventListener("click", () => B.selectCategory("light", "exposure"));
    actions.append(addBtn, doneBtn);
    header.append(title, actions);
    panelEl.appendChild(header);

    if (!cur) {
      const hint = document.createElement("div");
      hint.className = "de-hint";
      hint.textContent = "Tap + Add to place crisp typography and drag it anywhere on the photo.";
      panelEl.appendChild(hint);
      return;
    }

    if (textItems.length > 1) {
      const layers = document.createElement("div");
      layers.className = "style-layer-strip";
      textItems.forEach((it, idx) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = `tool-chip${it.id === activeTextId ? " active" : ""}`;
        chip.textContent = `${idx + 1}. ${it.text.trim().slice(0, 10) || "Text"}`;
        chip.addEventListener("click", () => {
          activeTextId = it.id;
          renderTextPanel();
          renderTextDragHandles();
        });
        layers.appendChild(chip);
      });
      panelEl.appendChild(layers);
    }

    // Text input + Delete
    const inputRow = document.createElement("div");
    inputRow.className = "text-input-row";
    const txtIn = document.createElement("input");
    txtIn.type = "text";
    txtIn.className = "ai-chat-input";
    txtIn.maxLength = 120;
    txtIn.value = cur.text;
    txtIn.placeholder = "Type overlay text…";
    txtIn.addEventListener("input", () => {
      cur.text = txtIn.value;
      renderTextDragHandles();
      notifyChange(false);
    });
    txtIn.addEventListener("change", () => notifyChange(true));
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "mini-btn";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", () => {
      textItems = textItems.filter((x) => x.id !== cur.id);
      activeTextId = textItems[0]?.id || null;
      renderTextPanel();
      renderTextDragHandles();
      notifyChange(true);
    });
    inputRow.append(txtIn, delBtn);
    panelEl.appendChild(inputRow);

    // Font chips + Color swatches
    const styleRow = document.createElement("div");
    styleRow.className = "style-chip-strip";
    TEXT_FONTS.forEach((f) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `tool-chip${cur.font === f.v ? " active" : ""}`;
      btn.textContent = f.label;
      btn.addEventListener("click", () => {
        cur.font = f.v;
        renderTextPanel();
        notifyChange(true);
      });
      styleRow.appendChild(btn);
    });
    const swatches = document.createElement("div");
    swatches.className = "text-color-swatches";
    TEXT_SWATCHES.forEach((hex) => {
      const sw = document.createElement("button");
      sw.type = "button";
      sw.className = `color-swatch${cur.color.toLowerCase() === hex ? " active" : ""}`;
      sw.style.background = hex;
      sw.ariaLabel = `Color ${hex}`;
      sw.addEventListener("click", () => {
        cur.color = hex;
        renderTextPanel();
        notifyChange(true);
      });
      swatches.appendChild(sw);
    });
    const picker = document.createElement("input");
    picker.type = "color";
    picker.className = "text-color-picker";
    picker.value = cur.color;
    picker.addEventListener("input", () => {
      cur.color = picker.value;
      notifyChange(false);
    });
    picker.addEventListener("change", () => notifyChange(true));
    swatches.appendChild(picker);
    styleRow.appendChild(swatches);
    panelEl.appendChild(styleRow);

    // Blend modes
    const modeRow = document.createElement("div");
    modeRow.className = "style-chip-strip";
    TEXT_MODES.forEach((m) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `tool-chip${cur.blend_mode === m.v ? " active" : ""}`;
      btn.textContent = m.label;
      btn.addEventListener("click", () => {
        cur.blend_mode = m.v;
        renderTextPanel();
        notifyChange(true);
      });
      modeRow.appendChild(btn);
    });
    panelEl.appendChild(modeRow);

    // Scale, Opacity, Rotation sliders
    const grid = document.createElement("div");
    grid.className = "style-sliders-grid three-col";
    [
      { k: "scale", label: "Scale", min: 2, max: 35, step: 0.5, unit: "%" },
      { k: "opacity", label: "Opacity", min: 0, max: 100, step: 1, unit: "%" },
      { k: "rotation", label: "Rotate", min: -180, max: 180, step: 1, unit: "°" },
    ].forEach((sl) => {
      const col = document.createElement("div");
      col.className = "brush-slider-col";
      const r = document.createElement("div");
      r.className = "slider-header";
      const lbl = document.createElement("span");
      lbl.className = "brush-label";
      lbl.textContent = sl.label;
      const valEl = document.createElement("span");
      valEl.className = "slider-value";
      valEl.textContent = `${Math.round(cur[sl.k])}${sl.unit}`;
      r.append(lbl, valEl);
      const input = document.createElement("input");
      input.type = "range";
      input.className = "range-slider compact";
      input.min = String(sl.min);
      input.max = String(sl.max);
      input.step = String(sl.step);
      input.value = String(cur[sl.k]);
      input.addEventListener("input", () => {
        cur[sl.k] = parseFloat(input.value);
        valEl.textContent = `${Math.round(cur[sl.k])}${sl.unit}`;
        notifyChange(false);
      });
      input.addEventListener("change", () => notifyChange(true));
      col.append(r, input);
      grid.appendChild(col);
    });
    panelEl.appendChild(grid);
  }

  function renderEditCards(container, appendProCard) {
    Object.entries(TOOL_DEFS).forEach(([k, def]) => {
      const s = state[k];
      if (!def.isActive(s)) return;
      appendProCard(container, {
        tag: def.tag,
        title: def.title,
        detail: def.summary(s),
        enabled: s.enabled,
        onToggle: () => { s.enabled = !s.enabled; },
        onModify: () => B.selectCategory(k),
        onDelete: () => { state[k] = def.defaults(); },
      });
    });
    if (activeTextCount() > 0) {
      const count = activeTextCount();
      appendProCard(container, {
        tag: "TEXT",
        title: "Text Overlay",
        detail: `${count} text layer${count === 1 ? "" : "s"}`,
        enabled: textItems.some((t) => t.enabled),
        onToggle: () => {
          const next = !textItems.some((t) => t.enabled);
          textItems.forEach((t) => { t.enabled = next; });
        },
        onModify: () => B.selectCategory("text_overlay"),
        onDelete: () => {
          textItems = [];
          activeTextId = null;
          renderTextDragHandles();
        },
      });
    }
    if (isSignatureActive()) {
      const rec = sigLibrary.find((r) => r.id === sigState.signature_id);
      appendProCard(container, {
        tag: "SIGN",
        title: "Signature",
        detail: `${rec?.name || "PNG"} · ${Math.round(sigState.scale)}% · ${sigState.ink}`,
        enabled: sigState.enabled,
        onToggle: () => { sigState.enabled = !sigState.enabled; },
        onModify: () => B.selectCategory("signature"),
        onDelete: () => {
          sigState.signature_id = "";
          renderSignatureHandle();
        },
      });
    }
  }

  // ---- Signature (PNG Watermark) Library, Snap & Drag ----
  function getSelectedSignature() {
    return sigLibrary.find((r) => r.id === sigState.signature_id) || null;
  }

  async function fetchSignatureLibrary() {
    try {
      const resp = await fetch("/api/signatures", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      sigLibrary = Array.isArray(data.signatures) ? data.signatures : [];
      sigLibLoaded = true;
      if (sigState.signature_id && !getSelectedSignature()) {
        sigState.signature_id = "";
      }
      sigErrorMsg = "";
    } catch (err) {
      sigErrorMsg = err instanceof Error ? err.message : "Could not load saved signatures.";
    }
    if (B && B.getActiveCategory() === "signature") {
      renderSignaturePanel();
      renderSignatureHandle();
    }
  }

  function snapSignature(corner) {
    const rec = getSelectedSignature();
    const imgRect = sigLayerEl?.getBoundingClientRect();
    const pw = Math.max(1, imgRect?.width || B?.getImageMeta()?.width || 1000);
    const ph = Math.max(1, imgRect?.height || B?.getImageMeta()?.height || 1000);
    const sigAspect = rec ? rec.height / Math.max(1, rec.width) : 0.35;

    const wFrac = Math.max(0.05, Math.min(0.6, sigState.scale / 100));
    const hFrac = wFrac * sigAspect * (pw / ph);
    const shortEdge = Math.min(pw, ph);
    const padX = ((sigState.padding / 100) * shortEdge) / pw;
    const padY = ((sigState.padding / 100) * shortEdge) / ph;

    if (corner === "tl") {
      sigState.x = padX + wFrac * 0.5;
      sigState.y = padY + hFrac * 0.5;
    } else if (corner === "tr") {
      sigState.x = 1 - padX - wFrac * 0.5;
      sigState.y = padY + hFrac * 0.5;
    } else if (corner === "bl") {
      sigState.x = padX + wFrac * 0.5;
      sigState.y = 1 - padY - hFrac * 0.5;
    } else if (corner === "bc") {
      sigState.x = 0.5;
      sigState.y = 1 - padY - hFrac * 0.5;
    } else {
      sigState.x = 1 - padX - wFrac * 0.5;
      sigState.y = 1 - padY - hFrac * 0.5;
    }
    sigState.x = Math.max(0.01, Math.min(0.99, sigState.x));
    sigState.y = Math.max(0.01, Math.min(0.99, sigState.y));
    renderSignatureHandle();
    notifyChange(true);
  }

  function renderSignatureHandle() {
    if (!sigLayerEl) return;
    sigLayerEl.innerHTML = "";
    if (!B || B.getActiveCategory() !== "signature" || !isSignatureActive()) return;
    const rec = getSelectedSignature();
    const rect = sigLayerEl.getBoundingClientRect();
    const pw = Math.max(1, rect.width || 1);
    const ph = Math.max(1, rect.height || 1);
    const sigAspect = rec ? rec.height / Math.max(1, rec.width) : 0.35;
    const wPct = Math.max(5, Math.min(60, sigState.scale));
    const hPct = Math.max(4, wPct * sigAspect * (pw / ph));

    const box = document.createElement("div");
    box.className = "sig-drag-box";
    box.style.left = `${(sigState.x * 100).toFixed(2)}%`;
    box.style.top = `${(sigState.y * 100).toFixed(2)}%`;
    box.style.width = `${wPct.toFixed(2)}%`;
    box.style.height = `${hPct.toFixed(2)}%`;

    let drag = null;
    box.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const r = sigLayerEl.getBoundingClientRect();
      drag = { sx: e.clientX, sy: e.clientY, bx: sigState.x, by: sigState.y, r };
      box.setPointerCapture(e.pointerId);
    });
    box.addEventListener("pointermove", (e) => {
      if (!drag) return;
      e.preventDefault();
      sigState.x = Math.max(0.01, Math.min(0.99, drag.bx + (e.clientX - drag.sx) / Math.max(1, drag.r.width)));
      sigState.y = Math.max(0.01, Math.min(0.99, drag.by + (e.clientY - drag.sy) / Math.max(1, drag.r.height)));
      box.style.left = `${(sigState.x * 100).toFixed(2)}%`;
      box.style.top = `${(sigState.y * 100).toFixed(2)}%`;
    });
    const endDrag = () => {
      if (!drag) return;
      drag = null;
      notifyChange(true);
    };
    box.addEventListener("pointerup", endDrag);
    box.addEventListener("pointercancel", endDrag);
    sigLayerEl.appendChild(box);
  }

  function renderSignaturePanel() {
    panelEl.innerHTML = "";
    const header = document.createElement("div");
    header.className = "style-panel-header";
    const title = document.createElement("span");
    title.className = "style-panel-title";
    title.textContent = "Signature";

    const actions = document.createElement("div");
    actions.className = "style-panel-actions";
    const fileIn = document.createElement("input");
    fileIn.type = "file";
    fileIn.accept = ".png,image/png";
    fileIn.hidden = true;
    fileIn.addEventListener("change", async () => {
      const f = fileIn.files && fileIn.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      try {
        const resp = await fetch("/api/signatures", { method: "POST", body: fd });
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(payload.detail || `Upload failed (HTTP ${resp.status})`);
        sigLibrary.push(payload);
        sigState.signature_id = payload.id;
        sigState.enabled = true;
        sigErrorMsg = "";
        snapSignature("br");
        renderSignaturePanel();
        renderSignatureHandle();
      } catch (err) {
        sigErrorMsg = err instanceof Error ? err.message : "Could not upload signature PNG.";
        renderSignaturePanel();
      }
    });

    const uploadBtn = document.createElement("button");
    uploadBtn.type = "button";
    uploadBtn.className = "mini-btn";
    uploadBtn.textContent = "+ Upload PNG";
    uploadBtn.addEventListener("click", () => {
      fileIn.value = "";
      fileIn.click();
    });
    const doneBtn = document.createElement("button");
    doneBtn.type = "button";
    doneBtn.className = "mini-btn primary";
    doneBtn.textContent = "Done";
    doneBtn.addEventListener("click", () => B.selectCategory("light", "exposure"));
    actions.append(fileIn, uploadBtn, doneBtn);
    header.append(title, actions);
    panelEl.appendChild(header);

    if (sigErrorMsg) {
      const err = document.createElement("div");
      err.className = "sig-status-err";
      err.textContent = sigErrorMsg;
      panelEl.appendChild(err);
    }

    // Saved PNG Library Strip
    const lib = document.createElement("div");
    lib.className = "sig-library-strip";
    if (sigLibrary.length === 0) {
      const hint = document.createElement("div");
      hint.className = "de-hint";
      hint.textContent = "Upload a transparent .PNG signature once — it stays saved privately in signatures/.";
      lib.appendChild(hint);
    } else {
      sigLibrary.forEach((rec) => {
        const wrap = document.createElement("div");
        wrap.className = `sig-thumb${sigState.signature_id === rec.id ? " active" : ""}`;
        wrap.title = rec.name;
        const img = document.createElement("img");
        img.src = `${rec.preview_url}?t=1`;
        img.alt = rec.name;
        wrap.addEventListener("click", () => {
          sigState.signature_id = sigState.signature_id === rec.id ? "" : rec.id;
          sigState.enabled = true;
          renderSignaturePanel();
          renderSignatureHandle();
          notifyChange(true);
        });
        const del = document.createElement("button");
        del.type = "button";
        del.className = "sig-thumb-del";
        del.textContent = "×";
        del.setAttribute("aria-label", `Delete ${rec.name}`);
        del.addEventListener("click", async (e) => {
          e.stopPropagation();
          try {
            await fetch(`/api/signatures/${rec.id}`, { method: "DELETE" });
          } catch (_) {}
          sigLibrary = sigLibrary.filter((x) => x.id !== rec.id);
          if (sigState.signature_id === rec.id) sigState.signature_id = "";
          renderSignaturePanel();
          renderSignatureHandle();
          notifyChange(true);
        });
        wrap.append(img, del);
        lib.appendChild(wrap);
      });
    }
    panelEl.appendChild(lib);

    if (!sigState.signature_id) return;

    // Ink color chips
    const inkRow = document.createElement("div");
    inkRow.className = "style-chip-strip";
    SIG_INKS.forEach((ik) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `tool-chip${sigState.ink === ik.v ? " active" : ""}`;
      btn.textContent = ik.label;
      btn.addEventListener("click", () => {
        sigState.ink = ik.v;
        sigState.enabled = true;
        renderSignaturePanel();
        notifyChange(true);
      });
      inkRow.appendChild(btn);
    });
    panelEl.appendChild(inkRow);

    // 1-tap corner snap buttons
    const snapRow = document.createElement("div");
    snapRow.className = "style-chip-strip";
    SIG_SNAPS.forEach((sn) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tool-chip";
      btn.textContent = sn.label;
      btn.addEventListener("click", () => snapSignature(sn.v));
      snapRow.appendChild(btn);
    });
    panelEl.appendChild(snapRow);

    // Scale, Opacity, Edge Padding sliders
    const grid = document.createElement("div");
    grid.className = "style-sliders-grid three-col";
    [
      { k: "scale", label: "Scale", min: 5, max: 60, step: 1, unit: "%" },
      { k: "opacity", label: "Opacity", min: 10, max: 100, step: 1, unit: "%" },
      { k: "padding", label: "Padding", min: 0, max: 20, step: 0.5, unit: "%" },
    ].forEach((sl) => {
      const col = document.createElement("div");
      col.className = "brush-slider-col";
      const r = document.createElement("div");
      r.className = "slider-header";
      const lbl = document.createElement("span");
      lbl.className = "brush-label";
      lbl.textContent = sl.label;
      const valEl = document.createElement("span");
      valEl.className = "slider-value";
      valEl.textContent = `${sl.k === "padding" ? Number(sigState[sl.k]).toFixed(1) : Math.round(sigState[sl.k])}${sl.unit}`;
      r.append(lbl, valEl);
      const input = document.createElement("input");
      input.type = "range";
      input.className = "range-slider compact";
      input.min = String(sl.min);
      input.max = String(sl.max);
      input.step = String(sl.step);
      input.value = String(sigState[sl.k]);
      input.addEventListener("input", () => {
        sigState[sl.k] = parseFloat(input.value);
        valEl.textContent = `${sl.k === "padding" ? Number(sigState[sl.k]).toFixed(1) : Math.round(sigState[sl.k])}${sl.unit}`;
        renderSignatureHandle();
        notifyChange(false);
      });
      input.addEventListener("change", () => notifyChange(true));
      col.append(r, input);
      grid.appendChild(col);
    });
    panelEl.appendChild(grid);
  }

  // ---- Interactive Portrait Bokeh Focus Reticle ----
  function renderBokehReticle() {
    if (!bokehLayerEl) return;
    bokehLayerEl.innerHTML = "";
    if (!B || B.getActiveCategory() !== "bokeh") return;
    const s = state.bokeh;
    const rect = bokehLayerEl.getBoundingClientRect();
    const w = Math.max(1, rect.width);
    const h = Math.max(1, rect.height);
    const aspect = w / h;

    const ring = document.createElement("div");
    ring.className = `bokeh-reticle${s.mode === "tilt" ? " is-tilt" : ""}`;
    if (s.mode === "tilt") {
      const bandH = Math.max(12, s.focus_size * 0.7);
      ring.style.left = "0";
      ring.style.right = "0";
      ring.style.top = `${(s.y * 100).toFixed(2)}%`;
      ring.style.height = `${bandH.toFixed(1)}%`;
    } else {
      const rxNorm = s.mode === "portrait" ? (s.focus_size / 100) * 0.48 * 0.78 : (s.focus_size / 100) * 0.48;
      const ryNorm = s.mode === "portrait" ? (s.focus_size / 100) * 0.48 * 1.18 : (s.focus_size / 100) * 0.48;
      const rw = (aspect > 1 ? rxNorm / aspect : rxNorm) * 200;
      const rh = (aspect < 1 ? ryNorm * aspect : ryNorm) * 200;
      ring.style.left = `${(s.x * 100).toFixed(2)}%`;
      ring.style.top = `${(s.y * 100).toFixed(2)}%`;
      ring.style.width = `${Math.max(10, rw).toFixed(1)}%`;
      ring.style.height = `${Math.max(10, rh).toFixed(1)}%`;
    }

    const dot = document.createElement("div");
    dot.className = "bokeh-focus-dot";
    dot.style.left = `${(s.x * 100).toFixed(2)}%`;
    dot.style.top = `${(s.y * 100).toFixed(2)}%`;

    let dragging = false;
    const setPos = (clientX, clientY) => {
      const r = bokehLayerEl.getBoundingClientRect();
      s.x = Math.max(0.05, Math.min(0.95, (clientX - r.left) / Math.max(1, r.width)));
      s.y = Math.max(0.05, Math.min(0.95, (clientY - r.top) / Math.max(1, r.height)));
      s.enabled = true;
      renderBokehReticle();
    };
    bokehLayerEl.onpointerdown = (e) => {
      e.preventDefault();
      e.stopPropagation();
      dragging = true;
      bokehLayerEl.setPointerCapture(e.pointerId);
      setPos(e.clientX, e.clientY);
    };
    bokehLayerEl.onpointermove = (e) => {
      if (!dragging) return;
      e.preventDefault();
      setPos(e.clientX, e.clientY);
    };
    bokehLayerEl.onpointerup = () => {
      if (!dragging) return;
      dragging = false;
      if (s.blur < 0.5) {
        s.blur = 45;
        renderStandardToolPanel("bokeh");
      }
      notifyChange(true);
    };
    bokehLayerEl.onpointercancel = () => { dragging = false; };

    bokehLayerEl.append(ring, dot);
  }

  function onSelectCategory(cat) {
    if (!panelEl) return;
    if (cat === "text_overlay") {
      renderTextPanel();
      renderTextDragHandles();
      if (bokehLayerEl) bokehLayerEl.innerHTML = "";
      if (sigLayerEl) sigLayerEl.innerHTML = "";
    } else if (cat === "signature") {
      if (textLayerEl) textLayerEl.innerHTML = "";
      if (bokehLayerEl) bokehLayerEl.innerHTML = "";
      renderSignaturePanel();
      renderSignatureHandle();
      if (!sigLibLoaded) fetchSignatureLibrary();
    } else if (TOOL_DEFS[cat]) {
      renderStandardToolPanel(cat);
      if (textLayerEl) textLayerEl.innerHTML = "";
      if (sigLayerEl) sigLayerEl.innerHTML = "";
      if (cat === "bokeh") renderBokehReticle();
      else if (bokehLayerEl) bokehLayerEl.innerHTML = "";
    }
  }

  function resetAll() {
    initState();
    if (textLayerEl) textLayerEl.innerHTML = "";
    if (bokehLayerEl) bokehLayerEl.innerHTML = "";
    if (sigLayerEl) sigLayerEl.innerHTML = "";
    if (panelEl) panelEl.innerHTML = "";
  }

  function init() {
    B = window.RawSeedBridge;
    panelEl = document.getElementById("style-tool-panel");
    textLayerEl = document.getElementById("text-overlay-layer");
    bokehLayerEl = document.getElementById("bokeh-focus-layer");
    sigLayerEl = document.getElementById("signature-drag-layer");
    window.RawSeedStyle = {
      buildExtraLayers,
      countActiveSteps,
      renderEditCards,
      onSelectCategory,
      resetAll,
      isToolActive: (key) => {
        if (key === "text_overlay") return activeTextCount() > 0;
        if (key === "signature") return isSignatureActive();
        return Boolean(TOOL_DEFS[key] && TOOL_DEFS[key].isActive(state[key]));
      },
      getSnapshot: () => JSON.parse(JSON.stringify({ state, textItems, sigState })),
      applySnapshot: (snap) => {
        if (!snap) return;
        if (snap.state) {
          Object.keys(TOOL_DEFS).forEach((k) => {
            if (snap.state[k]) state[k] = JSON.parse(JSON.stringify(snap.state[k]));
          });
        }
        if (Array.isArray(snap.textItems)) textItems = JSON.parse(JSON.stringify(snap.textItems));
        if (snap.sigState) sigState = JSON.parse(JSON.stringify(snap.sigState));
        const activeCat = B?.getActiveCategory?.() || "";
        if (activeCat === "text_overlay") { renderTextPanel(); renderTextDragHandles(); }
        else if (activeCat === "signature") { renderSignaturePanel(); renderSignatureHandle(); }
        else if (TOOL_DEFS[activeCat]) {
          renderStandardToolPanel(activeCat);
          if (activeCat === "bokeh") renderBokehReticle();
        }
      },
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
