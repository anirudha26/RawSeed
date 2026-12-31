(() => {
  // Step 12: Studio Suite Modal
  // 1. Contact Sheet / Collage Maker (calls POST /api/contact-sheet -> rawseed_contact_sheet.jpg)
  // 2. Before / After Recipe Card (client-side HTML5 canvas -> rawseed_recipe_card.png)
  // 3. Guided Practice Challenges (live local checklist evaluated against active edit recipe)

  const CHALLENGES = [
    {
      id: "highkey_recover",
      title: "High-Key Recovery",
      goal: "Save bright sky detail while keeping shadows clean.",
      hint: "Pull Highlights down (≤ -20) and lift Shadows (+15 or higher).",
      check: (r) => num(r, "highlights") <= -20 && num(r, "shadows") >= 15,
    },
    {
      id: "golden_hour",
      title: "Golden Hour Glow",
      goal: "Build warm sunset tones with subtle optical softness.",
      hint: "Raise Temperature (≥ +12) and add Bloom or Glamour Glow.",
      check: (r, ex) => num(r, "temperature") >= 12 && (active(ex.bloom, "amount") || active(ex.glamour_glow, "glow")),
    },
    {
      id: "manga_noir",
      title: "Silver Screen B&W",
      goal: "Classic high-contrast monochrome with organic texture.",
      hint: "Enable Black & White (or Noir) and add Film Grain (≥ 15).",
      check: (r, ex) => (num(r, "bw") >= 50 || Boolean(ex.bw_darkroom) || Boolean(ex.noir)) && num(r, "grain") >= 15,
    },
    {
      id: "anamorphic_night",
      title: "Anamorphic Night Street",
      goal: "Turn city lamps into cinema-wide lens streaks.",
      hint: "Activate Anamorphic Flare (Intensity ≥ 20) and add subtle Contrast (≥ 8).",
      check: (r, ex) => (ex.anamorphic_flare?.intensity || 0) >= 20 && num(r, "contrast") >= 8,
    },
    {
      id: "diorama_tilt",
      title: "Tilt-Shift Diorama",
      goal: "Make an aerial scene feel like a miniature tabletop model.",
      hint: "Enable Tilt-Shift (Blur ≥ 30) and raise Toy Pop (≥ 20).",
      check: (_, ex) => (ex.tilt_shift?.blur || 0) >= 30 && (ex.tilt_shift?.miniature_pop || 0) >= 20,
    },
    {
      id: "gallery_print",
      title: "Museum Palette Print",
      goal: "Frame your finished edit with extracted dominant swatches.",
      hint: "Turn on Palette Frame (Paper White or Sumi Black).",
      check: (_, ex) => Boolean(ex.palette_frame && ex.palette_frame.style && ex.palette_frame.style !== "none"),
    },
  ];

  function num(recipe, key) {
    const step = (recipe || []).find((s) => s.enabled !== false && s.type === key);
    if (!step || !step.params) return 0;
    const v = step.params.value ?? step.params.amount ?? 0;
    return Number.isFinite(Number(v)) ? Number(v) : 0;
  }

  function active(obj, field) {
    return Boolean(obj && Number(obj[field] || 0) >= 1);
  }

  const openBtn = document.getElementById("studio-open-btn");
  const backdrop = document.getElementById("studio-backdrop");
  const closeBtn = document.getElementById("studio-close-btn");
  const tabBtns = Array.from(document.querySelectorAll(".studio-tab-btn"));
  const panes = {
    sheet: document.getElementById("studio-pane-sheet"),
    card: document.getElementById("studio-pane-card"),
    practice: document.getElementById("studio-pane-practice"),
  };

  // Contact sheet controls
  const csPickBtn = document.getElementById("cs-pick-btn");
  const csFileIn = document.getElementById("cs-file-input");
  const csListEl = document.getElementById("cs-file-list");
  const csTitleIn = document.getElementById("cs-title-input");
  const csLayoutSel = document.getElementById("cs-layout-select");
  const csThemeSel = document.getElementById("cs-theme-select");
  const csCapsChk = document.getElementById("cs-captions-check");
  const csRunBtn = document.getElementById("cs-run-btn");
  const csStatus = document.getElementById("cs-status");
  const csError = document.getElementById("cs-error");

  // Recipe card controls
  const rcCanvas = document.getElementById("recipe-card-canvas");
  const rcThemeSel = document.getElementById("rc-theme-select");
  const rcRenderBtn = document.getElementById("rc-render-btn");
  const rcDownloadBtn = document.getElementById("rc-download-btn");
  const rcError = document.getElementById("rc-error");

  // Guided practice container
  const practiceListEl = document.getElementById("practice-list");

  let csFiles = [];
  let csRunning = false;

  function switchTab(tabKey) {
    tabBtns.forEach((b) => b.classList.toggle("active", b.dataset.studioTab === tabKey));
    Object.entries(panes).forEach(([k, el]) => {
      if (el) el.hidden = k !== tabKey;
    });
    if (tabKey === "card") renderRecipeCard();
    if (tabKey === "practice") renderPracticeList();
  }

  function close() {
    if (backdrop) backdrop.hidden = true;
  }

  function renderCsFiles() {
    if (!csListEl || !csRunBtn) return;
    if (!csFiles.length) {
      csListEl.textContent = "No photos selected yet (up to 12 RAW/JPG files).";
      csRunBtn.disabled = true;
      return;
    }
    const preview = csFiles.slice(0, 6).map((f) => f.name).join(", ");
    const extra = csFiles.length > 6 ? ` + ${csFiles.length - 6} more` : "";
    csListEl.textContent = `${csFiles.length} frame(s): ${preview}${extra}`;
    csRunBtn.disabled = csRunning;
  }

  async function runContactSheet() {
    if (!csFiles.length || csRunning) return;
    csRunning = true;
    if (csRunBtn) csRunBtn.disabled = true;
    if (csError) csError.hidden = true;
    if (csStatus) csStatus.hidden = false;

    const fd = new FormData();
    csFiles.forEach((f) => fd.append("files", f));
    fd.append("layout", csLayoutSel?.value || "3x2");
    fd.append("theme", csThemeSel?.value || "paper");
    fd.append("captions", csCapsChk?.checked ? "true" : "false");
    fd.append("title", csTitleIn?.value || "RAWSEED CONTACT SHEET");

    try {
      const resp = await fetch("/api/contact-sheet", { method: "POST", body: fd });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `Contact sheet failed (HTTP ${resp.status}).`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "rawseed_contact_sheet.jpg";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (err) {
      if (csError) {
        csError.textContent = err instanceof Error ? err.message : "Contact sheet failed.";
        csError.hidden = false;
      }
    } finally {
      csRunning = false;
      if (csStatus) csStatus.hidden = true;
      renderCsFiles();
    }
  }

  function summarizeRecipe() {
    const bridge = window.RawSeedBatchBridge;
    const payload = bridge?.getCurrentRecipe ? bridge.getCurrentRecipe() : { edits: [], extra: {} };
    const lines = [];
    (payload.edits || []).forEach((s) => {
      if (s.enabled === false) return;
      const p = s.params || {};
      const val = p.value ?? p.amount;
      if (typeof val === "number" && Math.abs(val) > 0.01) {
        lines.push(`${s.type.toUpperCase()} ${val > 0 ? "+" : ""}${Number.isInteger(val) ? val : val.toFixed(2)}`);
      }
    });
    const ex = payload.extra || {};
    Object.keys(ex).forEach((k) => {
      if (ex[k]) lines.push(k.replace(/_/g, " ").toUpperCase());
    });
    return lines;
  }

  function renderRecipeCard() {
    if (!rcCanvas) return;
    if (rcError) rcError.hidden = true;
    const origImg = document.getElementById("before-img");
    const editImg = document.getElementById("preview-img");
    const ctx = rcCanvas.getContext("2d");
    const isDark = (rcThemeSel?.value || "paper") === "dark";
    const bg = isDark ? "#111111" : "#F7F6F2";
    const fg = isDark ? "#F7F6F2" : "#111111";
    const muted = isDark ? "#BDBDB6" : "#444440";

    const W = 1280;
    const H = 820;
    rcCanvas.width = W;
    rcCanvas.height = H;

    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Outer manga ink border
    ctx.strokeStyle = fg;
    ctx.lineWidth = 6;
    ctx.strokeRect(18, 18, W - 36, H - 36);

    // Title bar
    ctx.fillStyle = fg;
    ctx.font = '900 28px "Archivo Black", "Space Grotesk", sans-serif';
    ctx.fillText("RAWSEED // BEFORE & AFTER RECIPE", 48, 72);
    ctx.font = '600 14px "JetBrains Mono", monospace';
    ctx.fillStyle = muted;
    ctx.fillText("PURE-MATH INKROOM · 100% NON-GENERATIVE", W - 404, 70);
    ctx.strokeStyle = fg;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(48, 90);
    ctx.lineTo(W - 48, 90);
    ctx.stroke();

    const ready = editImg && editImg.complete && editImg.naturalWidth > 0;
    const pad = 48;
    const gap = 24;
    const boxW = (W - pad * 2 - gap) / 2;
    const boxH = 500;
    const boxY = 116;

    const drawFrame = (imgEl, x, stamp) => {
      ctx.fillStyle = isDark ? "#1F1F1F" : "#E5E2D9";
      ctx.fillRect(x, boxY, boxW, boxH);

      if (imgEl && imgEl.complete && imgEl.naturalWidth > 0) {
        const iw = imgEl.naturalWidth;
        const ih = imgEl.naturalHeight;
        const scale = Math.min(boxW / iw, boxH / ih);
        const dw = iw * scale;
        const dh = ih * scale;
        ctx.drawImage(imgEl, x + (boxW - dw) / 2, boxY + (boxH - dh) / 2, dw, dh);
      } else {
        ctx.fillStyle = muted;
        ctx.font = '700 18px "JetBrains Mono", monospace';
        ctx.fillText("UPLOAD A PHOTO FIRST", x + 170, boxY + boxH / 2);
      }

      ctx.strokeStyle = fg;
      ctx.lineWidth = 4;
      ctx.strokeRect(x, boxY, boxW, boxH);

      // Corner ink stamp
      ctx.fillStyle = fg;
      ctx.fillRect(x + 12, boxY + 12, 92, 30);
      ctx.fillStyle = bg;
      ctx.font = '900 15px "Archivo Black", sans-serif';
      ctx.fillText(stamp, x + 26, boxY + 32);
    };

    drawFrame(ready && origImg?.naturalWidth ? origImg : editImg, pad, "RAW");
    drawFrame(editImg, pad + boxW + gap, "INKED");

    // Recipe list panel
    const ry = boxY + boxH + 26;
    ctx.strokeStyle = fg;
    ctx.lineWidth = 3;
    ctx.strokeRect(pad, ry, W - pad * 2, 134);

    ctx.fillStyle = fg;
    ctx.font = '800 15px "Archivo Black", sans-serif';
    ctx.fillText("ACTIVE RECIPE", pad + 18, ry + 30);

    const lines = summarizeRecipe();
    ctx.font = '600 13px "JetBrains Mono", monospace';
    ctx.fillStyle = muted;
    if (!lines.length) {
      ctx.fillText("No active edits yet — adjust sliders or Style tools to build your recipe.", pad + 18, ry + 64);
    } else {
      const colMax = 3;
      const perCol = Math.ceil(Math.min(lines.length, 12) / colMax);
      const shown = lines.slice(0, 12);
      shown.forEach((txt, i) => {
        const col = Math.floor(i / perCol);
        const row = i % perCol;
        ctx.fillStyle = fg;
        ctx.fillText(`• ${txt}`, pad + 18 + col * 375, ry + 58 + row * 22);
      });
      if (lines.length > 12) {
        ctx.fillStyle = muted;
        ctx.fillText(`+ ${lines.length - 12} more tool(s)`, pad + 18, ry + 122);
      }
    }

    if (rcDownloadBtn) rcDownloadBtn.disabled = !ready;
    if (!ready && rcError) {
      rcError.textContent = "Open a photo in the editor to generate a shareable Before/After Recipe Card.";
      rcError.hidden = false;
    }
  }

  function downloadRecipeCard() {
    if (!rcCanvas) return;
    renderRecipeCard();
    const url = rcCanvas.toDataURL("image/png");
    const a = document.createElement("a");
    a.href = url;
    a.download = "rawseed_recipe_card.png";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function renderPracticeList() {
    if (!practiceListEl) return;
    const bridge = window.RawSeedBatchBridge;
    const payload = bridge?.getCurrentRecipe ? bridge.getCurrentRecipe() : { edits: [], extra: {} };
    practiceListEl.innerHTML = "";
    CHALLENGES.forEach((ch) => {
      const done = Boolean(ch.check(payload.edits || [], payload.extra || {}));
      const card = document.createElement("div");
      card.className = `practice-card${done ? " done" : ""}`;
      card.innerHTML = `
        <div class="practice-head">
          <strong class="practice-title">${ch.title}</strong>
          <span class="practice-badge">${done ? "DONE" : "TRY"}</span>
        </div>
        <p class="practice-goal">${ch.goal}</p>
        <p class="practice-hint">${ch.hint}</p>
      `;
      practiceListEl.appendChild(card);
    });
  }

  if (openBtn && backdrop) {
    openBtn.addEventListener("click", () => {
      renderCsFiles();
      switchTab("sheet");
      backdrop.hidden = false;
    });
  }
  if (closeBtn) closeBtn.addEventListener("click", close);
  if (backdrop) backdrop.addEventListener("click", (e) => { if (e.target === backdrop) close(); });
  tabBtns.forEach((btn) => btn.addEventListener("click", () => switchTab(btn.dataset.studioTab)));

  if (csPickBtn && csFileIn) csPickBtn.addEventListener("click", () => { csFileIn.value = ""; csFileIn.click(); });
  if (csFileIn) {
    csFileIn.addEventListener("change", () => {
      csFiles = Array.from(csFileIn.files || []).slice(0, 12);
      renderCsFiles();
    });
  }
  if (csRunBtn) csRunBtn.addEventListener("click", runContactSheet);
  if (rcRenderBtn) rcRenderBtn.addEventListener("click", renderRecipeCard);
  if (rcThemeSel) rcThemeSel.addEventListener("change", renderRecipeCard);
  if (rcDownloadBtn) rcDownloadBtn.addEventListener("click", downloadRecipeCard);
})();
