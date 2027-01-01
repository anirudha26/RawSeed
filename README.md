---
title: RawSeed
emoji: 📷
colorFrom: red
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# RawSeed — 16-Bit Pure-Math RAW Darkroom

Mobile-first, zero-login **16-bit linear RAW photo editor** built with **FastAPI**, **`rawpy` (LibRaw)**, **NumPy**, **OpenCV**, **Pillow**, and optional **Google Gemini** (intent translation only). **Zero generative AI ever redraws, invents, or modifies pixels**—every adjustment is pure deterministic math executed in linear RGB and replayed identically at full sensor resolution on export.

- **Cover Page & Interactive Showcase:** `/`
- **Direct Editor (adaptive full-space viewport):** `/editor`
- **Repository:** https://github.com/anirudha26/RawSeed

---

## Key Highlights

- **58 Auto-Discovered Pure-Math Plugins (`backend/tools/`):**
  - **REFINE (25):** Temperature, Tint, Exposure, Shadows, Highlights, Whites, Blacks, Fade, Contrast, Dehaze (Dark Channel Prior + guided filter), Ambiance, Luma Denoise, Color Denoise (`fastNlMeansDenoisingColored`), Low/Mid/High Tonal Contrast, Clarity, Structure, Sharpness, Monotone Cubic RGB/R/G/B Curves (4096-entry LUT), Vibrance, 8-Channel Colour (HSL), 3-Way Colour Grade, Saturation, B&W.
  - **FIX (7):** Rotate 90°, Flip, Straighten (inscribed crop), Perspective (homography keystone), Crop, Healing Brush (OpenCV Telea / Navier-Stokes inpainting), Selective (CIE Lab radial tap-point pins) — plus feathered **Brush Masks** with **Parametric Luminosity Range Targeting** (`Shadows Only`, `Midtones Only`, `Highlights Only`, `Luma Min/Max`).
  - **STYLE (26):** Double Exposure (7 blend modes, drag/scale/rotate), Film Presets (5 analog looks), Presets & `.CUBE` 3D LUTs (+ 3 built-in **Signature Templates**: *High-Contrast Alpine*, *Golden Hour Portrait*, *Neon Rain Street*), Vignette, Drama, Grain, Grain Size, HDR-scape, Darkroom B&W, Vintage, Retrolux, Noir, Portrait Bokeh (round f/1.4 & 7-blade iris), Motion Blur, Tilt-Shift Miniature, Chromatic Aberration, Bloom, Halation, Starburst (4/6/8-point diffraction rays), Anamorphic Flare (Blue/Amber/Neutral streaks), Glamour Glow, Grunge, Text Overlay, Saved PNG Signatures, Gallery Frames, and Color Palette Extractor Frames (deterministic k-means swatches + hex codes).
- **AgX Filmic Highlight Roll-Off:** Linear hyperbolic highlight compression and progressive desaturation toward white prior to sRGB gamma encoding.
- **Supported Formats:** `.CR3`, `.CR2`, `.DNG`, `.ARW`, `.NEF`, `.RAF`, `.ORF`, `.RW2`, `.PEF`, `.SRW`, `.RAW` (including headerless Bayer sensor dumps demosaiced via OpenCV), `.JPG`/`.JPEG` (plus `.PNG` for overlays & signatures).
- **Dual Switchable Themes (`DARKROOM | MANGA`):**
  - **Optical Rangefinder Darkroom** (default): `#111214` charcoal, `#18191C` matte slate, `#E04F33` Optical Vermilion, dark-glass floating HUD, precision needle sliders, `Instrument Serif` / `Plus Jakarta Sans` / `JetBrains Mono`.
  - **Monochrome Japanese Manga:** `#F7F6F2` warm paper, `#111111` sumi ink borders, hard offset shadows, halftone screentones, jagged ink-slash split divider, speech-bubble AI command bar.
  - Both themes use lightweight tiled `128×128` static noise textures, isolated CSS custom properties, `100dvh` mobile sizing, safe-area insets, and instant zero-reload switching persisted in `localStorage`.
- **Full-Size Adaptive Viewport & Client-Side Instruments (0 Server CPU):**
  - Fluid full-space canvas (`minmax(0, 1fr)`) with **`FULL` (`F`)** sidebar collapse toggle and **dynamic ambient backlight** (auto-muted on Neutral Matte and Manga mode).
  - **Cinema Scopes (`H`):** `HISTO` (RGB + Luma), `WAVE` (0–100 IRE Waveform), and `VECTOR` (YCbCr Vectorscope with ~123° Skin-Tone I-Line).
  - **Overlays:** Highlight/Shadow Clipping (`J`), **Focus Peaking** (`P`, Sobel edges in `#E04F33`), **Ansel Adams 11-Zone False-Color Map** (`Z` + legend bar), **sRGB Out-of-Gamut Warning** (`G`, magenta/cyan stripes).
  - Split Before/After (`\`), Zoom & Pan (100%–400%), A/B/C Look Snapshots (`SNAP A/B/C`), Eye-icon group toggles, `Shift+Wheel` `±0.1` slider nudge, double-click reset, live cursor `X/Y · RGB · CIE L*a*b*`, and 40-step Undo/Redo.
- **Zero-Login Local Persistence & Studio Suite:**
  - Portable **`.rawseed` Sidecar** Save/Load and **Copy/Paste Edits** inside View Edits.
  - Secure-context-safe **OPFS** working RAW cache (with automatic in-memory `Blob` / `IndexedDB` fallback over plain HTTP local Wi-Fi) for silent re-hydration if an idle server buffer is evicted.
  - **Studio Suite Modal:** **Contact Sheet / Collage Maker** (up to 12 frames), client-side **Before/After Recipe Card** PNG export, and 6 **Guided Practice Challenges**.
  - **Export & Batch:** Full-res JPEG 95% (4:4:4), lossless 16-bit zlib TIFF, smart presets (`Instagram 4:5`, `Story 9:16`, `Web <2 MB`, `Print 300 DPI`), and **Batch Edit (`.ZIP`, up to 25 photos)**.
  - **Mathematical Provenance:** Deterministic `SHA-256` hash of sensor buffer + recipe JSON embedded in exported JPEG EXIF (`ImageDescription` & `Software`) and 16-bit TIFF tags, plus `X-RawSeed-Provenance-SHA256`.
  - **PWA (`sw.js` `rawseed-v3`):** Network-first for `.html`/`.css`/`.js`, never caches `/api/*`.

---

## Constant-RAM Scaling & Concurrency
- **Global Export Concurrency Gate:** `EXPORT_SEMAPHORE = asyncio.Semaphore(1)` serializes `/api/export`, `/api/batch-export`, and `/api/contact-sheet` with a live `GET /api/queue-status` badge (*"In Export Queue — Rendering Full Resolution…"*).
- **Bounded `uint16` `np.memmap` Cache:** Stores resting sensor buffers as `.dat` files in `/tmp/rawseed_cache` (`%TEMP%\rawseed_cache` on Windows) namespaced by `X-Session-ID` (`sessionStorage` UUID). Enforces **1 buffer/session**, **max 4 globally** (LRU), **10-minute idle TTL**, explicit `_mmap.close()` + `gc.collect()` before `os.remove()` (WinError-32 safe), and `cache.clear_all()` on shutdown.
- **Precision & In-Place Math:** Auto-upcasts `uint16 → float32` before curves/shadow recovery/gamma, blends masked layers in-place, and deletes intermediate arrays + calls `gc.collect()` after every export.

---

## Optional Plain-English AI Assistant
Set `GEMINI_API_KEY` in `.env` (or as a Space/container secret). All 58 pure-math tools work completely without it.
- Primary model: **`gemini-3.5-flash-lite`** (~2–4 s) with 15 s timeout and automatic failover: `gemini-3.5-flash-lite → gemini-3.1-flash-lite → gemini-3.7-flash → gemini-3.8-flash`.
- Friendly error translation for `503`/`504`/timeout, `429` rate limits, auth issues, and offline errors.
- Client-side prompt-hash `localStorage` cache (0 ms repeat hits), optional BYOK **`X-Gemini-Key`** header, and a sliding per-IP hourly limit (`AI_HOURLY_LIMIT`, default `30/hr`) on the server's `.env` key.

---

## Quick Start (Local)

```powershell
# 1. Create virtual environment and install dependencies
python -m venv venv
venv\Scripts\pip install -r requirements.txt

# 2. (Optional) Configure AI assistant key
copy .env.example .env
# Add your GEMINI_API_KEY inside .env

# 3. Run on 0.0.0.0:8000 (reachable from your phone on the same Wi-Fi)
venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000/` (cover page) or `http://localhost:8000/editor` (direct editor). On your phone over the same Wi-Fi, open `http://<your-laptop-ip>:8000/editor`.

## API Overview (28 Routes)
- **Pages & Meta:** `GET /`, `/editor`, `/api/health`, `/api/tools`, `/api/queue-status`
- **Photos:** `POST /api/upload`, `/api/upload-raw-sensor`, `GET /api/preview/{image_id}`, `/api/info/{image_id}`
- **Masks & Overlays:** `POST/PUT/DELETE /api/masks`, `POST/GET/DELETE /api/overlays`
- **Libraries (gitignored `signatures/`, `luts/`):** `GET/POST/DELETE /api/signatures`, `GET/POST/DELETE /api/luts`
- **Rendering & Export:** `POST /api/render`, `/api/export`, `/api/batch-export`, `/api/contact-sheet`
- **AI Translation:** `POST /api/ai-edit`, `/api/suggest-options`

## Deployment
Includes `Dockerfile`, `.dockerignore`, `render.yaml`, and [DEPLOY.md](DEPLOY.md). Secrets (`.env`) and private assets (`signatures/`, `luts/`) are gitignored.
