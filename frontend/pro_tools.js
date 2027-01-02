(() => {
  // Layer 8 Pro Tools UI: Searchable Drawer, Curves, HSL, Colour Grade,
  // Selective Tap-Point Pins, Perspective, and Gallery Frames.
  const DRAWER_TOOLS = [
    { label: "Tune Light", group: "refine", cat: "light", tool: "exposure", kw: "exposure contrast highlights shadows whites blacks fade" },
    { label: "Color", group: "refine", cat: "color", tool: "temperature", kw: "temperature tint vibrance saturation bw monochrome" },
    { label: "Curves", group: "refine", cat: "curves", kw: "rgb tone curve spline contrast" },
    { label: "Colour (HSL)", group: "refine", cat: "hsl", kw: "hue saturation luminance red orange yellow green blue" },
    { label: "Colour Grade", group: "refine", cat: "grade", kw: "split tone shadows midtones highlights wheel" },
    { label: "Tonal Contrast", group: "refine", cat: "detail", tool: "tonal_mid", kw: "low mid high tone contrast" },
    { label: "Details", group: "refine", cat: "detail", tool: "structure", kw: "structure sharpness sharpening unsharp micro" },
    { label: "Dehaze", group: "refine", cat: "detail", tool: "dehaze", kw: "fog haze mist atmosphere" },
    { label: "Denoise", group: "refine", cat: "detail", tool: "denoise_luma", kw: "noise grain reduce chroma luma" },
    { label: "Clarity & Amb", group: "refine", cat: "detail", tool: "clarity", kw: "clarity ambiance pop" },
    { label: "Crop & Rotate", group: "fix", cat: "crop", kw: "crop straighten rotate flip aspect ratio" },
    { label: "Perspective", group: "fix", cat: "perspective", kw: "keystone tilt vertical horizontal homography" },
    { label: "Selective", group: "fix", cat: "selective", kw: "pin tap point u-point spot brightness" },
    { label: "Healing Brush", group: "fix", cat: "heal", kw: "inpaint dust spot blemish wire telea" },
    { label: "Brush Mask", group: "fix", cat: "brush", kw: "paint mask feather eraser local" },
    { label: "Grainy Film", group: "style", cat: "film", kw: "film preset grain analog vintage cinema bw" },
    { label: "Presets & LUTs", group: "style", cat: "lut3d", kw: "preset save custom cube 3d lut import grade" },
    { label: "Double Exposure", group: "style", cat: "blend", kw: "overlay blend screen add multiply" },
    { label: "Vignette", group: "style", cat: "detail", tool: "vignette", kw: "edges darken border" },
    { label: "Frames", group: "style", cat: "frames", kw: "border white black gallery exif caption" },
    // Layer 9: Optical & Creative STYLE Tools
    { label: "Bokeh (Portrait)", group: "style", cat: "bokeh", kw: "portrait depth of field blur f1.4 lens aperture orbs background" },
    { label: "Bloom", group: "style", cat: "bloom", kw: "glow highlight soft screen mist optical" },
    { label: "Starburst", group: "style", cat: "starburst", kw: "sunburst diffraction star rays lights 6 point 8 point" },
    { label: "Anamorphic Flare", group: "style", cat: "anamorphic_flare", kw: "cinema streak horizontal blue amber sci-fi lens flare" },
    { label: "Tilt-Shift", group: "style", cat: "tilt_shift", kw: "miniature diorama fake toy focus band blur plane aerial" },
    { label: "Palette Frame", group: "style", cat: "palette_frame", kw: "color swatch hex pantone dominant gallery border exif" },
    { label: "Halation", group: "style", cat: "halation", kw: "red orange analog film edge glow" },
    { label: "Chromatic Aberration", group: "style", cat: "chromatic_aberration", kw: "lens fringe red cyan blue yellow shift" },
    { label: "Glamour Glow", group: "style", cat: "glamour_glow", kw: "dreamy diffuse warm soft skin" },
    { label: "Motion Blur", group: "style", cat: "motion_blur", kw: "speed angle direction blur streak" },
    { label: "Black & White", group: "style", cat: "bw_darkroom", kw: "monochrome filter red orange yellow green grain" },
    { label: "Drama", group: "style", cat: "drama", kw: "gritty local tone contrast punch" },
    { label: "HDR-scape", group: "style", cat: "hdr_scape", kw: "hdr tone mapping dynamic range crisp" },
    { label: "Vintage", group: "style", cat: "vintage", kw: "retro faded analog film warm teal olive" },
    { label: "Retrolux", group: "style", cat: "retrolux", kw: "light leak gradient flare retro" },
    { label: "Noir", group: "style", cat: "noir", kw: "moody cinema black white wash silver" },
    { label: "Grunge", group: "style", cat: "grunge", kw: "scratch dust texture distress film" },
    { label: "Text Overlay", group: "style", cat: "text_overlay", kw: "typography caption title font watermark" },
    { label: "Signature", group: "style", cat: "signature", kw: "watermark png logo stamp copyright corner ink gold white black" },
  ];

  const HSL_COLORS = ["red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta"];
  const CURVE_COLORS = { rgb: "#f2f2f6", r: "#f87171", g: "#4ade80", b: "#60a5fa" };

  let B = null;
  let state = null;
  let drawerGroup = "all";
  let activeCurveCh = "rgb";
  let activeHslCh = "red";
  let activeGradeZone = "shadows";
  let activePinId = null;

  function isCurvesActive() {
    if (!state.curves.enabled) return false;
    return ["rgb", "r", "g", "b"].some((ch) => {
      const pts = state.curves[ch];
      return pts.length > 2 || pts.some(([x, y]) => Math.abs(x - y) > 0.005);
    });
  }

  function isHslActive() {
    if (!state.hsl.enabled) return false;
    return HSL_COLORS.some((c) => {
      const o = state.hsl[c];
      return Math.abs(o.h) >= 0.5 || Math.abs(o.s) >= 0.5 || Math.abs(o.l) >= 0.5;
    });
  }

  function isGradeActive() {
    if (!state.color_grade.enabled) return false;
    return ["shadows", "midtones", "highlights"].some((z) => state.color_grade[z].strength >= 0.5);
  }

  function isSelectiveActive() {
    return state.selective.some((p) => p.enabled && (Math.abs(p.brightness) >= 0.5 || Math.abs(p.contrast) >= 0.5 || Math.abs(p.saturation) >= 0.5));
  }

  function isPerspectiveActive() {
    if (!state.perspective.enabled) return false;
    const p = state.perspective;
    return Math.abs(p.vertical) >= 0.5 || Math.abs(p.horizontal) >= 0.5 || Math.abs(p.rotate) >= 0.1;
  }

  function isFramesActive() {
    return state.frames.enabled && state.frames.style !== "none" && state.frames.width >= 0.5;
  }

  function buildExtraLayers() {
    const out = {};
    if (isCurvesActive()) out.curves = { rgb: state.curves.rgb, r: state.curves.r, g: state.curves.g, b: state.curves.b };
    if (isHslActive()) out.hsl = state.hsl;
    if (isGradeActive()) out.color_grade = state.color_grade;
    if (isSelectiveActive()) out.selective = state.selective;
    if (isPerspectiveActive()) out.perspective = state.perspective;
    if (isFramesActive()) out.frames = { style: state.frames.style, width: state.frames.width, caption: state.frames.caption };
    if (window.RawSeedStyle?.buildExtraLayers) {
      Object.assign(out, window.RawSeedStyle.buildExtraLayers());
    }
    if (window.RawSeedLuts?.buildExtra) {
      Object.assign(out, window.RawSeedLuts.buildExtra());
    }
    return out;
  }

  function countActiveSteps() {
    const base = [isCurvesActive(), isHslActive(), isGradeActive(), isSelectiveActive(), isPerspectiveActive(), isFramesActive()].filter(Boolean).length;
    const extra = window.RawSeedStyle?.countActiveSteps ? window.RawSeedStyle.countActiveSteps() : 0;
    const lutN = window.RawSeedLuts?.isActive?.() ? 1 : 0;
    return base + extra + lutN;
  }

  // ---- Searchable Drawer ----
  const drawerBtn = document.getElementById("tools-drawer-btn");
  const drawerBackdrop = document.getElementById("tools-drawer-backdrop");
  const drawerClose = document.getElementById("tools-drawer-close");
  const searchInput = document.getElementById("tools-search-input");
  const groupBtns = Array.from(document.querySelectorAll(".drawer-group-btn"));
  const drawerGrid = document.getElementById("tools-drawer-grid");

  function isTileActive(item) {
    if (item.cat === "curves") return isCurvesActive();
    if (item.cat === "hsl") return isHslActive();
    if (item.cat === "grade") return isGradeActive();
    if (item.cat === "selective") return isSelectiveActive();
    if (item.cat === "perspective") return isPerspectiveActive();
    if (item.cat === "frames") return isFramesActive();
    if (window.RawSeedStyle?.isToolActive && window.RawSeedStyle.isToolActive(item.cat)) return true;
    if (item.cat === "lut3d" && window.RawSeedLuts?.isActive?.()) return true;
    if (item.tool) return B.isToolModified(item.tool);
    return false;
  }

  // Minimalist crisp vector SVG icon paths (24x24 viewBox) for every tool.
  const TOOL_ICON_PATHS = {
    light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M4.9 4.9l2.1 2.1m10 10 2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
    color: '<path d="M12 3a9 9 0 1 0 0 18 2.5 2.5 0 0 0 0-5h-1a2 2 0 0 1 0-4h4a5 5 0 0 0-3-9Z"/><circle cx="7.5" cy="10.5" r="1"/><circle cx="10.5" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
    curves: '<path d="M3 20C8 20 8 10 12 10s4-6 9-6"/><line x1="3" y1="20" x2="21" y2="20"/><line x1="3" y1="4" x2="3" y2="20"/>',
    hsl: '<line x1="4" y1="7" x2="20" y2="7"/><circle cx="9" cy="7" r="2"/><line x1="4" y1="12" x2="20" y2="12"/><circle cx="15" cy="12" r="2"/><line x1="4" y1="17" x2="20" y2="17"/><circle cx="11" cy="17" r="2"/>',
    grade: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2"/><path d="M12 4v6m0 4v6M4 12h6m4 0h6"/>',
    detail: '<polygon points="12,3 21,20 3,20"/><line x1="12" y1="3" x2="12" y2="20"/>',
    tonal_mid: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16Z" fill="currentColor" fill-opacity="0.35"/>',
    dehaze: '<path d="M3 10h13a3 3 0 1 0-3-3M3 14h15a2.5 2.5 0 1 1-2.5 2.5M5 18h8"/>',
    denoise_luma: '<circle cx="7" cy="7" r="1.1"/><circle cx="12" cy="7" r="1.1"/><circle cx="17" cy="7" r="1.1"/><circle cx="9.5" cy="12" r="1.1"/><circle cx="14.5" cy="12" r="1.1"/><circle cx="7" cy="17" r="1.1"/><circle cx="12" cy="17" r="1.1"/><circle cx="17" cy="17" r="1.1"/>',
    clarity: '<path d="M12 3l2.2 6.2L20 11l-5.8 1.8L12 19l-2.2-6.2L4 11l5.8-1.8Z"/>',
    crop: '<path d="M6 2v14a2 2 0 0 0 2 2h14M2 6h14a2 2 0 0 1 2 2v14"/>',
    perspective: '<polygon points="5,5 19,3 21,21 3,19"/><line x1="12" y1="4" x2="12" y2="20"/>',
    selective: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8" stroke-dasharray="3 3"/>',
    heal: '<rect x="3" y="9" width="18" height="6" rx="3" transform="rotate(-45 12 12)"/><circle cx="10" cy="10" r="0.9"/><circle cx="14" cy="14" r="0.9"/>',
    brush: '<path d="m14.5 3.5 6 6L9 21H3v-6L14.5 3.5ZM12 6l6 6"/>',
    lut3d: '<path d="M12 3 4 7.5v9L12 21l8-4.5v-9L12 3Z"/><path d="M12 12 4 7.5M12 12l8-4.5M12 12v9"/>',
    film: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 5v14M17 5v14M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    blend: '<circle cx="9.5" cy="12" r="5.5"/><circle cx="14.5" cy="12" r="5.5"/>',
    vignette: '<rect x="3" y="5" width="18" height="14" rx="3"/><ellipse cx="12" cy="12" rx="6" ry="4"/>',
    frames: '<rect x="3" y="4" width="18" height="16" rx="1.5"/><rect x="6.5" y="7.5" width="11" height="7.5"/>',
    bokeh: '<circle cx="12" cy="12" r="4"/><circle cx="6.5" cy="7.5" r="2.2"/><circle cx="17.5" cy="8.5" r="1.8"/><circle cx="16.5" cy="16.5" r="2.5"/><circle cx="7" cy="16" r="1.6"/>',
    bloom: '<circle cx="12" cy="12" r="3.5"/><circle cx="12" cy="12" r="7" stroke-dasharray="2 2.5"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2"/>',
    starburst: '<path d="M12 2v20M2 12h20M4.9 4.9l14.2 14.2M19.1 4.9 4.9 19.1"/><circle cx="12" cy="12" r="2.2" fill="currentColor"/>',
    anamorphic_flare: '<line x1="1" y1="12" x2="23" y2="12"/><circle cx="12" cy="12" r="3"/><path d="M12 5v2m0 10v2M6 12h12"/>',
    tilt_shift: '<rect x="3" y="4" width="18" height="16"/><line x1="3" y1="9" x2="21" y2="9" stroke-dasharray="2 2"/><line x1="3" y1="15" x2="21" y2="15" stroke-dasharray="2 2"/><line x1="3" y1="12" x2="21" y2="12"/>',
    palette_frame: '<rect x="3" y="3" width="18" height="12"/><rect x="3" y="17" width="4" height="4"/><rect x="8" y="17" width="4" height="4"/><rect x="13" y="17" width="4" height="4"/><rect x="18" y="17" width="3" height="4"/>',
    halation: '<circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2.5"/><path d="M12 2v2m8 8h2M12 20v2M2 12h2"/>',
    chromatic_aberration: '<circle cx="10" cy="12" r="5"/><circle cx="14" cy="12" r="5" stroke-dasharray="2.5 2"/>',
    glamour_glow: '<path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6Z"/><circle cx="18" cy="17" r="1.5"/><circle cx="6" cy="17.5" r="1.1"/>',
    motion_blur: '<path d="M3 7h11M5 12h14M3 17h11M16 9l3 3-3 3"/>',
    bw_darkroom: '<circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16Z" fill="currentColor" fill-opacity="0.75"/>',
    drama: '<path d="M13 2 5 13h6l-1 9 9-12h-6l1-8Z"/>',
    hdr_scape: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="m6 15 3.5-4 3 3 2.5-2.5L18 15"/>',
    vintage: '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="3"/><path d="M4 6h2m12 0h2"/>',
    retrolux: '<path d="M4 20 14 4m-4 16 8-12M3 15l9-9"/>',
    noir: '<path d="M18 14.5A7 7 0 0 1 9.5 6a7 7 0 1 0 8.5 8.5Z"/>',
    grunge: '<path d="M6 3v18M11 6l-1 12M17 3l1 15M4 10h2m10-3h2m-5 9h2"/>',
    text_overlay: '<path d="M5 6h14M12 6v13M9 19h6"/>',
    signature: '<path d="M3 17c2-4 4-4 5 0s3-9 5-10-1 8 1 9 3-2 4-2 2 2 3 2"/>',
  };

  function getToolSvg(item) {
    const key = (item.tool && TOOL_ICON_PATHS[item.tool]) ? item.tool : item.cat;
    const inner = TOOL_ICON_PATHS[key] || TOOL_ICON_PATHS[item.cat] || '<circle cx="12" cy="12" r="5"/>';
    return `<svg class="tool-svg" viewBox="0 0 24 24" aria-hidden="true">${inner}</svg>`;
  }

  function getToolMeta(item) {
    const toolsMap = B?.getTools ? B.getTools() : {};
    const key = (item && (item.tool || item.cat)) || "";
    const meta = toolsMap[key] || toolsMap[item?.cat] || null;
    return {
      subtitle: meta?.subtitle || "",
      tip: meta?.tip || "",
    };
  }

  function updateActiveToolTip(cat, tool) {
    const el = document.getElementById("active-tool-tip");
    const txtEl = document.getElementById("active-tool-tip-text");
    if (!el) return;
    const toolsMap = B?.getTools ? B.getTools() : {};
    const key = tool || cat || "";
    const entry = toolsMap[key] || toolsMap[cat] || null;
    const tip = entry?.tip || "";
    if (!tip) {
      el.hidden = true;
      if (txtEl) txtEl.textContent = "";
      window.RawSeedToolGuide?.syncActive?.(cat, tool, null);
      return;
    }
    if (txtEl) txtEl.textContent = tip;
    else el.textContent = tip;
    el.hidden = false;
    window.RawSeedToolGuide?.syncActive?.(cat, tool, entry);
  }

  function renderDrawerGrid() {
    const q = (searchInput.value || "").trim().toLowerCase();
    drawerGrid.innerHTML = "";
    const filtered = DRAWER_TOOLS.filter((item) => {
      if (drawerGroup !== "all" && item.group !== drawerGroup) return false;
      if (q && !`${item.label} ${item.kw} ${item.group}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const appendTiles = (items, targetGrid) => {
      items.forEach((item) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `drawer-tile${isTileActive(item) ? " active-edit" : ""}`;
        const meta = getToolMeta(item);
        const subHtml = meta.subtitle ? `<span class="drawer-tile-sub">${meta.subtitle}</span>` : "";
        btn.innerHTML = `${getToolSvg(item)}<span class="drawer-tile-label">${item.label}</span>${subHtml}`;
        btn.addEventListener("click", () => {
          drawerBackdrop.hidden = true;
          B.selectCategory(item.cat, item.tool);
        });
        targetGrid.appendChild(btn);
      });
    };

    if (drawerGroup === "all" && !q) {
      // Organize cleanly into REFINE / FIX / STYLE sections inside the toolbox.
      [
        { key: "refine", label: "Refine" },
        { key: "fix", label: "Fix" },
        { key: "style", label: "Style" },
      ].forEach((sec) => {
        const groupItems = filtered.filter((it) => it.group === sec.key);
        if (!groupItems.length) return;
        const heading = document.createElement("div");
        heading.className = "drawer-section-title";
        heading.innerHTML = `<span>${sec.label}</span><span class="drawer-section-count">${groupItems.length}</span>`;
        drawerGrid.appendChild(heading);

        const subGrid = document.createElement("div");
        subGrid.className = "tools-drawer-subgrid";
        appendTiles(groupItems, subGrid);
        drawerGrid.appendChild(subGrid);
      });
    } else {
      const subGrid = document.createElement("div");
      subGrid.className = "tools-drawer-subgrid";
      appendTiles(filtered, subGrid);
      drawerGrid.appendChild(subGrid);
    }
  }

  drawerBtn.addEventListener("click", () => {
    searchInput.value = "";
    renderDrawerGrid();
    drawerBackdrop.hidden = false;
  });
  drawerClose.addEventListener("click", () => { drawerBackdrop.hidden = true; });
  drawerBackdrop.addEventListener("click", (e) => {
    if (e.target === drawerBackdrop) drawerBackdrop.hidden = true;
  });
  searchInput.addEventListener("input", renderDrawerGrid);
  groupBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      drawerGroup = btn.dataset.group;
      groupBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderDrawerGrid();
    });
  });

  // ---- Header Live Quick-Search Bar (all tools + individual scalar sliders) ----
  const qsWrap = document.getElementById("quick-search-wrap");
  const qsInput = document.getElementById("quick-search-input");
  const qsClear = document.getElementById("quick-search-clear");
  const qsResults = document.getElementById("quick-search-results");

  function getQuickSearchCatalog() {
    const list = DRAWER_TOOLS.map((item) => ({ ...item }));
    const seen = new Set(list.filter((x) => x.tool).map((x) => x.tool));
    const toolsMap = B?.getTools ? B.getTools() : {};
    Object.values(toolsMap).forEach((t) => {
      if (!t.isScalar || seen.has(t.key)) return;
      seen.add(t.key);
      list.push({
        label: t.label,
        group: t.group || "refine",
        cat: t.cat,
        tool: t.key,
        kw: `${t.key} ${t.cat}`,
      });
    });
    return list;
  }

  function closeQuickSearch() {
    if (qsResults) qsResults.hidden = true;
  }

  function pickQuickItem(item) {
    if (!item || !B) return;
    if (!B.getImageMeta()) {
      // Prompt upload if no photo is loaded yet
      closeQuickSearch();
      qsInput.blur();
      document.getElementById("upload-btn")?.click();
      return;
    }
    B.selectCategory(item.cat, item.tool);
    qsInput.value = "";
    qsClear.hidden = true;
    closeQuickSearch();
    qsInput.blur();
  }

  function renderQuickSearch() {
    if (!qsInput || !qsResults) return;
    const raw = qsInput.value || "";
    const q = raw.trim().toLowerCase();
    qsClear.hidden = raw.length === 0;
    const catalog = getQuickSearchCatalog();
    const matches = q
      ? catalog.filter((it) => {
          const meta = getToolMeta(it);
          return `${it.label} ${it.kw} ${it.group} ${meta.subtitle} ${meta.tip}`.toLowerCase().includes(q);
        })
      : catalog.slice(0, 8);

    qsResults.innerHTML = "";
    if (!matches.length) {
      const empty = document.createElement("div");
      empty.className = "qs-empty";
      empty.textContent = `No tools match "${raw.trim()}"`;
      qsResults.appendChild(empty);
      qsResults.hidden = false;
      return;
    }

    matches.slice(0, 10).forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.role = "option";
      btn.className = `qs-item${idx === 0 ? " first" : ""}${isTileActive(item) ? " active-edit" : ""}`;
      const meta = getToolMeta(item);
      const subHtml = meta.subtitle ? `<span class="qs-sub">${meta.subtitle}</span>` : "";
      btn.innerHTML = `<span class="qs-left">${getToolSvg(item)}<span class="qs-text"><span class="qs-label">${item.label}</span>${subHtml}</span></span><span class="qs-group">${item.group}</span>`;
      btn.addEventListener("mousedown", (e) => {
        // mousedown fires before input blur so selection always registers cleanly.
        e.preventDefault();
        pickQuickItem(item);
      });
      qsResults.appendChild(btn);
    });
    qsResults.hidden = false;
  }

  if (qsInput && qsResults && qsClear) {
    qsInput.addEventListener("focus", renderQuickSearch);
    qsInput.addEventListener("input", renderQuickSearch);
    qsInput.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeQuickSearch();
        qsInput.blur();
      } else if (e.key === "Enter") {
        e.preventDefault();
        const q = (qsInput.value || "").trim().toLowerCase();
        const catalog = getQuickSearchCatalog();
        const matches = q
          ? catalog.filter((it) => `${it.label} ${it.kw} ${it.group}`.toLowerCase().includes(q))
          : catalog;
        if (matches.length) pickQuickItem(matches[0]);
      }
    });
    qsClear.addEventListener("click", () => {
      qsInput.value = "";
      qsClear.hidden = true;
      qsInput.focus();
      renderQuickSearch();
    });
    document.addEventListener("click", (e) => {
      if (qsWrap && !qsWrap.contains(e.target)) closeQuickSearch();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
      const tag = (document.activeElement?.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea") return;
      e.preventDefault();
      qsInput.focus();
    });
  }

  // ---- Curves Interactive SVG Editor ----
  const curvesSvg = document.getElementById("curves-svg");
  const curvesPath = document.getElementById("curves-path");
  const curvesPointsG = document.getElementById("curves-points");
  const curveChBtns = Array.from(document.querySelectorAll(".curve-ch-btn"));
  let dragCurveIdx = -1;

  function evalMonotonePath(pts) {
    const s = [...pts].sort((a, b) => a[0] - b[0]);
    const parts = [];
    for (let i = 0; i < s.length; i += 1) {
      const px = s[i][0] * 256;
      const py = (1 - s[i][1]) * 256;
      parts.push(`${i === 0 ? "M" : "L"}${px.toFixed(1)},${py.toFixed(1)}`);
    }
    return parts.join(" ");
  }

  function renderCurveUI() {
    const pts = state.curves[activeCurveCh];
    curvesPath.setAttribute("d", evalMonotonePath(pts));
    curvesPath.style.stroke = CURVE_COLORS[activeCurveCh];
    curvesPointsG.innerHTML = "";
    pts.forEach(([x, y], idx) => {
      const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      c.setAttribute("cx", String(x * 256));
      c.setAttribute("cy", String((1 - y) * 256));
      c.setAttribute("r", "7");
      c.setAttribute("class", "curve-pt");
      c.style.stroke = CURVE_COLORS[activeCurveCh];
      c.addEventListener("pointerdown", (e) => {
        e.stopPropagation();
        dragCurveIdx = idx;
        curvesSvg.setPointerCapture(e.pointerId);
      });
      c.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        if (idx > 0 && idx < pts.length - 1) {
          pts.splice(idx, 1);
          renderCurveUI();
          B.updateIndicators();
          B.scheduleRender(true);
        }
      });
      curvesPointsG.appendChild(c);
    });
  }

  function svgPointerToNorm(e) {
    const r = curvesSvg.getBoundingClientRect();
    return [
      Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width))),
      Math.max(0, Math.min(1, 1 - (e.clientY - r.top) / Math.max(1, r.height))),
    ];
  }

  curvesSvg.addEventListener("pointerdown", (e) => {
    const [nx, ny] = svgPointerToNorm(e);
    const pts = state.curves[activeCurveCh];
    if (pts.length < 12) {
      pts.push([nx, ny]);
      pts.sort((a, b) => a[0] - b[0]);
      dragCurveIdx = pts.findIndex((p) => p[0] === nx && p[1] === ny);
      curvesSvg.setPointerCapture(e.pointerId);
      state.curves.enabled = true;
      renderCurveUI();
      B.updateIndicators();
      B.scheduleRender(false);
    }
  });
  curvesSvg.addEventListener("pointermove", (e) => {
    if (dragCurveIdx === -1) return;
    const pts = state.curves[activeCurveCh];
    let [nx, ny] = svgPointerToNorm(e);
    if (dragCurveIdx === 0) nx = 0;
    else if (dragCurveIdx === pts.length - 1) nx = 1;
    else {
      nx = Math.max(pts[dragCurveIdx - 1][0] + 0.02, Math.min(pts[dragCurveIdx + 1][0] - 0.02, nx));
    }
    pts[dragCurveIdx] = [nx, ny];
    state.curves.enabled = true;
    renderCurveUI();
    B.scheduleRender(false);
  });
  curvesSvg.addEventListener("pointerup", () => {
    if (dragCurveIdx !== -1) {
      dragCurveIdx = -1;
      B.updateIndicators();
      B.scheduleRender(true);
    }
  });
  curveChBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCurveCh = btn.dataset.ch;
      curveChBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderCurveUI();
    });
  });
  document.getElementById("curves-reset-ch-btn").addEventListener("click", () => {
    state.curves[activeCurveCh] = [[0, 0], [1, 1]];
    renderCurveUI();
    B.updateIndicators();
    B.scheduleRender(true);
  });
  document.getElementById("curves-reset-all-btn").addEventListener("click", () => {
    ["rgb", "r", "g", "b"].forEach((ch) => { state.curves[ch] = [[0, 0], [1, 1]]; });
    renderCurveUI();
    B.updateIndicators();
    B.scheduleRender(true);
  });
  document.getElementById("curves-done-btn").addEventListener("click", () => B.selectCategory("light", "exposure"));

  // ---- HSL (8 Channels) ----
  const hslChBtns = Array.from(document.querySelectorAll(".hsl-ch-btn"));
  const hslH = document.getElementById("hsl-h-slider");
  const hslS = document.getElementById("hsl-s-slider");
  const hslL = document.getElementById("hsl-l-slider");
  function syncHslUI() {
    const o = state.hsl[activeHslCh];
    hslH.value = String(o.h); hslS.value = String(o.s); hslL.value = String(o.l);
    document.getElementById("hsl-h-val").textContent = String(Math.round(o.h));
    document.getElementById("hsl-s-val").textContent = String(Math.round(o.s));
    document.getElementById("hsl-l-val").textContent = String(Math.round(o.l));
  }
  hslChBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeHslCh = btn.dataset.hsl;
      hslChBtns.forEach((b) => b.classList.toggle("active", b === btn));
      syncHslUI();
    });
  });
  [["h", hslH], ["s", hslS], ["l", hslL]].forEach(([prop, el]) => {
    el.addEventListener("input", () => {
      state.hsl[activeHslCh][prop] = parseInt(el.value, 10);
      state.hsl.enabled = true;
      syncHslUI();
      B.updateIndicators();
      B.scheduleRender(false);
    });
    el.addEventListener("change", () => B.scheduleRender(true));
  });
  document.getElementById("hsl-reset-ch-btn").addEventListener("click", () => {
    state.hsl[activeHslCh] = { h: 0, s: 0, l: 0 };
    syncHslUI(); B.updateIndicators(); B.scheduleRender(true);
  });
  document.getElementById("hsl-reset-all-btn").addEventListener("click", () => {
    HSL_COLORS.forEach((c) => { state.hsl[c] = { h: 0, s: 0, l: 0 }; });
    syncHslUI(); B.updateIndicators(); B.scheduleRender(true);
  });
  document.getElementById("hsl-done-btn").addEventListener("click", () => B.selectCategory("light", "exposure"));

  // ---- Colour Grade (3-Way Wheel) ----
  const gradeWheel = document.getElementById("grade-wheel");
  const gradeCtx = gradeWheel.getContext("2d");
  const gradeZoneBtns = Array.from(document.querySelectorAll(".grade-zone-btn"));
  const gradeHue = document.getElementById("grade-hue-slider");
  const gradeStr = document.getElementById("grade-str-slider");
  const gradeBal = document.getElementById("grade-bal-slider");

  function drawGradeWheel() {
    const size = gradeWheel.width;
    const cx = size / 2;
    const r = size / 2 - 2;
    gradeCtx.clearRect(0, 0, size, size);
    for (let deg = 0; deg < 360; deg += 2) {
      const a0 = ((deg - 1) * Math.PI) / 180;
      const a1 = ((deg + 2) * Math.PI) / 180;
      const g = gradeCtx.createRadialGradient(cx, cx, 0, cx, cx, r);
      g.addColorStop(0, "hsl(" + deg + ", 0%, 50%)");
      g.addColorStop(1, "hsl(" + deg + ", 90%, 55%)");
      gradeCtx.beginPath();
      gradeCtx.moveTo(cx, cx);
      gradeCtx.arc(cx, cx, r, a0, a1);
      gradeCtx.closePath();
      gradeCtx.fillStyle = g;
      gradeCtx.fill();
    }
    const z = state.color_grade[activeGradeZone];
    const ang = (z.hue * Math.PI) / 180;
    const rad = (z.strength / 100) * r;
    const px = cx + Math.cos(ang) * rad;
    const py = cx + Math.sin(ang) * rad;
    gradeCtx.beginPath();
    gradeCtx.arc(px, py, 6, 0, Math.PI * 2);
    gradeCtx.strokeStyle = "#fff";
    gradeCtx.lineWidth = 2;
    gradeCtx.stroke();
  }

  function syncGradeUI() {
    const z = state.color_grade[activeGradeZone];
    gradeHue.value = String(Math.round(z.hue));
    gradeStr.value = String(Math.round(z.strength));
    gradeBal.value = String(Math.round(state.color_grade.balance));
    document.getElementById("grade-hue-val").textContent = `${Math.round(z.hue)}°`;
    document.getElementById("grade-str-val").textContent = String(Math.round(z.strength));
    document.getElementById("grade-bal-val").textContent = String(Math.round(state.color_grade.balance));
    drawGradeWheel();
  }

  function updateWheelFromPointer(e) {
    const rect = gradeWheel.getBoundingClientRect();
    const dx = e.clientX - (rect.left + rect.width / 2);
    const dy = e.clientY - (rect.top + rect.height / 2);
    const maxR = rect.width / 2 - 2;
    const deg = ((Math.atan2(dy, dx) * 180) / Math.PI + 360) % 360;
    const str = Math.max(0, Math.min(100, (Math.hypot(dx, dy) / maxR) * 100));
    state.color_grade[activeGradeZone] = { hue: deg, strength: str };
    state.color_grade.enabled = true;
    syncGradeUI();
    B.scheduleRender(false);
  }
  let wheelDragging = false;
  gradeWheel.addEventListener("pointerdown", (e) => {
    wheelDragging = true;
    gradeWheel.setPointerCapture(e.pointerId);
    updateWheelFromPointer(e);
  });
  gradeWheel.addEventListener("pointermove", (e) => {
    if (wheelDragging) updateWheelFromPointer(e);
  });
  gradeWheel.addEventListener("pointerup", () => {
    if (wheelDragging) {
      wheelDragging = false;
      B.updateIndicators();
      B.scheduleRender(true);
    }
  });
  gradeZoneBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeGradeZone = btn.dataset.zone;
      gradeZoneBtns.forEach((b) => b.classList.toggle("active", b === btn));
      syncGradeUI();
    });
  });
  gradeHue.addEventListener("input", () => {
    state.color_grade[activeGradeZone].hue = parseInt(gradeHue.value, 10);
    state.color_grade.enabled = true;
    syncGradeUI(); B.scheduleRender(false);
  });
  gradeHue.addEventListener("change", () => { B.updateIndicators(); B.scheduleRender(true); });
  gradeStr.addEventListener("input", () => {
    state.color_grade[activeGradeZone].strength = parseInt(gradeStr.value, 10);
    state.color_grade.enabled = true;
    syncGradeUI(); B.scheduleRender(false);
  });
  gradeStr.addEventListener("change", () => { B.updateIndicators(); B.scheduleRender(true); });
  gradeBal.addEventListener("input", () => {
    state.color_grade.balance = parseInt(gradeBal.value, 10);
    syncGradeUI(); B.scheduleRender(false);
  });
  gradeBal.addEventListener("change", () => B.scheduleRender(true));
  document.getElementById("grade-reset-btn").addEventListener("click", () => {
    state.color_grade = { enabled: true, shadows: { hue: 210, strength: 0 }, midtones: { hue: 40, strength: 0 }, highlights: { hue: 35, strength: 0 }, balance: 0 };
    syncGradeUI(); B.updateIndicators(); B.scheduleRender(true);
  });
  document.getElementById("grade-done-btn").addEventListener("click", () => B.selectCategory("light", "exposure"));

  // ---- Selective Tap-Point Pins ----
  const pinsLayer = document.getElementById("selective-pins-layer");
  const selStatus = document.getElementById("sel-status");
  const selDelBtn = document.getElementById("sel-del-btn");
  const selSliders = document.getElementById("sel-sliders");
  const selRad = document.getElementById("sel-rad-slider");
  const selBr = document.getElementById("sel-br-slider");
  const selCo = document.getElementById("sel-co-slider");
  const selSa = document.getElementById("sel-sa-slider");

  function renderPinsUI() {
    pinsLayer.innerHTML = "";
    state.selective.forEach((pin, idx) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = `sel-pin${pin.id === activePinId ? " active" : ""}`;
      el.textContent = String(idx + 1);
      el.style.left = `${pin.x * 100}%`;
      el.style.top = `${pin.y * 100}%`;
      el.addEventListener("pointerdown", (e) => {
        e.stopPropagation();
        activePinId = pin.id;
        renderPinsUI();
        const rect = B.getImageStage().getBoundingClientRect();
        const onMove = (me) => {
          pin.x = Math.max(0, Math.min(1, (me.clientX - rect.left) / Math.max(1, rect.width)));
          pin.y = Math.max(0, Math.min(1, (me.clientY - rect.top) / Math.max(1, rect.height)));
          el.style.left = `${pin.x * 100}%`;
          el.style.top = `${pin.y * 100}%`;
          B.scheduleRender(false);
        };
        const onUp = () => {
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          B.scheduleRender(true);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
      });
      pinsLayer.appendChild(el);
    });

    const active = state.selective.find((p) => p.id === activePinId);
    selSliders.hidden = !active;
    selDelBtn.disabled = !active;
    if (active) {
      selStatus.textContent = `Pin ${state.selective.indexOf(active) + 1} active`;
      selRad.value = String(active.radius); selBr.value = String(active.brightness);
      selCo.value = String(active.contrast); selSa.value = String(active.saturation);
      document.getElementById("sel-rad-val").textContent = `${Math.round(active.radius)}%`;
      document.getElementById("sel-br-val").textContent = String(Math.round(active.brightness));
      document.getElementById("sel-co-val").textContent = String(Math.round(active.contrast));
      document.getElementById("sel-sa-val").textContent = String(Math.round(active.saturation));
    } else {
      selStatus.textContent = "Tap the photo to drop a control pin";
    }
  }

  function onStageTap(e, stage) {
    const rect = stage.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height)));
    const pin = { id: `pin-${Date.now()}`, x, y, radius: 25, brightness: 0, contrast: 0, saturation: 0, enabled: true };
    state.selective.push(pin);
    activePinId = pin.id;
    renderPinsUI();
    B.updateIndicators();
  }

  [["radius", selRad], ["brightness", selBr], ["contrast", selCo], ["saturation", selSa]].forEach(([prop, el]) => {
    el.addEventListener("input", () => {
      const p = state.selective.find((x) => x.id === activePinId);
      if (!p) return;
      p[prop] = parseInt(el.value, 10);
      renderPinsUI(); B.updateIndicators(); B.scheduleRender(false);
    });
    el.addEventListener("change", () => B.scheduleRender(true));
  });
  selDelBtn.addEventListener("click", () => {
    state.selective = state.selective.filter((p) => p.id !== activePinId);
    activePinId = state.selective.length ? state.selective[0].id : null;
    renderPinsUI(); B.updateIndicators(); B.scheduleRender(true);
  });
  document.getElementById("sel-done-btn").addEventListener("click", () => B.selectCategory("light", "exposure"));

  // ---- Perspective ----
  const perspV = document.getElementById("persp-v-slider");
  const perspH = document.getElementById("persp-h-slider");
  const perspR = document.getElementById("persp-r-slider");
  function syncPerspUI() {
    perspV.value = String(state.perspective.vertical);
    perspH.value = String(state.perspective.horizontal);
    perspR.value = String(state.perspective.rotate);
    document.getElementById("persp-v-val").textContent = String(Math.round(state.perspective.vertical));
    document.getElementById("persp-h-val").textContent = String(Math.round(state.perspective.horizontal));
    document.getElementById("persp-r-val").textContent = `${Number(state.perspective.rotate).toFixed(1)}°`;
  }
  [["vertical", perspV], ["horizontal", perspH], ["rotate", perspR]].forEach(([prop, el]) => {
    el.addEventListener("input", () => {
      state.perspective[prop] = parseFloat(el.value);
      state.perspective.enabled = true;
      syncPerspUI(); B.updateIndicators(); B.scheduleRender(false);
    });
    el.addEventListener("change", () => B.scheduleRender(true));
  });
  document.getElementById("persp-reset-btn").addEventListener("click", () => {
    state.perspective = { enabled: true, vertical: 0, horizontal: 0, rotate: 0 };
    syncPerspUI(); B.updateIndicators(); B.scheduleRender(true);
  });
  document.getElementById("persp-done-btn").addEventListener("click", () => B.selectCategory("light", "exposure"));

  // ---- Frames ----
  const frameStyleBtns = Array.from(document.querySelectorAll(".frame-style-btn"));
  const frameW = document.getElementById("frame-w-slider");
  const frameCap = document.getElementById("frame-caption-toggle");
  const frameExifPreview = document.getElementById("frame-exif-preview");
  function syncFramesUI() {
    frameStyleBtns.forEach((b) => b.classList.toggle("active", b.dataset.fstyle === state.frames.style));
    frameW.value = String(state.frames.width);
    document.getElementById("frame-w-val").textContent = `${Math.round(state.frames.width)}%`;
    frameCap.classList.toggle("on", Boolean(state.frames.caption));
    frameCap.setAttribute("aria-pressed", String(Boolean(state.frames.caption)));
    const meta = B.getImageMeta();
    frameExifPreview.textContent = meta?.exif_caption ? `EXIF: ${meta.exif_caption}` : "Caption falls back to resolution & format";
  }
  frameStyleBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.frames.style = btn.dataset.fstyle;
      state.frames.enabled = true;
      syncFramesUI(); B.updateIndicators(); B.scheduleRender(true);
    });
  });
  frameW.addEventListener("input", () => {
    state.frames.width = parseInt(frameW.value, 10);
    if (state.frames.style === "none") state.frames.style = "white";
    state.frames.enabled = true;
    syncFramesUI(); B.updateIndicators(); B.scheduleRender(false);
  });
  frameW.addEventListener("change", () => B.scheduleRender(true));
  frameCap.addEventListener("click", () => {
    state.frames.caption = !state.frames.caption;
    if (state.frames.style === "none") state.frames.style = "white";
    state.frames.enabled = true;
    syncFramesUI(); B.updateIndicators(); B.scheduleRender(true);
  });
  document.getElementById("frames-done-btn").addEventListener("click", () => B.selectCategory("light", "exposure"));

  // ---- View Edits Cards ----
  function appendProCard(container, { tag, title, detail, enabled, onToggle, onModify, onDelete }) {
    const row = document.createElement("div");
    row.className = `edit-row pro-row${enabled ? "" : " disabled"}`;
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = `toggle-switch${enabled ? " on" : ""}`;
    toggle.setAttribute("aria-pressed", String(enabled));
    toggle.addEventListener("click", () => { onToggle(); B.updateIndicators(); B.scheduleRender(true); });

    const body = document.createElement("div");
    body.className = "edit-row-ai-body";
    body.innerHTML = `<div class="edit-row-ai-title"><span class="pro-tag">${tag}</span><span class="edit-row-ai-prompt">${title}</span></div><div class="edit-row-ai-expl">${detail}</div>`;
    const modBtn = document.createElement("button");
    modBtn.type = "button";
    modBtn.className = "mask-modify-btn";
    modBtn.textContent = "Modify";
    modBtn.addEventListener("click", () => { B.closeEditsDrawer(); onModify(); });
    body.appendChild(modBtn);

    const del = document.createElement("button");
    del.type = "button";
    del.className = "edit-row-del";
    del.innerHTML = "&times;";
    del.addEventListener("click", () => { onDelete(); B.updateIndicators(); B.scheduleRender(true); });

    row.append(toggle, body, del);
    container.appendChild(row);
  }

  function renderEditCards(container) {
    if (isCurvesActive()) appendProCard(container, {
      tag: "CURVES", title: "Tone Curves", detail: "Monotone cubic RGB/R/G/B", enabled: state.curves.enabled,
      onToggle: () => { state.curves.enabled = !state.curves.enabled; },
      onModify: () => B.selectCategory("curves"),
      onDelete: () => { ["rgb", "r", "g", "b"].forEach((c) => { state.curves[c] = [[0, 0], [1, 1]]; }); },
    });
    if (isHslActive()) appendProCard(container, {
      tag: "HSL", title: "Colour (HSL)", detail: "8-channel hue/sat/lum", enabled: state.hsl.enabled,
      onToggle: () => { state.hsl.enabled = !state.hsl.enabled; },
      onModify: () => B.selectCategory("hsl"),
      onDelete: () => { HSL_COLORS.forEach((c) => { state.hsl[c] = { h: 0, s: 0, l: 0 }; }); },
    });
    if (isGradeActive()) appendProCard(container, {
      tag: "GRADE", title: "Colour Grade", detail: `3-way balance ${Math.round(state.color_grade.balance)}`, enabled: state.color_grade.enabled,
      onToggle: () => { state.color_grade.enabled = !state.color_grade.enabled; },
      onModify: () => B.selectCategory("grade"),
      onDelete: () => { state.color_grade = { enabled: true, shadows: { hue: 210, strength: 0 }, midtones: { hue: 40, strength: 0 }, highlights: { hue: 35, strength: 0 }, balance: 0 }; },
    });
    if (isSelectiveActive()) appendProCard(container, {
      tag: "PIN", title: "Selective", detail: `${state.selective.length} control pin(s)`, enabled: true,
      onToggle: () => { state.selective.forEach((p) => { p.enabled = !p.enabled; }); },
      onModify: () => B.selectCategory("selective"),
      onDelete: () => { state.selective = []; activePinId = null; renderPinsUI(); },
    });
    if (isPerspectiveActive()) appendProCard(container, {
      tag: "PERSP", title: "Perspective", detail: `V ${Math.round(state.perspective.vertical)} · H ${Math.round(state.perspective.horizontal)} · R ${Number(state.perspective.rotate).toFixed(1)}°`, enabled: state.perspective.enabled,
      onToggle: () => { state.perspective.enabled = !state.perspective.enabled; },
      onModify: () => B.selectCategory("perspective"),
      onDelete: () => { state.perspective = { enabled: true, vertical: 0, horizontal: 0, rotate: 0 }; },
    });
    if (isFramesActive()) appendProCard(container, {
      tag: "FRAME", title: "Gallery Frame", detail: `${state.frames.style} · ${Math.round(state.frames.width)}%${state.frames.caption ? " · EXIF" : ""}`, enabled: state.frames.enabled,
      onToggle: () => { state.frames.enabled = !state.frames.enabled; },
      onModify: () => B.selectCategory("frames"),
      onDelete: () => { state.frames = { enabled: true, style: "none", width: 6, caption: false }; },
    });
    if (window.RawSeedStyle?.renderEditCards) {
      window.RawSeedStyle.renderEditCards(container, appendProCard);
    }
    if (window.RawSeedLuts?.renderEditCard) {
      window.RawSeedLuts.renderEditCard(container, appendProCard);
    }
  }

  function resetAll() {
    state.curves = { enabled: true, rgb: [[0, 0], [1, 1]], r: [[0, 0], [1, 1]], g: [[0, 0], [1, 1]], b: [[0, 0], [1, 1]] };
    state.hsl = { enabled: true, red: { h: 0, s: 0, l: 0 }, orange: { h: 0, s: 0, l: 0 }, yellow: { h: 0, s: 0, l: 0 }, green: { h: 0, s: 0, l: 0 }, aqua: { h: 0, s: 0, l: 0 }, blue: { h: 0, s: 0, l: 0 }, purple: { h: 0, s: 0, l: 0 }, magenta: { h: 0, s: 0, l: 0 } };
    state.color_grade = { enabled: true, shadows: { hue: 210, strength: 0 }, midtones: { hue: 40, strength: 0 }, highlights: { hue: 35, strength: 0 }, balance: 0 };
    state.selective = [];
    state.perspective = { enabled: true, vertical: 0, horizontal: 0, rotate: 0 };
    state.frames = { enabled: true, style: "none", width: 6, caption: false };
    activePinId = null;
    renderPinsUI();
    if (window.RawSeedStyle?.resetAll) window.RawSeedStyle.resetAll();
    if (window.RawSeedLuts?.resetAll) window.RawSeedLuts.resetAll();
  }

  // ---- Populate Full Outside Tiled Tool Tables (REFINE / FIX / STYLE) ----
  const dockEl = document.getElementById("category-dock");
  const outsideGroupBtns = Array.from(document.querySelectorAll(".outside-tab"));
  const outsideToggleBtn = document.getElementById("outside-toggle-btn");
  const outsideToggleLabel = document.getElementById("outside-toggle-label");
  const outsideToggleArrow = document.getElementById("outside-toggle-arrow");
  let outsideGroup = "all";
  let outsideCollapsed = false;

  function renderOutsideDock() {
    if (!dockEl) return;
    dockEl.innerHTML = "";
    const sections = [
      { key: "refine", label: "Refine" },
      { key: "fix", label: "Fix" },
      { key: "style", label: "Style" },
    ].filter((sec) => outsideGroup === "all" || sec.key === outsideGroup);

    dockEl.classList.toggle("single-group", outsideGroup !== "all");

    sections.forEach((sec) => {
      const items = DRAWER_TOOLS.filter((it) => it.group === sec.key);
      if (!items.length) return;

      const secEl = document.createElement("div");
      secEl.className = "dock-table-section";

      const head = document.createElement("div");
      head.className = "drawer-section-title";
      head.innerHTML = `<span>${sec.label}</span><span class="drawer-section-count">${items.length}</span>`;
      secEl.appendChild(head);

      const grid = document.createElement("div");
      grid.className = "dock-table-grid";
      items.forEach((item) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `drawer-tile dock-item${isTileActive(item) ? " active-edit" : ""}`;
        btn.dataset.cat = item.cat;
        if (item.tool) btn.dataset.tool = item.tool;
        const meta = getToolMeta(item);
        const subHtml = meta.subtitle ? `<span class="drawer-tile-sub">${meta.subtitle}</span>` : "";
        btn.innerHTML = `${getToolSvg(item)}<span class="drawer-tile-label">${item.label}</span>${subHtml}`;
        btn.addEventListener("click", () => B.selectCategory(item.cat, item.tool));
        grid.appendChild(btn);
      });
      secEl.appendChild(grid);
      dockEl.appendChild(secEl);
    });

    updateDockDots();
    syncDockActive(B.getActiveCategory());
  }

  outsideGroupBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      outsideGroup = btn.dataset.ogroup || "all";
      outsideGroupBtns.forEach((b) => b.classList.toggle("active", b === btn));
      if (outsideCollapsed && outsideToggleBtn) {
        outsideCollapsed = false;
        dockEl.hidden = false;
        outsideToggleBtn.setAttribute("aria-expanded", "true");
        if (outsideToggleLabel) outsideToggleLabel.textContent = "Hide";
        if (outsideToggleArrow) outsideToggleArrow.innerHTML = "&#9662;";
      }
      renderOutsideDock();
    });
  });

  if (outsideToggleBtn && dockEl) {
    outsideToggleBtn.addEventListener("click", () => {
      outsideCollapsed = !outsideCollapsed;
      dockEl.hidden = outsideCollapsed;
      outsideToggleBtn.setAttribute("aria-expanded", String(!outsideCollapsed));
      if (outsideToggleLabel) outsideToggleLabel.textContent = outsideCollapsed ? "Tools" : "Hide";
      if (outsideToggleArrow) outsideToggleArrow.innerHTML = outsideCollapsed ? "&#9652;" : "&#9662;";
    });
  }

  function updateDockDots() {
    if (!dockEl) return;
    dockEl.querySelectorAll(".dock-item").forEach((btn) => {
      const item = DRAWER_TOOLS.find(
        (d) => d.cat === btn.dataset.cat && (d.tool || "") === (btn.dataset.tool || "")
      );
      if (item) btn.classList.toggle("active-edit", isTileActive(item));
    });
  }

  function syncDockActive(cat, tool) {
    if (!dockEl) return;
    let activeBtn = null;
    dockEl.querySelectorAll(".dock-item").forEach((btn) => {
      const match =
        btn.dataset.cat === cat && (!tool || !btn.dataset.tool || btn.dataset.tool === tool);
      btn.classList.toggle("selected", match);
      if (match && !activeBtn) activeBtn = btn;
    });
    updateActiveToolTip(cat, tool);
    if (activeBtn && !outsideCollapsed && typeof activeBtn.scrollIntoView === "function") {
      activeBtn.scrollIntoView({ inline: "nearest", block: "nearest", behavior: "smooth" });
    }
  }

  function init() {
    B = window.RawSeedBridge;
    if (!B) return;
    state = B.proState;
    B.setExtraBuilder(buildExtraLayers);
    renderOutsideDock();
    window.RawSeedPro = {
      countActiveSteps,
      renderEditCards,
      resetAll,
      onStageTap,
      updateDockDots,
      syncDock: syncDockActive,
      refreshToolMeta: () => {
        renderOutsideDock();
        if (!drawerBackdrop.hidden) renderDrawerGrid();
        updateActiveToolTip(B?.getActiveCategory?.());
      },
      onSelectCategory: (cat) => {
        updateActiveToolTip(cat);
        if (cat === "curves") renderCurveUI();
        if (cat === "hsl") syncHslUI();
        if (cat === "grade") syncGradeUI();
        if (cat === "selective") renderPinsUI();
        if (cat === "perspective") syncPerspUI();
        if (cat === "frames") syncFramesUI();
        if (cat === "lut3d" && window.RawSeedLuts?.onSelect) window.RawSeedLuts.onSelect();
        else if (window.RawSeedStyle?.onSelectCategory) window.RawSeedStyle.onSelectCategory(cat);
      },
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
