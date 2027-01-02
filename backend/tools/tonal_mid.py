"""Tonal Contrast — Mid (midtone micro-contrast) plugin + shared single-pass helper."""

from __future__ import annotations

import numpy as np

from backend.tools.base import (
    ToolSpec,
    apply_luma_ratio,
    gaussian_blur_f32,
    luminance,
    smoothstep,
)


def apply_tonal_contrast_combined(
    rgb: np.ndarray, low: float = 0.0, mid: float = 0.0, high: float = 0.0
) -> np.ndarray:
    """Apply Low, Mid, and High local tonal contrast in a single blur pass."""
    l_v = low / 100.0
    m_v = mid / 100.0
    h_v = high / 100.0
    if abs(l_v) < 1e-4 and abs(m_v) < 1e-4 and abs(h_v) < 1e-4:
        return rgb

    height, width = rgb.shape[:2]
    longest = max(height, width)

    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)

    sigma = max(1.0, 0.012 * longest)
    detail = p_clip - gaussian_blur_f32(p_clip, sigma)

    delta = np.zeros_like(p)
    if abs(l_v) >= 1e-4:
        w_low = smoothstep(0.45, 0.0, p_clip)
        delta += l_v * 0.85 * detail * w_low
    if abs(m_v) >= 1e-4:
        w_mid = 4.0 * p_clip * (1.0 - p_clip)
        delta += m_v * 0.85 * detail * w_mid
    if abs(h_v) >= 1e-4:
        w_hi = smoothstep(0.55, 1.0, p_clip)
        delta += h_v * 0.85 * detail * w_hi

    p_new = np.maximum(0.0, p + delta)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return apply_tonal_contrast_combined(rgb, low=0.0, mid=value, high=0.0)


TOOL = ToolSpec(
    key="tonal_mid",
    label="Mid Contrast",
    category="detail",
    group="refine",
    order=54.5,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="local micro-contrast in midtones",
    apply=apply,
    subtitle='Punches up midtone detail',
    tip='Adjusts local micro-contrast strictly across middle brightness values; use it to give foliage, clothing, and stone more bite.',
    region='edges / whole frame',
    sample_preset={'value': 22},
)
