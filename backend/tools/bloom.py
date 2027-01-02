"""Bloom optical plugin: threshold highlights -> Gaussian blur -> Screen blend."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import (
    ToolSpec,
    gaussian_blur_rgb_f32,
    linear_to_srgb,
    luminance,
    smoothstep,
    srgb_to_linear,
)


def apply_bloom(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Isolate bright highlights, softly blur, and Screen-blend back."""
    if not isinstance(cfg, dict):
        return rgb
    amount = max(0.0, min(100.0, float(cfg.get("amount", 0.0)))) / 100.0
    if amount < 1e-3:
        return rgb
    radius_pct = max(1.0, min(100.0, float(cfg.get("radius", 35.0))))
    threshold_pct = max(0.0, min(100.0, float(cfg.get("threshold", 65.0)))) / 100.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    luma = luminance(srgb)
    # Soft threshold transition avoids banding around specular edges.
    lo = max(0.0, threshold_pct - 0.14)
    hi = min(1.0, threshold_pct + 0.10)
    mask = smoothstep(lo, max(lo + 1e-3, hi), luma)
    highlights = srgb * mask[:, :, None]

    longest = max(rgb.shape[0], rgb.shape[1])
    sigma = max(1.5, (radius_pct / 100.0) * 0.045 * longest)
    glow = gaussian_blur_rgb_f32(highlights, sigma)
    # Slight two-scale halo gives a natural lens veiling glare falloff.
    glow_wide = gaussian_blur_rgb_f32(glow, max(2.0, sigma * 1.8))
    combined = np.clip(0.58 * glow + 0.42 * glow_wide, 0.0, 1.0)

    screened = 1.0 - (1.0 - srgb) * (1.0 - combined)
    out_srgb = np.clip(srgb * (1.0 - amount) + screened * amount, 0.0, 1.0)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_bloom(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="bloom",
    label="Bloom",
    category="style",
    group="style",
    order=81.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Adds soft highlight halo',
    tip='Isolates pixels above a brightness threshold, blurs them softly, and Screen-blends them back; ideal for sunlit windows and dreamy street lamps.',
    region='highlights',
    sample_preset={'enabled': True, 'amount': 40, 'radius': 38, 'threshold': 66},
)
