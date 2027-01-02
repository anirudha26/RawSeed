"""Noir style plugin: moody high-contrast monochrome with crushed blacks & wash."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import (
    ToolSpec,
    apply_radial_vignette_srgb,
    linear_to_srgb,
    s_curve_smooth,
    srgb_to_linear,
)

# (channel weights, s_curve_strength, tint_rgb)
_NOIR_STYLES: dict[int, tuple[tuple[float, float, float], float, tuple[float, float, float]]] = {
    1: ((0.30, 0.58, 0.12), 0.72, (1.00, 1.00, 1.00)),  # Pure Silver Noir
    2: ((0.42, 0.48, 0.10), 0.80, (1.04, 0.99, 0.92)),  # Warm Classic
    3: ((0.22, 0.62, 0.16), 0.68, (0.94, 0.98, 1.04)),  # Cool Slate
    4: ((0.50, 0.42, 0.08), 0.85, (1.02, 0.97, 0.99)),  # Selenium Punch
}


def apply_noir(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply high-contrast film noir monochrome with optional wash and vignette."""
    if not isinstance(cfg, dict):
        return rgb
    style = max(1, min(4, int(round(float(cfg.get("style", 1))))))
    active = bool(cfg.get("active", True))
    if not active:
        return rgb
    bright = max(-50.0, min(50.0, float(cfg.get("brightness", 0.0)))) / 100.0
    wash = max(0.0, min(100.0, float(cfg.get("wash", 0.0)))) / 100.0
    vig = max(0.0, min(100.0, float(cfg.get("vignette", 45.0)))) / 100.0

    weights, curve, tint = _NOIR_STYLES[style]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    wr, wg, wb = weights
    gray = np.clip(wr * srgb[:, :, 0] + wg * srgb[:, :, 1] + wb * srgb[:, :, 2], 0.0, 1.0)
    gray = np.clip(gray + bright * 0.45, 0.0, 1.0)
    gray = s_curve_smooth(gray, curve)
    # Crush extreme toe subtly unless wash lifts the shadows back up.
    gray = np.clip(np.power(gray, 1.12), 0.0, 1.0)
    if wash >= 1e-3:
        gray = gray * (1.0 - 0.28 * wash) + 0.14 * wash

    out_srgb = np.clip(
        np.repeat(gray[:, :, None], 3, axis=2) * np.array(tint, dtype=np.float32)[None, None, :],
        0.0,
        1.0,
    )
    if vig >= 0.01:
        out_srgb = apply_radial_vignette_srgb(out_srgb, vig)

    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_noir(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="noir",
    label="Noir",
    category="style",
    group="style",
    order=77.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='High-contrast moody cinema B&W',
    tip='Pairs 4 darkroom silver-to-selenium monochrome recipes with deep toe crush, contrast curve, wash, and vignette for dramatic low-key scenes.',
    region='shadows / whole frame',
    sample_preset={'enabled': True, 'active': True, 'style': 1, 'brightness': 0, 'wash': 12, 'vignette': 52},
)
