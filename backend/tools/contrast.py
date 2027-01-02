"""Contrast (strictly monotonic perceptual S-curve) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, apply_luma_ratio, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    c = value / 100.0
    old_luma = np.maximum(luminance(rgb), 0.0)
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)
    s_curve = p_clip * p_clip * (3.0 - 2.0 * p_clip)
    p_new = np.where(
        p <= 1.0,
        p + c * 0.42 * (s_curve - p_clip),
        p + c * 0.10 * (p - 1.0),
    )
    p_new = np.maximum(p_new, 0.0)
    return apply_luma_ratio(rgb, old_luma, np.power(p_new, 2.2))


TOOL = ToolSpec(
    key="contrast",
    label="Contrast",
    category="light",
    order=48,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="S-curve midtone contrast",
    apply=apply,
    subtitle='Boosts midtone light separation',
    tip='Applies a monotonic perceptual S-curve around midtones; raise it for punchy depth or lower it for flatter gentle light.',
    region='whole frame',
    sample_preset={'value': 18},
)
