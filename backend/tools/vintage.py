"""Vintage style plugin: faded tone curves, analog matrices, and vignette."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import (
    ToolSpec,
    apply_radial_vignette_srgb,
    linear_to_srgb,
    luminance,
    s_curve_smooth,
    srgb_to_linear,
)

# 5 procedural analog matrices + faded toe/shoulder definitions.
_STYLES: dict[int, tuple[float, float, list[list[float]], tuple[float, float, float]]] = {
    # (toe_lift, s_curve, 3x3 matrix, shadow_rgb_tint)
    1: (0.06, 0.16, [[1.04, 0.03, -0.02], [0.01, 1.00, 0.00], [-0.04, 0.02, 0.90]], (0.04, 0.02, -0.03)),  # Warm Amber
    2: (0.08, 0.10, [[0.96, 0.04, 0.02], [0.00, 1.02, 0.02], [-0.02, 0.05, 0.98]], (-0.02, 0.03, 0.02)),   # Cool Teal
    3: (0.05, 0.24, [[1.02, 0.04, -0.03], [0.02, 1.04, -0.04], [-0.05, 0.02, 0.86]], (0.02, 0.03, -0.04)), # Olive Gold
    4: (0.09, 0.08, [[1.06, 0.02, 0.01], [0.00, 0.96, 0.01], [0.02, 0.01, 0.95]], (0.04, -0.01, 0.02)),   # Rose Fade
    5: (0.07, 0.20, [[0.98, 0.02, 0.03], [-0.01, 0.97, 0.05], [0.03, 0.02, 1.05]], (-0.01, 0.00, 0.05)),  # Matte Blue
}


def apply_vintage(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply procedural faded film look with matrix, curve, saturation, and vignette."""
    if not isinstance(cfg, dict):
        return rgb
    strength = max(0.0, min(100.0, float(cfg.get("strength", 0.0)))) / 100.0
    if strength < 1e-3:
        return rgb
    style = max(1, min(5, int(round(float(cfg.get("style", 1))))))
    vig = max(0.0, min(100.0, float(cfg.get("vignette", 25.0)))) / 100.0
    sat = max(-100.0, min(100.0, float(cfg.get("saturation", -15.0)))) / 100.0

    toe, curve, mat, tint = _STYLES[style]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    styled = toe + srgb * (1.0 - toe * 1.45)
    styled = s_curve_smooth(np.clip(styled, 0.0, 1.0), curve)
    m = np.array(mat, dtype=np.float32)
    styled = np.clip(np.einsum("ij,hwj->hwi", m, styled), 0.0, 1.0)

    luma = luminance(styled)
    sh = np.clip(1.0 - luma * 1.4, 0.0, 1.0)
    styled[:, :, 0] += tint[0] * sh
    styled[:, :, 1] += tint[1] * sh
    styled[:, :, 2] += tint[2] * sh
    styled = np.clip(styled, 0.0, 1.0)

    out_srgb = np.clip(srgb * (1.0 - strength) + styled * strength, 0.0, 1.0)
    nl = luminance(out_srgb)[:, :, None]
    out_srgb = np.clip(nl + (out_srgb - nl) * max(0.0, 1.0 + sat * 0.85), 0.0, 1.0)
    if vig >= 0.01:
        out_srgb = apply_radial_vignette_srgb(out_srgb, vig * strength)

    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_vintage(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="vintage",
    label="Vintage",
    category="style",
    group="style",
    order=75.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Faded retro color tones',
    tip='Combines lifted toe curves, 5 analog 3x3 color matrices, shadow tinting, and vignette; use it for nostalgic sun-faded print aesthetics.',
    region='whole frame / colors',
    sample_preset={'enabled': True, 'style': 1, 'strength': 55, 'vignette': 28, 'saturation': -16},
)
