"""Vignette (post-crop radial optical falloff) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, smoothstep


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    v = value / 100.0
    height, width = rgb.shape[:2]
    ny = np.linspace(-1.0, 1.0, height, dtype=np.float32)[:, None]
    nx = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :]
    radius = np.sqrt(nx * nx + ny * ny)
    mask = np.power(smoothstep(0.45, 1.38, radius), 1.5)
    stops = v * (1.8 if v < 0.0 else 1.1)
    gain = np.power(2.0, stops * mask)
    return rgb * gain[:, :, None]


TOOL = ToolSpec(
    key="vignette",
    label="Vignette",
    category="detail",
    group="style",
    order=70,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="negative = darker edges, positive = brighter edges",
    apply=apply,
    subtitle='Darkens or brightens corners',
    tip='Adds smooth post-crop radial corner falloff; use negative values to pull viewer attention inward toward your main subject.',
    region='whole frame / edges',
    sample_preset={'value': -32},
)
