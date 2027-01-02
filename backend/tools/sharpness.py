"""Sharpness (resolution-independent luminance unsharp mask) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, gaussian_blur_f32, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    amount = max(0.0, min(1.0, value / 100.0))
    if amount < 1e-4:
        return rgb

    height, width = rgb.shape[:2]
    longest = max(height, width)

    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)

    sigma = max(0.7, 0.0014 * longest)
    p_blur = gaussian_blur_f32(p_clip, sigma)
    detail = p_clip - p_blur

    # Gentle coring threshold keeps flat skies/shadows from amplifying sensor noise.
    coring = np.clip((np.abs(detail) - 0.004) / 0.012, 0.0, 1.0)
    p_new = np.maximum(0.0, p + amount * 1.45 * detail * coring)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="sharpness",
    label="Sharpness",
    category="detail",
    order=58,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, crisp edge sharpening with noise coring",
    apply=apply,
    subtitle='Crisps up fine edges',
    tip='Runs a luminance unsharp mask with noise coring to tighten optical edge definition; apply lightly as a final detail step.',
    region='edges',
    sample_preset={'value': 30},
)
