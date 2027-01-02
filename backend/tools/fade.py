"""Fade / Matte (lifted black point for classic film look) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    f = max(0.0, min(1.0, value / 100.0))
    if f < 1e-4:
        return rgb
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    # Lift black point smoothly toward 0.24 while gently easing top contrast.
    lift = 0.24 * f
    out_srgb = lift + srgb * (1.0 - lift * 0.85)
    return np.ascontiguousarray(srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="fade",
    label="Fade",
    category="light",
    order=47,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, lifts blacks for a soft matte film look",
    apply=apply,
    subtitle='Lifts blacks for matte look',
    tip='Raises the black floor smoothly into soft charcoal; use it for vintage, muted, or editorial matte film tones.',
    region='shadows',
    sample_preset={'value': 22},
)
