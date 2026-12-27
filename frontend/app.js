(() => {
  // ---- Tool Definitions ----
  const CATEGORIES = {
    light: ["exposure", "contrast", "highlights", "shadows", "whites", "blacks"],
    color: ["temperature", "tint", "vibrance", "saturation"],
    detail: ["ambiance", "clarity", "vignette"],
    crop: ["straighten", "crop"],
  };

  const TOOLS = {
    exposure:    { label: "Exposure",    cat: "light",  min: -4,   max: 4,   step: 0.05, fmt: (v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)} EV` },
    contrast:    { label: "Contrast",    cat: "light",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    highlights:  { label: "Highlights",  cat: "light",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    shadows:     { label: "Shadows",     cat: "light",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    whites:      { label: "Whites",      cat: "light",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    blacks:      { label: "Blacks",      cat: "light",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    temperature: { label: "Temperature", cat: "color",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    tint:        { label: "Tint",        cat: "color",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    vibrance:    { label: "Vibrance",    cat: "color",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    saturation:  { label: "Saturation",  cat: "color",  min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    ambiance:    { label: "Ambiance",    cat: "detail", min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    clarity:     { label: "Clarity",     cat: "detail", min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    vignette:    { label: "Vignette",    cat: "detail", min: -100, max: 100, step: 1,    fmt: (v) => `${v > 0 ? "+" : ""}${Math.round(v)}` },
    straighten:  { label: "Straighten",  cat: "crop",   min: -45,  max: 45,  step: 0.1,  fmt: (v) => `${v > 0 ? "+" : ""}${v.toFixed(1)}°` },
    crop:        { label: "Crop",        cat: "crop",   fmt: (_, p) => p && p.aspect ? p.aspect : `${Math.round((p?.w ?? 1) * 100)}×${Math.round((p?.h ?? 1) * 100)}%` },
  };

  const DEFAULT_CROP = { x: 0, y: 0, w: 1, h: 1 };
  const MIN_CROP = 0.08;

  // ---- DOM Elements ----
  const uploadBtn = document.getElementById("upload-btn");
  const editsBtn = document.getElementById("edits-btn");
  const editsBadge = document.getElementById("edits-badge");
  const exportBtn = document.getElementById("export-btn");
  const fileInput = document.getElementById("file-input");

  const errorBanner = document.getElementById("error-banner");
  const errorText = document.getElementById("error-text");
  const errorDismiss = document.getElementById("error-dismiss");

  const viewer = document.getElementById("viewer");
  const emptyState = document.getElementById("empty-state");
  const imageStage = document.getElementById("image-stage");
  const previewImg = document.getElementById("preview-img");
  const comparePill = document.getElementById("compare-pill");
  const renderIndicator = document.getElementById("render-indicator");
  const metaStrip = document.getElementById("meta-strip");
  const metaFilename = document.getElementById("meta-filename");
  const metaSummary = document.getElementById("meta-summary");
  const loadingOverlay = document.getElementById("loading-overlay");
  const loadingText = document.getElementById("loading-text");

  const editorTray = document.getElementById("editor-tray");
  const sliderPanel = document.getElementById("slider-panel");
  const cropPanel = document.getElementById("crop-panel");
  const sliderLabelBtn = document.getElementById("slider-label-btn");
  const sliderLabel = document.getElementById("slider-label");
  const sliderResetHint = document.getElementById("slider-reset-hint");
  const sliderValue = document.getElementById("slider-value");
  const activeSlider = document.getElementById("active-slider");
  const toolStrip = document.getElementById("tool-strip");

  const straightenLabelBtn = document.getElementById("straighten-label-btn");
  const straightenSlider = document.getElementById("straighten-slider");
  const straightenValue = document.getElementById("straighten-value");
  const aspectChips = Array.from(document.querySelectorAll(".aspect-chip"));
  const cropResetBtn = document.getElementById("crop-reset-btn");
  const cropDoneBtn = document.getElementById("crop-done-btn");
  const cropOverlay = document.getElementById("crop-overlay");
  const cropBox = document.getElementById("crop-box");
  const catTabs = Array.from(document.querySelectorAll(".cat-tab"));

  const editsBackdrop = document.getElementById("edits-backdrop");
  const editsCloseBtn = document.getElementById("edits-close-btn");
  const editsList = document.getElementById("edits-list");
  const resetAllBtn = document.getElementById("reset-all-btn");

  const exportBackdrop = document.getElementById("export-backdrop");
  const exportCloseBtn = document.getElementById("export-close-btn");
  const exportMeta = document.getElementById("export-meta");
  const exportJpegBtn = document.getElementById("export-jpeg-btn");
  const exportTiffBtn = document.getElementById("export-tiff-btn");
  const exportStatus = document.getElementById("export-status");
  const exportStatusText = document.getElementById("export-status-text");
  const exportError = document.getElementById("export-error");

  // ---- Application State ----
  let imageMeta = null;
  let originalBlobUrl = null;
  let renderedBlobUrl = null;
  let isUploading = false;
  let isExporting = false;
  let isComparing = false;

  // Ordered non-destructive edit steps: [{ id, type, enabled, params }]
  let editStack = [];
  let activeCategory = "light";
  let activeTool = "exposure";
  let selectedAspect = "original";
  let draftCrop = { ...DEFAULT_CROP };

  let renderTimer = null;
  let renderAbort = null;
  let renderSeq = 0;

  // ---- Helpers ----
  function showError(msg) {
    errorText.textContent = msg;
    errorBanner.hidden = false;
  }

  function clearError() {
    errorBanner.hidden = true;
    errorText.textContent = "";
  }

  function setLoading(active, label) {
    isUploading = active;
    uploadBtn.disabled = active;
    loadingOverlay.hidden = !active;
    if (label) loadingText.textContent = label;
  }

  function revokeUrl(url) {
    if (url) URL.revokeObjectURL(url);
  }

  function isDefaultCrop(c) {
    return (
      Math.abs(c.x) < 1e-3 &&
      Math.abs(c.y) < 1e-3 &&
      Math.abs(c.w - 1) < 1e-3 &&
      Math.abs(c.h - 1) < 1e-3
    );
  }

  function findStep(type) {
    return editStack.find((s) => s.type === type) || null;
  }

  function upsertStep(type, params) {
    const existing = findStep(type);
    if (existing) {
      existing.params = params;
      existing.enabled = true;
    } else {
      editStack.push({ id: `${type}-${Date.now()}`, type, enabled: true, params });
    }
  }

  function removeStep(type) {
    editStack = editStack.filter((s) => s.type !== type);
  }

  function getScalarValue(type) {
    const step = findStep(type);
    return step ? Number(step.params.value || 0) : 0;
  }

  function getSerializedEdits({ includeCrop = true } = {}) {
    return editStack
      .filter((s) => includeCrop || s.type !== "crop")
      .map((s) => ({
        id: s.id,
        type: s.type,
        enabled: s.enabled,
        params:
          s.type === "crop"
            ? { x: s.params.x, y: s.params.y, w: s.params.w, h: s.params.h }
            : { value: Number(s.params.value || 0) },
      }));
  }

  function computePostGeometryDims() {
    if (!imageMeta) return { w: 0, h: 0 };
    let w = imageMeta.width;
    let h = imageMeta.height;
    const strStep = findStep("straighten");
    if (strStep && strStep.enabled && Math.abs(strStep.params.value) >= 0.05) {
      const rad = (Math.abs(strStep.params.value) * Math.PI) / 180;
      const cosA = Math.cos(rad);
      const sinA = Math.sin(rad);
      const scale = Math.min(w / (w * cosA + h * sinA), h / (w * sinA + h * cosA));
      w = Math.max(1, Math.min(w, Math.floor(w * scale) - 2));
      h = Math.max(1, Math.min(h, Math.floor(h * scale) - 2));
    }
    const cropStep = findStep("crop");
    if (cropStep && cropStep.enabled && !isDefaultCrop(cropStep.params)) {
      const { x, y, w: cw, h: ch } = cropStep.params;
      const x0 = Math.round(x * w);
      const y0 = Math.round(y * h);
      const x1 = Math.min(w, Math.max(x0 + 1, Math.round((x + cw) * w)));
      const y1 = Math.min(h, Math.max(y0 + 1, Math.round((y + ch) * h)));
      w = Math.max(1, x1 - x0);
      h = Math.max(1, y1 - y0);
    }
    return { w, h };
  }

  // ---- Stage Sizing (keeps crop overlay pixel-exact on all browsers) ----
  function syncStageSize() {
    if (!imageMeta || !previewImg.naturalWidth || !previewImg.naturalHeight) return;
    const rect = viewer.getBoundingClientRect();
    const padX = 20;
    const padY = 38;
    const availW = Math.max(1, rect.width - padX);
    const availH = Math.max(1, rect.height - padY);
    const imgRatio = previewImg.naturalWidth / previewImg.naturalHeight;
    let stageW = availW;
    let stageH = stageW / imgRatio;
    if (stageH > availH) {
      stageH = availH;
      stageW = stageH * imgRatio;
    }
    imageStage.style.width = `${Math.floor(stageW)}px`;
    imageStage.style.height = `${Math.floor(stageH)}px`;
  }

  function updateDisplayedImage() {
    if (!imageMeta) return;
    if (isComparing && originalBlobUrl) {
      previewImg.src = originalBlobUrl;
      comparePill.hidden = false;
    } else {
      previewImg.src = renderedBlobUrl || originalBlobUrl;
      comparePill.hidden = true;
    }
  }

  function updateCropBoxUI() {
    cropBox.style.left = `${draftCrop.x * 100}%`;
    cropBox.style.top = `${draftCrop.y * 100}%`;
    cropBox.style.width = `${draftCrop.w * 100}%`;
    cropBox.style.height = `${draftCrop.h * 100}%`;
  }

  function updateMetaStrip() {
    if (!imageMeta) return;
    const out = computePostGeometryDims();
    metaFilename.textContent = imageMeta.filename;
    metaSummary.textContent = `${imageMeta.format} · ${out.w}×${out.h} · 16-bit`;
    metaStrip.hidden = false;
  }

  function updateIndicators() {
    const count = editStack.filter((s) => s.enabled).length;
    editsBadge.textContent = String(editStack.length);
    editsBadge.hidden = editStack.length === 0;
    resetAllBtn.disabled = editStack.length === 0;

    catTabs.forEach((tab) => {
      const cat = tab.dataset.cat;
      const hasAny = editStack.some((s) => s.enabled && TOOLS[s.type]?.cat === cat);
      tab.querySelector(".cat-dot").hidden = !hasAny;
    });

    if (activeCategory !== "crop") {
      toolStrip.querySelectorAll(".tool-chip").forEach((chip) => {
        const step = findStep(chip.dataset.tool);
        chip.classList.toggle("modified", Boolean(step && step.enabled));
      });
    }

    updateMetaStrip();
    if (!editsBackdrop.hidden) renderEditsList();
    // Reflect active count gently in button title
    editsBtn.title = `View Edits (${count} active)`;
  }

  // ---- Render Engine (throttled + AbortController) ----
  function scheduleRender(immediate = false) {
    if (!imageMeta) return;
    clearTimeout(renderTimer);
    if (immediate) {
      executeRender();
    } else {
      renderTimer = setTimeout(executeRender, 75);
    }
  }

  async function executeRender() {
    if (!imageMeta) return;
    const includeCrop = activeCategory !== "crop";
    const edits = getSerializedEdits({ includeCrop });

    if (edits.filter((e) => e.enabled).length === 0) {
      if (renderAbort) renderAbort.abort();
      renderIndicator.hidden = true;
      revokeUrl(renderedBlobUrl);
      renderedBlobUrl = null;
      updateDisplayedImage();
      return;
    }

    if (renderAbort) renderAbort.abort();
    const controller = new AbortController();
    renderAbort = controller;
    const seq = ++renderSeq;
    renderIndicator.hidden = false;

    try {
      const resp = await fetch("/api/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_id: imageMeta.image_id, edits }),
        signal: controller.signal,
      });

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `Render failed (HTTP ${resp.status})`);
      }

      const blob = await resp.blob();
      if (seq !== renderSeq) return;

      const nextUrl = URL.createObjectURL(blob);
      const prevUrl = renderedBlobUrl;
      renderedBlobUrl = nextUrl;

      await new Promise((resolve) => {
        const onLoad = () => {
          previewImg.removeEventListener("load", onLoad);
          resolve();
        };
        previewImg.addEventListener("load", onLoad);
        updateDisplayedImage();
      });

      revokeUrl(prevUrl);
      syncStageSize();
    } catch (err) {
      if (err && err.name === "AbortError") return;
      showError(err instanceof Error ? err.message : "Preview render failed.");
    } finally {
      if (seq === renderSeq) renderIndicator.hidden = true;
    }
  }

  // ---- UI Sync ----
  function renderToolStrip() {
    if (activeCategory === "crop") return;
    const list = CATEGORIES[activeCategory];
    toolStrip.innerHTML = "";
    list.forEach((toolKey) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tool-chip";
      btn.dataset.tool = toolKey;
      btn.textContent = TOOLS[toolKey].label;
      if (toolKey === activeTool) btn.classList.add("active");
      const step = findStep(toolKey);
      if (step && step.enabled) btn.classList.add("modified");
      btn.addEventListener("click", () => selectTool(toolKey));
      toolStrip.appendChild(btn);
    });
  }

  function syncActiveSlider() {
    const spec = TOOLS[activeTool];
    if (!spec || activeCategory === "crop") return;
    const val = getScalarValue(activeTool);
    sliderLabel.textContent = spec.label;
    activeSlider.min = String(spec.min);
    activeSlider.max = String(spec.max);
    activeSlider.step = String(spec.step);
    activeSlider.value = String(val);
    sliderValue.textContent = spec.fmt(val);
    sliderResetHint.hidden = Math.abs(val) < 1e-4;
    toolStrip.querySelectorAll(".tool-chip").forEach((c) => {
      c.classList.toggle("active", c.dataset.tool === activeTool);
    });
  }

  function syncCropControls() {
    const strVal = getScalarValue("straighten");
    straightenSlider.value = String(strVal);
    straightenValue.textContent = TOOLS.straighten.fmt(strVal);

    const cropStep = findStep("crop");
    draftCrop = cropStep ? { ...cropStep.params } : { ...DEFAULT_CROP };
    selectedAspect = cropStep?.params?.aspect || "original";
    aspectChips.forEach((chip) => {
      chip.classList.toggle("active", chip.dataset.aspect === selectedAspect);
    });
    updateCropBoxUI();
  }

  function selectCategory(cat, preferredTool) {
    const wasCrop = activeCategory === "crop";
    activeCategory = cat;

    catTabs.forEach((tab) => {
      tab.classList.toggle("active", tab.dataset.cat === cat);
    });

    if (cat === "crop") {
      sliderPanel.hidden = true;
      cropPanel.hidden = false;
      syncCropControls();
      cropOverlay.hidden = false;
      scheduleRender(true);
    } else {
      cropPanel.hidden = true;
      cropOverlay.hidden = true;
      sliderPanel.hidden = false;
      if (preferredTool && CATEGORIES[cat].includes(preferredTool)) {
        activeTool = preferredTool;
      } else if (!CATEGORIES[cat].includes(activeTool)) {
        activeTool = CATEGORIES[cat][0];
      }
      renderToolStrip();
      syncActiveSlider();
      if (wasCrop) scheduleRender(true);
    }
    syncStageSize();
  }

  function selectTool(toolKey) {
    activeTool = toolKey;
    syncActiveSlider();
  }

  function commitScalarEdit(type, val, immediate = false) {
    const eps = type === "exposure" ? 1e-3 : 0.05;
    if (Math.abs(val) < eps) {
      removeStep(type);
    } else {
      upsertStep(type, { value: val });
    }
    updateIndicators();
    scheduleRender(immediate);
  }

  // ---- View Edits List ----
  function renderEditsList() {
    editsList.innerHTML = "";
    if (editStack.length === 0) {
      const empty = document.createElement("div");
      empty.className = "edits-empty";
      empty.textContent = "No edits yet — adjust a slider below to begin.";
      editsList.appendChild(empty);
      return;
    }

    editStack.forEach((step) => {
      const spec = TOOLS[step.type];
      const row = document.createElement("div");
      row.className = "edit-row";
      if (!step.enabled) row.classList.add("disabled");

      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = `toggle-switch${step.enabled ? " on" : ""}`;
      toggle.setAttribute("aria-label", `Toggle ${spec.label}`);
      toggle.setAttribute("aria-pressed", String(step.enabled));
      toggle.addEventListener("click", () => {
        step.enabled = !step.enabled;
        if (step.type === "crop" && activeCategory === "crop") syncCropControls();
        updateIndicators();
        scheduleRender(true);
      });

      const main = document.createElement("button");
      main.type = "button";
      main.className = "edit-row-main";
      const name = document.createElement("span");
      name.className = "edit-row-name";
      name.textContent = spec.label;
      const val = document.createElement("span");
      val.className = "edit-row-val";
      val.textContent = spec.fmt(Number(step.params.value || 0), step.params);
      main.append(name, val);
      main.addEventListener("click", () => {
        editsBackdrop.hidden = true;
        selectCategory(spec.cat, step.type);
      });

      const del = document.createElement("button");
      del.type = "button";
      del.className = "edit-row-del";
      del.innerHTML = "&times;";
      del.setAttribute("aria-label", `Delete ${spec.label}`);
      del.addEventListener("click", () => {
        removeStep(step.type);
        if (activeTool === step.type) syncActiveSlider();
        if (step.type === "straighten" || step.type === "crop") syncCropControls();
        updateIndicators();
        scheduleRender(true);
      });

      row.append(toggle, main, del);
      editsList.appendChild(row);
    });
  }

  // ---- Crop Drag Interaction ----
  let cropDrag = null;

  function applyAspectToBox(ratioKey) {
    selectedAspect = ratioKey;
    aspectChips.forEach((c) => c.classList.toggle("active", c.dataset.aspect === ratioKey));

    if (ratioKey === "original") {
      draftCrop = { ...DEFAULT_CROP };
      removeStep("crop");
      updateCropBoxUI();
      updateIndicators();
      return;
    }

    if (ratioKey === "free") {
      updateCropBoxUI();
      return;
    }

    const [rw, rh] = ratioKey.split(":").map(Number);
    const targetRatio = rw / rh;
    const frameW = previewImg.naturalWidth || 1;
    const frameH = previewImg.naturalHeight || 1;
    const frameRatio = frameW / frameH;

    let w = 1;
    let h = 1;
    if (frameRatio > targetRatio) {
      w = targetRatio / frameRatio;
    } else {
      h = frameRatio / targetRatio;
    }
    draftCrop = {
      x: (1 - w) / 2,
      y: (1 - h) / 2,
      w,
      h,
    };
    upsertStep("crop", { ...draftCrop, aspect: ratioKey });
    updateCropBoxUI();
    updateIndicators();
  }

  function getActiveNumericAspect() {
    if (selectedAspect === "free" || selectedAspect === "original") return null;
    const [rw, rh] = selectedAspect.split(":").map(Number);
    if (!rw || !rh) return null;
    const frameRatio = (previewImg.naturalWidth || 1) / (previewImg.naturalHeight || 1);
    return rw / rh / frameRatio;
  }

  cropBox.addEventListener("pointerdown", (e) => {
    if (!imageMeta || activeCategory !== "crop") return;
    e.stopPropagation();
    e.preventDefault();
    const handle = e.target.closest(".crop-handle")?.dataset.handle || "move";
    cropDrag = {
      handle,
      startX: e.clientX,
      startY: e.clientY,
      startBox: { ...draftCrop },
      rect: imageStage.getBoundingClientRect(),
      normAspect: getActiveNumericAspect(),
    };
    cropBox.setPointerCapture(e.pointerId);
  });

  cropBox.addEventListener("pointermove", (e) => {
    if (!cropDrag) return;
    e.preventDefault();
    const dx = (e.clientX - cropDrag.startX) / Math.max(1, cropDrag.rect.width);
    const dy = (e.clientY - cropDrag.startY) / Math.max(1, cropDrag.rect.height);
    const sb = cropDrag.startBox;
    let { x, y, w, h } = sb;

    if (cropDrag.handle === "move") {
      x = Math.max(0, Math.min(1 - w, sb.x + dx));
      y = Math.max(0, Math.min(1 - h, sb.y + dy));
    } else {
      let left = sb.x;
      let top = sb.y;
      let right = sb.x + sb.w;
      let bottom = sb.y + sb.h;

      if (cropDrag.handle.includes("w")) left = Math.max(0, Math.min(right - MIN_CROP, sb.x + dx));
      if (cropDrag.handle.includes("e")) right = Math.min(1, Math.max(left + MIN_CROP, sb.x + sb.w + dx));
      if (cropDrag.handle.includes("n")) top = Math.max(0, Math.min(bottom - MIN_CROP, sb.y + dy));
      if (cropDrag.handle.includes("s")) bottom = Math.min(1, Math.max(top + MIN_CROP, sb.y + sb.h + dy));

      w = right - left;
      h = bottom - top;

      if (cropDrag.normAspect) {
        const na = cropDrag.normAspect;
        if (w / h > na) {
          w = h * na;
        } else {
          h = w / na;
        }
        w = Math.max(MIN_CROP, w);
        h = Math.max(MIN_CROP, h);
        if (cropDrag.handle.includes("w")) left = Math.max(0, right - w);
        if (cropDrag.handle.includes("n")) top = Math.max(0, bottom - h);
        right = Math.min(1, left + w);
        bottom = Math.min(1, top + h);
        w = right - left;
        h = bottom - top;
      }

      x = left;
      y = top;
    }

    draftCrop = { x, y, w, h };
    updateCropBoxUI();
  });

  function finishCropDrag() {
    if (!cropDrag) return;
    cropDrag = null;
    if (isDefaultCrop(draftCrop)) {
      removeStep("crop");
    } else {
      upsertStep("crop", {
        ...draftCrop,
        aspect: selectedAspect === "original" ? "free" : selectedAspect,
      });
    }
    updateIndicators();
  }

  cropBox.addEventListener("pointerup", finishCropDrag);
  cropBox.addEventListener("pointercancel", finishCropDrag);

  // ---- Press-and-Hold Compare with Original ----
  function startCompare(e) {
    if (!imageMeta || activeCategory === "crop" || isUploading) return;
    if (editStack.filter((s) => s.enabled).length === 0) return;
    e.preventDefault();
    isComparing = true;
    updateDisplayedImage();
  }

  function stopCompare() {
    if (!isComparing) return;
    isComparing = false;
    updateDisplayedImage();
  }

  imageStage.addEventListener("pointerdown", startCompare);
  imageStage.addEventListener("pointerup", stopCompare);
  imageStage.addEventListener("pointercancel", stopCompare);
  imageStage.addEventListener("pointerleave", stopCompare);
  imageStage.addEventListener("contextmenu", (e) => e.preventDefault());

  // ---- Upload Flow ----
  function openPicker() {
    if (isUploading) return;
    fileInput.value = "";
    fileInput.click();
  }

  async function handleFile(file) {
    if (!file || isUploading) return;
    clearError();
    setLoading(true, `Uploading & decoding ${file.name}…`);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const resp = await fetch("/api/upload", { method: "POST", body: formData });
      const payload = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(payload.detail || `Upload failed (HTTP ${resp.status}).`);
      }

      // Preload unedited original into Blob URL for instant hold-to-compare.
      const prevResp = await fetch(`${payload.original_preview_url}?t=${Date.now()}`);
      if (!prevResp.ok) throw new Error("Preview image failed to load.");
      const prevBlob = await prevResp.blob();

      if (renderAbort) renderAbort.abort();
      clearTimeout(renderTimer);
      revokeUrl(originalBlobUrl);
      revokeUrl(renderedBlobUrl);

      imageMeta = payload;
      originalBlobUrl = URL.createObjectURL(prevBlob);
      renderedBlobUrl = null;
      editStack = [];
      draftCrop = { ...DEFAULT_CROP };
      selectedAspect = "original";
      isComparing = false;

      await new Promise((resolve, reject) => {
        previewImg.onload = () => resolve();
        previewImg.onerror = () => reject(new Error("Could not display preview image."));
        previewImg.src = originalBlobUrl;
      });

      emptyState.hidden = true;
      imageStage.hidden = false;
      editorTray.hidden = false;
      editsBtn.disabled = false;
      exportBtn.disabled = false;

      selectCategory("light", "exposure");
      updateIndicators();
      syncStageSize();
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not load image.");
    } finally {
      setLoading(false);
    }
  }

  // ---- Export Flow ----
  function openExportSheet() {
    if (!imageMeta) return;
    const out = computePostGeometryDims();
    const activeCount = editStack.filter((s) => s.enabled).length;
    exportMeta.textContent = `${imageMeta.filename} → ${out.w}×${out.h} px (${activeCount} active edit${activeCount === 1 ? "" : "s"})`;
    exportError.hidden = true;
    exportStatus.hidden = true;
    exportBackdrop.hidden = false;
  }

  async function runExport(format) {
    if (!imageMeta || isExporting) return;
    isExporting = true;
    exportError.hidden = true;
    exportStatus.hidden = false;
    exportStatusText.textContent =
      format === "tiff"
        ? "Applying stack to 16-bit RAW & encoding TIFF…"
        : "Applying stack to full-resolution RAW & encoding JPEG 95%…";
    exportJpegBtn.disabled = true;
    exportTiffBtn.disabled = true;

    try {
      const resp = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: imageMeta.image_id,
          edits: getSerializedEdits({ includeCrop: true }),
          format,
        }),
      });

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `Export failed (HTTP ${resp.status}).`);
      }

      const disp = resp.headers.get("Content-Disposition") || "";
      const match = disp.match(/filename="([^"]+)"/i);
      const fallbackExt = format === "tiff" ? "tif" : "jpg";
      const stem = imageMeta.filename.replace(/\.[^.]+$/, "") || "rawseed";
      const downloadName = match ? match[1] : `${stem}_edited.${fallbackExt}`;

      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = downloadName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      exportBackdrop.hidden = true;
    } catch (err) {
      exportError.textContent = err instanceof Error ? err.message : "Export failed.";
      exportError.hidden = false;
    } finally {
      isExporting = false;
      exportStatus.hidden = true;
      exportJpegBtn.disabled = false;
      exportTiffBtn.disabled = false;
    }
  }

  // ---- Wire Events ----
  uploadBtn.addEventListener("click", openPicker);
  emptyState.addEventListener("click", openPicker);
  errorDismiss.addEventListener("click", clearError);

  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    if (file) handleFile(file);
  });

  // Slider events
  activeSlider.addEventListener("input", () => {
    const val = parseFloat(activeSlider.value);
    const spec = TOOLS[activeTool];
    sliderValue.textContent = spec.fmt(val);
    sliderResetHint.hidden = Math.abs(val) < 1e-4;
    commitScalarEdit(activeTool, val, false);
  });

  activeSlider.addEventListener("change", () => {
    commitScalarEdit(activeTool, parseFloat(activeSlider.value), true);
  });

  sliderLabelBtn.addEventListener("dblclick", () => {
    activeSlider.value = "0";
    sliderValue.textContent = TOOLS[activeTool].fmt(0);
    sliderResetHint.hidden = true;
    commitScalarEdit(activeTool, 0, true);
  });

  // Straighten slider
  straightenSlider.addEventListener("input", () => {
    const val = parseFloat(straightenSlider.value);
    straightenValue.textContent = TOOLS.straighten.fmt(val);
    commitScalarEdit("straighten", val, false);
  });

  straightenSlider.addEventListener("change", () => {
    commitScalarEdit("straighten", parseFloat(straightenSlider.value), true);
  });

  straightenLabelBtn.addEventListener("dblclick", () => {
    straightenSlider.value = "0";
    straightenValue.textContent = TOOLS.straighten.fmt(0);
    commitScalarEdit("straighten", 0, true);
  });

  // Aspect chips & crop actions
  aspectChips.forEach((chip) => {
    chip.addEventListener("click", () => applyAspectToBox(chip.dataset.aspect));
  });

  cropResetBtn.addEventListener("click", () => {
    removeStep("crop");
    removeStep("straighten");
    syncCropControls();
    updateIndicators();
    scheduleRender(true);
  });

  cropDoneBtn.addEventListener("click", () => {
    selectCategory("light", "exposure");
  });

  // Category tabs
  catTabs.forEach((tab) => {
    tab.addEventListener("click", () => selectCategory(tab.dataset.cat));
  });

  // View Edits sheet
  editsBtn.addEventListener("click", () => {
    renderEditsList();
    editsBackdrop.hidden = false;
  });
  editsCloseBtn.addEventListener("click", () => { editsBackdrop.hidden = true; });
  editsBackdrop.addEventListener("click", (e) => {
    if (e.target === editsBackdrop) editsBackdrop.hidden = true;
  });

  resetAllBtn.addEventListener("click", () => {
    editStack = [];
    syncActiveSlider();
    syncCropControls();
    updateIndicators();
    scheduleRender(true);
  });

  // Export sheet
  exportBtn.addEventListener("click", openExportSheet);
  exportCloseBtn.addEventListener("click", () => { exportBackdrop.hidden = true; });
  exportBackdrop.addEventListener("click", (e) => {
    if (e.target === exportBackdrop) exportBackdrop.hidden = true;
  });
  exportJpegBtn.addEventListener("click", () => runExport("jpeg"));
  exportTiffBtn.addEventListener("click", () => runExport("tiff"));

  // Responsive stage resize
  window.addEventListener("resize", syncStageSize);

  // Desktop drag-and-drop upload
  let dragDepth = 0;
  viewer.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth += 1;
    viewer.classList.add("drag-over");
  });
  viewer.addEventListener("dragover", (e) => e.preventDefault());
  viewer.addEventListener("dragleave", () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) viewer.classList.remove("drag-over");
  });
  viewer.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    viewer.classList.remove("drag-over");
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) handleFile(file);
  });
})();
