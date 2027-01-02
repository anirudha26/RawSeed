"""Tonal Contrast — High (highlight micro-contrast) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec
from backend.tools.tonal_mid import apply_tonal_contrast_combined


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return apply_tonal_contrast_combined(rgb, low=0.0, mid=0.0, high=value)


TOOL = ToolSpec(
    key="tonal_high",
    label="High Contrast",
    category="detail",
    group="refine",
    order=55.2,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="local micro-contrast in bright/highlight tones",
    apply=apply,
    subtitle='Shapes bright area micro-contrast',
    tip='Adjusts local edge contrast inside highlights; raise it to etch cloud texture or lower it to keep bright skin smooth.',
    region='highlights / edges',
    sample_preset={'value': 20},
)
