(() => {
  // Searchable "?" Tool Guide cheat-sheet modal + non-destructive "Preview Sample" toggle.
  // Never modifies any backend math formulas or View Edits stack unless user clicks "Keep".

  const openBtn = document.getElementById("guide-open-btn");
  const backdrop = document.getElementById("guide-backdrop");
  const closeBtn = document.getElementById("guide-close-btn");
  const searchIn = document.getElementById("guide-search-input");
  const groupBtns = Array.from(document.querySelectorAll(".guide-group-btn"));
  const listEl = document.getElementById("guide-list");
  const previewBtn = document.getElementById("preview-sample-btn");
  const keepBtn = document.getElementById("keep-sample-btn");

  let guideGroup = "all";
  let activeEntry = null;
  let activeCat = "";
  let activeTool = "";
  let previewingKey = null;

  function buildTempOverride(entry) {
    if (!entry || !entry.samplePreset) return null;
    const p = entry.samplePreset;
    if (entry.isScalar && p.value !== undefined) {
      return {
        edits: [{ id: `tmp-${entry.key}`, type: entry.key, enabled: true, params: { value: Number(p.value) } }],
        extra: {},
      };
    }
    if (entry.key === "text_overlay") {
      return { edits: [], extra: { text_overlay: [{ id: "tmp-txt", ...p }] } };
    }
    if (["curves", "hsl", "color_grade", "perspective", "frames", "palette_frame",
         "drama", "hdr_scape", "bw_darkroom", "vintage", "retrolux", "noir", "bokeh",
         "motion_blur", "tilt_shift", "chromatic_aberration", "bloom", "halation",
         "starburst", "anamorphic_flare", "glamour_glow", "grunge"].includes(entry.key)) {
      return { edits: [], extra: { [entry.key]: p } };
    }
    return null;
  }

  function canPreview(entry) {
    return Boolean(entry && buildTempOverride(entry));
  }

  function clearPreview() {
    if (!previewingKey) return;
    previewingKey = null;
    if (previewBtn) {
      previewBtn.classList.remove("active");
      previewBtn.setAttribute("aria-pressed", "false");
      previewBtn.textContent = "Preview Sample";
    }
    if (keepBtn) keepBtn.hidden = true;
    window.RawSeedBridge?.setTempPreview?.(null);
  }

  function togglePreviewSample() {
    const B = window.RawSeedBridge;
    if (!B || !B.getImageMeta?.() || !activeEntry) return;
    if (previewingKey === activeEntry.key) {
      clearPreview();
      return;
    }
    const ov = buildTempOverride(activeEntry);
    if (!ov) return;
    previewingKey = activeEntry.key;
    if (previewBtn) {
      previewBtn.classList.add("active");
      previewBtn.setAttribute("aria-pressed", "true");
      previewBtn.textContent = "Revert Preview";
    }
    if (keepBtn) keepBtn.hidden = false;
    B.setTempPreview(ov);
  }

  function syncActive(cat, tool, entry) {
    const nextKey = entry?.key || tool || cat || "";
    if (previewingKey && previewingKey !== nextKey) {
      clearPreview();
    }
    activeCat = cat || "";
    activeTool = tool || "";
    activeEntry = entry || null;
    if (previewBtn) {
      const ok = Boolean(window.RawSeedBridge?.getImageMeta?.() && canPreview(activeEntry));
      previewBtn.hidden = !ok;
      if (!ok && keepBtn) keepBtn.hidden = true;
    }
  }

  function renderGuideList() {
    if (!listEl) return;
    const B = window.RawSeedBridge;
    const toolsMap = B?.getTools ? B.getTools() : {};
    const tools = Object.values(toolsMap).sort((a, b) => (a.order || 0) - (b.order || 0));
    const q = (searchIn?.value || "").trim().toLowerCase();

    listEl.innerHTML = "";
    const filtered = tools.filter((t) => {
      if (guideGroup !== "all" && t.group !== guideGroup) return false;
      if (q && !`${t.label} ${t.key} ${t.group} ${t.subtitle || ""} ${t.tip || ""} ${t.region || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });

    if (!filtered.length) {
      listEl.innerHTML = `<p class="de-hint">No tools match "${q}".</p>`;
      return;
    }

    const groups = [
      { key: "refine", label: "REFINE" },
      { key: "fix", label: "FIX" },
      { key: "style", label: "STYLE" },
    ];
    groups.forEach((g) => {
      const items = filtered.filter((t) => t.group === g.key);
      if (!items.length) return;
      const head = document.createElement("div");
      head.className = "drawer-section-title";
      head.innerHTML = `<span>${g.label}</span><span class="drawer-section-count">${items.length}</span>`;
      listEl.appendChild(head);

      const grid = document.createElement("div");
      grid.className = "guide-cards-grid";
      items.forEach((t) => {
        const card = document.createElement("div");
        card.className = "guide-card";
        const regionHtml = t.region ? `<span class="guide-region">${t.region}</span>` : "";
        card.innerHTML = `
          <div class="guide-card-head">
            <strong class="guide-card-title">${t.label}</strong>
            ${regionHtml}
          </div>
          <div class="guide-card-sub">${t.subtitle || ""}</div>
          <p class="guide-card-tip">${t.tip || ""}</p>
        `;
        const openToolBtn = document.createElement("button");
        openToolBtn.type = "button";
        openToolBtn.className = "mini-btn guide-open-tool-btn";
        openToolBtn.textContent = "Open Tool";
        openToolBtn.addEventListener("click", () => {
          closeGuide();
          if (!B?.getImageMeta?.()) {
            document.getElementById("upload-btn")?.click();
            return;
          }
          const targetCat = t.isScalar ? (t.cat || t.key) : (t.key === "color_grade" ? "grade" : t.key);
          B.selectCategory(targetCat, t.isScalar ? t.key : undefined);
        });
        card.appendChild(openToolBtn);
        grid.appendChild(card);
      });
      listEl.appendChild(grid);
    });
  }

  function openGuide() {
    if (!backdrop) return;
    if (searchIn) searchIn.value = "";
    renderGuideList();
    backdrop.hidden = false;
    searchIn?.focus();
  }

  function closeGuide() {
    if (backdrop) backdrop.hidden = true;
  }

  if (openBtn) openBtn.addEventListener("click", openGuide);
  if (closeBtn) closeBtn.addEventListener("click", closeGuide);
  if (backdrop) backdrop.addEventListener("click", (e) => { if (e.target === backdrop) closeGuide(); });
  if (searchIn) searchIn.addEventListener("input", renderGuideList);
  groupBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      guideGroup = btn.dataset.ggroup || "all";
      groupBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderGuideList();
    });
  });

  if (previewBtn) previewBtn.addEventListener("click", togglePreviewSample);
  if (keepBtn) {
    keepBtn.addEventListener("click", () => {
      if (!activeEntry || !activeEntry.samplePreset) return;
      const entry = activeEntry;
      clearPreview();
      window.RawSeedBridge?.commitSampleEdit?.(entry.key, entry.samplePreset);
    });
  }

  // Keyboard shortcut "?" opens/closes Tool Guide cleanly.
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    if (e.key === "?") {
      e.preventDefault();
      if (backdrop?.hidden) openGuide();
      else closeGuide();
    } else if (e.key === "Escape" && backdrop && !backdrop.hidden) {
      closeGuide();
    }
  });

  window.RawSeedToolGuide = {
    open: openGuide,
    close: closeGuide,
    syncActive,
    clearPreview,
  };
})();
