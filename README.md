---
title: RawSeed
emoji: 📷
colorFrom: red
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# RawSeed — Pure-Math RAW Photo Editor

Browser-based **16-bit RAW photo editor & photography mentor** built with FastAPI, `rawpy` (LibRaw), NumPy, OpenCV, and Pillow. Zero generative AI touches your pixels.

- **Cover page:** `/`
- **Direct editor (70/30 darkroom):** `/editor`
- **Supported formats:** `.CR3`, `.CR2`, `.DNG`, `.ARW`, `.NEF`, `.RAF`, `.ORF`, `.RW2`, `.PEF`, `.SRW`, `.RAW` (including headerless Bayer sensor dumps), `.JPG`.
- **Optional AI Mentor:** Set `GEMINI_API_KEY` as a Space secret (or `.env` locally). All 53 pure-math editing tools & the Canon R50 Meter Advisor work without it.
