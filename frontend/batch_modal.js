(() => {
  // Step 7: Batch Edit Mode — apply current recipe + LUT + Signature across up to 25 photos -> .ZIP.

  const openBtn = document.getElementById("batch-open-btn");
  const backdrop = document.getElementById("batch-backdrop");
  const closeBtn = document.getElementById("batch-close-btn");
  const fileIn = document.getElementById("batch-file-input");
  const pickBtn = document.getElementById("batch-pick-btn");
  const fileListEl = document.getElementById("batch-file-list");
  const presetSel = document.getElementById("batch-preset-select");
  const runBtn = document.getElementById("batch-run-btn");
  const statusEl = document.getElementById("batch-status");
  const statusText = document.getElementById("batch-status-text");
  const errorEl = document.getElementById("batch-error");

  let selectedFiles = [];
  let isRunning = false;

  function renderFileList() {
    if (!fileListEl || !runBtn) return;
    if (!selectedFiles.length) {
      fileListEl.textContent = "No photos selected yet (up to 25 RAW/JPG files).";
      runBtn.disabled = true;
      return;
    }
    const names = selectedFiles.slice(0, 6).map((f) => f.name).join(", ");
    const more = selectedFiles.length > 6 ? ` + ${selectedFiles.length - 6} more` : "";
    fileListEl.textContent = `${selectedFiles.length} photo(s): ${names}${more}`;
    runBtn.disabled = isRunning;
  }

  function close() {
    if (backdrop) backdrop.hidden = true;
  }

  if (openBtn && backdrop) {
    openBtn.addEventListener("click", () => {
      const expBack = document.getElementById("export-backdrop");
      if (expBack) expBack.hidden = true;
      if (errorEl) errorEl.hidden = true;
      if (statusEl) statusEl.hidden = true;
      renderFileList();
      backdrop.hidden = false;
    });
  }
  if (closeBtn) closeBtn.addEventListener("click", close);
  if (backdrop) backdrop.addEventListener("click", (e) => { if (e.target === backdrop) close(); });
  if (pickBtn && fileIn) pickBtn.addEventListener("click", () => { fileIn.value = ""; fileIn.click(); });
  if (fileIn) {
    fileIn.addEventListener("change", () => {
      selectedFiles = Array.from(fileIn.files || []).slice(0, 25);
      renderFileList();
    });
  }

  if (runBtn) {
    runBtn.addEventListener("click", async () => {
      if (!selectedFiles.length || isRunning) return;
      isRunning = true;
      runBtn.disabled = true;
      if (errorEl) errorEl.hidden = true;
      if (statusEl) statusEl.hidden = false;
      if (statusText) statusText.textContent = `Processing ${selectedFiles.length} photo(s) into rawseed_batch.zip…`;

      const preset = presetSel?.value || "full";
      const fmt = preset === "tiff" || preset === "print_300dpi" ? "tiff" : "jpeg";
      const apiPreset = preset === "tiff" ? "full" : preset;

      // Capture current portable edits & extra layers (Curves, HSL, Film, LUT, Signature, Frames, etc.)
      let edits = [];
      let extra = {};
      try {
        if (window.RawSeedBatchBridge) {
          const payload = window.RawSeedBatchBridge.getCurrentRecipe();
          edits = payload.edits || [];
          extra = payload.extra || {};
        }
      } catch (_) {}

      const fd = new FormData();
      selectedFiles.forEach((f) => fd.append("files", f));
      fd.append("edits_json", JSON.stringify(edits));
      fd.append("extra_layers_json", JSON.stringify(extra));
      fd.append("format", fmt);
      fd.append("preset", apiPreset);

      try {
        const resp = await fetch("/api/batch-export", { method: "POST", body: fd });
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          throw new Error(err.detail || `Batch failed (HTTP ${resp.status}).`);
        }
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "rawseed_batch.zip";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
        close();
      } catch (err) {
        if (errorEl) {
          errorEl.textContent = err instanceof Error ? err.message : "Batch export failed.";
          errorEl.hidden = false;
        }
      } finally {
        isRunning = false;
        if (statusEl) statusEl.hidden = true;
        renderFileList();
      }
    });
  }
})();
