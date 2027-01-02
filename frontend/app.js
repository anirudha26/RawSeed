(() => {
  const FILM_PRESETS = {
    0: { label: "None", grain: 0, size: 25 },
    1: { label: "Warm Portrait", grain: 18, size: 22 },
    2: { label: "Crisp Daylight", grain: 16, size: 18 },
    3: { label: "Faded Vintage", grain: 28, size: 36 },
    4: { label: "Moody Cinema", grain: 26, size: 32 },
    5: { label: "Classic B&W", grain: 32, size: 42 },
  };

  // ---- Central Tool Registry (loaded from GET /api/tools) ----
  let CATEGORIES = { light: [], color: [], detail: [], film: [], crop: [], brush: ["brush"], heal: ["heal"], blend: ["double_exposure"] };
  let SCALAR_TOOLS = [];
  let TOOLS = {};
  let registryReady = false;

  function makeFormatter(spec) {
    if (spec.key === "film_preset") {
      return (v) => FILM_PRESETS[Math.round(v || 0)]?.label || "None";
    }
    if (spec.key === "rotate") {
      return (_, p) => `${((Math.round(p?.value || 0) % 360) + 360) % 360}° CW`;
    }
    if (spec.key === "flip") {
      return (_, p) => {
        const parts = [];
        if (p && p.h) parts.push("H");
        if (p && p.v) parts.push("V");
        return parts.length ? parts.join(" + ") : "None";
      };
    }
    if (!spec.is_scalar) {
      return (_, p) =>
        p && p.aspect ? p.aspect : `${Math.round((p?.w ?? 1) * 100)}×${Math.round((p?.h ?? 1) * 100)}%`;
    }
    const dec = Number(spec.decimals || 0);
    const unit = spec.unit || "";
    return (v) => {
      const n = Number(v || 0);
      if (dec > 0) {
        const eps = Math.pow(10, -(dec + 1));
        if (Math.abs(n) < eps) return `${(0).toFixed(dec)}${unit}`;
        return `${n >= 0 ? "+" : ""}${n.toFixed(dec)}${unit}`;
      }
      const r = Math.round(n);
      return r !== 0 ? `${r > 0 ? "+" : ""}${r}${unit}` : `0${unit}`;
    };
  }

  async function loadToolRegistry() {
    if (registryReady) return;
    const resp = await fetch("/api/tools", { cache: "no-store" });
    if (!resp.ok) {
      throw new Error(`Failed to load tool registry (HTTP ${resp.status}).`);
    }
    const data = await resp.json();
    const cats = { brush: ["brush"], heal: ["heal"], blend: ["double_exposure"] };
    (data.categories || []).forEach((c) => {
      cats[c.key] = [];
    });

    const scalar = [];
    const toolsMap = {};
    (data.tools || []).forEach((t) => {
      if (!cats[t.category]) cats[t.category] = [];
      cats[t.category].push(t.key);
      if (t.is_scalar) scalar.push(t.key);
      toolsMap[t.key] = {
        key: t.key,
        label: t.label,
        cat: t.category,
        min: t.min,
        max: t.max,
        step: t.step,
        default: t.default ?? 0,
        unit: t.unit || "",
        decimals: t.decimals || 0,
        isScalar: Boolean(t.is_scalar),
        maskable: Boolean(t.maskable),
        aiEnabled: Boolean(t.ai_enabled),
        subtitle: String(t.subtitle || ""),
        tip: String(t.tip || ""),
        region: String(t.region || ""),
        samplePreset: t.sample_preset || null,
        fmt: makeFormatter(t),
      };
    });

    CATEGORIES = cats;
    SCALAR_TOOLS = scalar;
    TOOLS = toolsMap;
    registryReady = true;
    if (window.RawSeedPro?.refreshToolMeta) window.RawSeedPro.refreshToolMeta();

    // Sync straighten slider bounds directly from registry.
    if (TOOLS.straighten) {
      straightenSlider.min = String(TOOLS.straighten.min);
      straightenSlider.max = String(TOOLS.straighten.max);
      straightenSlider.step = String(TOOLS.straighten.step);
    }
  }

  const DEFAULT_CROP = { x: 0, y: 0, w: 1, h: 1 };
  const MIN_CROP = 0.08;
  const MASK_MAX_EDGE = 800;

  // ---- DOM Elements ----
  const uploadBtn = document.getElementById("upload-btn");
  const editsBtn = document.getElementById("edits-btn");
  const undoBtn = document.getElementById("undo-btn");
  const redoBtn = document.getElementById("redo-btn");
  const splitBtn = document.getElementById("split-btn");
  const beforeImg = document.getElementById("before-img");
  const splitDivider = document.getElementById("split-divider");
  const splitHandle = document.getElementById("split-handle");
  let isSplitMode = false;
  let splitPct = 50;
  let historyStack = [];
  let historyIdx = -1;
  let isRestoringHistory = false;
  const MAX_HISTORY = 40;
  const editsBadge = document.getElementById("edits-badge");
  const exportBtn = document.getElementById("export-btn");
  const fileInput = document.getElementById("file-input");

  const errorBanner = document.getElementById("error-banner");
  const errorText = document.getElementById("error-text");
  const errorDismiss = document.getElementById("error-dismiss");

  const rawParamsBackdrop = document.getElementById("raw-params-backdrop");
  const rawParamsClose = document.getElementById("raw-params-close");
  const rawParamsCancel = document.getElementById("raw-params-cancel");
  const rawParamsForm = document.getElementById("raw-params-form");
  const rawParamsHint = document.getElementById("raw-params-hint");
  const rawParamsError = document.getElementById("raw-params-error");
  const rawWidthInput = document.getElementById("raw-width-input");
  const rawHeightInput = document.getElementById("raw-height-input");
  const rawBitsSelect = document.getElementById("raw-bits-select");
  const rawEndianSelect = document.getElementById("raw-endian-select");
  const rawBayerSelect = document.getElementById("raw-bayer-select");
  let pendingRawFile = null;

  const viewer = document.getElementById("viewer");
  const emptyState = document.getElementById("empty-state");
  const imageStage = document.getElementById("image-stage");
  const previewImg = document.getElementById("preview-img");
  const dePreviewImg = document.getElementById("de-preview-img");
  const maskCanvas = document.getElementById("mask-canvas");
  const maskCtx = maskCanvas.getContext("2d");
  const healCanvas = document.getElementById("heal-canvas");
  const healCtx = healCanvas.getContext("2d");
  const brushCursor = document.getElementById("brush-cursor");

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
  const brushPanel = document.getElementById("brush-panel");
  const healPanel = document.getElementById("heal-panel");
  const filmPanel = document.getElementById("film-panel");
  const blendPanel = document.getElementById("blend-panel");
  const sliderLabelBtn = document.getElementById("slider-label-btn");
  const sliderLabel = document.getElementById("slider-label");
  const sliderResetHint = document.getElementById("slider-reset-hint");
  const sliderValue = document.getElementById("slider-value");
  const sliderDoneBtn = document.getElementById("slider-done-btn");
  const filmResetBtn = document.getElementById("film-reset-btn");
  const filmDoneBtn = document.getElementById("film-done-btn");
  let sliderPendingDone = false;
  let sliderSavedTimer = null;
  const sliderCenterTick = document.getElementById("slider-center-tick");
  const activeSliderWrap = document.getElementById("active-slider-wrap");
  const sliderFill = document.getElementById("slider-fill");
  const sliderBubble = document.getElementById("slider-bubble");
  const activeSlider = document.getElementById("active-slider");
  const toolStrip = document.getElementById("tool-strip");

  const straightenLabelBtn = document.getElementById("straighten-label-btn");
  const straightenSliderWrap = document.getElementById("straighten-slider-wrap");
  const straightenFill = document.getElementById("straighten-fill");
  const straightenBubble = document.getElementById("straighten-bubble");
  const straightenSlider = document.getElementById("straighten-slider");
  const straightenValue = document.getElementById("straighten-value");
  const rotateLeftBtn = document.getElementById("rotate-left-btn");
  const rotateRightBtn = document.getElementById("rotate-right-btn");
  const flipHBtn = document.getElementById("flip-h-btn");
  const flipVBtn = document.getElementById("flip-v-btn");
  const aspectChips = Array.from(document.querySelectorAll(".aspect-chip"));
  const cropResetBtn = document.getElementById("crop-reset-btn");
  const cropDoneBtn = document.getElementById("crop-done-btn");
  const cropOverlay = document.getElementById("crop-overlay");
  const cropBox = document.getElementById("crop-box");
  const catTabs = Array.from(document.querySelectorAll(".cat-tab"));

  const brushSizeSlider = document.getElementById("brush-size-slider");
  const brushSizeValue = document.getElementById("brush-size-value");
  const brushFeatherSlider = document.getElementById("brush-feather-slider");
  const brushFeatherValue = document.getElementById("brush-feather-value");
  const brushPaintBtn = document.getElementById("brush-paint-btn");
  const brushEraseBtn = document.getElementById("brush-erase-btn");
  const brushOverlayBtn = document.getElementById("brush-overlay-btn");
  const brushNewBtn = document.getElementById("brush-new-btn");
  const brushClearBtn = document.getElementById("brush-clear-btn");
  const brushDoneBtn = document.getElementById("brush-done-btn");

  const healSizeSlider = document.getElementById("heal-size-slider");
  const healSizeValue = document.getElementById("heal-size-value");
  const healTeleaBtn = document.getElementById("heal-telea-btn");
  const healNsBtn = document.getElementById("heal-ns-btn");
  const healUndoBtn = document.getElementById("heal-undo-btn");
  const healClearBtn = document.getElementById("heal-clear-btn");
  const healDoneBtn = document.getElementById("heal-done-btn");

  const filmPresetChips = Array.from(document.querySelectorAll(".film-chip"));
  const filmGrainSlider = document.getElementById("film-grain-slider");
  const filmGrainValue = document.getElementById("film-grain-value");
  const filmSizeSlider = document.getElementById("film-size-slider");
  const filmSizeValue = document.getElementById("film-size-value");

  const deUploadBtn = document.getElementById("de-upload-btn");
  const deHint = document.getElementById("de-hint");
  const deResetBtn = document.getElementById("de-reset-btn");
  const deDoneBtn = document.getElementById("de-done-btn");
  const overlayInput = document.getElementById("overlay-input");
  const deControls = document.getElementById("de-controls");
  const deOpacitySlider = document.getElementById("de-opacity-slider");
  const deOpacityValue = document.getElementById("de-opacity-value");
  const deScaleSlider = document.getElementById("de-scale-slider");
  const deScaleValue = document.getElementById("de-scale-value");
  const deRotateSlider = document.getElementById("de-rotate-slider");
  const deRotateValue = document.getElementById("de-rotate-value");
  const deModeChips = Array.from(document.querySelectorAll(".de-mode-chip"));

  const maskTargetStrip = document.getElementById("mask-target-strip");
  const maskTargetLabel = document.getElementById("mask-target-label");
  const maskTargetOverlayBtn = document.getElementById("mask-target-overlay-btn");
  const maskTargetClearBtn = document.getElementById("mask-target-clear-btn");

  const aiResponseStrip = document.getElementById("ai-response-strip");
  const aiResponseTag = document.getElementById("ai-response-tag");
  const aiExplanation = document.getElementById("ai-explanation");
  const aiResponseDismiss = document.getElementById("ai-response-dismiss");
  const aiPills = document.getElementById("ai-pills");
  const aiChatForm = document.getElementById("ai-chat-form");
  const aiChatInput = document.getElementById("ai-chat-input");
  const aiSendBtn = document.getElementById("ai-send-btn");
  const aiSendIcon = document.getElementById("ai-send-icon");
  const aiSendSpinner = document.getElementById("ai-send-spinner");
  const suggestBtn = document.getElementById("suggest-btn");

  const suggestBackdrop = document.getElementById("suggest-backdrop");
  const suggestCloseBtn = document.getElementById("suggest-close-btn");
  const suggestLoading = document.getElementById("suggest-loading");
  const suggestError = document.getElementById("suggest-error");
  const suggestContent = document.getElementById("suggest-content");
  const suggestDiagnosis = document.getElementById("suggest-diagnosis");
  const suggestOptionsList = document.getElementById("suggest-options-list");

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
  let isAiBusy = false;
  let isComparing = false;

  // Ordered non-destructive edit stack:
  //   manual: { id, type: <toolKey>, enabled, params }
  //   AI:     { id, type: "ai", enabled, prompt, explanation, changes }
  //   mask:   { id, type: "mask", enabled, name, maskId, feather, coveragePct, maskDataUrl, changes, explanation }
  let editStack = [];
  let maskCounter = 0;

  let activeCategory = "light";
  let activeTool = "exposure";
  let selectedAspect = "original";
  let draftCrop = { ...DEFAULT_CROP };

  // Brush state
  let brushSizePct = 14;
  let brushFeatherPct = 50;
  let brushMode = "paint"; // "paint" | "erase"
  let overlayVisible = true;
  let activeMaskLayerId = null;
  let maskDirty = false;
  let maskHasStrokes = false;
  let isPainting = false;
  let lastPaintPt = null;

  // Healing Brush state
  let healSizePct = 6;
  let healMethod = "telea"; // "telea" | "ns"
  let isHealing = false;
  let currentHealStroke = null;

  // Double Exposure gesture state
  const dePointers = new Map();
  let deGesture = null;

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

  function setAiBusy(active) {
    isAiBusy = active;
    aiChatInput.disabled = active;
    aiSendBtn.disabled = active;
    suggestBtn.disabled = active;
    aiSendIcon.hidden = active;
    aiSendSpinner.hidden = !active;
  }

  function hideAiResponse() {
    aiResponseStrip.hidden = true;
    aiExplanation.textContent = "";
    aiPills.innerHTML = "";
  }

  function showAiResponse(explanation, changes, { tagText = "AI", isMentor = false } = {}) {
    aiResponseTag.textContent = tagText;
    aiResponseTag.className = isMentor ? "mentor-tag" : "ai-tag";
    aiExplanation.textContent = explanation;
    aiExplanation.title = explanation;
    aiPills.innerHTML = "";
    (changes || []).forEach((chg) => {
      const spec = TOOLS[chg.slider];
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className = isMentor ? "mentor-pill" : "ai-pill";
      pill.textContent = `${chg.label || spec?.label || chg.slider} ${chg.formatted || spec?.fmt(chg.value) || chg.value}`;
      pill.addEventListener("click", () => {
        if (spec) selectCategory(spec.cat, chg.slider);
      });
      aiPills.appendChild(pill);
    });
    aiResponseStrip.hidden = false;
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

  function findMaskLayer(id) {
    if (!id) return null;
    return editStack.find((s) => s.type === "mask" && s.id === id) || null;
  }

  function findManualStep(type) {
    for (let i = editStack.length - 1; i >= 0; i -= 1) {
      if (editStack[i].type === type) return editStack[i];
    }
    return null;
  }

  function lastAiIndexForSlider(slider) {
    for (let i = editStack.length - 1; i >= 0; i -= 1) {
      const s = editStack[i];
      if (s.type === "ai" && s.changes.some((c) => c.slider === slider)) {
        return i;
      }
    }
    return -1;
  }

  function getEffectiveScalar(slider) {
    let val = 0;
    for (const step of editStack) {
      if (!step.enabled) continue;
      if (step.type === "ai") {
        const hit = step.changes.find((c) => c.slider === slider);
        if (hit) val = Number(hit.value);
      } else if (step.type !== "mask" && step.type === slider) {
        val = Number(step.params.value || 0);
      }
    }
    return val;
  }

  function getAllEffectiveValues() {
    const values = {};
    SCALAR_TOOLS.forEach((key) => {
      values[key] = getEffectiveScalar(key);
    });
    return values;
  }

  function getMaskEffectiveValues(layer) {
    const values = {};
    SCALAR_TOOLS.forEach((key) => {
      if (key === "straighten") return;
      values[key] = 0;
    });
    if (layer && Array.isArray(layer.changes)) {
      layer.changes.forEach((c) => {
        if (c.slider in values) values[c.slider] = Number(c.value);
      });
    }
    return values;
  }

  // ---- Healing Layer Helpers ----
  function findHealLayer() {
    return editStack.find((s) => s.type === "heal") || null;
  }

  function getOrCreateHealLayer() {
    let layer = findHealLayer();
    if (!layer) {
      layer = {
        id: `heal-${Date.now()}`,
        type: "heal",
        enabled: true,
        method: healMethod,
        strokes: [],
      };
      editStack.push(layer);
    }
    return layer;
  }

  function getSerializedHealLayers() {
    return editStack
      .filter((s) => s.type === "heal" && s.enabled && Array.isArray(s.strokes) && s.strokes.length > 0)
      .map((s) => ({
        id: s.id,
        enabled: true,
        method: s.method === "ns" ? "ns" : "telea",
        strokes: s.strokes.map((st) => ({
          radius_norm: st.radius_norm,
          points: st.points,
        })),
      }));
  }

  function syncHealButtons() {
    const layer = findHealLayer();
    const count = layer && layer.strokes ? layer.strokes.length : 0;
    healUndoBtn.disabled = count === 0;
    healClearBtn.disabled = count === 0;
    healTeleaBtn.classList.toggle("active", healMethod === "telea");
    healNsBtn.classList.toggle("active", healMethod === "ns");
  }

  function ensureHealCanvasSize() {
    const out = computePostGeometryDims();
    if (!out.w || !out.h) return;
    const scale = Math.min(1, MASK_MAX_EDGE / Math.max(out.w, out.h));
    const hw = Math.max(16, Math.round(out.w * scale));
    const hh = Math.max(16, Math.round(out.h * scale));
    if (healCanvas.width !== hw || healCanvas.height !== hh) {
      healCanvas.width = hw;
      healCanvas.height = hh;
    }
  }

  function drawHealGuideDot(nx, ny, radiusNorm) {
    const x = nx * healCanvas.width;
    const y = ny * healCanvas.height;
    const r = Math.max(2, radiusNorm * Math.min(healCanvas.width, healCanvas.height) * 0.5);
    healCtx.fillStyle = "rgba(245, 158, 11, 1)";
    healCtx.beginPath();
    healCtx.arc(x, y, r, 0, Math.PI * 2);
    healCtx.fill();
  }

  function drawHealGuideSegment(p0, p1, radiusNorm) {
    const r = Math.max(2, radiusNorm * Math.min(healCanvas.width, healCanvas.height) * 0.5);
    healCtx.strokeStyle = "rgba(245, 158, 11, 1)";
    healCtx.lineWidth = r * 2;
    healCtx.lineCap = "round";
    healCtx.beginPath();
    healCtx.moveTo(p0[0] * healCanvas.width, p0[1] * healCanvas.height);
    healCtx.lineTo(p1[0] * healCanvas.width, p1[1] * healCanvas.height);
    healCtx.stroke();
  }

  function clearHealGuide() {
    healCtx.clearRect(0, 0, healCanvas.width, healCanvas.height);
  }

  // ---- Film & Double Exposure Helpers ----
  function syncFilmControls() {
    const presetIdx = Math.round(getEffectiveScalar("film_preset"));
    filmPresetChips.forEach((chip) => {
      chip.classList.toggle("active", parseInt(chip.dataset.preset, 10) === presetIdx);
    });
    const grainVal = Math.round(getEffectiveScalar("grain"));
    const sizeStep = findManualStep("grain_size");
    const sizeVal = Math.round(sizeStep ? getEffectiveScalar("grain_size") : 25);
    filmGrainSlider.value = String(grainVal);
    filmGrainValue.textContent = String(grainVal);
    filmSizeSlider.value = String(sizeVal);
    filmSizeValue.textContent = String(sizeVal);
  }

  function findDoubleLayer() {
    return editStack.find((s) => s.type === "double_exposure") || null;
  }

  function getSerializedDoubleLayers() {
    return editStack
      .filter((s) => s.type === "double_exposure" && s.enabled && s.overlayId)
      .map((s) => ({
        id: s.id,
        overlay_id: s.overlayId,
        enabled: true,
        blend_mode: s.blendMode || "screen",
        opacity: Number(s.opacity ?? 65),
        scale: Number(s.scale ?? 1.0),
        rotation: Number(s.rotation ?? 0.0),
        offset_x: Number(s.offsetX ?? 0.0),
        offset_y: Number(s.offsetY ?? 0.0),
      }));
  }

  function cssBlendMode(mode) {
    if (mode === "add") return "plus-lighter";
    return mode || "screen";
  }

  function updateDeLivePreview(active) {
    const layer = findDoubleLayer();
    if (!active || !layer || !layer.previewBlobUrl) {
      dePreviewImg.hidden = true;
      return;
    }
    if (dePreviewImg.src !== layer.previewBlobUrl) {
      dePreviewImg.src = layer.previewBlobUrl;
    }
    const stageRect = imageStage.getBoundingClientRect();
    const tx = (layer.offsetX || 0) * stageRect.width;
    const ty = (layer.offsetY || 0) * stageRect.height;
    dePreviewImg.style.mixBlendMode = cssBlendMode(layer.blendMode);
    dePreviewImg.style.opacity = String(Math.max(0, Math.min(1, (layer.opacity ?? 65) / 100)));
    dePreviewImg.style.transform = `translate(${tx}px, ${ty}px) rotate(${layer.rotation || 0}deg) scale(${layer.scale || 1})`;
    dePreviewImg.hidden = false;
  }

  function syncBlendControls() {
    const layer = findDoubleLayer();
    const hasLayer = Boolean(layer && layer.overlayId);
    deControls.hidden = !hasLayer;
    deResetBtn.disabled = !hasLayer;
    deUploadBtn.textContent = hasLayer ? "Replace Photo" : "Add Photo";
    if (!hasLayer) {
      deHint.textContent = "Add a 2nd photo to blend";
      dePreviewImg.hidden = true;
      return;
    }
    deHint.textContent = layer.filename;
    deOpacitySlider.value = String(Math.round(layer.opacity ?? 65));
    deOpacityValue.textContent = `${Math.round(layer.opacity ?? 65)}%`;
    deScaleSlider.value = String(Number(layer.scale ?? 1).toFixed(2));
    deScaleValue.textContent = `${Number(layer.scale ?? 1).toFixed(2)}×`;
    deRotateSlider.value = String(Math.round(layer.rotation ?? 0));
    deRotateValue.textContent = `${Math.round(layer.rotation ?? 0)}°`;
    deModeChips.forEach((chip) => {
      chip.classList.toggle("active", chip.dataset.mode === (layer.blendMode || "screen"));
    });
  }

  async function handleOverlayFile(file) {
    if (!file || !imageMeta || isUploading) return;
    clearError();
    setLoading(true, `Loading overlay ${file.name}…`);
    const formData = new FormData();
    formData.append("image_id", imageMeta.image_id);
    formData.append("file", file);
    try {
      const resp = await fetch("/api/overlays", { method: "POST", body: formData });
      const payload = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(payload.detail || "Overlay upload failed.");

      const prevResp = await fetch(`${payload.preview_url}?t=${Date.now()}`);
      const prevBlob = await prevResp.blob();
      const previewBlobUrl = URL.createObjectURL(prevBlob);

      const existing = findDoubleLayer();
      if (existing) {
        if (existing.overlayId) fetch(`/api/overlays/${existing.overlayId}`, { method: "DELETE" }).catch(() => {});
        revokeUrl(existing.previewBlobUrl);
        existing.overlayId = payload.overlay_id;
        existing.filename = payload.filename;
        existing.previewBlobUrl = previewBlobUrl;
        existing.enabled = true;
      } else {
        editStack.push({
          id: `de-${Date.now()}`,
          type: "double_exposure",
          enabled: true,
          overlayId: payload.overlay_id,
          filename: payload.filename,
          previewBlobUrl,
          blendMode: "screen",
          opacity: 65,
          scale: 1.0,
          rotation: 0.0,
          offsetX: 0.0,
          offsetY: 0.0,
        });
      }
      syncBlendControls();
      updateIndicators();
      scheduleRender(true);
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not load overlay photo.");
    } finally {
      setLoading(false);
    }
  }

  function upsertManualStep(type, params) {
    const lastAiIdx = lastAiIndexForSlider(type);
    const existingIdx = editStack.findIndex((s) => s.type === type);

    if (existingIdx !== -1 && existingIdx > lastAiIdx) {
      editStack[existingIdx].params = params;
      editStack[existingIdx].enabled = true;
      return;
    }
    if (existingIdx !== -1) editStack.splice(existingIdx, 1);
    editStack.push({ id: `${type}-${Date.now()}`, type, enabled: true, params });
  }

  function removeStepByType(type) {
    editStack = editStack.filter((s) => s.type !== type);
  }

  function removeStepById(id) {
    editStack = editStack.filter((s) => s.id !== id);
  }

  function getSerializedEdits({ includeCrop = true } = {}) {
    const flattened = [];
    for (const step of editStack) {
      if (!step.enabled || step.type === "mask" || step.type === "heal" || step.type === "double_exposure") continue;
      if (step.type === "ai") {
        step.changes.forEach((chg, idx) => {
          flattened.push({
            id: `${step.id}-${idx}`,
            type: chg.slider,
            enabled: true,
            params: { value: Number(chg.value) },
          });
        });
      } else if (step.type === "crop") {
        if (!includeCrop) continue;
        flattened.push({
          id: step.id,
          type: "crop",
          enabled: true,
          params: {
            x: step.params.x,
            y: step.params.y,
            w: step.params.w,
            h: step.params.h,
          },
        });
      } else if (step.type === "flip") {
        flattened.push({
          id: step.id,
          type: "flip",
          enabled: true,
          params: {
            h: step.params.h ? 1 : 0,
            v: step.params.v ? 1 : 0,
          },
        });
      } else {
        flattened.push({
          id: step.id,
          type: step.type,
          enabled: true,
          params: { value: Number(step.params.value || 0) },
        });
      }
    }
    return flattened;
  }

  function getSerializedMaskLayers({ excludeId = null } = {}) {
    return editStack
      .filter((s) => s.type === "mask" && s.enabled && s.maskId && s.id !== excludeId)
      .filter((s) => Array.isArray(s.changes) && s.changes.length > 0)
      .map((s) => ({
        id: s.id,
        mask_id: s.maskId,
        enabled: true,
        feather: Number(s.feather || 0),
        luma_min: Number.isFinite(Number(s.lumaMin)) ? Number(s.lumaMin) : 0.0,
        luma_max: Number.isFinite(Number(s.lumaMax)) ? Number(s.lumaMax) : 1.0,
        luma_feather: Number.isFinite(Number(s.lumaFeather)) ? Number(s.lumaFeather) : 0.15,
        edits: s.changes.map((chg, idx) => ({
          id: `${s.id}-e-${idx}`,
          type: chg.slider,
          enabled: true,
          params: { value: Number(chg.value) },
        })),
      }));
  }

  function computePostGeometryDims() {
    if (!imageMeta) return { w: 0, h: 0 };
    let w = imageMeta.width;
    let h = imageMeta.height;
    const rotStep = findManualStep("rotate");
    if (rotStep && rotStep.enabled) {
      const deg = ((Math.round(rotStep.params.value || 0) % 360) + 360) % 360;
      if (deg === 90 || deg === 270) {
        const tmp = w;
        w = h;
        h = tmp;
      }
    }
    const strVal = getEffectiveScalar("straighten");
    if (Math.abs(strVal) >= 0.05) {
      const rad = (Math.abs(strVal) * Math.PI) / 180;
      const cosA = Math.cos(rad);
      const sinA = Math.sin(rad);
      const scale = Math.min(w / (w * cosA + h * sinA), h / (w * sinA + h * cosA));
      w = Math.max(1, Math.min(w, Math.floor(w * scale) - 2));
      h = Math.max(1, Math.min(h, Math.floor(h * scale) - 2));
    }
    const cropStep = findManualStep("crop");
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

  // ---- Mask Canvas Management ----
  function ensureMaskCanvasSize() {
    const out = computePostGeometryDims();
    if (!out.w || !out.h) return;
    const scale = Math.min(1, MASK_MAX_EDGE / Math.max(out.w, out.h));
    const mw = Math.max(16, Math.round(out.w * scale));
    const mh = Math.max(16, Math.round(out.h * scale));
    if (maskCanvas.width === mw && maskCanvas.height === mh) return;

    // Preserve any existing painted strokes when resizing
    let snapshot = null;
    if (maskHasStrokes && maskCanvas.width > 0 && maskCanvas.height > 0) {
      snapshot = document.createElement("canvas");
      snapshot.width = maskCanvas.width;
      snapshot.height = maskCanvas.height;
      snapshot.getContext("2d").drawImage(maskCanvas, 0, 0);
    }
    maskCanvas.width = mw;
    maskCanvas.height = mh;
    if (snapshot) {
      maskCtx.drawImage(snapshot, 0, 0, mw, mh);
    }
  }

  function clearMaskCanvas() {
    maskCtx.clearRect(0, 0, maskCanvas.width, maskCanvas.height);
    maskHasStrokes = false;
    maskDirty = true;
  }

  async function restoreMaskCanvas(dataUrl) {
    ensureMaskCanvasSize();
    maskCtx.clearRect(0, 0, maskCanvas.width, maskCanvas.height);
    if (!dataUrl) {
      maskHasStrokes = false;
      maskDirty = false;
      return;
    }
    await new Promise((resolve) => {
      const img = new Image();
      img.onload = () => {
        maskCtx.drawImage(img, 0, 0, maskCanvas.width, maskCanvas.height);
        maskHasStrokes = true;
        maskDirty = false;
        resolve();
      };
      img.onerror = () => resolve();
      img.src = dataUrl;
    });
  }

  function updateMaskOverlayUI() {
    const show = overlayVisible && (activeCategory === "brush" || Boolean(activeMaskLayerId));
    maskCanvas.hidden = !show;
    brushOverlayBtn.classList.toggle("active", overlayVisible);
    brushOverlayBtn.textContent = overlayVisible ? "Mask On" : "Mask Off";
    brushOverlayBtn.setAttribute("aria-pressed", String(overlayVisible));

    const layer = findMaskLayer(activeMaskLayerId);
    const hasTarget = Boolean(layer || (activeCategory === "brush" && maskHasStrokes));
    maskTargetStrip.hidden = !hasTarget;
    if (hasTarget) {
      const label = layer
        ? `${layer.name}${layer.coveragePct ? ` (${layer.coveragePct}%)` : ""}`
        : "New Brush Mask";
      maskTargetLabel.textContent = `Target: ${label}`;
      maskTargetOverlayBtn.textContent = overlayVisible ? "Hide" : "Show";
      aiChatInput.placeholder = "Describe edit for masked area… e.g. brighten face";
    } else {
      aiChatInput.placeholder = "Ask for an edit… e.g. recover sky, warmer";
    }
  }

  function stampBrush(x, y) {
    const radius = Math.max(2, (brushSizePct / 100) * Math.min(maskCanvas.width, maskCanvas.height) * 0.5);
    const feather = brushFeatherPct / 100;
    const innerR = Math.max(0, radius * (1 - feather * 0.92));

    maskCtx.save();
    maskCtx.globalCompositeOperation = brushMode === "erase" ? "destination-out" : "source-over";
    const grad = maskCtx.createRadialGradient(x, y, innerR, x, y, radius);
    if (brushMode === "erase") {
      grad.addColorStop(0, "rgba(0,0,0,1)");
      grad.addColorStop(1, "rgba(0,0,0,0)");
    } else {
      grad.addColorStop(0, "rgba(255,42,42,1)");
      grad.addColorStop(1, "rgba(255,42,42,0)");
    }
    maskCtx.fillStyle = grad;
    maskCtx.beginPath();
    maskCtx.arc(x, y, radius, 0, Math.PI * 2);
    maskCtx.fill();
    maskCtx.restore();
  }

  function pointerToMaskCoords(e) {
    const rect = imageStage.getBoundingClientRect();
    const nx = (e.clientX - rect.left) / Math.max(1, rect.width);
    const ny = (e.clientY - rect.top) / Math.max(1, rect.height);
    return {
      x: nx * maskCanvas.width,
      y: ny * maskCanvas.height,
      localX: e.clientX - rect.left,
      localY: e.clientY - rect.top,
      rectW: rect.width,
      rectH: rect.height,
    };
  }

  function updateBrushCursor(e) {
    if ((activeCategory !== "brush" && activeCategory !== "heal") || e.pointerType === "touch") {
      brushCursor.hidden = true;
      return;
    }
    const pt = pointerToMaskCoords(e);
    const pct = activeCategory === "heal" ? healSizePct : brushSizePct;
    const diam = Math.max(6, (pct / 100) * Math.min(pt.rectW, pt.rectH));
    brushCursor.style.width = `${diam}px`;
    brushCursor.style.height = `${diam}px`;
    brushCursor.style.left = `${pt.localX}px`;
    brushCursor.style.top = `${pt.localY}px`;
    brushCursor.hidden = false;
  }

  function hasAnyPaintedPixel() {
    if (!maskCanvas.width || !maskCanvas.height) return false;
    const data = maskCtx.getImageData(0, 0, maskCanvas.width, maskCanvas.height).data;
    for (let i = 3; i < data.length; i += 16) {
      if (data[i] > 8) return true;
    }
    return false;
  }

  async function syncActiveMaskToServer() {
    if (!imageMeta) return null;
    ensureMaskCanvasSize();

    let layer = findMaskLayer(activeMaskLayerId);
    if (!maskHasStrokes && !hasAnyPaintedPixel()) {
      return layer;
    }
    if (layer && !maskDirty && layer.maskId) {
      return layer;
    }

    const maskDataUrl = maskCanvas.toDataURL("image/png");

    if (layer && layer.maskId) {
      const resp = await fetch(`/api/masks/${layer.maskId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mask_png_b64: maskDataUrl }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to update brush mask.");
      }
      const payload = await resp.json();
      layer.coveragePct = payload.coverage_pct;
      layer.feather = brushFeatherPct;
      layer.maskDataUrl = maskDataUrl;
      maskDirty = false;
      updateMaskOverlayUI();
      updateIndicators();
      return layer;
    }

    const resp = await fetch("/api/masks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_id: imageMeta.image_id, mask_png_b64: maskDataUrl }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to save brush mask.");
    }
    const payload = await resp.json();
    maskCounter += 1;
    layer = {
      id: `mask-${Date.now()}`,
      type: "mask",
      enabled: true,
      name: `Brush Mask ${maskCounter}`,
      maskId: payload.mask_id,
      feather: brushFeatherPct,
      coveragePct: payload.coverage_pct,
      maskDataUrl,
      changes: [],
      explanation: "",
    };
    editStack.push(layer);
    activeMaskLayerId = layer.id;
    maskDirty = false;
    updateMaskOverlayUI();
    updateIndicators();
    return layer;
  }

  function startNewMask() {
    activeMaskLayerId = null;
    clearMaskCanvas();
    maskDirty = false;
    overlayVisible = true;
    updateMaskOverlayUI();
  }

  async function openMaskForModify(layer) {
    activeMaskLayerId = layer.id;
    brushFeatherPct = Number(layer.feather ?? 50);
    brushFeatherSlider.value = String(brushFeatherPct);
    brushFeatherValue.textContent = `${Math.round(brushFeatherPct)}%`;
    overlayVisible = true;
    editsBackdrop.hidden = true;
    selectCategory("brush");
    await restoreMaskCanvas(layer.maskDataUrl);
    updateMaskOverlayUI();
  }

  // ---- Stage Sizing ----
  function syncStageSize() {
    if (!imageMeta || !previewImg.naturalWidth || !previewImg.naturalHeight) return;
    const rect = viewer.getBoundingClientRect();
    const padX = 12;
    const padY = 16;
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
    ensureMaskCanvasSize();
    ensureHealCanvasSize();
  }

  function syncSplitUI() {
    if (!beforeImg || !splitDivider || !splitBtn) return;
    const show = Boolean(isSplitMode && imageMeta && originalBlobUrl && !isComparing);
    splitBtn.classList.toggle("active", isSplitMode);
    splitBtn.setAttribute("aria-pressed", String(isSplitMode));
    beforeImg.hidden = !show;
    splitDivider.hidden = !show;
    if (!show) return;
    if (beforeImg.src !== originalBlobUrl) beforeImg.src = originalBlobUrl;
    const pct = Math.max(2, Math.min(98, splitPct));
    beforeImg.style.clipPath = `inset(0 ${(100 - pct).toFixed(2)}% 0 0)`;
    splitDivider.style.left = `${pct.toFixed(2)}%`;
    if (splitHandle) splitHandle.setAttribute("aria-valuenow", String(Math.round(pct)));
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
    syncSplitUI();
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

  function isToolModified(toolKey) {
    if (toolKey === "crop") {
      const c = findManualStep("crop");
      return Boolean(c && c.enabled && !isDefaultCrop(c.params));
    }
    if (toolKey === "rotate") {
      const r = findManualStep("rotate");
      return Boolean(r && r.enabled && ((Math.round(r.params.value || 0) % 360) + 360) % 360 !== 0);
    }
    if (toolKey === "flip") {
      const f = findManualStep("flip");
      return Boolean(f && f.enabled && (f.params.h || f.params.v));
    }
    if (toolKey === "brush") {
      return editStack.some((s) => s.type === "mask" && s.enabled);
    }
    if (toolKey === "heal") {
      return editStack.some((s) => s.type === "heal" && s.enabled && s.strokes && s.strokes.length > 0);
    }
    if (toolKey === "double_exposure") {
      return editStack.some((s) => s.type === "double_exposure" && s.enabled && s.overlayId);
    }
    if (toolKey === "grain_size") {
      return Math.abs(getEffectiveScalar("grain_size") - 25) >= 0.5 && getEffectiveScalar("grain") > 0;
    }
    const val = getEffectiveScalar(toolKey);
    const eps = toolKey === "exposure" ? 1e-3 : 0.05;
    return Math.abs(val) >= eps;
  }

  function updateIndicators() {
    const proCount = window.RawSeedPro?.countActiveSteps ? window.RawSeedPro.countActiveSteps() : 0;
    const totalCount = editStack.length + proCount;
    const activeSteps = editStack.filter((s) => s.enabled).length + proCount;
    editsBadge.textContent = String(totalCount);
    editsBadge.hidden = totalCount === 0;
    resetAllBtn.disabled = totalCount === 0;
    editsBtn.title = `View Edits (${activeSteps} active)`;

    catTabs.forEach((tab) => {
      const cat = tab.dataset.cat;
      if (!cat || !CATEGORIES[cat]) return;
      const hasAny = CATEGORIES[cat].some((toolKey) => isToolModified(toolKey));
      const dot = tab.querySelector(".cat-dot");
      if (dot) dot.hidden = !hasAny;
    });

    if (!CUSTOM_CATS.includes(activeCategory)) {
      toolStrip.querySelectorAll(".tool-chip").forEach((chip) => {
        chip.classList.toggle("modified", isToolModified(chip.dataset.tool));
      });
    }

    syncHealButtons();
    if (activeCategory === "film") syncFilmControls();
    if (activeCategory === "blend") syncBlendControls();
    updateMetaStrip();
    updateMaskOverlayUI();
    if (window.RawSeedPro?.updateDockDots) window.RawSeedPro.updateDockDots();
    if (!editsBackdrop.hidden) renderEditsList();
  }

  const PRO_CATS = ["curves", "hsl", "grade", "selective", "perspective", "frames"];
  const STYLE_CATS = [
    "lut3d", "bokeh", "tilt_shift", "starburst", "anamorphic_flare", "bloom", "halation", "chromatic_aberration", "glamour_glow", "motion_blur",
    "bw_darkroom", "drama", "hdr_scape", "vintage", "retrolux", "noir", "grunge", "text_overlay", "signature", "palette_frame",
  ];
  const CUSTOM_CATS = ["crop", "brush", "heal", "film", "blend", ...PRO_CATS, ...STYLE_CATS];
  const proState = {
    curves: { enabled: true, rgb: [[0, 0], [1, 1]], r: [[0, 0], [1, 1]], g: [[0, 0], [1, 1]], b: [[0, 0], [1, 1]] },
    hsl: { enabled: true, red: { h: 0, s: 0, l: 0 }, orange: { h: 0, s: 0, l: 0 }, yellow: { h: 0, s: 0, l: 0 }, green: { h: 0, s: 0, l: 0 }, aqua: { h: 0, s: 0, l: 0 }, blue: { h: 0, s: 0, l: 0 }, purple: { h: 0, s: 0, l: 0 }, magenta: { h: 0, s: 0, l: 0 } },
    color_grade: { enabled: true, shadows: { hue: 210, strength: 0 }, midtones: { hue: 40, strength: 0 }, highlights: { hue: 35, strength: 0 }, balance: 0 },
    selective: [],
    perspective: { enabled: true, vertical: 0, horizontal: 0, rotate: 0 },
    frames: { enabled: true, style: "none", width: 6, caption: false },
  };
  let extraBuilder = () => {
    const agx = window.RawSeedAgx?.getValue ? window.RawSeedAgx.getValue() : 0;
    return agx >= 0.5 ? { agx_rolloff: agx } : {};
  };

  // ---- Step 4: Full-Stack Undo / Redo History ----
  function syncUndoRedoButtons() {
    if (undoBtn) undoBtn.disabled = !imageMeta || historyIdx <= 0;
    if (redoBtn) redoBtn.disabled = !imageMeta || historyIdx >= historyStack.length - 1;
  }

  function makeHistorySnapshot() {
    const styleSnap = window.RawSeedStyle?.getSnapshot ? window.RawSeedStyle.getSnapshot() : null;
    const lutSnap = window.RawSeedLuts?.getSnapshot ? window.RawSeedLuts.getSnapshot() : null;
    return JSON.stringify({
      editStack,
      proState,
      styleSnap,
      lutSnap,
    });
  }

  function resetHistory() {
    historyStack = imageMeta ? [makeHistorySnapshot()] : [];
    historyIdx = historyStack.length - 1;
    syncUndoRedoButtons();
  }

  function recordHistoryPoint() {
    if (!imageMeta || isRestoringHistory) return;
    const snap = makeHistorySnapshot();
    if (historyIdx >= 0 && historyStack[historyIdx] === snap) return;
    if (historyIdx < historyStack.length - 1) {
      historyStack = historyStack.slice(0, historyIdx + 1);
    }
    historyStack.push(snap);
    if (historyStack.length > MAX_HISTORY) {
      historyStack.shift();
    }
    historyIdx = historyStack.length - 1;
    syncUndoRedoButtons();
  }

  function applyHistorySnapshot(snapStr) {
    if (!snapStr) return;
    isRestoringHistory = true;
    try {
      const parsed = JSON.parse(snapStr);
      // Preserve live blob URLs for any Double Exposure layers still in memory.
      const prevUrls = new Map();
      editStack.forEach((s) => {
        if (s.type === "double_exposure" && s.overlayId && s.previewBlobUrl) {
          prevUrls.set(s.overlayId, s.previewBlobUrl);
        }
      });
      editStack = Array.isArray(parsed.editStack) ? parsed.editStack : [];
      editStack.forEach((s) => {
        if (s.type === "double_exposure" && s.overlayId && prevUrls.has(s.overlayId)) {
          s.previewBlobUrl = prevUrls.get(s.overlayId);
        }
      });
      if (parsed.proState && typeof parsed.proState === "object") {
        Object.keys(proState).forEach((k) => {
          if (k in parsed.proState) proState[k] = parsed.proState[k];
        });
      }
      if (parsed.styleSnap && window.RawSeedStyle?.applySnapshot) {
        window.RawSeedStyle.applySnapshot(parsed.styleSnap);
      }
      if (parsed.lutSnap && window.RawSeedLuts?.applySnapshot) {
        window.RawSeedLuts.applySnapshot(parsed.lutSnap);
      }
      if (PRO_CATS.includes(activeCategory) && window.RawSeedPro?.onSelectCategory) {
        window.RawSeedPro.onSelectCategory(activeCategory);
      }
      syncActiveSlider();
      if (activeCategory === "crop") syncCropControls();
      if (activeCategory === "film") syncFilmControls();
      if (activeCategory === "blend") syncBlendControls();
      updateIndicators();
      executeRender();
    } finally {
      isRestoringHistory = false;
      syncUndoRedoButtons();
    }
  }

  function undoEdit() {
    if (!imageMeta || historyIdx <= 0) return;
    historyIdx -= 1;
    applyHistorySnapshot(historyStack[historyIdx]);
  }

  function redoEdit() {
    if (!imageMeta || historyIdx >= historyStack.length - 1) return;
    historyIdx += 1;
    applyHistorySnapshot(historyStack[historyIdx]);
  }

  // ---- Render Engine (throttled + AbortController) ----
  function scheduleRender(immediate = false) {
    if (!imageMeta) return;
    clearTimeout(renderTimer);
    if (immediate) {
      recordHistoryPoint();
      executeRender();
    } else {
      renderTimer = setTimeout(executeRender, 75);
    }
  }

  let tempPreviewOverride = null;

  async function executeRender() {
    if (!imageMeta) return;
    const includeCrop = activeCategory !== "crop";
    let edits = getSerializedEdits({ includeCrop });
    const maskLayers = includeCrop ? getSerializedMaskLayers() : [];
    const healLayers = includeCrop ? getSerializedHealLayers() : [];
    const deLayers = includeCrop ? getSerializedDoubleLayers() : [];
    let extraLayers = extraBuilder();

    // Non-destructive temporary "Preview Sample" override (never modifies editStack / View Edits).
    if (tempPreviewOverride) {
      if (Array.isArray(tempPreviewOverride.edits) && tempPreviewOverride.edits.length > 0) {
        const merged = edits.filter((s) => !tempPreviewOverride.edits.some((o) => o.type === s.type));
        edits = merged.concat(tempPreviewOverride.edits);
      }
      if (tempPreviewOverride.extra && typeof tempPreviewOverride.extra === "object") {
        extraLayers = { ...extraLayers, ...tempPreviewOverride.extra };
      }
    }

    if (edits.length === 0 && maskLayers.length === 0 && healLayers.length === 0 && deLayers.length === 0 && Object.keys(extraLayers).length === 0) {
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
        body: JSON.stringify({
          image_id: imageMeta.image_id,
          edits,
          mask_layers: maskLayers,
          heal_layers: healLayers,
          double_exposure_layers: deLayers,
          extra_layers: extraLayers,
        }),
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
    if (CUSTOM_CATS.includes(activeCategory)) return;
    const list = CATEGORIES[activeCategory];
    toolStrip.innerHTML = "";
    list.forEach((toolKey) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tool-chip";
      btn.dataset.tool = toolKey;
      btn.textContent = TOOLS[toolKey].label;
      if (toolKey === activeTool) btn.classList.add("active");
      if (isToolModified(toolKey)) btn.classList.add("modified");
      btn.addEventListener("click", () => selectTool(toolKey));
      toolStrip.appendChild(btn);
    });
  }

  function updatePrecisionSliderUI(input, fillEl, bubbleEl, formattedText, { centerTickEl } = {}) {
    const min = parseFloat(input.min);
    const max = parseFloat(input.max);
    const val = parseFloat(input.value);
    const span = max - min || 1;
    const t = Math.max(0, Math.min(1, (val - min) / span));
    const isBipolar = min < 0 && max > 0;
    const zeroT = isBipolar ? Math.max(0, Math.min(1, (0 - min) / span)) : 0;

    if (centerTickEl) {
      centerTickEl.hidden = !isBipolar;
      if (isBipolar) {
        centerTickEl.style.left = `calc(7px + ${zeroT.toFixed(4)} * (100% - 14px))`;
      }
    }

    if (fillEl) {
      const startT = Math.min(zeroT, t);
      const endT = Math.max(zeroT, t);
      fillEl.style.left = `calc(7px + ${startT.toFixed(4)} * (100% - 14px))`;
      fillEl.style.width = `calc(${(endT - startT).toFixed(4)} * (100% - 14px))`;
    }

    if (bubbleEl) {
      bubbleEl.style.left = `calc(7px + ${t.toFixed(4)} * (100% - 14px))`;
      bubbleEl.textContent = formattedText;
    }
  }

  function applyMagneticZero(input) {
    const min = parseFloat(input.min);
    const max = parseFloat(input.max);
    const val = parseFloat(input.value);
    if (min < 0 && max > 0) {
      const span = max - min;
      if (Math.abs(val) <= span * 0.018) {
        input.value = "0";
        return 0;
      }
    }
    return val;
  }

  function bindPrecisionDrag(wrapEl, inputEl) {
    if (!wrapEl || !inputEl) return;
    const start = () => wrapEl.classList.add("is-dragging");
    const end = () => wrapEl.classList.remove("is-dragging");
    inputEl.addEventListener("pointerdown", start);
    inputEl.addEventListener("pointerup", end);
    inputEl.addEventListener("pointercancel", end);
    inputEl.addEventListener("blur", end);
  }

  function bindDoubleTap(el, onDoubleTap) {
    if (!el) return;
    let lastTap = 0;
    el.addEventListener("dblclick", (e) => {
      e.preventDefault();
      onDoubleTap();
    });
    el.addEventListener("touchend", () => {
      const now = Date.now();
      if (now - lastTap > 40 && now - lastTap < 320) {
        lastTap = 0;
        onDoubleTap();
      } else {
        lastTap = now;
      }
    });
  }

  function syncActiveSlider() {
    const spec = TOOLS[activeTool];
    if (!spec || CUSTOM_CATS.includes(activeCategory)) return;
    const val = getEffectiveScalar(activeTool);
    const formatted = spec.fmt(val);
    sliderLabel.textContent = spec.label;
    activeSlider.min = String(spec.min);
    activeSlider.max = String(spec.max);
    activeSlider.step = String(spec.step);
    activeSlider.value = String(val);
    sliderValue.textContent = formatted;
    sliderResetHint.hidden = Math.abs(val) < 1e-4;
    if (sliderDoneBtn && !sliderPendingDone) {
      sliderDoneBtn.hidden = true;
      sliderDoneBtn.classList.remove("is-saved");
      sliderDoneBtn.textContent = "✓ Done";
    }
    updatePrecisionSliderUI(activeSlider, sliderFill, sliderBubble, formatted, { centerTickEl: sliderCenterTick });
    toolStrip.querySelectorAll(".tool-chip").forEach((c) => {
      c.classList.toggle("active", c.dataset.tool === activeTool);
    });
  }

  function syncCropControls() {
    const strVal = getEffectiveScalar("straighten");
    const strFmt = TOOLS.straighten.fmt(strVal);
    straightenSlider.value = String(strVal);
    straightenValue.textContent = strFmt;
    updatePrecisionSliderUI(straightenSlider, straightenFill, straightenBubble, strFmt);

    const rotStep = findManualStep("rotate");
    const rotDeg = rotStep && rotStep.enabled ? ((Math.round(rotStep.params.value || 0) % 360) + 360) % 360 : 0;
    rotateLeftBtn.classList.toggle("active", rotDeg === 270);
    rotateRightBtn.classList.toggle("active", rotDeg === 90);

    const flipStep = findManualStep("flip");
    const fh = Boolean(flipStep && flipStep.enabled && flipStep.params.h);
    const fv = Boolean(flipStep && flipStep.enabled && flipStep.params.v);
    flipHBtn.classList.toggle("active", fh);
    flipVBtn.classList.toggle("active", fv);

    const cropStep = findManualStep("crop");
    draftCrop = cropStep ? { ...cropStep.params } : { ...DEFAULT_CROP };
    selectedAspect = cropStep?.params?.aspect || "original";
    aspectChips.forEach((chip) => {
      chip.classList.toggle("active", chip.dataset.aspect === selectedAspect);
    });
    updateCropBoxUI();
  }

  function applyRotateStep(deltaDeg) {
    const existing = findManualStep("rotate");
    const cur = existing && existing.enabled ? Math.round(existing.params.value || 0) : 0;
    const next = ((cur + deltaDeg) % 360 + 360) % 360;
    if (next === 0) {
      removeStepByType("rotate");
    } else {
      upsertManualStep("rotate", { value: next });
    }
    // Reset crop box on 90-degree rotation so normalized bounds stay intuitive.
    removeStepByType("crop");
    syncCropControls();
    updateIndicators();
    scheduleRender(true);
  }

  function toggleFlipAxis(axis) {
    const existing = findManualStep("flip");
    const h = existing && existing.enabled && existing.params.h ? 1 : 0;
    const v = existing && existing.enabled && existing.params.v ? 1 : 0;
    const nextH = axis === "h" ? (h ? 0 : 1) : h;
    const nextV = axis === "v" ? (v ? 0 : 1) : v;
    if (!nextH && !nextV) {
      removeStepByType("flip");
    } else {
      upsertManualStep("flip", { h: nextH, v: nextV });
    }
    syncCropControls();
    updateIndicators();
    scheduleRender(true);
  }

  function selectCategory(cat, preferredTool) {
    const wasCrop = activeCategory === "crop";
    activeCategory = cat;

    catTabs.forEach((tab) => {
      tab.classList.toggle("active", tab.dataset.cat === cat);
    });

    sliderPanel.hidden = CUSTOM_CATS.includes(cat);
    cropPanel.hidden = cat !== "crop";
    cropOverlay.hidden = cat !== "crop";
    brushPanel.hidden = cat !== "brush";
    healPanel.hidden = cat !== "heal";
    healCanvas.hidden = cat !== "heal";
    filmPanel.hidden = cat !== "film";
    blendPanel.hidden = cat !== "blend";
    PRO_CATS.forEach((pk) => {
      const panel = document.getElementById(`${pk}-panel`);
      if (panel) panel.hidden = cat !== pk;
    });
    const stylePanel = document.getElementById("style-tool-panel");
    if (stylePanel) stylePanel.hidden = !STYLE_CATS.includes(cat);
    const pinsLayer = document.getElementById("selective-pins-layer");
    if (pinsLayer) pinsLayer.hidden = cat !== "selective";
    const textLayer = document.getElementById("text-overlay-layer");
    if (textLayer) textLayer.hidden = cat !== "text_overlay";
    const bokehLayer = document.getElementById("bokeh-focus-layer");
    if (bokehLayer) bokehLayer.hidden = cat !== "bokeh";
    const sigLayer = document.getElementById("signature-drag-layer");
    if (sigLayer) sigLayer.hidden = cat !== "signature";
    if (cat !== "blend") dePreviewImg.hidden = true;
    imageStage.classList.toggle("painting", cat === "brush" || cat === "heal");
    imageStage.classList.toggle("blending", cat === "blend" && Boolean(findDoubleLayer()));
    if (cat !== "brush" && cat !== "heal") brushCursor.hidden = true;

    if (cat === "crop") {
      syncCropControls();
      scheduleRender(true);
    } else if (cat === "brush") {
      ensureMaskCanvasSize();
      overlayVisible = true;
      if (wasCrop) scheduleRender(true);
    } else if (cat === "heal") {
      ensureHealCanvasSize();
      clearHealGuide();
      const hl = findHealLayer();
      if (hl) healMethod = hl.method === "ns" ? "ns" : "telea";
      syncHealButtons();
      if (wasCrop) scheduleRender(true);
    } else if (cat === "film") {
      syncFilmControls();
      if (wasCrop) scheduleRender(true);
    } else if (cat === "blend") {
      syncBlendControls();
      if (wasCrop) scheduleRender(true);
    } else if (PRO_CATS.includes(cat) || STYLE_CATS.includes(cat)) {
      if (window.RawSeedPro?.onSelectCategory) window.RawSeedPro.onSelectCategory(cat);
      if (wasCrop) scheduleRender(true);
    } else {
      if (preferredTool && CATEGORIES[cat].includes(preferredTool)) {
        activeTool = preferredTool;
      } else if (!CATEGORIES[cat].includes(activeTool)) {
        activeTool = CATEGORIES[cat][0];
      }
      renderToolStrip();
      syncActiveSlider();
      if (wasCrop) scheduleRender(true);
    }

    updateMaskOverlayUI();
    syncStageSize();
    if (window.RawSeedPro?.syncDock) window.RawSeedPro.syncDock(cat, preferredTool);
  }

  function selectTool(toolKey) {
    activeTool = toolKey;
    syncActiveSlider();
    if (window.RawSeedPro?.syncDock) window.RawSeedPro.syncDock(activeCategory, toolKey);
  }

  function commitScalarEdit(type, val, immediate = false) {
    const eps = type === "exposure" ? 1e-3 : 0.05;
    const hasAiForTool = lastAiIndexForSlider(type) !== -1;
    if (Math.abs(val) < eps && !hasAiForTool) {
      removeStepByType(type);
    } else {
      upsertManualStep(type, { value: val });
    }
    updateIndicators();
    scheduleRender(immediate);
  }

  // ---- View Edits List ----
  function renderEditsList() {
    editsList.innerHTML = "";
    if (window.RawSeedPro?.renderEditCards) {
      window.RawSeedPro.renderEditCards(editsList);
    }
    if (editStack.length === 0 && editsList.children.length === 0) {
      const empty = document.createElement("div");
      empty.className = "edits-empty";
      empty.textContent = "No edits yet — open Tools, adjust a slider, or use the chat bar.";
      editsList.appendChild(empty);
      return;
    }

    editStack.forEach((step) => {
      const isAi = step.type === "ai";
      const isMentor = isAi && step.source === "suggest";
      const isMask = step.type === "mask";
      const isHeal = step.type === "heal";
      const isDouble = step.type === "double_exposure";
      const row = document.createElement("div");
      row.className = `edit-row${isMentor ? " mentor-row" : isAi ? " ai-row" : ""}${isMask ? " mask-row" : ""}${isHeal ? " heal-row" : ""}${isDouble ? " double-row" : ""}${step.enabled ? "" : " disabled"}`;

      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = `toggle-switch${step.enabled ? " on" : ""}`;
      toggle.setAttribute(
        "aria-label",
        isDouble ? "Toggle Double Exposure" : isHeal ? "Toggle Healing Brush" : isMask ? `Toggle ${step.name}` : isAi ? "Toggle AI edit" : `Toggle ${TOOLS[step.type].label}`
      );
      toggle.setAttribute("aria-pressed", String(step.enabled));
      toggle.addEventListener("click", () => {
        step.enabled = !step.enabled;
        syncActiveSlider();
        if (activeCategory === "crop") syncCropControls();
        updateIndicators();
        scheduleRender(true);
      });

      if (isDouble) {
        const body = document.createElement("div");
        body.className = "edit-row-ai-body";
        const titleRow = document.createElement("div");
        titleRow.className = "edit-row-ai-title";
        const tag = document.createElement("span");
        tag.className = "double-tag";
        tag.textContent = "DOUBLE";
        const nameEl = document.createElement("span");
        nameEl.className = "edit-row-ai-prompt";
        nameEl.textContent = step.filename || "Overlay Photo";
        titleRow.append(tag, nameEl);

        const metaEl = document.createElement("div");
        metaEl.className = "edit-row-ai-expl";
        const modeName = (step.blendMode || "screen").replace(/^./, (c) => c.toUpperCase());
        metaEl.textContent = `${modeName} · ${Math.round(step.opacity ?? 65)}% opacity · ${Number(step.scale ?? 1).toFixed(2)}×`;

        const modBtn = document.createElement("button");
        modBtn.type = "button";
        modBtn.className = "mask-modify-btn";
        modBtn.textContent = "Modify";
        modBtn.addEventListener("click", () => {
          editsBackdrop.hidden = true;
          selectCategory("blend");
        });

        body.append(titleRow, metaEl, modBtn);
        row.append(toggle, body);
      } else if (isHeal) {
        const body = document.createElement("div");
        body.className = "edit-row-ai-body";
        const titleRow = document.createElement("div");
        titleRow.className = "edit-row-ai-title";
        const tag = document.createElement("span");
        tag.className = "heal-tag";
        tag.textContent = "HEAL";
        const nameEl = document.createElement("span");
        nameEl.className = "edit-row-ai-prompt";
        nameEl.textContent = "Healing Brush";
        titleRow.append(tag, nameEl);

        const count = step.strokes ? step.strokes.length : 0;
        const metaEl = document.createElement("div");
        metaEl.className = "edit-row-ai-expl";
        metaEl.textContent = `${step.method === "ns" ? "Navier-Stokes" : "Telea"} · ${count} stroke${count === 1 ? "" : "s"}`;

        const modBtn = document.createElement("button");
        modBtn.type = "button";
        modBtn.className = "mask-modify-btn";
        modBtn.textContent = "Modify";
        modBtn.addEventListener("click", () => {
          editsBackdrop.hidden = true;
          selectCategory("heal");
        });

        body.append(titleRow, metaEl, modBtn);
        row.append(toggle, body);
      } else if (isMask) {
        const body = document.createElement("div");
        body.className = "edit-row-ai-body";

        const titleRow = document.createElement("div");
        titleRow.className = "edit-row-ai-title";
        const tag = document.createElement("span");
        tag.className = "mask-tag";
        tag.textContent = "MASK";
        const nameEl = document.createElement("span");
        nameEl.className = "edit-row-ai-prompt";
        nameEl.textContent = step.name;
        titleRow.append(tag, nameEl);

        const metaEl = document.createElement("div");
        metaEl.className = "edit-row-ai-expl";
        const parts = [`${step.coveragePct ?? 0}% area`, `Feather ${Math.round(step.feather || 0)}%`];
        if (step.explanation) parts.push(step.explanation);
        metaEl.textContent = parts.join(" · ");

        body.append(titleRow, metaEl);

        if (Array.isArray(step.changes) && step.changes.length > 0) {
          const pills = document.createElement("div");
          pills.className = "ai-pills";
          step.changes.forEach((chg) => {
            const pill = document.createElement("span");
            pill.className = "mask-pill";
            pill.textContent = `${chg.label} ${chg.formatted}`;
            pills.appendChild(pill);
          });
          body.appendChild(pills);
        }

        const modBtn = document.createElement("button");
        modBtn.type = "button";
        modBtn.className = "mask-modify-btn";
        modBtn.textContent = "Modify";
        modBtn.addEventListener("click", () => openMaskForModify(step));
        body.appendChild(modBtn);

        row.append(toggle, body);
      } else if (isAi) {
        const body = document.createElement("div");
        body.className = "edit-row-ai-body";

        const titleRow = document.createElement("div");
        titleRow.className = "edit-row-ai-title";
        const tag = document.createElement("span");
        tag.className = isMentor ? "mentor-tag" : "ai-tag";
        tag.textContent = isMentor ? "MENTOR" : "AI";
        const promptEl = document.createElement("span");
        promptEl.className = "edit-row-ai-prompt";
        promptEl.textContent = step.prompt;
        promptEl.title = step.prompt;
        titleRow.append(tag, promptEl);

        const expl = document.createElement("div");
        expl.className = "edit-row-ai-expl";
        expl.textContent = step.explanation;

        const pills = document.createElement("div");
        pills.className = "ai-pills";
        step.changes.forEach((chg) => {
          const pill = document.createElement("span");
          pill.className = isMentor ? "mentor-pill" : "ai-pill static";
          pill.textContent = `${chg.label} ${chg.formatted}`;
          pills.appendChild(pill);
        });

        body.append(titleRow, expl, pills);
        row.append(toggle, body);
      } else {
        const spec = TOOLS[step.type];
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
        row.append(toggle, main);
      }

      const del = document.createElement("button");
      del.type = "button";
      del.className = "edit-row-del";
      del.innerHTML = "&times;";
      del.setAttribute(
        "aria-label",
        isDouble ? "Delete Double Exposure" : isHeal ? "Delete Healing Brush" : isMask ? `Delete ${step.name}` : isAi ? "Delete AI edit" : `Delete ${TOOLS[step.type].label}`
      );
      del.addEventListener("click", async () => {
        if (isDouble && step.overlayId) {
          fetch(`/api/overlays/${step.overlayId}`, { method: "DELETE" }).catch(() => {});
          revokeUrl(step.previewBlobUrl);
          dePreviewImg.hidden = true;
        }
        if (isMask && step.maskId) {
          fetch(`/api/masks/${step.maskId}`, { method: "DELETE" }).catch(() => {});
          if (activeMaskLayerId === step.id) {
            activeMaskLayerId = null;
            clearMaskCanvas();
            maskDirty = false;
          }
        }
        removeStepById(step.id);
        syncActiveSlider();
        if (activeCategory === "crop") syncCropControls();
        updateIndicators();
        scheduleRender(true);
      });

      row.appendChild(del);
      editsList.appendChild(row);
    });
  }

  // ---- Plain-English AI Chat Submission (Global OR Masked) ----
  async function submitAiPrompt(e) {
    e.preventDefault();
    if (!imageMeta || isAiBusy) return;
    const prompt = aiChatInput.value.trim();
    if (!prompt) return;

    clearError();
    setAiBusy(true);

    try {
      let targetLayer = findMaskLayer(activeMaskLayerId);
      if ((activeCategory === "brush" && (maskHasStrokes || hasAnyPaintedPixel())) || (targetLayer && maskDirty)) {
        targetLayer = await syncActiveMaskToServer();
      }

      const isMasked = Boolean(targetLayer && targetLayer.maskId);
      const vault = window.RawSeedVault;
      const cachedHit = vault?.getAiCache ? vault.getAiCache(prompt, isMasked) : null;
      let payload = null;
      if (cachedHit) {
        payload = cachedHit;
      } else {
        const resp = await fetch("/api/ai-edit", {
          method: "POST",
          headers: vault?.getAiHeaders ? vault.getAiHeaders() : { "Content-Type": "application/json" },
          body: JSON.stringify({
            image_id: imageMeta.image_id,
            prompt,
            edits: getSerializedEdits({ includeCrop: true }),
            mask_layers: getSerializedMaskLayers({ excludeId: isMasked ? targetLayer.id : null }),
            heal_layers: getSerializedHealLayers(),
            double_exposure_layers: getSerializedDoubleLayers(),
            extra_layers: extraBuilder(),
            current_values: isMasked ? getMaskEffectiveValues(targetLayer) : getAllEffectiveValues(),
            active_mask_id: isMasked ? targetLayer.maskId : null,
            active_mask_feather: isMasked ? Number(targetLayer.feather || 0) : 0,
          }),
        });

        payload = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          throw new Error(payload.detail || `AI edit failed (HTTP ${resp.status}).`);
        }
        if (vault?.setAiCache) vault.setAiCache(prompt, isMasked, payload);
      }

      const changes = Array.isArray(payload.changes) ? payload.changes : [];
      const explanation = payload.explanation || "Done.";

      if (changes.length > 0) {
        if (isMasked && targetLayer) {
          // Merge returned slider updates into this Brush Mask layer
          const merged = new Map((targetLayer.changes || []).map((c) => [c.slider, c]));
          changes.forEach((c) => merged.set(c.slider, c));
          targetLayer.changes = Array.from(merged.values());
          targetLayer.explanation = explanation;
          targetLayer.enabled = true;
          if (!targetLayer.name.includes("—")) {
            const snippet = prompt.length > 26 ? `${prompt.slice(0, 26)}…` : prompt;
            targetLayer.name = `${targetLayer.name} — ${snippet}`;
          }
          // Auto-hide red overlay so user immediately inspects the blended result.
          overlayVisible = false;
        } else {
          editStack.push({
            id: `ai-${Date.now()}`,
            type: "ai",
            enabled: true,
            prompt,
            explanation,
            changes,
          });
        }

        syncActiveSlider();
        if (activeCategory === "crop") syncCropControls();
        updateIndicators();
        scheduleRender(true);
      }

      showAiResponse(explanation, changes);
      aiChatInput.value = "";
      aiChatInput.blur();
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not apply AI edit.");
    } finally {
      setAiBusy(false);
    }
  }

  // ---- Crop Drag Interaction ----
  let cropDrag = null;

  function applyAspectToBox(ratioKey) {
    selectedAspect = ratioKey;
    aspectChips.forEach((c) => c.classList.toggle("active", c.dataset.aspect === ratioKey));

    if (ratioKey === "original") {
      draftCrop = { ...DEFAULT_CROP };
      removeStepByType("crop");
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
    draftCrop = { x: (1 - w) / 2, y: (1 - h) / 2, w, h };
    upsertManualStep("crop", { ...draftCrop, aspect: ratioKey });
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
        if (w / h > na) w = h * na;
        else h = w / na;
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
      removeStepByType("crop");
    } else {
      upsertManualStep("crop", {
        ...draftCrop,
        aspect: selectedAspect === "original" ? "free" : selectedAspect,
      });
    }
    updateIndicators();
  }

  cropBox.addEventListener("pointerup", finishCropDrag);
  cropBox.addEventListener("pointercancel", finishCropDrag);

  // ---- Stage Pointer Events (Blend Drag/Pinch/Rotate, Brush/Heal, or Hold-to-Compare) ----
  imageStage.addEventListener("pointerdown", (e) => {
    if (!imageMeta || isUploading || activeCategory === "crop") return;

    if (activeCategory === "blend") {
      const layer = findDoubleLayer();
      if (!layer) return;
      e.preventDefault();
      imageStage.setPointerCapture(e.pointerId);
      dePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      const pts = Array.from(dePointers.values());
      const rect = imageStage.getBoundingClientRect();
      deGesture = {
        startX: pts[0].x,
        startY: pts[0].y,
        startOffsetX: layer.offsetX || 0,
        startOffsetY: layer.offsetY || 0,
        startScale: layer.scale || 1,
        startRotation: layer.rotation || 0,
        startDist: pts.length >= 2 ? Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y) : 0,
        startAngle: pts.length >= 2 ? Math.atan2(pts[1].y - pts[0].y, pts[1].x - pts[0].x) : 0,
        rectW: Math.max(1, rect.width),
        rectH: Math.max(1, rect.height),
      };
      updateDeLivePreview(true);
      return;
    }

    if (activeCategory === "heal") {
      e.preventDefault();
      ensureHealCanvasSize();
      healCanvas.hidden = false;
      isHealing = true;
      const rect = imageStage.getBoundingClientRect();
      const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
      const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height)));
      const rNorm = healSizePct / 100;
      currentHealStroke = { radius_norm: rNorm, points: [[nx, ny]] };
      drawHealGuideDot(nx, ny, rNorm);
      imageStage.setPointerCapture(e.pointerId);
      updateBrushCursor(e);
      return;
    }

    if (activeCategory === "brush") {
      e.preventDefault();
      ensureMaskCanvasSize();
      overlayVisible = true;
      maskCanvas.hidden = false;
      isPainting = true;
      const pt = pointerToMaskCoords(e);
      lastPaintPt = { x: pt.x, y: pt.y };
      stampBrush(pt.x, pt.y);
      maskHasStrokes = true;
      maskDirty = true;
      imageStage.setPointerCapture(e.pointerId);
      updateBrushCursor(e);
      updateMaskOverlayUI();
      return;
    }

    if (activeCategory === "selective") {
      if (window.RawSeedPro?.onStageTap) window.RawSeedPro.onStageTap(e, imageStage);
      return;
    }

    if (editStack.filter((s) => s.enabled).length === 0 && Object.keys(extraBuilder()).length === 0) return;
    e.preventDefault();
    isComparing = true;
    updateDisplayedImage();
  });

  imageStage.addEventListener("pointermove", (e) => {
    if (activeCategory === "blend") {
      if (!dePointers.has(e.pointerId) || !deGesture) return;
      const layer = findDoubleLayer();
      if (!layer) return;
      e.preventDefault();
      dePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      const pts = Array.from(dePointers.values());
      if (pts.length >= 2 && deGesture.startDist > 5) {
        const curDist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
        const curAngle = Math.atan2(pts[1].y - pts[0].y, pts[1].x - pts[0].x);
        layer.scale = Math.max(0.2, Math.min(3.0, deGesture.startScale * (curDist / deGesture.startDist)));
        const deltaDeg = ((curAngle - deGesture.startAngle) * 180) / Math.PI;
        let rot = deGesture.startRotation + deltaDeg;
        if (rot > 180) rot -= 360;
        if (rot < -180) rot += 360;
        layer.rotation = rot;
      } else {
        layer.offsetX = Math.max(-1.5, Math.min(1.5, deGesture.startOffsetX + (pts[0].x - deGesture.startX) / deGesture.rectW));
        layer.offsetY = Math.max(-1.5, Math.min(1.5, deGesture.startOffsetY + (pts[0].y - deGesture.startY) / deGesture.rectH));
      }
      syncBlendControls();
      updateDeLivePreview(true);
      return;
    }

    if (activeCategory === "heal") {
      updateBrushCursor(e);
      if (!isHealing || !currentHealStroke) return;
      e.preventDefault();
      const rect = imageStage.getBoundingClientRect();
      const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
      const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height)));
      const prev = currentHealStroke.points[currentHealStroke.points.length - 1];
      if (Math.hypot(nx - prev[0], ny - prev[1]) >= 0.004) {
        currentHealStroke.points.push([nx, ny]);
        drawHealGuideSegment(prev, [nx, ny], currentHealStroke.radius_norm);
      }
      return;
    }

    if (activeCategory === "brush") {
      updateBrushCursor(e);
      if (!isPainting) return;
      e.preventDefault();
      const pt = pointerToMaskCoords(e);
      const dist = Math.hypot(pt.x - lastPaintPt.x, pt.y - lastPaintPt.y);
      const stepPx = Math.max(
        2,
        ((brushSizePct / 100) * Math.min(maskCanvas.width, maskCanvas.height)) * 0.14
      );
      const steps = Math.max(1, Math.ceil(dist / stepPx));
      for (let i = 1; i <= steps; i += 1) {
        const t = i / steps;
        stampBrush(
          lastPaintPt.x + (pt.x - lastPaintPt.x) * t,
          lastPaintPt.y + (pt.y - lastPaintPt.y) * t
        );
      }
      lastPaintPt = { x: pt.x, y: pt.y };
      maskDirty = true;
    }
  });

  function stopStagePointer(e) {
    if (activeCategory === "blend" && e && dePointers.has(e.pointerId)) {
      dePointers.delete(e.pointerId);
      if (dePointers.size === 0) {
        deGesture = null;
        updateDeLivePreview(false);
        updateIndicators();
        scheduleRender(true);
      } else {
        const pts = Array.from(dePointers.values());
        const layer = findDoubleLayer();
        const rect = imageStage.getBoundingClientRect();
        if (layer) {
          deGesture = {
            startX: pts[0].x,
            startY: pts[0].y,
            startOffsetX: layer.offsetX || 0,
            startOffsetY: layer.offsetY || 0,
            startScale: layer.scale || 1,
            startRotation: layer.rotation || 0,
            startDist: 0,
            startAngle: 0,
            rectW: Math.max(1, rect.width),
            rectH: Math.max(1, rect.height),
          };
        }
      }
      return;
    }
    if (isHealing) {
      isHealing = false;
      const finished = currentHealStroke;
      currentHealStroke = null;
      clearHealGuide();
      if (finished && finished.points.length > 0) {
        const layer = getOrCreateHealLayer();
        layer.method = healMethod;
        layer.enabled = true;
        layer.strokes.push(finished);
        updateIndicators();
        scheduleRender(true);
      }
    }
    if (isPainting) {
      isPainting = false;
      lastPaintPt = null;
      syncActiveMaskToServer()
        .then((layer) => {
          if (layer && layer.changes && layer.changes.length > 0) {
            scheduleRender(true);
          }
        })
        .catch((err) => showError(err instanceof Error ? err.message : "Could not save mask."));
    }
    if (isComparing) {
      isComparing = false;
      updateDisplayedImage();
    }
  }

  imageStage.addEventListener("pointerup", stopStagePointer);
  imageStage.addEventListener("pointercancel", stopStagePointer);
  imageStage.addEventListener("pointerleave", () => {
    brushCursor.hidden = true;
    if (isComparing) {
      isComparing = false;
      updateDisplayedImage();
    }
  });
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
    hideAiResponse();
    setLoading(true, `Uploading & decoding ${file.name}…`);

    const formData = new FormData();
    formData.append("file", file);

    try {
      await loadToolRegistry();
      const sid = window.RawSeedVault?.getSessionId ? window.RawSeedVault.getSessionId() : "default";
      const resp = await fetch("/api/upload", {
        method: "POST",
        headers: { "X-Session-ID": sid },
        body: formData,
      });
      const payload = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        if (payload && payload.requires_raw_params) {
          pendingRawFile = file;
          rawParamsError.hidden = true;
          rawParamsHint.textContent = `${payload.filename || file.name} (${Number(payload.file_size || file.size).toLocaleString()} bytes) has no camera header. Enter sensor layout:`;
          rawParamsBackdrop.hidden = false;
          rawWidthInput.focus();
          return;
        }
        throw new Error(payload.detail || `Upload failed (HTTP ${resp.status}).`);
      }

      if (window.RawSeedVault?.saveWorkingRaw) {
        window.RawSeedVault.saveWorkingRaw(file);
      }
      await finishImageLoad(payload);
      if (pendingTemplateId && window.RawSeedTemplates) {
        const chosenId = pendingTemplateId;
        pendingTemplateId = null;
        const tpl = window.RawSeedTemplates.list().find((t) => t.id === chosenId);
        if (tpl) {
          aiResponseText.textContent = `Ready to apply ${tpl.name} (${tpl.badge}) — `;
          aiResponsePills.innerHTML = "";
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "mini-btn primary";
          btn.textContent = "Apply Template";
          btn.addEventListener("click", () => {
            window.RawSeedTemplates.apply(chosenId);
            aiResponseText.textContent = `Applied ${tpl.name} (${tpl.badge}).`;
            aiResponsePills.innerHTML = "";
          });
          aiResponsePills.appendChild(btn);
          aiResponseBar.hidden = false;
        }
      }
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not load image.");
    } finally {
      setLoading(false);
    }
  }

  async function finishImageLoad(payload) {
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
      maskCounter = 0;
      activeMaskLayerId = null;
      maskHasStrokes = false;
      maskDirty = false;
      overlayVisible = true;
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
      if (splitBtn) splitBtn.disabled = false;
      exportBtn.disabled = false;
      syncSplitUI();
      resetHistory();
      if (window.RawSeedHistogram?.enableForImage) window.RawSeedHistogram.enableForImage();

      ensureMaskCanvasSize();
      clearMaskCanvas();
      maskDirty = false;

      selectCategory("light", TOOLS.exposure ? "exposure" : (CATEGORIES.light && CATEGORIES.light[0]));
      updateIndicators();
      syncStageSize();
  }

  function closeRawParamsModal() {
    if (rawParamsBackdrop) rawParamsBackdrop.hidden = true;
    pendingRawFile = null;
  }

  if (rawParamsClose) rawParamsClose.addEventListener("click", closeRawParamsModal);
  if (rawParamsCancel) rawParamsCancel.addEventListener("click", closeRawParamsModal);
  if (rawParamsBackdrop) {
    rawParamsBackdrop.addEventListener("click", (e) => {
      if (e.target === rawParamsBackdrop) closeRawParamsModal();
    });
  }
  if (rawParamsForm) {
    rawParamsForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!pendingRawFile) return;
      const w = parseInt(rawWidthInput.value, 10);
      const h = parseInt(rawHeightInput.value, 10);
      if (!w || !h || w < 1 || h < 1) {
        rawParamsError.textContent = "Enter valid positive Width and Height values.";
        rawParamsError.hidden = false;
        return;
      }
      rawParamsError.hidden = true;
      setLoading(true, `Decoding sensor RAW ${pendingRawFile.name} (${w}×${h})…`);
      const fd = new FormData();
      fd.append("file", pendingRawFile);
      fd.append("width", String(w));
      fd.append("height", String(h));
      fd.append("bit_depth", rawBitsSelect.value);
      fd.append("endianness", rawEndianSelect.value);
      fd.append("bayer_pattern", rawBayerSelect.value);
      try {
        await loadToolRegistry();
        const resp = await fetch("/api/upload-raw-sensor", { method: "POST", body: fd });
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(payload.detail || `Decode failed (HTTP ${resp.status}).`);
        rawParamsBackdrop.hidden = true;
        pendingRawFile = null;
        await finishImageLoad(payload);
      } catch (err) {
        rawParamsError.textContent = err instanceof Error ? err.message : "Could not decode sensor RAW.";
        rawParamsError.hidden = false;
      } finally {
        setLoading(false);
      }
    });
  }

  // ---- Export Flow ----
  function openExportSheet() {
    if (!imageMeta) return;
    const out = computePostGeometryDims();
    const activeCount = editStack.filter((s) => s.enabled).length;
    exportMeta.textContent = `${imageMeta.filename} → ${out.w}×${out.h} px (${activeCount} active layer${activeCount === 1 ? "" : "s"})`;
    exportError.hidden = true;
    exportStatus.hidden = true;
    exportBackdrop.hidden = false;
  }

  async function runExport(format, preset = "full") {
    if (!imageMeta || isExporting) return;
    isExporting = true;
    exportError.hidden = true;
    exportStatus.hidden = false;
    const labelMap = {
      ig_portrait: "Exporting Instagram 4:5 (1080×1350)…",
      story_9x16: "Exporting Story / Reel 9:16 (1080×1920)…",
      web_2mb: "Optimizing JPEG under 2 MB for web…",
      print_300dpi: "Rendering 300 DPI 16-bit TIFF print master…",
    };
    exportStatusText.textContent =
      labelMap[preset] ||
      (format === "tiff"
        ? "Applying stack & masks to 16-bit RAW & encoding TIFF…"
        : "Applying stack & masks to full-resolution RAW & encoding JPEG 95%…");
    exportJpegBtn.disabled = true;
    exportTiffBtn.disabled = true;
    document.querySelectorAll(".export-preset-btn").forEach((b) => { b.disabled = true; });

    const queuePill = document.getElementById("queue-status-pill");
    let queuePollTimer = null;
    const setQueuePill = (show) => {
      if (queuePill) queuePill.hidden = !show;
    };
    const sid = window.RawSeedVault?.getSessionId ? window.RawSeedVault.getSessionId() : "default";

    try {
      // Soft pre-flight queue check so users see live semaphore contention immediately.
      const qCheck = await fetch("/api/queue-status").then((r) => (r.ok ? r.json() : null)).catch(() => null);
      if (qCheck && qCheck.busy) setQueuePill(true);
      queuePollTimer = setInterval(async () => {
        const st = await fetch("/api/queue-status").then((r) => (r.ok ? r.json() : null)).catch(() => null);
        if (st && (st.waiting > 0 || st.busy)) setQueuePill(true);
      }, 900);

      const postExport = (imgId) => fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Session-ID": sid },
        body: JSON.stringify({
          image_id: imgId,
          edits: getSerializedEdits({ includeCrop: true }),
          mask_layers: getSerializedMaskLayers(),
          heal_layers: getSerializedHealLayers(),
          double_exposure_layers: getSerializedDoubleLayers(),
          extra_layers: extraBuilder(),
          format,
          preset,
        }),
      });

      let resp = await postExport(imageMeta.image_id);
      // Seamless OPFS session re-hydration if idle /tmp buffer was evicted.
      if (resp.status === 404 && window.RawSeedVault?.loadWorkingRaw) {
        const cachedFile = await window.RawSeedVault.loadWorkingRaw();
        if (cachedFile) {
          exportStatusText.textContent = "Re-hydrating RAW session from browser OPFS…";
          const fd = new FormData();
          fd.append("file", cachedFile);
          const up = await fetch("/api/upload", {
            method: "POST",
            headers: { "X-Session-ID": sid },
            body: fd,
          });
          if (up.ok) {
            const upMeta = await up.json();
            imageMeta.image_id = upMeta.image_id;
            resp = await postExport(imageMeta.image_id);
          }
        }
      }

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
      if (queuePollTimer) clearInterval(queuePollTimer);
      setQueuePill(false);
      isExporting = false;
      exportStatus.hidden = true;
      exportJpegBtn.disabled = false;
      exportTiffBtn.disabled = false;
      document.querySelectorAll(".export-preset-btn").forEach((b) => { b.disabled = false; });
    }
  }

  // ---- Suggest Enhancements (Photography Mentor) ----
  async function openSuggestOptions() {
    if (!imageMeta || isAiBusy) return;
    suggestBackdrop.hidden = false;
    suggestLoading.hidden = false;
    suggestError.hidden = true;
    suggestContent.hidden = true;
    suggestOptionsList.innerHTML = "";
    setAiBusy(true);

    try {
      const resp = await fetch("/api/suggest-options", {
        method: "POST",
        headers: window.RawSeedVault?.getAiHeaders ? window.RawSeedVault.getAiHeaders() : { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: imageMeta.image_id,
          edits: getSerializedEdits({ includeCrop: true }),
          mask_layers: getSerializedMaskLayers(),
          heal_layers: getSerializedHealLayers(),
          double_exposure_layers: getSerializedDoubleLayers(),
          extra_layers: extraBuilder(),
          current_values: getAllEffectiveValues(),
        }),
      });

      const payload = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(payload.detail || `Could not get suggestions (HTTP ${resp.status}).`);
      }

      // Display diagnosis + 3 options WITHOUT applying any changes yet.
      suggestDiagnosis.textContent = payload.diagnosis || "";
      const options = Array.isArray(payload.options) ? payload.options : [];
      options.forEach((opt, idx) => {
        const card = document.createElement("div");
        card.className = "option-card";

        const head = document.createElement("div");
        head.className = "option-card-head";
        const num = document.createElement("span");
        num.className = "option-num";
        num.textContent = String(idx + 1);
        const title = document.createElement("span");
        title.className = "option-title";
        title.textContent = opt.title || `Option ${idx + 1}`;
        head.append(num, title);

        const desc = document.createElement("p");
        desc.className = "option-desc";
        desc.textContent = opt.description || "";

        const pills = document.createElement("div");
        pills.className = "ai-pills";
        const changes = Array.isArray(opt.changes) ? opt.changes : [];
        changes.forEach((chg) => {
          const pill = document.createElement("span");
          pill.className = "mentor-pill";
          pill.textContent = `${chg.label} ${chg.formatted}`;
          pills.appendChild(pill);
        });

        const applyBtn = document.createElement("button");
        applyBtn.type = "button";
        applyBtn.className = "apply-option-btn";
        applyBtn.textContent = "Apply Option";
        applyBtn.disabled = changes.length === 0;
        applyBtn.addEventListener("click", () => applySuggestedOption(opt));

        card.append(head, desc, pills, applyBtn);
        suggestOptionsList.appendChild(card);
      });

      suggestContent.hidden = false;
    } catch (err) {
      suggestError.textContent = err instanceof Error ? err.message : "Could not load suggestions.";
      suggestError.hidden = false;
    } finally {
      suggestLoading.hidden = true;
      setAiBusy(false);
    }
  }

  function applySuggestedOption(opt) {
    const changes = Array.isArray(opt.changes) ? opt.changes : [];
    if (changes.length === 0) return;

    editStack.push({
      id: `mentor-${Date.now()}`,
      type: "ai",
      source: "suggest",
      enabled: true,
      prompt: opt.title || "Mentor Enhancement",
      explanation: opt.description || "",
      changes,
    });

    suggestBackdrop.hidden = true;
    showAiResponse(
      `${opt.title}: ${opt.description}`,
      changes,
      { tagText: "Learn As You Edit", isMentor: true }
    );
    syncActiveSlider();
    if (activeCategory === "crop") syncCropControls();
    updateIndicators();
    scheduleRender(true);
  }

  // ---- Dynamic Gallery Ambient Backlight (16x16 offscreen canvas sampler) ----
  const ambientCanvas = document.createElement("canvas");
  ambientCanvas.width = 16;
  ambientCanvas.height = 16;
  const ambientCtx = ambientCanvas.getContext("2d", { willReadFrequently: true });

  function updateAmbientBacklight(img) {
    if (!viewer || !ambientCtx || !img || !img.naturalWidth) return;
    try {
      ambientCtx.clearRect(0, 0, 16, 16);
      ambientCtx.drawImage(img, 0, 0, 16, 16);
      const data = ambientCtx.getImageData(0, 0, 16, 16).data;
      const buckets = new Map();
      for (let i = 0; i < data.length; i += 4) {
        const r = data[i];
        const g = data[i + 1];
        const b = data[i + 2];
        const maxC = Math.max(r, g, b);
        const minC = Math.min(r, g, b);
        const sat = maxC > 0 ? (maxC - minC) / maxC : 0;
        const luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        // Skip pure black/white clipping so ambient light reflects rich midtones.
        if (luma < 20 || luma > 240) continue;
        const key = `${Math.round(r / 32) * 32},${Math.round(g / 32) * 32},${Math.round(b / 32) * 32}`;
        const prev = buckets.get(key) || { w: 0, r: 0, g: 0, b: 0 };
        const wt = 1 + sat * 2.5;
        prev.w += wt;
        prev.r += r * wt;
        prev.g += g * wt;
        prev.b += b * wt;
        buckets.set(key, prev);
      }
      const sorted = Array.from(buckets.values())
        .map((o) => ({ w: o.w, r: Math.round(o.r / o.w), g: Math.round(o.g / o.w), b: Math.round(o.b / o.w) }))
        .sort((a, b) => b.w - a.w);
      const c1 = sorted[0] || { r: 224, g: 79, b: 51 };
      let c2 = sorted[1] || c1;
      for (let i = 1; i < sorted.length; i += 1) {
        const d = Math.abs(sorted[i].r - c1.r) + Math.abs(sorted[i].g - c1.g) + Math.abs(sorted[i].b - c1.b);
        if (d > 85) { c2 = sorted[i]; break; }
      }
      viewer.style.setProperty("--ambient-1", `rgb(${c1.r}, ${c1.g}, ${c1.b})`);
      viewer.style.setProperty("--ambient-2", `rgb(${c2.r}, ${c2.g}, ${c2.b})`);
    } catch (_) {}
  }

  // ---- Self-Contained Procedural Sample Frames (1-click / ?sample=1|2|3) ----
  async function loadSampleFrame(sampleId) {
    const id = String(sampleId || "1");
    const cv = document.createElement("canvas");
    cv.width = 1600;
    cv.height = 1000;
    const ctx = cv.getContext("2d");
    let filename = "sample_alpine.jpg";

    if (id === "2") {
      filename = "sample_golden_hour.jpg";
      const bg = ctx.createLinearGradient(0, 0, 0, 1000);
      bg.addColorStop(0, "#24191a");
      bg.addColorStop(0.55, "#7d4531");
      bg.addColorStop(1, "#1a1314");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, 1600, 1000);
      const orbs = [[320, 260, 190, "rgba(255,196,128,0.42)"], [1220, 310, 230, "rgba(224,79,51,0.36)"], [980, 620, 140, "rgba(255,214,158,0.28)"], [540, 740, 120, "rgba(255,152,96,0.24)"]];
      orbs.forEach(([x, y, r, col]) => {
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, col);
        g.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
      });
      ctx.fillStyle = "#161112";
      ctx.beginPath();
      ctx.arc(800, 420, 130, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(520, 1000);
      ctx.bezierCurveTo(540, 680, 1060, 680, 1080, 1000);
      ctx.fill();
    } else if (id === "3") {
      filename = "sample_nocturne_street.jpg";
      const bg = ctx.createLinearGradient(0, 0, 0, 1000);
      bg.addColorStop(0, "#0b1120");
      bg.addColorStop(0.6, "#162238");
      bg.addColorStop(1, "#090c14");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, 1600, 1000);
      [[100, 180, 240, 820], [420, 90, 280, 910], [820, 140, 260, 860], [1220, 220, 300, 780]].forEach(([x, y, w, h], i) => {
        ctx.fillStyle = i % 2 === 0 ? "#121a2d" : "#0f1626";
        ctx.fillRect(x, y, w, h);
      });
      const lamps = [[390, 460, "#e04f33"], [1100, 420, "#38bdf8"], [740, 490, "#f59e0b"]];
      lamps.forEach(([x, y, col]) => {
        const g = ctx.createRadialGradient(x, y, 4, x, y, 210);
        g.addColorStop(0, "#ffffff");
        g.addColorStop(0.18, col);
        g.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, 210, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = col;
        ctx.globalAlpha = 0.25;
        ctx.fillRect(x - 24, 660, 48, 340);
        ctx.globalAlpha = 1;
      });
    } else {
      const sky = ctx.createLinearGradient(0, 0, 0, 680);
      sky.addColorStop(0, "#142138");
      sky.addColorStop(0.55, "#42506d");
      sky.addColorStop(0.85, "#c9744d");
      sky.addColorStop(1, "#f2b87e");
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, 1600, 680);
      const sun = ctx.createRadialGradient(1020, 330, 12, 1020, 330, 340);
      sun.addColorStop(0, "rgba(255,244,218,0.96)");
      sun.addColorStop(0.35, "rgba(245,162,100,0.52)");
      sun.addColorStop(1, "rgba(224,79,51,0)");
      ctx.fillStyle = sun;
      ctx.fillRect(0, 0, 1600, 680);
      ctx.fillStyle = "#222a3a";
      ctx.beginPath();
      ctx.moveTo(0, 680); ctx.lineTo(240, 430); ctx.lineTo(490, 560); ctx.lineTo(820, 310); ctx.lineTo(1160, 540); ctx.lineTo(1430, 390); ctx.lineTo(1600, 500); ctx.lineTo(1600, 680);
      ctx.fill();
      ctx.fillStyle = "#161d29";
      ctx.beginPath();
      ctx.moveTo(80, 680); ctx.lineTo(450, 260); ctx.lineTo(820, 680);
      ctx.fill();
      ctx.fillStyle = "#d99d79";
      ctx.beginPath();
      ctx.moveTo(450, 260); ctx.lineTo(540, 410); ctx.lineTo(660, 520); ctx.lineTo(820, 680); ctx.lineTo(450, 680);
      ctx.fill();
      const lake = ctx.createLinearGradient(0, 680, 0, 1000);
      lake.addColorStop(0, "#4c566e");
      lake.addColorStop(1, "#111620");
      ctx.fillStyle = lake;
      ctx.fillRect(0, 680, 1600, 320);
      ctx.fillStyle = "rgba(250,192,138,0.28)";
      ctx.fillRect(940, 710, 160, 10);
      ctx.fillRect(900, 748, 240, 8);
      ctx.fillRect(960, 786, 120, 6);
    }

    const blob = await new Promise((resolve) => cv.toBlob(resolve, "image/jpeg", 0.92));
    if (!blob) return;
    await handleFile(new File([blob], filename, { type: "image/jpeg" }));
    if (window.RawSeedTemplates && imageMeta) {
      const tpl = window.RawSeedTemplates.list().find((t) => t.id === id);
      if (tpl) {
        aiResponseText.textContent = `Loaded ${tpl.name} (${tpl.badge}) — `;
        aiResponsePills.innerHTML = "";
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mini-btn primary";
        btn.textContent = "Apply Matching Template";
        btn.addEventListener("click", () => {
          window.RawSeedTemplates.apply(id);
          aiResponseText.textContent = `Applied ${tpl.name} recipe (${tpl.badge}).`;
          aiResponsePills.innerHTML = "";
        });
        aiResponsePills.appendChild(btn);
        aiResponseBar.hidden = false;
      }
    }
  }

  // ---- Wire Events ----
  uploadBtn.addEventListener("click", openPicker);
  const emptyDropBtn = document.getElementById("empty-drop-btn");
  if (emptyDropBtn) emptyDropBtn.addEventListener("click", openPicker);
  else emptyState.addEventListener("click", openPicker);
  document.querySelectorAll(".film-card[data-sample]").forEach((card) => {
    card.addEventListener("click", (e) => {
      e.stopPropagation();
      loadSampleFrame(card.dataset.sample);
    });
  });
  previewImg.addEventListener("load", () => updateAmbientBacklight(previewImg));
  let pendingTemplateId = null;
  const _sampleParam = new URLSearchParams(window.location.search).get("sample");
  if (_sampleParam && ["1", "2", "3"].includes(_sampleParam)) {
    pendingTemplateId = _sampleParam;
    // Do NOT auto-load a synthetic sample image over the empty viewfinder;
    // keep the editor clean and auto-offer the chosen Signature Template after upload.
    const checkTpl = () => {
      const tpl = window.RawSeedTemplates?.list?.().find((t) => t.id === pendingTemplateId);
      if (!tpl) return;
      const sub = document.querySelector(".viewfinder-stage .empty-sub");
      if (sub) sub.textContent = `Template ready: ${tpl.name} (${tpl.badge}) — upload your photo to apply it`;
    };
    setTimeout(checkTpl, 60);
  }
  errorDismiss.addEventListener("click", clearError);
  aiResponseDismiss.addEventListener("click", hideAiResponse);
  aiChatForm.addEventListener("submit", submitAiPrompt);
  suggestBtn.addEventListener("click", openSuggestOptions);
  suggestCloseBtn.addEventListener("click", () => { suggestBackdrop.hidden = true; });
  suggestBackdrop.addEventListener("click", (e) => {
    if (e.target === suggestBackdrop) suggestBackdrop.hidden = true;
  });

  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    if (file) handleFile(file);
  });

  // Standard precision slider events
  bindPrecisionDrag(activeSliderWrap, activeSlider);
  activeSlider.addEventListener("input", () => {
    const val = applyMagneticZero(activeSlider);
    const spec = TOOLS[activeTool];
    const formatted = spec.fmt(val);
    sliderValue.textContent = formatted;
    sliderResetHint.hidden = Math.abs(val) < 1e-4;
    sliderPendingDone = true;
    if (sliderDoneBtn) {
      clearTimeout(sliderSavedTimer);
      sliderDoneBtn.classList.remove("is-saved");
      sliderDoneBtn.textContent = "✓ Done";
      sliderDoneBtn.hidden = false;
    }
    updatePrecisionSliderUI(activeSlider, sliderFill, sliderBubble, formatted, { centerTickEl: sliderCenterTick });
    commitScalarEdit(activeTool, val, false);
  });
  activeSlider.addEventListener("change", () => {
    const val = applyMagneticZero(activeSlider);
    commitScalarEdit(activeTool, val, true);
  });
  if (sliderDoneBtn) {
    sliderDoneBtn.addEventListener("click", () => {
      const val = applyMagneticZero(activeSlider);
      commitScalarEdit(activeTool, val, true);
      sliderPendingDone = false;
      sliderDoneBtn.classList.add("is-saved");
      sliderDoneBtn.textContent = "✓ Saved";
      updateIndicators();
      scheduleRender(true);
      clearTimeout(sliderSavedTimer);
      sliderSavedTimer = setTimeout(() => {
        sliderDoneBtn.hidden = true;
        sliderDoneBtn.classList.remove("is-saved");
        sliderDoneBtn.textContent = "✓ Done";
      }, 950);
    });
  }
  bindDoubleTap(sliderLabelBtn, () => {
    const spec = TOOLS[activeTool];
    const formatted = spec.fmt(0);
    activeSlider.value = "0";
    sliderValue.textContent = formatted;
    sliderResetHint.hidden = true;
    sliderPendingDone = false;
    if (sliderDoneBtn) sliderDoneBtn.hidden = true;
    updatePrecisionSliderUI(activeSlider, sliderFill, sliderBubble, formatted, { centerTickEl: sliderCenterTick });
    commitScalarEdit(activeTool, 0, true);
  });

  // Straighten precision slider
  bindPrecisionDrag(straightenSliderWrap, straightenSlider);
  straightenSlider.addEventListener("input", () => {
    const val = applyMagneticZero(straightenSlider);
    const formatted = TOOLS.straighten.fmt(val);
    straightenValue.textContent = formatted;
    updatePrecisionSliderUI(straightenSlider, straightenFill, straightenBubble, formatted);
    commitScalarEdit("straighten", val, false);
  });
  straightenSlider.addEventListener("change", () => {
    const val = applyMagneticZero(straightenSlider);
    commitScalarEdit("straighten", val, true);
  });
  bindDoubleTap(straightenLabelBtn, () => {
    const formatted = TOOLS.straighten.fmt(0);
    straightenSlider.value = "0";
    straightenValue.textContent = formatted;
    updatePrecisionSliderUI(straightenSlider, straightenFill, straightenBubble, formatted);
    commitScalarEdit("straighten", 0, true);
  });

  aspectChips.forEach((chip) => {
    chip.addEventListener("click", () => applyAspectToBox(chip.dataset.aspect));
  });
  rotateLeftBtn.addEventListener("click", () => applyRotateStep(-90));
  rotateRightBtn.addEventListener("click", () => applyRotateStep(90));
  flipHBtn.addEventListener("click", () => toggleFlipAxis("h"));
  flipVBtn.addEventListener("click", () => toggleFlipAxis("v"));
  cropResetBtn.addEventListener("click", () => {
    removeStepByType("crop");
    removeStepByType("straighten");
    removeStepByType("rotate");
    removeStepByType("flip");
    syncCropControls();
    updateIndicators();
    scheduleRender(true);
  });
  cropDoneBtn.addEventListener("click", () => selectCategory("light", "exposure"));

  // Brush panel events
  brushSizeSlider.addEventListener("input", () => {
    brushSizePct = parseInt(brushSizeSlider.value, 10);
    brushSizeValue.textContent = `${brushSizePct}%`;
  });
  brushFeatherSlider.addEventListener("input", () => {
    brushFeatherPct = parseInt(brushFeatherSlider.value, 10);
    brushFeatherValue.textContent = `${brushFeatherPct}%`;
    const layer = findMaskLayer(activeMaskLayerId);
    if (layer) {
      layer.feather = brushFeatherPct;
      if (layer.changes && layer.changes.length > 0) scheduleRender(false);
    }
  });
  brushFeatherSlider.addEventListener("change", () => {
    const layer = findMaskLayer(activeMaskLayerId);
    if (layer && layer.changes && layer.changes.length > 0) scheduleRender(true);
  });
  brushPaintBtn.addEventListener("click", () => {
    brushMode = "paint";
    brushPaintBtn.classList.add("active");
    brushEraseBtn.classList.remove("active");
  });
  brushEraseBtn.addEventListener("click", () => {
    brushMode = "erase";
    brushEraseBtn.classList.add("active");
    brushPaintBtn.classList.remove("active");
  });
  brushOverlayBtn.addEventListener("click", () => {
    overlayVisible = !overlayVisible;
    updateMaskOverlayUI();
  });
  brushNewBtn.addEventListener("click", startNewMask);
  brushClearBtn.addEventListener("click", async () => {
    clearMaskCanvas();
    const layer = findMaskLayer(activeMaskLayerId);
    if (layer && layer.maskId) {
      try {
        await syncActiveMaskToServer();
        scheduleRender(true);
      } catch (err) {
        showError(err instanceof Error ? err.message : "Could not clear mask.");
      }
    }
    updateMaskOverlayUI();
  });
  brushDoneBtn.addEventListener("click", async () => {
    try {
      if (maskHasStrokes || hasAnyPaintedPixel()) {
        await syncActiveMaskToServer();
      }
      selectCategory("light", "exposure");
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not save brush mask.");
    }
  });

  // Mask target strip above chat bar
  maskTargetOverlayBtn.addEventListener("click", () => {
    overlayVisible = !overlayVisible;
    updateMaskOverlayUI();
  });
  maskTargetClearBtn.addEventListener("click", () => {
    activeMaskLayerId = null;
    overlayVisible = false;
    updateMaskOverlayUI();
  });

  // Healing Brush panel events
  healSizeSlider.addEventListener("input", () => {
    healSizePct = parseInt(healSizeSlider.value, 10);
    healSizeValue.textContent = `${healSizePct}%`;
  });
  healTeleaBtn.addEventListener("click", () => {
    healMethod = "telea";
    const layer = findHealLayer();
    if (layer && layer.strokes.length > 0) {
      layer.method = "telea";
      scheduleRender(true);
    }
    syncHealButtons();
    updateIndicators();
  });
  healNsBtn.addEventListener("click", () => {
    healMethod = "ns";
    const layer = findHealLayer();
    if (layer && layer.strokes.length > 0) {
      layer.method = "ns";
      scheduleRender(true);
    }
    syncHealButtons();
    updateIndicators();
  });
  healUndoBtn.addEventListener("click", () => {
    const layer = findHealLayer();
    if (!layer || !layer.strokes.length) return;
    layer.strokes.pop();
    if (layer.strokes.length === 0) {
      removeStepById(layer.id);
    }
    updateIndicators();
    scheduleRender(true);
  });
  healClearBtn.addEventListener("click", () => {
    const layer = findHealLayer();
    if (!layer) return;
    removeStepById(layer.id);
    clearHealGuide();
    updateIndicators();
    scheduleRender(true);
  });
  healDoneBtn.addEventListener("click", () => {
    clearHealGuide();
    selectCategory("light", TOOLS.exposure ? "exposure" : undefined);
  });

  // Film preset & grain controls
  filmPresetChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const idx = parseInt(chip.dataset.preset, 10);
      if (idx === 0) {
        removeStepByType("film_preset");
      } else {
        upsertManualStep("film_preset", { value: idx });
        // Populate subtle default film grain if grain is currently untouched.
        if (getEffectiveScalar("grain") < 0.5) {
          const def = FILM_PRESETS[idx];
          if (def && def.grain > 0) {
            upsertManualStep("grain", { value: def.grain });
            upsertManualStep("grain_size", { value: def.size });
          }
        }
      }
      syncFilmControls();
      updateIndicators();
      scheduleRender(true);
    });
  });
  filmGrainSlider.addEventListener("input", () => {
    const val = parseInt(filmGrainSlider.value, 10);
    filmGrainValue.textContent = String(val);
    commitScalarEdit("grain", val, false);
  });
  filmGrainSlider.addEventListener("change", () => {
    commitScalarEdit("grain", parseInt(filmGrainSlider.value, 10), true);
  });
  filmSizeSlider.addEventListener("input", () => {
    const val = parseInt(filmSizeSlider.value, 10);
    filmSizeValue.textContent = String(val);
    if (Math.abs(val - 25) < 0.5) removeStepByType("grain_size");
    else upsertManualStep("grain_size", { value: val });
    updateIndicators();
    if (getEffectiveScalar("grain") > 0) scheduleRender(false);
  });
  filmSizeSlider.addEventListener("change", () => {
    if (getEffectiveScalar("grain") > 0) scheduleRender(true);
  });
  if (filmResetBtn) {
    filmResetBtn.addEventListener("click", () => {
      removeStepByType("film_preset");
      removeStepByType("grain");
      removeStepByType("grain_size");
      syncFilmControls();
      updateIndicators();
      scheduleRender(true);
    });
  }
  if (filmDoneBtn) {
    filmDoneBtn.addEventListener("click", () => {
      updateIndicators();
      scheduleRender(true);
      selectCategory("light", TOOLS.exposure ? "exposure" : undefined);
    });
  }

  // Double Exposure panel events
  deUploadBtn.addEventListener("click", () => {
    if (!imageMeta || isUploading) return;
    overlayInput.value = "";
    overlayInput.click();
  });
  overlayInput.addEventListener("change", () => {
    const file = overlayInput.files && overlayInput.files[0];
    if (file) handleOverlayFile(file);
  });
  deOpacitySlider.addEventListener("input", () => {
    const layer = findDoubleLayer();
    if (!layer) return;
    layer.opacity = parseInt(deOpacitySlider.value, 10);
    deOpacityValue.textContent = `${layer.opacity}%`;
    scheduleRender(false);
  });
  deOpacitySlider.addEventListener("change", () => {
    updateIndicators();
    scheduleRender(true);
  });
  deScaleSlider.addEventListener("input", () => {
    const layer = findDoubleLayer();
    if (!layer) return;
    layer.scale = parseFloat(deScaleSlider.value);
    deScaleValue.textContent = `${layer.scale.toFixed(2)}×`;
    scheduleRender(false);
  });
  deScaleSlider.addEventListener("change", () => {
    updateIndicators();
    scheduleRender(true);
  });
  deRotateSlider.addEventListener("input", () => {
    const layer = findDoubleLayer();
    if (!layer) return;
    layer.rotation = parseInt(deRotateSlider.value, 10);
    deRotateValue.textContent = `${layer.rotation}°`;
    scheduleRender(false);
  });
  deRotateSlider.addEventListener("change", () => {
    updateIndicators();
    scheduleRender(true);
  });
  deModeChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const layer = findDoubleLayer();
      if (!layer) return;
      layer.blendMode = chip.dataset.mode;
      syncBlendControls();
      updateIndicators();
      scheduleRender(true);
    });
  });
  deResetBtn.addEventListener("click", () => {
    const layer = findDoubleLayer();
    if (!layer) return;
    layer.scale = 1.0;
    layer.rotation = 0.0;
    layer.offsetX = 0.0;
    layer.offsetY = 0.0;
    syncBlendControls();
    updateIndicators();
    scheduleRender(true);
  });
  deDoneBtn.addEventListener("click", () => {
    dePreviewImg.hidden = true;
    selectCategory("light", TOOLS.exposure ? "exposure" : undefined);
  });

  // Category tabs
  catTabs.forEach((tab) => {
    if (!tab.dataset.cat) return;
    tab.addEventListener("click", () => selectCategory(tab.dataset.cat));
  });

  // Live Split Before/After Slider controls (button, drag, keyboard "\")
  if (splitBtn) {
    splitBtn.addEventListener("click", () => {
      if (!imageMeta) return;
      isSplitMode = !isSplitMode;
      syncSplitUI();
    });
  }
  if (splitHandle && splitDivider) {
    let splitDragging = false;
    const updateFromClientX = (clientX) => {
      const rect = imageStage.getBoundingClientRect();
      if (!rect.width) return;
      splitPct = Math.max(2, Math.min(98, ((clientX - rect.left) / rect.width) * 100));
      syncSplitUI();
    };
    const startSplit = (e) => {
      e.preventDefault();
      e.stopPropagation();
      splitDragging = true;
      splitHandle.setPointerCapture(e.pointerId);
      updateFromClientX(e.clientX);
    };
    splitHandle.addEventListener("pointerdown", startSplit);
    splitHandle.addEventListener("pointermove", (e) => {
      if (!splitDragging) return;
      e.preventDefault();
      updateFromClientX(e.clientX);
    });
    const endSplit = () => { splitDragging = false; };
    splitHandle.addEventListener("pointerup", endSplit);
    splitHandle.addEventListener("pointercancel", endSplit);
    splitHandle.addEventListener("keydown", (e) => {
      if (e.key === "ArrowLeft") { splitPct = Math.max(2, splitPct - 3); syncSplitUI(); }
      if (e.key === "ArrowRight") { splitPct = Math.min(98, splitPct + 3); syncSplitUI(); }
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key !== "\\" || !imageMeta) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea") return;
    e.preventDefault();
    isSplitMode = !isSplitMode;
    syncSplitUI();
  });

  if (undoBtn) undoBtn.addEventListener("click", undoEdit);
  if (redoBtn) redoBtn.addEventListener("click", redoEdit);
  document.addEventListener("keydown", (e) => {
    if (!imageMeta) return;
    const mod = e.ctrlKey || e.metaKey;
    if (!mod) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    const k = e.key.toLowerCase();
    if (k === "z" && !e.shiftKey) {
      e.preventDefault();
      undoEdit();
    } else if ((k === "z" && e.shiftKey) || k === "y") {
      e.preventDefault();
      redoEdit();
    }
  });

  // View Edits drawer
  editsBtn.addEventListener("click", () => {
    renderEditsList();
    editsBackdrop.hidden = false;
  });
  editsCloseBtn.addEventListener("click", () => { editsBackdrop.hidden = true; });
  editsBackdrop.addEventListener("click", (e) => {
    if (e.target === editsBackdrop) editsBackdrop.hidden = true;
  });
  resetAllBtn.addEventListener("click", () => {
    editStack.forEach((s) => {
      if (s.type === "mask" && s.maskId) {
        fetch(`/api/masks/${s.maskId}`, { method: "DELETE" }).catch(() => {});
      }
      if (s.type === "double_exposure" && s.overlayId) {
        fetch(`/api/overlays/${s.overlayId}`, { method: "DELETE" }).catch(() => {});
        revokeUrl(s.previewBlobUrl);
      }
    });
    if (window.RawSeedPro?.resetAll) window.RawSeedPro.resetAll();
    dePreviewImg.hidden = true;
    editStack = [];
    activeMaskLayerId = null;
    clearMaskCanvas();
    maskDirty = false;
    hideAiResponse();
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
  exportJpegBtn.addEventListener("click", () => runExport("jpeg", "full"));
  exportTiffBtn.addEventListener("click", () => runExport("tiff", "full"));
  document.querySelectorAll(".export-preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const preset = btn.dataset.preset || "full";
      const fmt = preset === "print_300dpi" ? "tiff" : "jpeg";
      runExport(fmt, preset);
    });
  });

  const scheduleStageSync = () => {
    requestAnimationFrame(() => {
      syncStageSize();
      setTimeout(syncStageSize, 120);
    });
  };
  window.addEventListener("resize", scheduleStageSync);
  window.addEventListener("orientationchange", scheduleStageSync);
  if (typeof ResizeObserver !== "undefined" && viewer) {
    new ResizeObserver(() => requestAnimationFrame(syncStageSize)).observe(viewer);
  }

  // Preload central tool registry on boot.
  loadToolRegistry().catch((err) => {
    showError(err instanceof Error ? err.message : "Could not load editing tools.");
  });

  // Register auto-updating PWA service worker when supported.
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  // Wire AgX roll-off hook into pro_tools extraBuilder without losing proState extras
  function _mergeAgx(baseFn) {
    return () => {
      const out = baseFn ? baseFn() : {};
      const agx = window.RawSeedAgx?.getValue ? window.RawSeedAgx.getValue() : 0;
      if (agx >= 0.5) out.agx_rolloff = agx;
      return out;
    };
  }

  // ---- Parametric Luminosity Mask Controls ----
  const lumaMinSl = document.getElementById("luma-min-slider");
  const lumaMaxSl = document.getElementById("luma-max-slider");
  const lumaMinVal = document.getElementById("luma-min-value");
  const lumaMaxVal = document.getElementById("luma-max-value");
  const lumaPresetBtns = Array.from(document.querySelectorAll(".luma-preset-btn"));

  function applyLumaToActiveLayer(lo, hi, fth = 0.15, render = true) {
    const clampedLo = Math.max(0, Math.min(1, lo));
    const clampedHi = Math.max(clampedLo, Math.min(1, hi));
    if (lumaMinSl) lumaMinSl.value = String(Math.round(clampedLo * 100));
    if (lumaMaxSl) lumaMaxSl.value = String(Math.round(clampedHi * 100));
    if (lumaMinVal) lumaMinVal.textContent = `${Math.round(clampedLo * 100)}%`;
    if (lumaMaxVal) lumaMaxVal.textContent = `${Math.round(clampedHi * 100)}%`;
    lumaPresetBtns.forEach((b) => {
      const bLo = parseFloat(b.dataset.lmin || "0");
      const bHi = parseFloat(b.dataset.lmax || "1");
      b.classList.toggle("active", Math.abs(bLo - clampedLo) < 0.02 && Math.abs(bHi - clampedHi) < 0.02);
    });
    const layer = findMaskLayer(activeMaskLayerId);
    if (layer) {
      layer.lumaMin = clampedLo;
      layer.lumaMax = clampedHi;
      layer.lumaFeather = fth;
      if (render) {
        updateIndicators();
        scheduleRender(true);
      }
    }
  }

  lumaPresetBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      applyLumaToActiveLayer(
        parseFloat(btn.dataset.lmin || "0"),
        parseFloat(btn.dataset.lmax || "1"),
        parseFloat(btn.dataset.lf || "0.15"),
        true
      );
    });
  });
  if (lumaMinSl) {
    lumaMinSl.addEventListener("input", () => {
      const lo = parseFloat(lumaMinSl.value) / 100;
      const hi = Math.max(lo, parseFloat(lumaMaxSl?.value || "100") / 100);
      applyLumaToActiveLayer(lo, hi, 0.15, false);
    });
    lumaMinSl.addEventListener("change", () => scheduleRender(true));
  }
  if (lumaMaxSl) {
    lumaMaxSl.addEventListener("input", () => {
      const hi = parseFloat(lumaMaxSl.value) / 100;
      const lo = Math.min(hi, parseFloat(lumaMinSl?.value || "0") / 100);
      applyLumaToActiveLayer(lo, hi, 0.15, false);
    });
    lumaMaxSl.addEventListener("change", () => scheduleRender(true));
  }

  // Expose minimal clean bridge for Layer 8 pro_tools.js module.
  window.RawSeedBridge = {
    proState,
    setExtraBuilder: (fn) => { extraBuilder = _mergeAgx(fn); },
    selectCategory: (cat, tool) => selectCategory(cat, tool),
    scheduleRender: (imm) => scheduleRender(imm),
    updateIndicators: () => updateIndicators(),
    isToolModified: (k) => isToolModified(k),
    getImageMeta: () => imageMeta,
    closeEditsDrawer: () => { editsBackdrop.hidden = true; },
    getImageStage: () => imageStage,
    getActiveCategory: () => activeCategory,
    getActiveTool: () => activeTool,
    getTools: () => TOOLS,
    setTempPreview: (override) => {
      tempPreviewOverride = override || null;
      executeRender();
    },
    commitSampleEdit: (key, preset) => {
      const tool = TOOLS[key];
      if (!preset || !imageMeta) return;
      tempPreviewOverride = null;
      if (tool?.isScalar && preset.value !== undefined) {
        upsertManualStep(key, Number(preset.value));
      } else if (key === "curves" && preset.rgb) {
        proState.curves.enabled = true;
        proState.curves.rgb = JSON.parse(JSON.stringify(preset.rgb));
      } else if (key === "hsl") {
        proState.hsl.enabled = true;
        Object.entries(preset).forEach(([ch, val]) => {
          if (proState.hsl[ch]) proState.hsl[ch] = { ...proState.hsl[ch], ...val };
        });
      } else if (key === "color_grade") {
        proState.color_grade.enabled = true;
        Object.entries(preset).forEach(([z, val]) => {
          if (proState.color_grade[z]) proState.color_grade[z] = { ...proState.color_grade[z], ...val };
        });
      } else if (key === "perspective") {
        proState.perspective = { ...proState.perspective, enabled: true, ...preset };
      } else if (key === "frames") {
        proState.frames = { ...proState.frames, enabled: true, ...preset };
      } else if (window.RawSeedStyle?.getSnapshot && window.RawSeedStyle?.applySnapshot) {
        const snap = window.RawSeedStyle.getSnapshot();
        if (key === "text_overlay") {
          snap.textItems = [{ id: `txt-${Date.now()}`, ...preset }];
        } else if (snap.state && snap.state[key]) {
          snap.state[key] = { ...snap.state[key], ...preset, enabled: true };
        }
        window.RawSeedStyle.applySnapshot(snap);
      }
      updateIndicators();
      scheduleRender(true);
    },
  };

  // Expose capture/apply bridge for Custom Saved Presets (Step 5).
  window.RawSeedPresetBridge = {
    capture: () => {
      if (!imageMeta) return null;
      const portableEdits = editStack.filter((s) => s.type !== "mask" && s.type !== "heal" && s.type !== "double_exposure");
      const styleSnap = window.RawSeedStyle?.getSnapshot ? window.RawSeedStyle.getSnapshot() : null;
      const lutSnap = window.RawSeedLuts?.getSnapshot ? window.RawSeedLuts.getSnapshot() : null;
      return { editStack: JSON.parse(JSON.stringify(portableEdits)), proState: JSON.parse(JSON.stringify(proState)), styleSnap, lutSnap };
    },
    apply: (snap) => {
      if (!snap || !imageMeta) return;
      applyHistorySnapshot(JSON.stringify(snap));
      recordHistoryPoint();
    },
  };

  // ---- Portable .rawseed Sidecar Recipes & Copy / Paste Edits ----
  const COPIED_RECIPE_KEY = "rawseed_copied_recipe_v1";
  const copyEditsBtn = document.getElementById("copy-edits-btn");
  const pasteEditsBtn = document.getElementById("paste-edits-btn");
  const sidecarSaveBtn = document.getElementById("sidecar-save-btn");
  const sidecarLoadBtn = document.getElementById("sidecar-load-btn");
  const sidecarFileIn = document.getElementById("sidecar-file-input");

  function notifyRecipeToast(msg) {
    if (!aiResponseBar || !aiResponseText) return;
    aiResponseText.textContent = msg;
    if (aiResponsePills) aiResponsePills.innerHTML = "";
    aiResponseBar.hidden = false;
  }

  function syncPasteButton() {
    if (!pasteEditsBtn) return;
    try {
      pasteEditsBtn.disabled = !imageMeta || !localStorage.getItem(COPIED_RECIPE_KEY);
    } catch (_) {
      pasteEditsBtn.disabled = true;
    }
  }

  if (copyEditsBtn) {
    copyEditsBtn.addEventListener("click", () => {
      const snap = window.RawSeedPresetBridge?.capture?.();
      if (!snap) return;
      try {
        localStorage.setItem(COPIED_RECIPE_KEY, JSON.stringify(snap));
        syncPasteButton();
        notifyRecipeToast("Copied current edits — open another photo and click Paste Edits.");
      } catch (_) {}
    });
  }

  if (pasteEditsBtn) {
    pasteEditsBtn.addEventListener("click", () => {
      try {
        const raw = localStorage.getItem(COPIED_RECIPE_KEY);
        if (!raw || !imageMeta) return;
        window.RawSeedPresetBridge?.apply?.(JSON.parse(raw));
        notifyRecipeToast("Pasted copied edits onto this photo.");
      } catch (_) {
        notifyRecipeToast("Could not paste edits — copied recipe was invalid.");
      }
    });
  }

  if (sidecarSaveBtn) {
    sidecarSaveBtn.addEventListener("click", () => {
      const snap = window.RawSeedPresetBridge?.capture?.();
      if (!snap || !imageMeta) return;
      const sidecar = {
        app: "RawSeed",
        version: 1,
        filename: imageMeta.filename || "photo",
        saved_at: new Date().toISOString(),
        recipe: snap,
      };
      const blob = new Blob([JSON.stringify(sidecar, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const stem = (imageMeta.filename || "rawseed").replace(/\.[^.]+$/, "");
      a.href = url;
      a.download = `${stem}.rawseed`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      notifyRecipeToast(`Saved portable sidecar ${stem}.rawseed.`);
    });
  }

  if (sidecarLoadBtn && sidecarFileIn) {
    sidecarLoadBtn.addEventListener("click", () => {
      sidecarFileIn.value = "";
      sidecarFileIn.click();
    });
    sidecarFileIn.addEventListener("change", async () => {
      const f = sidecarFileIn.files && sidecarFileIn.files[0];
      if (!f || !imageMeta) return;
      try {
        const parsed = JSON.parse(await f.text());
        const recipe = parsed?.recipe || parsed;
        if (!recipe || !Array.isArray(recipe.editStack)) {
          throw new Error("Invalid .rawseed sidecar format.");
        }
        window.RawSeedPresetBridge?.apply?.(recipe);
        notifyRecipeToast(`Loaded sidecar ${f.name}.`);
      } catch (err) {
        showError(err instanceof Error ? err.message : "Could not load .rawseed sidecar.");
      }
    });
  }

  if (editsBtn) {
    editsBtn.addEventListener("click", syncPasteButton);
  }

  // ---- Adaptive Full-Size Photo Toggle (F shortcut / FULL HUD pill) ----
  const appShellEl = document.querySelector(".app-shell");
  const fullPhotoBtn = document.getElementById("fullscreen-photo-btn");

  function toggleFullPhoto() {
    if (!appShellEl || !imageMeta) return;
    const on = appShellEl.classList.toggle("is-fullscreen");
    if (fullPhotoBtn) {
      fullPhotoBtn.classList.toggle("active", on);
      fullPhotoBtn.setAttribute("aria-pressed", String(on));
      fullPhotoBtn.textContent = on ? "TOOLS" : "FULL";
    }
    requestAnimationFrame(() => syncStageSize());
    setTimeout(() => syncStageSize(), 260);
  }

  if (fullPhotoBtn) fullPhotoBtn.addEventListener("click", toggleFullPhoto);
  document.addEventListener("keydown", (e) => {
    if (!imageMeta || e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    if (e.key.toLowerCase() === "f") {
      e.preventDefault();
      toggleFullPhoto();
    }
  });

  window.RawSeedBatchBridge = {
    getCurrentRecipe: () => ({
      edits: getSerializedEdits({ includeCrop: true }),
      extra: extraBuilder(),
    }),
  };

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
