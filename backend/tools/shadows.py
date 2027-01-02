"""Shadows (lower-tone luminance recovery) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    s = value / 100.0
    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)
    w_sh = np.power(1.0 - p_clip, 2.2) * np.clip(p_clip * 8.0, 0.0, 1.0)
    p_new = np.maximum(0.0, p + s * 0.34 * w_sh)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="shadows",
    label="Shadows",
    category="light",
    order=40,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="positive lifts dark shadow detail",
    apply=apply,
    subtitle='Lifts dark area detail',
    tip='Brightens low luminance tones without blowing out the sky; use it to rescue subjects hidden in shade or backlight.',
    region='shadows',
    sample_preset={'value': 32},
)
