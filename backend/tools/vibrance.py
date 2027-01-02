"""Vibrance (skin-tone-aware muted chroma boost) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, luminance


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    vib = value / 100.0
    luma = luminance(rgb)[:, :, None]
    cmax = np.max(rgb, axis=-1)
    cmin = np.min(rgb, axis=-1)
    sat_est = np.where(cmax > 1e-6, (cmax - cmin) / np.maximum(cmax, 1e-6), 0.0)
    weight = 1.0 - np.clip(sat_est, 0.0, 1.0)

    if vib > 0.0:
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        denom = np.maximum(cmax, 1e-6)
        warm = np.clip((r - b) / denom, 0.0, 1.0) * np.clip((r - g) / denom * 4.0, 0.0, 1.0)
        weight = weight * (1.0 - 0.45 * warm)

    gain = 1.0 + vib * 0.75 * weight
    return np.maximum(0.0, luma + (rgb - luma) * gain[:, :, None])


TOOL = ToolSpec(
    key="vibrance",
    label="Vibrance",
    category="color",
    order=60,
    min_val=-100.0,
    max_val=100.0,
    step=1.0,
    ai_hint="gentle chroma boost protecting skin tones",
    apply=apply,
    subtitle='Boosts muted colors gently',
    tip='Increases saturation mostly in under-saturated colors while protecting skin tones; ideal for everyday natural color pop.',
    region='colors',
    sample_preset={'value': 22},
)
