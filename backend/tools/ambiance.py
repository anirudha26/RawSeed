"""Ambiance (resolution-independent balanced local tone & vibrance) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, gaussian_blur_f32, luminance
from backend.tools.vibrance import apply as apply_vibrance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    amb = value / 100.0
    height, width = rgb.shape[:2]
    longest = max(height, width)

    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)

    sigma = max(2.0, 0.065 * longest)
    p_blur = gaussian_blur_f32(p_clip, sigma)

    midtone_mask = 4.0 * p_clip * (1.0 - p_clip)
    balance = (0.5 - p_blur) * 0.28 * amb * (1.0 - 0.45 * np.abs(2.0 * p_clip - 1.0))
    local = (p_clip - p_blur) * 0.24 * amb * midtone_mask
    p_new = np.maximum(0.0, p + balance + local)

    out = apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))
    return apply_vibrance(out, 18.0 * amb)


TOOL = ToolSpec(
    key="ambiance",
    label="Ambiance",
    category="detail",
    order=50,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="balanced local tone + subtle richness",
    apply=apply,
    subtitle='Balances local light richness',
    tip='Combines gentle local tone mapping with subtle chroma boost; use it to open dull flat scenes without harshness.',
    region='whole frame / colors',
    sample_preset={'value': 24},
)
