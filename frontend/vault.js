(() => {
  // RawSeed Client-Side Edge Offload Vault:
  // 1. Persistent X-Session-ID namespace for bounded /tmp memmap buffers
  // 2. IndexedDB storage for custom presets, PNG signatures, and .CUBE 3D LUTs
  // 3. OPFS caching of the active working RAW file for seamless 404 re-hydration
  // 4. Client-side AI response cache in localStorage (0ms repeat prompt hits)
  // 5. Optional BYOK X-Gemini-Key header helper

  const SESSION_KEY = "rawseed_session_id";
  const AI_CACHE_KEY = "rawseed_ai_cache_v1";
  const BYOK_KEY = "rawseed_byok_gemini_key";
  const DB_NAME = "rawseed_vault";
  const DB_VERSION = 1;
  const OPFS_FILE = "rawseed_active_raw.bin";
  const AI_CACHE_LIMIT = 40;

  let _dbPromise = null;

  function getSessionId() {
    try {
      let sid = sessionStorage.getItem(SESSION_KEY);
      if (!sid) {
        sid =
          typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : `s_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
        sessionStorage.setItem(SESSION_KEY, sid);
      }
      return sid;
    } catch (_) {
      return "default";
    }
  }

  // Automatically attach X-Session-ID to every same-origin /api/* fetch call.
  if (typeof window.fetch === "function" && !window.__rawseedFetchWrapped) {
    window.__rawseedFetchWrapped = true;
    const _origFetch = window.fetch.bind(window);
    window.fetch = (input, init = {}) => {
      try {
        const url = typeof input === "string" ? input : input?.url || "";
        const isLocalApi =
          url.startsWith("/api/") ||
          url.startsWith(`${window.location.origin}/api/`);
        if (isLocalApi) {
          const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
          if (!headers.has("X-Session-ID")) {
            headers.set("X-Session-ID", getSessionId());
          }
          return _origFetch(input, { ...init, headers });
        }
      } catch (_) {}
      return _origFetch(input, init);
    };
  }

  function getByokKey() {
    try {
      return (localStorage.getItem(BYOK_KEY) || "").trim();
    } catch (_) {
      return "";
    }
  }

  function setByokKey(key) {
    try {
      const cleaned = String(key || "").trim();
      if (cleaned) localStorage.setItem(BYOK_KEY, cleaned);
      else localStorage.removeItem(BYOK_KEY);
    } catch (_) {}
  }

  function getAiHeaders() {
    const h = { "Content-Type": "application/json", "X-Session-ID": getSessionId() };
    const k = getByokKey();
    if (k) h["X-Gemini-Key"] = k;
    return h;
  }

  function openDb() {
    if (_dbPromise) return _dbPromise;
    if (typeof indexedDB === "undefined") return Promise.resolve(null);
    _dbPromise = new Promise((resolve) => {
      try {
        const req = indexedDB.open(DB_NAME, DB_VERSION);
        req.onupgradeneeded = () => {
          const db = req.result;
          for (const store of ["presets", "signatures", "luts", "meta"]) {
            if (!db.objectStoreNames.contains(store)) {
              db.createObjectStore(store, { keyPath: "id" });
            }
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch (_) {
        resolve(null);
      }
    });
    return _dbPromise;
  }

  async function idbPut(storeName, value) {
    const db = await openDb();
    if (!db || !value || !value.id) return false;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(storeName, "readwrite");
        tx.objectStore(storeName).put(value);
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      } catch (_) {
        resolve(false);
      }
    });
  }

  async function idbAll(storeName) {
    const db = await openDb();
    if (!db) return [];
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(storeName, "readonly");
        const req = tx.objectStore(storeName).getAll();
        req.onsuccess = () => resolve(Array.isArray(req.result) ? req.result : []);
        req.onerror = () => resolve([]);
      } catch (_) {
        resolve([]);
      }
    });
  }

  async function idbGet(storeName, id) {
    const db = await openDb();
    if (!db) return null;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(storeName, "readonly");
        const req = tx.objectStore(storeName).get(id);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => resolve(null);
      } catch (_) {
        resolve(null);
      }
    });
  }

  async function idbDelete(storeName, id) {
    const db = await openDb();
    if (!db) return false;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(storeName, "readwrite");
        tx.objectStore(storeName).delete(id);
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      } catch (_) {
        resolve(false);
      }
    });
  }

  // ---- Secure-Context Safe OPFS Working RAW Cache (+ in-memory / IndexedDB fallback) ----
  let _memWorkingFile = null;

  function canUseOpfs() {
    return Boolean(
      window.isSecureContext &&
      navigator.storage &&
      typeof navigator.storage.getDirectory === "function"
    );
  }

  async function saveWorkingRaw(file) {
    if (!file) return false;
    _memWorkingFile = file;
    const meta = {
      id: "active_raw",
      name: file.name || "photo.raw",
      type: file.type || "application/octet-stream",
      size: file.size || 0,
      savedAt: Date.now(),
    };
    await idbPut("meta", meta);

    if (canUseOpfs()) {
      try {
        const root = await navigator.storage.getDirectory();
        const handle = await root.getFileHandle(OPFS_FILE, { create: true });
        const writable = await handle.createWritable();
        await writable.write(file);
        await writable.close();
        return true;
      } catch (_) {
        // Fall through to IndexedDB blob storage.
      }
    }

    // Plain HTTP (e.g., local Wi-Fi http://192.168.x.x:8000) fallback: store Blob in IndexedDB.
    // Guard against huge (>60 MB) files to avoid blowing mobile browser quotas.
    if ((file.size || 0) <= 60 * 1024 * 1024) {
      await idbPut("meta", { id: "active_raw_blob", ...meta, blob: file });
    }
    return true;
  }

  async function loadWorkingRaw() {
    if (_memWorkingFile && _memWorkingFile.size > 0) return _memWorkingFile;
    const meta = await idbGet("meta", "active_raw");

    if (canUseOpfs()) {
      try {
        const root = await navigator.storage.getDirectory();
        const handle = await root.getFileHandle(OPFS_FILE, { create: false });
        const blob = await handle.getFile();
        if (blob && blob.size > 0) {
          return new File([blob], meta?.name || "photo.raw", {
            type: meta?.type || "application/octet-stream",
          });
        }
      } catch (_) {}
    }

    // IndexedDB Blob fallback for non-secure HTTP contexts
    try {
      const rec = await idbGet("meta", "active_raw_blob");
      if (rec && rec.blob) {
        return new File([rec.blob], rec.name || meta?.name || "photo.raw", {
          type: rec.type || meta?.type || "application/octet-stream",
        });
      }
    } catch (_) {}
    return null;
  }

  async function clearWorkingRaw() {
    _memWorkingFile = null;
    await idbDelete("meta", "active_raw");
    await idbDelete("meta", "active_raw_blob");
    if (!canUseOpfs()) return;
    try {
      const root = await navigator.storage.getDirectory();
      await root.removeEntry(OPFS_FILE);
    } catch (_) {}
  }

  // ---- Normalized Prompt Hash AI Cache (0ms repeated prompt hits) ----
  function normalizePromptKey(prompt, isMasked) {
    const clean = String(prompt || "").trim().toLowerCase().replace(/\s+/g, " ");
    let h = 2166136261;
    const raw = `${isMasked ? "M" : "G"}:${clean}`;
    for (let i = 0; i < raw.length; i += 1) {
      h ^= raw.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return `${isMasked ? "m" : "g"}_${(h >>> 0).toString(16)}`;
  }

  function readAiCacheMap() {
    try {
      const parsed = JSON.parse(localStorage.getItem(AI_CACHE_KEY) || "{}");
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function getAiCache(prompt, isMasked) {
    const key = normalizePromptKey(prompt, isMasked);
    const map = readAiCacheMap();
    const hit = map[key];
    if (!hit || !hit.payload) return null;
    return hit.payload;
  }

  function setAiCache(prompt, isMasked, payload) {
    if (!payload || !Array.isArray(payload.changes)) return;
    try {
      const key = normalizePromptKey(prompt, isMasked);
      const map = readAiCacheMap();
      map[key] = { ts: Date.now(), payload };
      const entries = Object.entries(map).sort((a, b) => (b[1].ts || 0) - (a[1].ts || 0));
      const trimmed = {};
      entries.slice(0, AI_CACHE_LIMIT).forEach(([k, v]) => {
        trimmed[k] = v;
      });
      localStorage.setItem(AI_CACHE_KEY, JSON.stringify(trimmed));
    } catch (_) {}
  }

  window.RawSeedVault = {
    getSessionId,
    getByokKey,
    setByokKey,
    getAiHeaders,
    savePreset: (p) => idbPut("presets", p),
    listPresets: () => idbAll("presets"),
    deletePreset: (id) => idbDelete("presets", id),
    saveSignature: (s) => idbPut("signatures", s),
    listSignatures: () => idbAll("signatures"),
    deleteSignature: (id) => idbDelete("signatures", id),
    saveLut: (l) => idbPut("luts", l),
    listLuts: () => idbAll("luts"),
    deleteLut: (id) => idbDelete("luts", id),
    saveWorkingRaw,
    loadWorkingRaw,
    clearWorkingRaw,
    getAiCache,
    setAiCache,
  };
})();
