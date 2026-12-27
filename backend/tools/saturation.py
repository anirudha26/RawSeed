"""Saturation (uniform chroma scaling around luminance) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    sat = value / 100.0
    luma = luminance(rgb)[:, :, None]
    return np.maximum(0.0, luma + (rgb - luma) * (1.0 + sat))


TOOL = ToolSpec(
    key="saturation",
    label="Saturation",
    category="color",
    order=65,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="uniform color intensity (-100 = monochrome)",
    apply=apply,
)
