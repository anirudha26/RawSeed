"""Whites (upper-endpoint tone anchor) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, luminance, smoothstep


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    w = value / 100.0
    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    w_wh = smoothstep(0.55, 1.0, np.clip(p, 0.0, 1.0))
    p_new = p * np.power(2.0, w * 0.60 * w_wh)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="whites",
    label="Whites",
    category="light",
    order=44,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="shifts white point / brightest tones",
    apply=apply,
    subtitle='Sets brightest white point',
    tip='Anchors the top end of the tonal range; raise it slightly for crisp sparkle or pull it down to prevent clipped whites.',
    region='highlights',
    sample_preset={'value': 16},
)
