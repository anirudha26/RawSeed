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
    { label: "Double Exposure", group: "style", cat: "blend", kw: "overlay blend screen add multiply" },
    { label: "Vignette", group: "style", cat: "detail", tool: "vignette", kw: "edges darken border" },
    { label: "Frames", group: "style", cat: "frames", kw: "border white black gallery exif caption" },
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
    return out;
  }

  function countActiveSteps() {
    return [isCurvesActive(), isHslActive(), isGradeActive(), isSelectiveActive(), isPerspectiveActive(), isFramesActive()].filter(Boolean).length;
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
    if (item.tool) return B.isToolModified(item.tool);
    return false;
  }

  function renderDrawerGrid() {
    const q = (searchInput.value || "").trim().toLowerCase();
    drawerGrid.innerHTML = "";
    DRAWER_TOOLS.forEach((item) => {
      if (drawerGroup !== "all" && item.group !== drawerGroup) return;
      if (q && !`${item.label} ${item.kw} ${item.group}`.toLowerCase().includes(q)) return;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `drawer-tile${isTileActive(item) ? " active-edit" : ""}`;
      btn.innerHTML = `<span>${item.label}</span><span class="drawer-tile-group">${item.group}</span>`;
      btn.addEventListener("click", () => {
        drawerBackdrop.hidden = true;
        B.selectCategory(item.cat, item.tool);
      });
      drawerGrid.appendChild(btn);
    });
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
  }

  function init() {
    B = window.RawSeedBridge;
    if (!B) return;
    state = B.proState;
    B.setExtraBuilder(buildExtraLayers);
    window.RawSeedPro = {
      countActiveSteps,
      renderEditCards,
      resetAll,
      onStageTap,
      onSelectCategory: (cat) => {
        if (cat === "curves") renderCurveUI();
        if (cat === "hsl") syncHslUI();
        if (cat === "grade") syncGradeUI();
        if (cat === "selective") renderPinsUI();
        if (cat === "perspective") syncPerspUI();
        if (cat === "frames") syncFramesUI();
      },
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
