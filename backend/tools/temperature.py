"""Temperature (warm/cool white balance) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import LUMA_B, LUMA_G, LUMA_R, ToolSpec


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    temp = value / 100.0
    r_gain = 2.0 ** (0.35 * temp)
    b_gain = 2.0 ** (-0.35 * temp)
    norm = LUMA_R * r_gain + LUMA_G + LUMA_B * b_gain
    gains = np.array([r_gain / norm, 1.0 / norm, b_gain / norm], dtype=np.float32)
    return rgb * gains


TOOL = ToolSpec(
    key="temperature",
    label="Temperature",
    category="color",
    order=10,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="positive = warmer (amber), negative = cooler (blue)",
    apply=apply,
    subtitle='Warms or cools light',
    tip='Shifts white balance toward amber (positive) or blue (negative); use it to match sunlight, shade, or indoor bulbs.',
    region='whole frame / colors',
    sample_preset={'value': 18},
)
