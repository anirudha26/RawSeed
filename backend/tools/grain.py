"""Film Grain (deterministic luminance-weighted analog texture) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    strength = max(0.0, min(1.0, value / 100.0))
    if strength < 1e-4:
        return rgb

    height, width = rgb.shape[:2]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    # Fixed seed ensures consistent grain between preview updates and re-renders.
    rng = np.random.default_rng(198401)
    noise = rng.normal(0.0, 1.0, size=(height, width)).astype(np.float32)

    # Weight grain stronger in midtones, lighter in deep blacks and pure whites.
    luma = 0.2126 * srgb[:, :, 0] + 0.7152 * srgb[:, :, 1] + 0.0722 * srgb[:, :, 2]
    weight = 0.35 + 0.65 * (4.0 * luma * (1.0 - luma))
    grain_layer = noise * weight * (strength * 0.075)

    out_srgb = np.clip(srgb + grain_layer[:, :, None], 0.0, 1.0)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="grain",
    label="Grain",
    category="detail",
    order=72,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, subtle analog film grain texture",
    apply=apply,
)
