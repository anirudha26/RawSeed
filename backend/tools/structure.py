"""Structure / Texture (fine high-frequency detail enhancer) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, gaussian_blur_f32, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    st = value / 100.0
    height, width = rgb.shape[:2]
    longest = max(height, width)

    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)

    # Finer radius than Clarity to target crisp surface texture / soften skin (<0).
    sigma = max(0.8, 0.005 * longest)
    p_blur = gaussian_blur_f32(p_clip, sigma)
    detail = p_clip - p_blur
    edge_guard = 1.0 - 0.5 * np.power(np.abs(2.0 * p_clip - 1.0), 2.0)
    p_new = np.maximum(0.0, p + st * 0.85 * detail * edge_guard)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="structure",
    label="Structure",
    category="detail",
    order=56,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="fine texture detail (negative softens skin/texture)",
    apply=apply,
    subtitle='Brings out surface textures',
    tip='Amplifies fine high-frequency texture details across surfaces; use positive values for rock or fabric and negative values to smooth skin.',
    region='edges',
    sample_preset={'value': 28},
)
