(() => {
  // Step 3: Smooth GPU-accelerated Zoom & Pan (100% to 400%).
  // Supports mouse wheel, pinch-to-zoom, drag-to-pan when zoomed, double-click toggle, and +/-/0 keys.

  const MIN_ZOOM = 1.0;
  const MAX_ZOOM = 4.0;
  const STEP = 0.35;

  const viewer = document.getElementById("viewer");
  const imageStage = document.getElementById("image-stage");
  const zoomBar = document.getElementById("zoom-bar");
  const zoomOutBtn = document.getElementById("zoom-out-btn");
  const zoomResetBtn = document.getElementById("zoom-reset-btn");
  const zoomInBtn = document.getElementById("zoom-in-btn");

  let scale = 1.0;
  let panX = 0;
  let panY = 0;
  let hasImage = false;

  const INTERACTIVE_CATS = new Set([
    "crop", "brush", "heal", "blend", "selective", "bokeh", "text_overlay", "signature",
  ]);

  function isInteractiveToolActive() {
    const cat = window.RawSeedBridge?.getActiveCategory?.() || "";
    return INTERACTIVE_CATS.has(cat);
  }

  function clampPan() {
    if (!imageStage || scale <= 1.001) {
      panX = 0;
      panY = 0;
      return;
    }
    const maxX = ((scale - 1) * imageStage.offsetWidth) * 0.55;
    const maxY = ((scale - 1) * imageStage.offsetHeight) * 0.55;
    panX = Math.max(-maxX, Math.min(maxX, panX));
    panY = Math.max(-maxY, Math.min(maxY, panY));
  }

  function applyTransform() {
    if (!imageStage) return;
    clampPan();
    if (scale <= 1.001) {
      imageStage.style.transform = "";
      imageStage.classList.remove("is-zoomed");
    } else {
      imageStage.style.transform = `translate3d(${panX.toFixed(1)}px, ${panY.toFixed(1)}px, 0) scale(${scale.toFixed(3)})`;
      imageStage.classList.add("is-zoomed");
    }
    if (zoomResetBtn) zoomResetBtn.textContent = `${Math.round(scale * 100)}%`;
    if (zoomOutBtn) zoomOutBtn.disabled = scale <= MIN_ZOOM + 0.01;
    if (zoomInBtn) zoomInBtn.disabled = scale >= MAX_ZOOM - 0.01;
  }

  function setZoom(nextScale, focusClientX = null, focusClientY = null) {
    if (!hasImage || !viewer) return;
    const prev = scale;
    scale = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, nextScale));
    if (Math.abs(scale - prev) < 1e-4) return;

    if (focusClientX !== null && focusClientY !== null && scale > 1.001) {
      const rect = viewer.getBoundingClientRect();
      const ox = focusClientX - (rect.left + rect.width * 0.5);
      const oy = focusClientY - (rect.top + rect.height * 0.5);
      const ratio = scale / prev;
      panX = ox - (ox - panX) * ratio;
      panY = oy - (oy - panY) * ratio;
    }
    applyTransform();
  }

  function resetZoom() {
    scale = 1.0;
    panX = 0;
    panY = 0;
    applyTransform();
  }

  if (zoomOutBtn) zoomOutBtn.addEventListener("click", () => setZoom(scale - STEP));
  if (zoomInBtn) zoomInBtn.addEventListener("click", () => setZoom(scale + STEP));
  if (zoomResetBtn) zoomResetBtn.addEventListener("click", resetZoom);

  if (viewer) {
    // Mouse wheel zoom toward cursor
    viewer.addEventListener(
      "wheel",
      (e) => {
        if (!hasImage || !e.deltaY) return;
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.16 : 1 / 1.16;
        setZoom(scale * factor, e.clientX, e.clientY);
      },
      { passive: false }
    );

    // Double-click toggles 100% <-> 200%
    viewer.addEventListener("dblclick", (e) => {
      if (!hasImage || isInteractiveToolActive()) return;
      if (e.target.closest(".zoom-bar, .histogram-card, .split-handle")) return;
      if (scale > 1.1) resetZoom();
      else setZoom(2.0, e.clientX, e.clientY);
    });

    // Drag-to-pan when zoomed in (mouse / single finger)
    let panDrag = null;
    viewer.addEventListener("pointerdown", (e) => {
      if (!hasImage || scale <= 1.01 || isInteractiveToolActive()) return;
      if (e.button !== 0 && e.pointerType === "mouse") return;
      if (e.target.closest(".zoom-bar, .histogram-card, .split-handle, .crop-handle")) return;
      panDrag = { sx: e.clientX, sy: e.clientY, bx: panX, by: panY };
      viewer.classList.add("is-panning");
      viewer.setPointerCapture(e.pointerId);
    });
    viewer.addEventListener("pointermove", (e) => {
      if (!panDrag) return;
      panX = panDrag.bx + (e.clientX - panDrag.sx);
      panY = panDrag.by + (e.clientY - panDrag.sy);
      applyTransform();
    });
    const endPan = () => {
      if (!panDrag) return;
      panDrag = null;
      viewer.classList.remove("is-panning");
    };
    viewer.addEventListener("pointerup", endPan);
    viewer.addEventListener("pointercancel", endPan);

    // Two-finger touch pinch-to-zoom
    let pinchStart = null;
    viewer.addEventListener(
      "touchstart",
      (e) => {
        if (!hasImage || e.touches.length !== 2) return;
        const [a, b] = e.touches;
        const dist = Math.hypot(b.clientX - a.clientX, b.clientY - a.clientY);
        pinchStart = {
          dist: Math.max(10, dist),
          scale,
          midX: (a.clientX + b.clientX) * 0.5,
          midY: (a.clientY + b.clientY) * 0.5,
        };
      },
      { passive: true }
    );
    viewer.addEventListener(
      "touchmove",
      (e) => {
        if (!pinchStart || e.touches.length !== 2) return;
        e.preventDefault();
        const [a, b] = e.touches;
        const dist = Math.hypot(b.clientX - a.clientX, b.clientY - a.clientY);
        setZoom(pinchStart.scale * (dist / pinchStart.dist), pinchStart.midX, pinchStart.midY);
      },
      { passive: false }
    );
    viewer.addEventListener("touchend", () => {
      pinchStart = null;
    });
  }

  document.addEventListener("keydown", (e) => {
    if (!hasImage || e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    if (e.key === "+" || e.key === "=") {
      e.preventDefault();
      setZoom(scale + STEP);
    } else if (e.key === "-") {
      e.preventDefault();
      setZoom(scale - STEP);
    } else if (e.key === "0") {
      e.preventDefault();
      resetZoom();
    }
  });

  // Enable cleanly once an image loads in /editor
  const previewImg = document.getElementById("preview-img");
  if (previewImg) {
    previewImg.addEventListener("load", () => {
      if (!previewImg.naturalWidth) return;
      if (!hasImage) {
        hasImage = true;
        if (zoomBar) zoomBar.hidden = false;
        applyTransform();
      }
    });
  }

  window.RawSeedZoom = { reset: resetZoom, setZoom };
})();
