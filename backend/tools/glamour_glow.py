"""Glamour Glow optical plugin: dreamy highlight diffusion with warmth & saturation."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import (
    ToolSpec,
    gaussian_blur_rgb_f32,
    linear_to_srgb,
    luminance,
    srgb_to_linear,
)


def apply_glamour_glow(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply soft dreamy highlight diffusion with adjustable warmth and saturation."""
    if not isinstance(cfg, dict):
        return rgb
    glow = max(0.0, min(100.0, float(cfg.get("glow", 0.0)))) / 100.0
    if glow < 1e-3:
        return rgb
    warmth = max(-100.0, min(100.0, float(cfg.get("warmth", 0.0)))) / 100.0
    sat = max(-100.0, min(100.0, float(cfg.get("saturation", 0.0)))) / 100.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    longest = max(rgb.shape[0], rgb.shape[1])
    sigma = max(2.0, (0.012 + 0.028 * glow) * longest)
    soft = gaussian_blur_rgb_f32(srgb, sigma)

    # Classic Orton/Pro-Mist feel: blend soft diffusion via weighted Screen + normal haze.
    screen = 1.0 - (1.0 - srgb) * (1.0 - soft * 0.92)
    diffused = srgb * (1.0 - 0.58 * glow) + (0.62 * screen + 0.38 * soft) * (0.58 * glow)

    # Gentle highlight-weighted warmth shift.
    if abs(warmth) >= 1e-3:
        luma = luminance(diffused)
        wmask = np.clip(0.35 + 0.65 * luma, 0.0, 1.0)
        diffused[:, :, 0] = np.clip(diffused[:, :, 0] + 0.08 * warmth * wmask, 0.0, 1.0)
        diffused[:, :, 1] = np.clip(diffused[:, :, 1] + 0.02 * warmth * wmask, 0.0, 1.0)
        diffused[:, :, 2] = np.clip(diffused[:, :, 2] - 0.08 * warmth * wmask, 0.0, 1.0)

    if abs(sat) >= 1e-3:
        luma = luminance(diffused)[:, :, None]
        diffused = np.clip(luma + (diffused - luma) * (1.0 + 0.65 * sat), 0.0, 1.0)

    return np.ascontiguousarray(srgb_to_linear(np.clip(diffused, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_glamour_glow(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="glamour_glow",
    label="Glamour Glow",
    category="style",
    group="style",
    order=83.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Dreamy warm soft diffusion',
    tip='Blends an Orton/Pro-Mist style highlight haze with adjustable warmth and saturation; ideal for flattering backlit portraits and weddings.',
    region='highlights / whole frame',
    sample_preset={'enabled': True, 'glow': 38, 'warmth': 20, 'saturation': 8},
)
