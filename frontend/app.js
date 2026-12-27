(() => {
  const uploadBtn = document.getElementById("upload-btn");
  const fileInput = document.getElementById("file-input");
  const emptyState = document.getElementById("empty-state");
  const viewer = document.getElementById("viewer");
  const previewImg = document.getElementById("preview-img");
  const loadingOverlay = document.getElementById("loading-overlay");
  const loadingText = document.getElementById("loading-text");
  const errorBanner = document.getElementById("error-banner");
  const errorText = document.getElementById("error-text");
  const errorDismiss = document.getElementById("error-dismiss");
  const infoBar = document.getElementById("info-bar");

  const metaFilename = document.getElementById("meta-filename");
  const metaFormat = document.getElementById("meta-format");
  const metaRes = document.getElementById("meta-res");
  const metaPreview = document.getElementById("meta-preview");
  const metaRam = document.getElementById("meta-ram");
  const metaTime = document.getElementById("meta-time");

  let isUploading = false;

  function openPicker() {
    if (isUploading) return;
    fileInput.value = "";
    fileInput.click();
  }

  function showError(message) {
    errorText.textContent = message;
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

  function renderMetadata(meta) {
    metaFilename.textContent = meta.filename;
    metaFilename.title = meta.filename;
    metaFormat.textContent = meta.format;
    metaRes.textContent = `${meta.width} × ${meta.height}`;
    metaPreview.textContent = `Preview ${meta.preview_width} × ${meta.preview_height}`;
    metaRam.textContent = `${meta.memory_mb.toFixed(1)} MB RAM`;
    metaTime.textContent = `${meta.decode_ms} ms`;
    infoBar.hidden = false;
  }

  async function handleFile(file) {
    if (!file || isUploading) return;
    clearError();
    setLoading(true, `Uploading & decoding ${file.name}…`);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch("/api/upload", {
        method: "POST",
        body: formData,
      });

      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = payload.detail || `Upload failed (HTTP ${response.status}).`;
        throw new Error(detail);
      }

      await new Promise((resolve, reject) => {
        previewImg.onload = () => resolve();
        previewImg.onerror = () => reject(new Error("Preview image failed to load."));
        previewImg.src = `${payload.preview_url}?t=${Date.now()}`;
      });

      previewImg.hidden = false;
      emptyState.hidden = true;
      renderMetadata(payload);
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not load image.");
    } finally {
      setLoading(false);
    }
  }

  uploadBtn.addEventListener("click", openPicker);
  emptyState.addEventListener("click", openPicker);
  errorDismiss.addEventListener("click", clearError);

  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    if (file) handleFile(file);
  });

  // Desktop drag-and-drop support
  let dragDepth = 0;
  viewer.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth += 1;
    viewer.classList.add("drag-over");
  });

  viewer.addEventListener("dragover", (e) => {
    e.preventDefault();
  });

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
