# Deploying RawSeed as a Public 24/7 Website

RawSeed runs **16-bit RAW decoding (`rawpy`/LibRaw), OpenCV, NumPy, and `tifffile` in RAM**, so a **Docker host** works dramatically better than serverless hosts like Vercel.

---

## Best Free Option: Hugging Face Spaces (2 vCPU · 16 GB RAM Free)

This is the strongest free host for editing real 24–45 MP camera RAW files 24/7—even when your laptop is **off**.

1. Go to https://huggingface.co/spaces and click **Create new Space**.
2. Choose:
   - **Space name:** `rawseed` (or any name you want)
   - **SDK:** **Docker** → **Blank**
   - **Hardware:** **CPU basic · 2 vCPU · 16 GB (Free)**
3. Upload or push this project folder to your Space's Git repo (make sure `.env` and `signatures/` are **never** uploaded—they're already in `.gitignore` and `.dockerignore`).
4. Inside your Space: **Settings → Variables and secrets → New secret**:
   - Name: `GEMINI_API_KEY`
   - Value: your Gemini API key *(optional — if omitted, all 53 pure-math editing tools & the Canon R50 Meter Advisor still work 100%!)*
5. Hugging Face builds the [Dockerfile](Dockerfile) automatically and gives you a permanent HTTPS link like:
   `https://<your-username>-rawseed.hf.space`

> Tip: Anyone opening your link gets the **cover page** (`/`) and can click **Open Editor →** (`/editor`) immediately. Your laptop does **not** need to stay on.

---

## Paid Custom-Domain Option: Render or Railway (~$5–$7/mo)

If you want your own domain (like `rawseed.com`) with automatic deploys on every `git push`:

1. Push this repo to a private or public **GitHub** repository (`.env` stays ignored automatically).
2. Connect the repo on **Render** (uses [render.yaml](render.yaml)) or **Railway** (auto-detects [Dockerfile](Dockerfile)).
3. Add `GEMINI_API_KEY` in the dashboard **Environment Variables** tab.
4. Choose a plan with **at least 2 GB RAM** so multiple users can edit high-resolution RAW photos comfortably.
