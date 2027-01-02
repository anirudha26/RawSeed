"""Retrolux style plugin: retro color cast + directional gradient light leaks."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.tools.base import (
    ToolSpec,
    linear_to_srgb,
    luminance,
    s_curve_smooth,
    smoothstep,
    srgb_to_linear,
)

# (leak_color_a, leak_color_b, matrix_diag_tint)
_LEAK_STYLES: dict[int, tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = {
    1: ((1.00, 0.36, 0.08), (1.00, 0.72, 0.25), (1.03, 1.00, 0.94)),  # Solar Flare
    2: ((0.96, 0.16, 0.32), (1.00, 0.56, 0.18), (1.04, 0.97, 0.95)),  # Crimson Burn
    3: ((0.22, 0.78, 0.85), (0.98, 0.42, 0.62), (0.95, 1.02, 1.05)),  # Cyan / Pink
    4: ((0.98, 0.76, 0.22), (0.45, 0.85, 0.55), (1.02, 1.03, 0.91)),  # Golden Fade
}


def apply_retrolux(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply retro color grading with customizable directional gradient light leak."""
    if not isinstance(cfg, dict):
        return rgb
    style = max(1, min(4, int(round(float(cfg.get("style", 1))))))
    leak_str = max(0.0, min(100.0, float(cfg.get("leak_strength", 0.0)))) / 100.0
    leak_angle = float(cfg.get("leak_angle", 35.0))
    contrast = max(-100.0, min(100.0, float(cfg.get("contrast", 0.0)))) / 100.0
    sat = max(-100.0, min(100.0, float(cfg.get("saturation", 0.0)))) / 100.0

    if leak_str < 1e-3 and abs(contrast) < 1e-3 and abs(sat) < 1e-3:
        return rgb

    col_a, col_b, gain = _LEAK_STYLES[style]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    out = np.clip(srgb * np.array(gain, dtype=np.float32)[None, None, :], 0.0, 1.0)
    if abs(contrast) >= 1e-3:
        out = s_curve_smooth(out, contrast * 0.65)
    if abs(sat) >= 1e-3:
        luma = luminance(out)[:, :, None]
        out = np.clip(luma + (out - luma) * max(0.0, 1.0 + sat * 0.85), 0.0, 1.0)

    if leak_str >= 1e-3:
        h, w = rgb.shape[:2]
        yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
        rad = math.radians(leak_angle)
        proj = xx * math.cos(rad) + yy * math.sin(rad)
        edge_grad = smoothstep(0.05, 1.15, proj)

        # Secondary soft streak creates organic lens light-leak variation.
        perp = -xx * math.sin(rad) + yy * math.cos(rad)
        band = np.exp(-np.square((perp - 0.15) / 0.72))
        leak_mask = np.clip(edge_grad * (0.45 + 0.55 * band), 0.0, 1.0)[:, :, None]

        mix_t = np.clip((perp + 1.0) * 0.5, 0.0, 1.0)[:, :, None]
        ca = np.array(col_a, dtype=np.float32)[None, None, :]
        cb = np.array(col_b, dtype=np.float32)[None, None, :]
        leak_rgb = np.clip((ca * (1.0 - mix_t) + cb * mix_t) * leak_mask * leak_str * 0.88, 0.0, 1.0)
        out = np.clip(1.0 - (1.0 - out) * (1.0 - leak_rgb), 0.0, 1.0)

    return np.ascontiguousarray(srgb_to_linear(out) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_retrolux(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="retrolux",
    label="Retrolux",
    category="style",
    group="style",
    order=76.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Retro cast and light leaks',
    tip='Applies vintage S-curves, diagonal tinted color matrices, and procedural gradient light leaks; use it for spontaneous analog camera character.',
    region='whole frame / highlights',
    sample_preset={'enabled': True, 'style': 1, 'leak_strength': 45, 'leak_angle': 32, 'contrast': 14, 'saturation': -8},
)
