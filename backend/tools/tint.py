"""Tint (green/magenta white balance) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import LUMA_B, LUMA_G, LUMA_R, ToolSpec


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    tint_v = value / 100.0
    g_gain = 2.0 ** (-0.20 * tint_v)
    norm = LUMA_R + LUMA_G * g_gain + LUMA_B
    gains = np.array([1.0 / norm, g_gain / norm, 1.0 / norm], dtype=np.float32)
    return rgb * gains


TOOL = ToolSpec(
    key="tint",
    label="Tint",
    category="color",
    order=15,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="positive = magenta, negative = green",
    apply=apply,
    subtitle='Balances green and magenta',
    tip='Compensates for green or magenta color casts; use it after Temperature to neutralize fluorescent light or skin tones.',
    region='whole frame / colors',
    sample_preset={'value': 10},
)
