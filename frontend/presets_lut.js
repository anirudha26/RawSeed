(() => {
  // Step 5: Custom Named Presets (localStorage) + Private .CUBE 3D LUT Library.

  const STORAGE_KEY = "rawseed_presets_v1";
  let lutLibrary = [];
  let lutLoaded = false;
  let lutError = "";
  let lutState = { enabled: true, lut_id: "", strength: 100 };
  let B = null;
  let panelEl = null;

  const SIGNATURE_TEMPLATES = [
    {
      id: "1",
      badge: "16-BIT CR3",
      name: "High-Contrast Alpine",
      desc: "Dynamic range stress test — recover snow peaks and lift valley shadows.",
      edits: [
        { type: "highlights", value: -42 },
        { type: "shadows", value: 36 },
        { type: "whites", value: 14 },
        { type: "blacks", value: -12 },
        { type: "contrast", value: 16 },
        { type: "clarity", value: 20 },
        { type: "dehaze", value: 22 },
        { type: "vibrance", value: 14 },
      ],
      style: {},
    },
    {
      id: "2",
      badge: "14-BIT DNG",
      name: "Golden Hour Portrait",
      desc: "Backlit skin tones, warm rim light, and creamy f/1.4 portrait bokeh.",
      edits: [
        { type: "temperature", value: 24 },
        { type: "tint", value: 4 },
        { type: "exposure", value: 0.35 },
        { type: "shadows", value: 28 },
        { type: "highlights", value: -18 },
        { type: "vibrance", value: 16 },
        { type: "fade", value: 10 },
      ],
      style: {
        bokeh: { enabled: true, blur: 55, focus_size: 40, feather: 58, highlight_bokeh: 70, mode: "portrait", aperture: "round", x: 0.5, y: 0.42 },
        glamour_glow: { enabled: true, glow: 22, warmth: 24, saturation: 6 },
      },
    },
    {
      id: "3",
      badge: "14-BIT ARW",
      name: "Neon Rain Street",
      desc: "High-ISO night street scene — ideal for Denoise, Halation & Anamorphic Flare.",
      edits: [
        { type: "contrast", value: 18 },
        { type: "shadows", value: 18 },
        { type: "blacks", value: -14 },
        { type: "temperature", value: -8 },
        { type: "vibrance", value: 18 },
        { type: "denoise_luma", value: 32 },
        { type: "denoise_color", value: 40 },
      ],
      style: {
        halation: { enabled: true, amount: 46, radius: 34, warmth: 72 },
        anamorphic_flare: { enabled: true, intensity: 58, stretch: 72, threshold: 70, angle: 0, tint: "blue" },
      },
    },
  ];

  function applySignatureTemplate(id) {
    const tpl = SIGNATURE_TEMPLATES.find((t) => t.id === String(id));
    if (!tpl || !window.RawSeedPresetBridge) return false;
    const baseSnap = window.RawSeedPresetBridge.capture();
    if (!baseSnap) return false;

    const now = Date.now();
    const editStack = tpl.edits.map((e, i) => ({
      id: `tpl-${tpl.id}-${now}-${i}`,
      type: e.type,
      enabled: true,
      params: { value: e.value },
    }));

    const styleSnap = window.RawSeedStyle?.getSnapshot ? window.RawSeedStyle.getSnapshot() : { state: {}, textItems: [], sigState: null };
    if (styleSnap.state && tpl.style) {
      Object.entries(tpl.style).forEach(([k, v]) => {
        styleSnap.state[k] = JSON.parse(JSON.stringify(v));
      });
    }

    window.RawSeedPresetBridge.apply({
      editStack,
      proState: baseSnap.proState,
      styleSnap,
      lutSnap: baseSnap.lutSnap,
    });
    return true;
  }

  window.RawSeedTemplates = {
    list: () => SIGNATURE_TEMPLATES.slice(),
    apply: applySignatureTemplate,
  };

  function loadCustomPresets() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const arr = raw ? JSON.parse(raw) : [];
      return Array.isArray(arr) ? arr : [];
    } catch (_) {
      return [];
    }
  }

  function saveCustomPresets(list) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
    } catch (_) {}
  }

  function isLutActive() {
    return lutState.enabled && Boolean(lutState.lut_id) && lutState.strength >= 0.5;
  }

  function notifyChange(immediate = true) {
    if (!B) return;
    B.updateIndicators();
    B.scheduleRender(immediate);
  }

  async function fetchLuts() {
    try {
      const resp = await fetch("/api/luts", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      lutLibrary = Array.isArray(data.luts) ? data.luts : [];
      lutLoaded = true;
      if (lutState.lut_id && !lutLibrary.some((l) => l.id === lutState.lut_id)) {
        lutState.lut_id = "";
      }
      lutError = "";
    } catch (err) {
      lutError = err instanceof Error ? err.message : "Could not load LUTs.";
    }
    if (B?.getActiveCategory?.() === "lut3d") renderPanel();
  }

  function renderPanel() {
    if (!panelEl) return;
    panelEl.innerHTML = "";

    // Header
    const header = document.createElement("div");
    header.className = "style-panel-header";
    const title = document.createElement("span");
    title.className = "style-panel-title";
    title.textContent = "Presets & 3D LUTs";

    const actions = document.createElement("div");
    actions.className = "style-panel-actions";
    const fileIn = document.createElement("input");
    fileIn.type = "file";
    fileIn.accept = ".cube";
    fileIn.hidden = true;
    fileIn.addEventListener("change", async () => {
      const f = fileIn.files && fileIn.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      try {
        const resp = await fetch("/api/luts", { method: "POST", body: fd });
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(payload.detail || `Import failed (HTTP ${resp.status})`);
        lutLibrary.push(payload);
        lutState.lut_id = payload.id;
        lutState.strength = 100;
        lutState.enabled = true;
        lutError = "";
        renderPanel();
        notifyChange(true);
      } catch (err) {
        lutError = err instanceof Error ? err.message : "Invalid .CUBE file.";
        renderPanel();
      }
    });

    const impBtn = document.createElement("button");
    impBtn.type = "button";
    impBtn.className = "mini-btn";
    impBtn.textContent = "+ .CUBE";
    impBtn.addEventListener("click", () => {
      fileIn.value = "";
      fileIn.click();
    });

    const doneBtn = document.createElement("button");
    doneBtn.type = "button";
    doneBtn.className = "mini-btn primary";
    doneBtn.textContent = "Done";
    doneBtn.addEventListener("click", () => B.selectCategory("light", "exposure"));
    actions.append(fileIn, impBtn, doneBtn);
    header.append(title, actions);
    panelEl.appendChild(header);

    if (lutError) {
      const err = document.createElement("div");
      err.className = "sig-status-err";
      err.textContent = lutError;
      panelEl.appendChild(err);
    }

    // ---- Signature Templates (advertised flagship looks) ----
    const tplLabel = document.createElement("div");
    tplLabel.className = "drawer-section-title";
    tplLabel.textContent = "Signature Templates";
    panelEl.appendChild(tplLabel);

    const tplGrid = document.createElement("div");
    tplGrid.className = "sig-template-grid";
    SIGNATURE_TEMPLATES.forEach((tpl) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "sig-template-card";
      card.innerHTML = `
        <span class="sig-template-badge">${tpl.badge}</span>
        <strong class="sig-template-name">${tpl.name}</strong>
        <span class="sig-template-desc">${tpl.desc}</span>
      `;
      card.addEventListener("click", () => applySignatureTemplate(tpl.id));
      tplGrid.appendChild(card);
    });
    panelEl.appendChild(tplGrid);

    // ---- Custom Presets Section ----
    const pRow = document.createElement("div");
    pRow.className = "text-input-row";
    const nameIn = document.createElement("input");
    nameIn.type = "text";
    nameIn.className = "ai-chat-input";
    nameIn.maxLength = 32;
    nameIn.placeholder = "Save current edit as preset… e.g. Alpine Crisp";
    const saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.className = "mini-btn primary";
    saveBtn.textContent = "Save";
    saveBtn.addEventListener("click", () => {
      const label = nameIn.value.trim();
      if (!label || !window.RawSeedPresetBridge) return;
      const snap = window.RawSeedPresetBridge.capture();
      if (!snap) return;
      const list = loadCustomPresets();
      list.push({ id: `pr-${Date.now()}`, name: label, snap });
      saveCustomPresets(list);
      nameIn.value = "";
      renderPanel();
    });
    pRow.append(nameIn, saveBtn);
    panelEl.appendChild(pRow);

    const presets = loadCustomPresets();
    if (presets.length > 0) {
      const strip = document.createElement("div");
      strip.className = "style-chip-strip";
      presets.forEach((pr) => {
        const wrap = document.createElement("span");
        wrap.className = "preset-pill-wrap";
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tool-chip";
        btn.textContent = pr.name;
        btn.addEventListener("click", () => {
          window.RawSeedPresetBridge?.apply(pr.snap);
        });
        const del = document.createElement("button");
        del.type = "button";
        del.className = "preset-pill-del";
        del.textContent = "×";
        del.ariaLabel = `Delete preset ${pr.name}`;
        del.addEventListener("click", (e) => {
          e.stopPropagation();
          saveCustomPresets(loadCustomPresets().filter((x) => x.id !== pr.id));
          renderPanel();
        });
        wrap.append(btn, del);
        strip.appendChild(wrap);
      });
      panelEl.appendChild(strip);
    }

    // ---- .CUBE 3D LUT Library Strip ----
    const lStrip = document.createElement("div");
    lStrip.className = "style-chip-strip";
    if (lutLibrary.length === 0) {
      const hint = document.createElement("div");
      hint.className = "de-hint";
      hint.textContent = "Import any free .CUBE 3D LUT (17³ / 33³ / 65³) to grade at full 16-bit precision.";
      lStrip.appendChild(hint);
    } else {
      lutLibrary.forEach((lut) => {
        const wrap = document.createElement("span");
        wrap.className = "preset-pill-wrap";
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `tool-chip${lutState.lut_id === lut.id ? " active" : ""}`;
        btn.textContent = `${lut.name} (${lut.size}³)`;
        btn.addEventListener("click", () => {
          lutState.lut_id = lutState.lut_id === lut.id ? "" : lut.id;
          lutState.enabled = true;
          renderPanel();
          notifyChange(true);
        });
        const del = document.createElement("button");
        del.type = "button";
        del.className = "preset-pill-del";
        del.textContent = "×";
        del.ariaLabel = `Delete LUT ${lut.name}`;
        del.addEventListener("click", async (e) => {
          e.stopPropagation();
          await fetch(`/api/luts/${lut.id}`, { method: "DELETE" }).catch(() => {});
          lutLibrary = lutLibrary.filter((x) => x.id !== lut.id);
          if (lutState.lut_id === lut.id) lutState.lut_id = "";
          renderPanel();
          notifyChange(true);
        });
        wrap.append(btn, del);
        lStrip.appendChild(wrap);
      });
    }
    panelEl.appendChild(lStrip);

    // Strength slider when a LUT is active
    if (lutState.lut_id) {
      const row = document.createElement("div");
      row.className = "slider-header";
      const lbl = document.createElement("span");
      lbl.className = "brush-label";
      lbl.textContent = "LUT Strength";
      const valEl = document.createElement("span");
      valEl.className = "slider-value";
      valEl.textContent = `${Math.round(lutState.strength)}%`;
      row.append(lbl, valEl);
      const input = document.createElement("input");
      input.type = "range";
      input.className = "range-slider compact";
      input.min = "0";
      input.max = "100";
      input.step = "1";
      input.value = String(lutState.strength);
      input.addEventListener("input", () => {
        lutState.strength = parseFloat(input.value);
        valEl.textContent = `${Math.round(lutState.strength)}%`;
        notifyChange(false);
      });
      input.addEventListener("change", () => notifyChange(true));
      panelEl.append(row, input);
    }
  }

  function init() {
    B = window.RawSeedBridge;
    panelEl = document.getElementById("style-tool-panel");
    window.RawSeedLuts = {
      isActive: isLutActive,
      buildExtra: () => (isLutActive() ? { lut3d: { ...lutState } } : {}),
      getSnapshot: () => JSON.parse(JSON.stringify(lutState)),
      applySnapshot: (snap) => {
        if (!snap) return;
        lutState = JSON.parse(JSON.stringify(snap));
        if (B?.getActiveCategory?.() === "lut3d") renderPanel();
      },
      renderEditCard: (container, appendProCard) => {
        if (!isLutActive()) return;
        const rec = lutLibrary.find((l) => l.id === lutState.lut_id);
        appendProCard(container, {
          tag: "LUT",
          title: rec ? rec.name : "3D LUT",
          detail: `${Math.round(lutState.strength)}% strength`,
          enabled: lutState.enabled,
          onToggle: () => { lutState.enabled = !lutState.enabled; },
          onModify: () => B.selectCategory("lut3d"),
          onDelete: () => { lutState.lut_id = ""; },
        });
      },
      resetAll: () => {
        lutState = { enabled: true, lut_id: "", strength: 100 };
      },
      onSelect: () => {
        renderPanel();
        if (!lutLoaded) fetchLuts();
      },
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
