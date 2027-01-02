"""Highlights (upper-tone HDR-aware recovery) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, luminance, smoothstep


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    h = value / 100.0
    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    w_hi = smoothstep(0.32, 0.98, p)
    scale = 0.85 if h < 0.0 else 0.45
    p_new = p * np.power(2.0, h * scale * w_hi)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="highlights",
    label="Highlights",
    category="light",
    order=42,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="negative recovers bright sky/highlight detail",
    apply=apply,
    subtitle='Recovers bright sky detail',
    tip='Compresses upper luminance tones with HDR awareness; use negative values to restore clouds and bright reflections.',
    region='highlights',
    sample_preset={'value': -35},
)
