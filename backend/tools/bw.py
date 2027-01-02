"""Black & White (smooth Rec. 709 perceptual monochrome) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, luminance, srgb_to_linear


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    mix = max(0.0, min(1.0, value / 100.0))
    if mix < 1e-4:
        return rgb
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    base_srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma_lin = np.maximum(luminance(np.clip(rgb, 0.0, 1.0)), 0.0)
    mono_srgb = linear_to_srgb(luma_lin)[:, :, None]
    out_srgb = base_srgb * (1.0 - mix) + mono_srgb * mix
    return np.ascontiguousarray(srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="bw",
    label="B&W",
    category="color",
    order=66,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, smooth conversion to black & white (100 = full monochrome)",
    apply=apply,
    subtitle='Converts photo to monochrome',
    tip='Desaturates using perceptual Rec. 709 luminance weights; blend partway for muted tones or push to 100 for classic monochrome.',
    region='whole frame / colors',
    sample_preset={'value': 100},
)
