"""Pure-math per-slider Meter Advisor & Canon R50 photography mentor.

Analyzes the cached linear preview image (exact exposure headroom, clipping,
dynamic range, white-balance drift, saturation, haze, sharpness, and Donoho
Laplacian noise floor) and returns for every scalar slider:
  - suggested: recommended value on that slider's meter
  - required: "required" | "optional" | "skip"
  - reason: concise 1-line mentor tip tailored to the shot & Canon R50 files
"""

from __future__ import annotations

import re
from typing import Any

import cv2
import numpy as np

from backend.tools.base import linear_to_srgb, luminance


def _parse_iso(exif_caption: str) -> int | None:
    m = re.search(r"\bISO\s+(\d+)\b", exif_caption or "", flags=re.IGNORECASE)
    return int(m.group(1)) if m else None


def _estimate_noise_mad(gray_srgb: np.ndarray) -> tuple[float, float]:
    """Estimate fine luminance noise sigma via median absolute deviation of Laplacian."""
    h, w = gray_srgb.shape
    scale = min(1.0, 640.0 / float(max(h, w)))
    work = (
        cv2.resize(gray_srgb, (max(32, int(round(w * scale))), max(32, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else gray_srgb
    )
    lap = cv2.Laplacian(work, cv2.CV_32F, ksize=3)
    # Focus on flatter patches (avoiding strong edges that skew noise upward).
    grad_x = cv2.Sobel(work, cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(work, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(grad_x * grad_x + grad_y * grad_y)
    flat = grad < float(np.percentile(grad, 35))
    vals = np.abs(lap[flat]) if np.any(flat) else np.abs(lap.ravel())
    sigma_luma = float(np.median(vals)) / 0.6745 if vals.size else 0.0
    sharp_var = float(np.percentile(np.abs(lap), 95))
    return sigma_luma, sharp_var


def _estimate_chroma_noise(srgb: np.ndarray) -> float:
    """Estimate chrominance speckle in Cr/Cb channels over flat mid-dark regions."""
    h, w = srgb.shape[:2]
    scale = min(1.0, 512.0 / float(max(h, w)))
    work = (
        cv2.resize(srgb, (max(32, int(round(w * scale))), max(32, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else srgb
    )
    u8 = np.clip(np.rint(work * 255.0), 0, 255).astype(np.uint8)
    ycrcb = cv2.cvtColor(u8, cv2.COLOR_RGB2YCrCb).astype(np.float32) / 255.0
    y = ycrcb[:, :, 0]
    cr_lap = np.abs(cv2.Laplacian(ycrcb[:, :, 1], cv2.CV_32F, ksize=3))
    cb_lap = np.abs(cv2.Laplacian(ycrcb[:, :, 2], cv2.CV_32F, ksize=3))
    mid_dark = (y > 0.04) & (y < 0.45)
    sample = (cr_lap[mid_dark] + cb_lap[mid_dark]) * 0.5 if np.any(mid_dark) else (cr_lap.ravel() + cb_lap.ravel()) * 0.5
    return float(np.median(sample)) / 0.6745 if sample.size else 0.0


def _advice(suggested: float, required: str, reason: str) -> dict[str, Any]:
    return {"suggested": suggested, "required": required, "reason": reason}


def analyze_image_meters(
    linear_rgb: np.ndarray,
    *,
    filename: str = "",
    exif_caption: str = "",
    is_raw: bool = False,
) -> dict[str, Any]:
    """Compute per-slider suggested meter positions and necessity tags."""
    srgb = linear_to_srgb(np.clip(linear_rgb, 0.0, 1.0)).astype(np.float32)
    luma = luminance(srgb)
    hsv = cv2.cvtColor(srgb, cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1]

    p1, p5, p25, p50, p75, p95, p99 = [float(v) for v in np.percentile(luma, [1, 5, 25, 50, 75, 95, 99])]
    hi_clip_pct = float(np.mean(luma >= 0.975) * 100.0)
    sh_clip_pct = float(np.mean(luma <= 0.015) * 100.0)
    dr_span = p95 - p5
    mean_sat = float(np.mean(sat))
    p90_sat = float(np.percentile(sat, 90))

    # Dark channel proxy for atmospheric haze (low values in clear contrasty scenes).
    min_rgb = np.min(srgb, axis=2)
    haze_floor = float(np.percentile(min_rgb, 8))

    # Noise & sharpness estimators.
    luma_noise, sharp_p95 = _estimate_noise_mad(luma)
    chroma_noise = _estimate_chroma_noise(srgb)

    # Neutral midtone color balance drift (excludes extreme clipped highlights/blacks).
    mid_mask = (luma >= 0.16) & (luma <= 0.82) & (sat < 0.42)
    if np.count_nonzero(mid_mask) > 200:
        mr = float(np.mean(srgb[:, :, 0][mid_mask]))
        mg = float(np.mean(srgb[:, :, 1][mid_mask]))
        mb = float(np.mean(srgb[:, :, 2][mid_mask]))
    else:
        mr, mg, mb = [float(np.mean(srgb[:, :, c])) for c in range(3)]
    rb_diff = (mb - mr) / max(0.05, (mr + mb) * 0.5)  # + means image is cool -> warm it
    gm_diff = (mg - (mr + mb) * 0.5) / max(0.05, mg)  # + means green cast -> add magenta

    iso = _parse_iso(exif_caption)
    is_r50 = "r50" in (exif_caption or "").lower()
    cam_tag = "Canon R50" if is_r50 else "camera"
    iso_note = f" (ISO {iso})" if iso else ""

    raw_note = "R50 RAW files start slightly flat — " if (is_raw and is_r50) else ("RAW files start flat — " if is_raw else "")

    meters: dict[str, dict[str, Any]] = {}

    # --- Exposure ---
    if p50 < 0.34:
        ev = round(min(1.6, max(0.15, (0.44 - p50) * 2.6)) / 0.05) * 0.05
        req = "required" if p50 < 0.27 else "optional"
        meters["exposure"] = _advice(round(ev, 2), req, f"Midtones sit dark ({int(p50*100)}%) — lift +{ev:.2f} EV for balanced exposure.")
    elif p50 > 0.64 and hi_clip_pct > 1.0:
        ev = round(max(-1.4, min(-0.15, (0.50 - p50) * 2.2)) / 0.05) * 0.05
        req = "required" if hi_clip_pct > 3.5 else "optional"
        meters["exposure"] = _advice(round(ev, 2), req, f"Image is bright ({hi_clip_pct:.1f}% near clip) — drop {ev:.2f} EV to save detail.")
    else:
        meters["exposure"] = _advice(0.0, "skip", f"Overall exposure looks balanced (midtone {int(p50*100)}%). Leave at 0.")

    # --- Highlights ---
    if hi_clip_pct >= 2.5 or p99 >= 0.94:
        pull = -int(round(min(70, max(18, 16 + hi_clip_pct * 4.5 + max(0.0, p99 - 0.90) * 240))))
        req = "required" if hi_clip_pct >= 3.0 or p99 >= 0.96 else "optional"
        meters["highlights"] = _advice(pull, req, f"{hi_clip_pct:.1f}% bright pixels near clipping — pull down to protect {cam_tag} highlights.")
    else:
        meters["highlights"] = _advice(0, "skip", "Highlights have healthy headroom — no recovery needed.")

    # --- Shadows ---
    if p5 < 0.09 or sh_clip_pct >= 3.5:
        lift = int(round(min(65, max(16, (0.12 - p5) * 320 + sh_clip_pct * 2.0))))
        req = "required" if sh_clip_pct >= 6.0 or p5 < 0.05 else "optional"
        meters["shadows"] = _advice(lift, req, f"Dark regions are tight ({sh_clip_pct:.1f}% crushed) — gentle lift brings out {cam_tag} detail.")
    else:
        meters["shadows"] = _advice(0, "skip", "Shadows already show clean separation — skip unless backlit.")

    # --- Whites & Blacks ---
    if p95 < 0.78:
        w_push = int(round(min(45, (0.86 - p95) * 180)))
        meters["whites"] = _advice(w_push, "optional", f"Brightest tones top out low ({int(p95*100)}%) — nudge Whites up for crisp sparkle.")
    elif hi_clip_pct > 4.0:
        w_pull = -int(round(min(40, hi_clip_pct * 3.5)))
        meters["whites"] = _advice(w_pull, "optional", "Hot white point — lowering Whites gently tames harsh speculars.")
    else:
        meters["whites"] = _advice(0, "skip", "White point is already nicely set — leave at 0.")

    if p5 > 0.16:
        b_pull = -int(round(min(40, (p5 - 0.10) * 190)))
        meters["blacks"] = _advice(b_pull, "required" if is_raw and p5 > 0.22 else "optional", f"{raw_note}Blacks look slightly milky ({int(p5*100)}%) — lower to anchor depth.")
    elif sh_clip_pct > 7.0:
        b_lift = int(round(min(30, sh_clip_pct * 2.2)))
        meters["blacks"] = _advice(b_lift, "optional", "Deep blacks are slightly crushed — lift gently if details matter.")
    else:
        meters["blacks"] = _advice(0, "skip", "Black point already feels grounded — leave at 0.")

    # --- Contrast ---
    if dr_span < 0.56:
        c_val = int(round(min(38, (0.68 - dr_span) * 110)))
        meters["contrast"] = _advice(c_val, "required" if is_raw and dr_span < 0.45 else "optional", f"{raw_note}Low dynamic spread ({int(dr_span*100)}%) — moderate contrast adds punch.")
    elif dr_span > 0.88:
        c_val = -int(round(min(22, (dr_span - 0.85) * 110)))
        meters["contrast"] = _advice(c_val, "optional", "Scene already has strong contrast — softening slightly helps transitions.")
    else:
        meters["contrast"] = _advice(0, "skip", "Natural contrast is well balanced — skip unless going moody.")

    # --- White Balance (Temperature & Tint) ---
    temp_sug = int(round(np.clip(rb_diff * 95.0, -35, 35)))
    if abs(temp_sug) >= 8:
        dir_lbl = "warmer" if temp_sug > 0 else "cooler"
        meters["temperature"] = _advice(temp_sug, "optional", f"Slight color drift detected — nudging {dir_lbl} neutralizes neutrals (keep 0 if intentional).")
    else:
        meters["temperature"] = _advice(0, "skip", "White balance looks neutral — skip unless setting a warm/cool mood.")

    tint_sug = int(round(np.clip(gm_diff * 120.0, -25, 25)))
    if abs(tint_sug) >= 7:
        dir_lbl = "magenta" if tint_sug > 0 else "green"
        meters["tint"] = _advice(tint_sug, "optional", f"Mild {('green' if tint_sug > 0 else 'magenta')} cast in midtones — small {dir_lbl} nudge balances skin tones.")
    else:
        meters["tint"] = _advice(0, "skip", "No green/magenta cast detected — leave Tint at 0.")

    # --- Vibrance & Saturation ---
    if mean_sat < 0.24 and p90_sat < 0.50:
        vib = int(round(min(36, (0.30 - mean_sat) * 175)))
        meters["vibrance"] = _advice(vib, "optional", f"{raw_note}Muted palette — gentle Vibrance boosts dull tones without oversaturating skin.")
    elif p90_sat > 0.84:
        meters["vibrance"] = _advice(-10, "optional", "Colors are already very punchy — slight pull avoids neon clipping.")
    else:
        meters["vibrance"] = _advice(0, "skip", "Color richness looks natural already — leave at 0.")

    meters["saturation"] = _advice(0, "skip", "Prefer Vibrance over global Saturation for portraits & Canon skin tones.")

    # --- Dehaze ---
    if haze_floor > 0.24 and dr_span < 0.65:
        dh = int(round(min(42, (haze_floor - 0.18) * 180)))
        meters["dehaze"] = _advice(dh, "required" if haze_floor > 0.34 else "optional", "Lifted atmospheric haze detected — Dehaze restores depth & distant contrast.")
    else:
        meters["dehaze"] = _advice(0, "skip", "Air looks clear with no haze veil — skip Dehaze to keep shadows clean.")

    # --- Denoise (Luma & Color) tailored to Canon R50 APS-C sensor ---
    high_iso_hint = iso is not None and iso >= 1600
    if luma_noise > 0.032 or (iso is not None and iso >= 3200):
        dn_l = int(round(min(48, max(12, luma_noise * 820))))
        meters["denoise_luma"] = _advice(dn_l, "required", f"Visible sensor grain detected{iso_note} — gentle Luma Denoise cleans shadows without turning waxy.")
    elif luma_noise > 0.020 or high_iso_hint:
        dn_l = int(round(min(26, max(8, luma_noise * 550))))
        meters["denoise_luma"] = _advice(dn_l, "optional", f"Light grain present{iso_note} — optional small touch if zooming in.")
    else:
        meters["denoise_luma"] = _advice(0, "skip", f"Very clean {cam_tag} signal{iso_note} — leave OFF to preserve sharp detail.")

    if chroma_noise > 0.016 or (iso is not None and iso >= 3200):
        dn_c = int(round(min(42, max(12, chroma_noise * 1250))))
        meters["denoise_color"] = _advice(dn_c, "required" if chroma_noise > 0.024 else "optional", f"Color speckle in shadows{iso_note} — Color Denoise removes it with zero sharpness loss.")
    else:
        meters["denoise_color"] = _advice(0, "skip", f"Minimal color noise on {cam_tag}{iso_note} — not required.")

    # --- Detail: Clarity, Structure, Sharpness, Ambiance, Tonal Contrast ---
    if sharp_p95 < 0.14:
        sh_val = int(round(min(32, max(12, (0.18 - sharp_p95) * 260))))
        meters["sharpness"] = _advice(sh_val, "optional", f"{'RAW files lack in-camera sharpening — ' if is_raw else ''}Image looks slightly soft — gentle sharpening restores crispness.")
    else:
        meters["sharpness"] = _advice(0, "skip", "Fine detail is already crisp — skip to avoid crunchy halos.")

    meters["clarity"] = _advice(
        10 if (dr_span < 0.52 and sharp_p95 < 0.22) else 0,
        "optional" if (dr_span < 0.52 and sharp_p95 < 0.22) else "skip",
        "Adds midtone punch — subtle on landscapes/architecture, keep low on portraits." if (dr_span < 0.52 and sharp_p95 < 0.22) else "Skip unless you want extra crisp midtone bite (keep low for flattering skin).",
    )
    meters["structure"] = _advice(0, "skip", "Best for textures (brick, foliage, clouds) — skip on smooth portraits.")
    meters["ambiance"] = _advice(
        12 if dr_span < 0.50 else 0,
        "optional" if dr_span < 0.50 else "skip",
        "Gently balances flat dynamic range — optional." if dr_span < 0.50 else "Balanced dynamic tone — leave at 0 unless experimenting.",
    )
    meters["tonal_low"] = _advice(0, "skip", "Advanced shadow micro-contrast — not required for standard edits.")
    meters["tonal_mid"] = _advice(0, "skip", "Advanced midtone punch — skip unless tuning textures.")
    meters["tonal_high"] = _advice(0, "skip", "Advanced highlight bite — skip on bright skies to avoid halos.")

    # --- Creative / Optional tools (always clearly marked skip/optional) ---
    meters["vignette"] = _advice(0, "skip", "Purely creative — subtle negative vignette draws eyes to center subject.")
    meters["fade"] = _advice(0, "skip", "Creative matte look only — not needed for clean natural photos.")
    meters["bw"] = _advice(0, "skip", "Creative monochrome conversion — leave at 0 for color photos.")
    meters["grain"] = _advice(0, "skip", "Creative film grain — not needed for clean digital R50 photos.")
    meters["grain_size"] = _advice(25, "skip", "Only affects look when Grain > 0.")
    meters["film_preset"] = _advice(0, "skip", "Optional creative film look — leave None for accurate color.")
    meters["straighten"] = _advice(0.0, "skip", "Adjust only if the horizon or vertical lines look tilted.")

    required_keys = [k for k, v in meters.items() if v["required"] == "required"]
    optional_keys = [k for k, v in meters.items() if v["required"] == "optional"]

    summary = (
        f"Start with {', '.join(k.replace('_', ' ').title() for k in required_keys[:3])}."
        if required_keys
        else "Great capture! No urgent fixes needed — only optional tweaks below."
    )

    return {
        "camera_hint": "Canon EOS R50" if is_r50 else ("RAW Capture" if is_raw else "JPEG Capture"),
        "iso": iso,
        "summary": summary,
        "required_count": len(required_keys),
        "optional_count": len(optional_keys),
        "meters": meters,
        "stats": {
            "midtone_pct": round(p50 * 100.0, 1),
            "highlight_clip_pct": round(hi_clip_pct, 2),
            "shadow_clip_pct": round(sh_clip_pct, 2),
            "dynamic_range_pct": round(dr_span * 100.0, 1),
        },
    }
