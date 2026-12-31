(() => {
  // Client-side Canvas2D Optical & Colorist Instruments (zero server CPU load):
  // 1. Cinema Scopes Switcher (H): HISTO | WAVE | VECTOR (w/ ~123 deg Skin-Tone I-Line)
  // 2. Highlight/Shadow Clipping (J)
  // 3. Focus Peaking Overlay (P) — Sobel edges in Optical Vermilion (#E04F33)
  // 4. Ansel Adams 11-Zone False-Color Map (Z) + legend bar
  // 5. sRGB Out-of-Gamut Warning (G) — magenta/cyan stripes

  const MAX_ANALYSIS_EDGE = 420;
  const histBtn = document.getElementById("hist-btn");
  const clipBtn = document.getElementById("clip-btn");
  const peakBtn = document.getElementById("peak-btn");
  const zonesBtn = document.getElementById("zones-btn");
  const gamutBtn = document.getElementById("gamut-btn");
  const zoneLegendBar = document.getElementById("zone-legend-bar");
  const histCard = document.getElementById("histogram-card");
  const histCanvas = document.getElementById("histogram-canvas");
  const histCtx = histCanvas ? histCanvas.getContext("2d") : null;
  const histModeLabel = document.getElementById("hist-mode-label");
  const scopeTabBtns = Array.from(document.querySelectorAll(".scope-tab-btn"));
  const shStat = document.getElementById("hist-sh-pct");
  const hiStat = document.getElementById("hist-hi-pct");
  const clipCanvas = document.getElementById("clipping-canvas");
  const clipCtx = clipCanvas ? clipCanvas.getContext("2d") : null;
  const previewImg = document.getElementById("preview-img");

  const sampleCanvas = document.createElement("canvas");
  const sampleCtx = sampleCanvas.getContext("2d", { willReadFrequently: true });

  // Ansel Adams 11 exposure zones (Zone 0 deep violet -> V emerald -> VI warm skin -> X crimson)
  const ZONE_LUT = [
    [62, 16, 110],   // Zone 0: Crushed black (deep violet)
    [45, 36, 145],   // Zone I: Near black (indigo)
    [32, 82, 185],   // Zone II: Deep shadow (cobalt)
    [30, 142, 198],  // Zone III: Textured shadow (cyan-blue)
    [42, 178, 165],  // Zone IV: Dark midtone (teal)
    [34, 197, 94],   // Zone V: 18% middle gray (emerald green)
    [244, 178, 134], // Zone VI: Skin-tone reference (light amber/pink)
    [250, 214, 96],  // Zone VII: Light textured highlight (warm gold)
    [248, 152, 62],  // Zone VIII: High highlight (orange)
    [238, 86, 56],   // Zone IX: Near white (vermilion)
    [210, 20, 56],   // Zone X: Clipped pure white (crimson)
  ];

  let showScope = false;
  let scopeMode = "histo"; // "histo" | "wave" | "vector"
  let overlayMode = "none"; // "none" | "clip" | "peak" | "zones" | "gamut"
  let hasImage = false;

  function clearOverlay() {
    if (clipCanvas && clipCtx) {
      clipCtx.clearRect(0, 0, clipCanvas.width, clipCanvas.height);
    }
  }

  function isMangaTheme() {
    return document.documentElement.getAttribute("data-theme") === "manga";
  }

  function drawChannel(counts, maxVal, color, fillAlpha) {
    const w = histCanvas.width;
    const h = histCanvas.height;
    histCtx.beginPath();
    histCtx.moveTo(0, h);
    for (let i = 0; i < 256; i += 1) {
      const x = (i / 255) * w;
      const y = h - Math.min(1, counts[i] / maxVal) * (h - 6);
      histCtx.lineTo(x, y);
    }
    histCtx.lineTo(w, h);
    histCtx.closePath();
    histCtx.fillStyle = color.replace("ALPHA", String(fillAlpha));
    histCtx.fill();
    histCtx.strokeStyle = color.replace("ALPHA", "0.85");
    histCtx.lineWidth = 1;
    histCtx.stroke();
  }

  function renderHistogram(rBins, gBins, bBins, lBins) {
    const w = histCanvas.width;
    const h = histCanvas.height;
    histCtx.clearRect(0, 0, w, h);

    const gridCol = isMangaTheme() ? "rgba(17,17,17,0.14)" : "rgba(255,255,255,0.08)";
    histCtx.strokeStyle = gridCol;
    histCtx.lineWidth = 1;
    for (let q = 1; q <= 3; q += 1) {
      const gx = (q / 4) * w;
      histCtx.beginPath();
      histCtx.moveTo(gx, 0);
      histCtx.lineTo(gx, h);
      histCtx.stroke();
    }

    let peak = 1;
    for (let i = 2; i < 254; i += 1) {
      if (rBins[i] > peak) peak = rBins[i];
      if (gBins[i] > peak) peak = gBins[i];
      if (bBins[i] > peak) peak = bBins[i];
    }
    const scaleMax = peak * 1.12;

    if (isMangaTheme()) {
      drawChannel(lBins, scaleMax * 1.15, "rgba(17, 17, 17, ALPHA)", 0.36);
      drawChannel(rBins, scaleMax, "rgba(17, 17, 17, ALPHA)", 0.12);
    } else {
      histCtx.globalCompositeOperation = "screen";
      drawChannel(rBins, scaleMax, "rgba(239, 68, 68, ALPHA)", 0.34);
      drawChannel(gBins, scaleMax, "rgba(34, 197, 94, ALPHA)", 0.30);
      drawChannel(bBins, scaleMax, "rgba(59, 130, 246, ALPHA)", 0.34);
      histCtx.globalCompositeOperation = "source-over";
      drawChannel(lBins, scaleMax * 1.15, "rgba(245, 245, 247, ALPHA)", 0.14);
    }
    if (histModeLabel) histModeLabel.textContent = "RGB + LUMA";
  }

  function renderWaveform(d, sw, sh) {
    const w = histCanvas.width;
    const h = histCanvas.height;
    histCtx.clearRect(0, 0, w, h);

    // Accumulate RGB waveform energy per horizontal column vs 0-100 IRE row.
    const rAcc = new Float32Array(w * h);
    const gAcc = new Float32Array(w * h);
    const bAcc = new Float32Array(w * h);
    const xScale = w / sw;
    const step = sh > 180 ? 2 : 1;

    for (let y = 0; y < sh; y += step) {
      for (let x = 0; x < sw; x += 1) {
        const idx = (y * sw + x) * 4;
        const dx = Math.min(w - 1, (x * xScale) | 0);
        const r = d[idx];
        const g = d[idx + 1];
        const b = d[idx + 2];
        const ry = Math.min(h - 1, Math.max(0, h - 1 - ((r / 255) * (h - 1)) | 0));
        const gy = Math.min(h - 1, Math.max(0, h - 1 - ((g / 255) * (h - 1)) | 0));
        const by = Math.min(h - 1, Math.max(0, h - 1 - ((b / 255) * (h - 1)) | 0));
        rAcc[ry * w + dx] += 1;
        gAcc[gy * w + dx] += 1;
        bAcc[by * w + dx] += 1;
      }
    }

    const out = histCtx.createImageData(w, h);
    const od = out.data;
    const manga = isMangaTheme();
    const gain = 58;
    for (let p = 0; p < w * h; p += 1) {
      const o = p * 4;
      const rv = Math.min(255, rAcc[p] * gain);
      const gv = Math.min(255, gAcc[p] * gain);
      const bv = Math.min(255, bAcc[p] * gain);
      const lum = Math.max(rv, gv, bv);
      if (lum <= 1) continue;
      if (manga) {
        od[o] = 17;
        od[o + 1] = 17;
        od[o + 2] = 17;
        od[o + 3] = Math.min(240, lum);
      } else {
        od[o] = rv;
        od[o + 1] = gv;
        od[o + 2] = bv;
        od[o + 3] = 235;
      }
    }
    histCtx.putImageData(out, 0, 0);

    // 0 / 25 / 50 / 75 / 100 IRE reference lines
    histCtx.font = "8px 'JetBrains Mono', monospace";
    histCtx.textBaseline = "middle";
    for (const ire of [25, 50, 75]) {
      const gy = Math.round(h - (ire / 100) * h);
      histCtx.strokeStyle = manga ? "rgba(17,17,17,0.22)" : "rgba(255,255,255,0.16)";
      histCtx.beginPath();
      histCtx.moveTo(0, gy);
      histCtx.lineTo(w, gy);
      histCtx.stroke();
      histCtx.fillStyle = manga ? "rgba(17,17,17,0.7)" : "rgba(242,242,240,0.6)";
      histCtx.fillText(String(ire), 3, gy - 5);
    }
    if (histModeLabel) histModeLabel.textContent = "0–100 IRE";
  }

  function renderVectorscope(d, sw, sh) {
    const w = histCanvas.width;
    const h = histCanvas.height;
    histCtx.clearRect(0, 0, w, h);

    const cx = w * 0.5;
    const cy = h * 0.5;
    const radius = Math.min(w, h) * 0.44;
    const manga = isMangaTheme();

    // Circular graticule & saturation rings
    histCtx.strokeStyle = manga ? "rgba(17,17,17,0.25)" : "rgba(255,255,255,0.16)";
    histCtx.lineWidth = 1;
    for (const frac of [0.5, 1.0]) {
      histCtx.beginPath();
      histCtx.arc(cx, cy, radius * frac, 0, Math.PI * 2);
      histCtx.stroke();
    }
    histCtx.beginPath();
    histCtx.moveTo(cx - radius, cy);
    histCtx.lineTo(cx + radius, cy);
    histCtx.moveTo(cx, cy - radius);
    histCtx.lineTo(cx, cy + radius);
    histCtx.stroke();

    // Skin-Tone Indicator Line (I-Line) at ~123 degrees (upper-left quadrant toward orange/red-yellow)
    const iRad = (123 * Math.PI) / 180;
    const ix = cx + Math.cos(iRad) * radius;
    const iy = cy - Math.sin(iRad) * radius;
    histCtx.strokeStyle = manga ? "#111111" : "#E04F33";
    histCtx.lineWidth = 1.25;
    histCtx.setLineDash([3, 2]);
    histCtx.beginPath();
    histCtx.moveTo(cx, cy);
    histCtx.lineTo(ix, iy);
    histCtx.stroke();
    histCtx.setLineDash([]);

    // Target color labels around perimeter
    histCtx.font = "7px 'JetBrains Mono', monospace";
    histCtx.textAlign = "center";
    histCtx.textBaseline = "middle";
    const targets = [
      ["R", 103, "#ef4444"], ["M", 61, "#d946ef"], ["B", 347, "#3b82f6"],
      ["C", 283, "#06b6d4"], ["G", 241, "#22c55e"], ["Y", 167, "#eab308"],
    ];
    for (const [lbl, deg, col] of targets) {
      const a = (deg * Math.PI) / 180;
      const lx = cx + Math.cos(a) * (radius + 6);
      const ly = cy - Math.sin(a) * (radius + 6);
      histCtx.fillStyle = manga ? "#111111" : col;
      histCtx.fillText(lbl, lx, ly);
    }

    // Plot chroma points (YCbCr Cb/Cr normalized into circle)
    const step = sw * sh > 60000 ? 4 : 2;
    const img = histCtx.getImageData(0, 0, w, h);
    const od = img.data;
    for (let i = 0; i < d.length; i += 4 * step) {
      const r = d[i] / 255;
      const g = d[i + 1] / 255;
      const b = d[i + 2] / 255;
      const cb = -0.168736 * r - 0.331264 * g + 0.5 * b;
      const cr = 0.5 * r - 0.418688 * g - 0.081312 * b;
      const px = Math.round(cx + cb * radius * 2.15);
      const py = Math.round(cy - cr * radius * 2.15);
      if (px < 0 || px >= w || py < 0 || py >= h) continue;
      const o = (py * w + px) * 4;
      if (manga) {
        od[o] = 17; od[o + 1] = 17; od[o + 2] = 17;
        od[o + 3] = Math.min(255, od[o + 3] + 70);
      } else {
        od[o] = Math.min(255, od[o] + Math.round(d[i] * 0.45));
        od[o + 1] = Math.min(255, od[o + 1] + Math.round(d[i + 1] * 0.45));
        od[o + 2] = Math.min(255, od[o + 2] + Math.round(d[i + 2] * 0.45));
        od[o + 3] = Math.min(255, od[o + 3] + 95);
      }
    }
    histCtx.putImageData(img, 0, 0);
    if (histModeLabel) histModeLabel.textContent = "I-LINE 123°";
  }

  function renderOverlay(d, sw, sh) {
    if (!clipCanvas || !clipCtx) return;
    if (overlayMode === "none") {
      clearOverlay();
      return;
    }
    if (clipCanvas.width !== sw || clipCanvas.height !== sh) {
      clipCanvas.width = sw;
      clipCanvas.height = sh;
    }
    const overlay = clipCtx.createImageData(sw, sh);
    const cd = overlay.data;

    if (overlayMode === "clip") {
      for (let i = 0; i < d.length; i += 4) {
        const r = d[i], g = d[i + 1], b = d[i + 2];
        if (r >= 252 && g >= 252 && b >= 252) {
          cd[i] = 239; cd[i + 1] = 68; cd[i + 2] = 68; cd[i + 3] = 185;
        } else if (r <= 3 && g <= 3 && b <= 3) {
          cd[i] = 59; cd[i + 1] = 130; cd[i + 2] = 246; cd[i + 3] = 185;
        }
      }
    } else if (overlayMode === "peak") {
      // Fast Sobel edge gradient magnitude on luminance -> Optical Vermilion (#E04F33)
      const luma = new Float32Array(sw * sh);
      for (let p = 0, i = 0; p < sw * sh; p += 1, i += 4) {
        luma[p] = 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
      }
      const thr = 68;
      for (let y = 1; y < sh - 1; y += 1) {
        for (let x = 1; x < sw - 1; x += 1) {
          const idx = y * sw + x;
          const gx =
            -luma[idx - sw - 1] + luma[idx - sw + 1]
            - 2 * luma[idx - 1] + 2 * luma[idx + 1]
            - luma[idx + sw - 1] + luma[idx + sw + 1];
          const gy =
            -luma[idx - sw - 1] - 2 * luma[idx - sw] - luma[idx - sw + 1]
            + luma[idx + sw - 1] + 2 * luma[idx + sw] + luma[idx + sw + 1];
          const mag = Math.hypot(gx, gy);
          if (mag > thr) {
            const o = idx * 4;
            cd[o] = 224;     // #E04F33 Optical Vermilion
            cd[o + 1] = 79;
            cd[o + 2] = 51;
            cd[o + 3] = Math.min(245, Math.round(135 + (mag - thr) * 1.1));
          }
        }
      }
    } else if (overlayMode === "zones") {
      for (let i = 0; i < d.length; i += 4) {
        const l = 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
        const z = Math.min(10, Math.max(0, Math.floor((l / 255) * 10.99)));
        const rgb = ZONE_LUT[z];
        cd[i] = rgb[0];
        cd[i + 1] = rgb[1];
        cd[i + 2] = rgb[2];
        cd[i + 3] = 212;
      }
    } else if (overlayMode === "gamut") {
      // Flag heavily saturated / clipped neon sRGB boundary pixels with magenta/cyan stripes.
      for (let y = 0; y < sh; y += 1) {
        for (let x = 0; x < sw; x += 1) {
          const i = (y * sw + x) * 4;
          const r = d[i], g = d[i + 1], b = d[i + 2];
          const maxC = Math.max(r, g, b);
          const minC = Math.min(r, g, b);
          const chroma = maxC - minC;
          const isGamutWarn =
            (chroma >= 175 && (maxC >= 250 || minC <= 4)) ||
            (chroma >= 218);
          if (isGamutWarn) {
            const stripe = ((x + y) >> 2) & 1;
            if (stripe) {
              cd[i] = 236; cd[i + 1] = 72; cd[i + 2] = 153; cd[i + 3] = 225; // Magenta
            } else {
              cd[i] = 34; cd[i + 1] = 211; cd[i + 2] = 238; cd[i + 3] = 225; // Cyan
            }
          }
        }
      }
    }

    clipCtx.putImageData(overlay, 0, 0);
  }

  function analyzeCurrentFrame() {
    if (!hasImage || !previewImg || !previewImg.naturalWidth || !previewImg.naturalHeight) return;
    if (!showScope && overlayMode === "none") {
      clearOverlay();
      return;
    }

    const nw = previewImg.naturalWidth;
    const nh = previewImg.naturalHeight;
    const scale = Math.min(1, MAX_ANALYSIS_EDGE / Math.max(nw, nh));
    const sw = Math.max(16, Math.round(nw * scale));
    const sh = Math.max(16, Math.round(nh * scale));

    if (sampleCanvas.width !== sw || sampleCanvas.height !== sh) {
      sampleCanvas.width = sw;
      sampleCanvas.height = sh;
    }

    try {
      sampleCtx.drawImage(previewImg, 0, 0, sw, sh);
      const d = sampleCtx.getImageData(0, 0, sw, sh).data;
      renderOverlay(d, sw, sh);

      if (showScope && histCtx && histCanvas) {
        const totalPx = sw * sh;
        const rBins = new Uint32Array(256);
        const gBins = new Uint32Array(256);
        const bBins = new Uint32Array(256);
        const lBins = new Uint32Array(256);
        let shClip = 0;
        let hiClip = 0;

        for (let i = 0; i < d.length; i += 4) {
          const r = d[i], g = d[i + 1], b = d[i + 2];
          const l = Math.min(255, Math.max(0, Math.round(0.2126 * r + 0.7152 * g + 0.0722 * b)));
          rBins[r] += 1; gBins[g] += 1; bBins[b] += 1; lBins[l] += 1;
          if (r <= 3 && g <= 3 && b <= 3) shClip += 1;
          if (r >= 252 && g >= 252 && b >= 252) hiClip += 1;
        }

        if (scopeMode === "wave") renderWaveform(d, sw, sh);
        else if (scopeMode === "vector") renderVectorscope(d, sw, sh);
        else renderHistogram(rBins, gBins, bBins, lBins);

        const shPct = (shClip / totalPx) * 100;
        const hiPct = (hiClip / totalPx) * 100;
        if (shStat) {
          shStat.textContent = `SH ${shPct.toFixed(1)}%`;
          shStat.classList.toggle("warn-blue", shPct >= 0.5);
        }
        if (hiStat) {
          hiStat.textContent = `HI ${hiPct.toFixed(1)}%`;
          hiStat.classList.toggle("warn-red", hiPct >= 0.5);
        }
      }
    } catch (_) {}
  }

  function syncUI() {
    if (histCard) histCard.hidden = !(showScope && hasImage);
    if (clipCanvas) clipCanvas.hidden = !(overlayMode !== "none" && hasImage);
    if (zoneLegendBar) zoneLegendBar.hidden = !(overlayMode === "zones" && hasImage);

    if (histBtn) {
      histBtn.classList.toggle("active", showScope);
      histBtn.setAttribute("aria-pressed", String(showScope));
    }
    const map = [
      [clipBtn, "clip"],
      [peakBtn, "peak"],
      [zonesBtn, "zones"],
      [gamutBtn, "gamut"],
    ];
    for (const [btn, mode] of map) {
      if (!btn) continue;
      const active = overlayMode === mode;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    }
    scopeTabBtns.forEach((btn) => {
      const active = btn.dataset.scope === scopeMode;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    analyzeCurrentFrame();
  }

  function toggleScope() {
    if (!hasImage) return;
    showScope = !showScope;
    syncUI();
  }

  function toggleOverlay(mode) {
    if (!hasImage) return;
    overlayMode = overlayMode === mode ? "none" : mode;
    syncUI();
  }

  if (histBtn) histBtn.addEventListener("click", toggleScope);
  if (clipBtn) clipBtn.addEventListener("click", () => toggleOverlay("clip"));
  if (peakBtn) peakBtn.addEventListener("click", () => toggleOverlay("peak"));
  if (zonesBtn) zonesBtn.addEventListener("click", () => toggleOverlay("zones"));
  if (gamutBtn) gamutBtn.addEventListener("click", () => toggleOverlay("gamut"));
  if (shStat) shStat.addEventListener("click", () => toggleOverlay("clip"));
  if (hiStat) hiStat.addEventListener("click", () => toggleOverlay("clip"));

  scopeTabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      scopeMode = btn.dataset.scope || "histo";
      if (!showScope && hasImage) showScope = true;
      syncUI();
    });
  });

  document.addEventListener("keydown", (e) => {
    if (!hasImage || e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    const key = e.key.toLowerCase();
    if (key === "h") { e.preventDefault(); toggleScope(); }
    else if (key === "j") { e.preventDefault(); toggleOverlay("clip"); }
    else if (key === "p") { e.preventDefault(); toggleOverlay("peak"); }
    else if (key === "z") { e.preventDefault(); toggleOverlay("zones"); }
    else if (key === "g") { e.preventDefault(); toggleOverlay("gamut"); }
  });

  if (previewImg) {
    previewImg.addEventListener("load", () => {
      if (hasImage) analyzeCurrentFrame();
    });
  }

  // Re-render scope colors immediately when toggling DARKROOM <-> MANGA.
  if (typeof MutationObserver !== "undefined") {
    new MutationObserver(() => {
      if (hasImage && (showScope || overlayMode !== "none")) analyzeCurrentFrame();
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  }

  window.RawSeedHistogram = {
    enableForImage: () => {
      hasImage = true;
      if (histBtn) histBtn.disabled = false;
      if (clipBtn) clipBtn.disabled = false;
      syncUI();
    },
    refresh: () => analyzeCurrentFrame(),
  };
})();
