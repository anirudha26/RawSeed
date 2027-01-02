"""Clarity (resolution-independent midtone local contrast) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, gaussian_blur_f32, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    cl = value / 100.0
    height, width = rgb.shape[:2]
    longest = max(height, width)

    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)

    sigma = max(1.0, 0.018 * longest)
    p_blur = gaussian_blur_f32(p_clip, sigma)
    detail = p_clip - p_blur
    midtone_mask = 4.0 * p_clip * (1.0 - p_clip)
    p_new = np.maximum(0.0, p + cl * 0.65 * detail * midtone_mask)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="clarity",
    label="Clarity",
    category="detail",
    order=55,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="midtone micro-contrast / punch",
    apply=apply,
    subtitle='Adds midtone punchy depth',
    tip='Applies resolution-independent local contrast around midtones; boost moderately for landscapes or lower slightly to soften portraits.',
    region='edges / whole frame',
    sample_preset={'value': 24},
)
