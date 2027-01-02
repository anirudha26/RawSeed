"""Blacks (lower-endpoint tone anchor) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, luminance, smoothstep


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    b = value / 100.0
    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    w_bl = smoothstep(0.40, 0.0, np.clip(p, 0.0, 1.0))
    p_new = np.maximum(0.0, p + b * 0.16 * w_bl)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="blacks",
    label="Blacks",
    category="light",
    order=46,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="negative deepens blacks, positive fades them",
    apply=apply,
    subtitle='Anchors deepest black point',
    tip='Controls the lowest shadow floor; lower it for rich depth and contrast or raise it to open crushed dark regions.',
    region='shadows',
    sample_preset={'value': -14},
)
