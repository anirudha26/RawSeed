// RawSeed auto-updating service worker (v3).
// Network-first for HTML, CSS, and JS assets so desktop & mobile PWAs always get
// the latest updates without requiring a reinstall. Never caches /api/* calls.
const CACHE_NAME = "rawseed-v3";
const SHELL_ASSETS = [
  "/",
  "/editor",
  "/landing.html",
  "/landing.css",
  "/landing_showcase.js",
  "/index.html",
  "/styles.css",
  "/darkroom_theme.css",
  "/manga_theme.css",
  "/vault.js",
  "/app.js",
  "/pro_tools.js",
  "/style_tools.js",
  "/presets_lut.js",
  "/histogram.js",
  "/zoom_pan.js",
  "/batch_modal.js",
  "/studio_modal.js",
  "/manga_ui.js",
  "/theme_switcher.js",
  "/manifest.json",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.pathname.startsWith("/api/")) return;

  const isCodeAsset =
    req.mode === "navigate" ||
    url.pathname === "/" ||
    url.pathname === "/editor" ||
    /\.(html|css|js)$/i.test(url.pathname);

  if (isCodeAsset) {
    // Network-first for HTML/CSS/JS so updates appear immediately online.
    event.respondWith(
      fetch(req, { cache: "no-cache" })
        .then((resp) => {
          if (resp && resp.ok && url.origin === self.location.origin) {
            const clone = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, clone)).catch(() => {});
          }
          return resp;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Static icons/manifest: cache-first with background refresh fallback.
  event.respondWith(
    caches.match(req).then(
      (cached) =>
        cached ||
        fetch(req).then((resp) => {
          if (resp && resp.ok && url.origin === self.location.origin) {
            const clone = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, clone)).catch(() => {});
          }
          return resp;
        })
    )
  );
});
