"""Tonal Contrast — Low (shadow micro-contrast) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec
from backend.tools.tonal_mid import apply_tonal_contrast_combined


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return apply_tonal_contrast_combined(rgb, low=value, mid=0.0, high=0.0)


TOOL = ToolSpec(
    key="tonal_low",
    label="Low Contrast",
    category="detail",
    group="refine",
    order=54.0,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="local micro-contrast in dark/shadow tones",
    apply=apply,
    subtitle='Shapes shadow micro-contrast',
    tip='Adjusts local edge contrast selectively inside dark tones; use it to add or soften grit in deep shadow textures.',
    region='shadows / edges',
    sample_preset={'value': 25},
)
