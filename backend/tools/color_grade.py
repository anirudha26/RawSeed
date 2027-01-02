"""Colour Grade (3-way Shadows / Midtones / Highlights hue & strength) plugin."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.tools.base import (
    LUMA_B,
    LUMA_G,
    LUMA_R,
    ToolSpec,
    linear_to_srgb,
    smoothstep,
    srgb_to_linear,
)


def _hue_to_zero_luma_tint(hue_deg: float) -> np.ndarray:
    """Convert hue angle [0, 360) to a zero-luminance RGB tint vector."""
    h = (hue_deg % 360.0) / 60.0
    c = 1.0
    x = c * (1.0 - abs((h % 2.0) - 1.0))
    if h < 1.0:
        r, g, b = c, x, 0.0
    elif h < 2.0:
        r, g, b = x, c, 0.0
    elif h < 3.0:
        r, g, b = 0.0, c, x
    elif h < 4.0:
        r, g, b = 0.0, x, c
    elif h < 5.0:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    luma = LUMA_R * r + LUMA_G * g + LUMA_B * b
    return np.array([r - luma, g - luma, b - luma], dtype=np.float32)


def apply_color_grade(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply 3-way luminance-preserving color grading in perceptual sRGB."""
    if not isinstance(cfg, dict):
        return rgb

    zones = {}
    any_active = False
    for name in ("shadows", "midtones", "highlights"):
        z = cfg.get(name) or {}
        hue = float(z.get("hue", 0.0)) % 360.0
        strength = max(0.0, min(100.0, float(z.get("strength", 0.0))))
        if not math.isfinite(hue):
            hue = 0.0
        if not math.isfinite(strength):
            strength = 0.0
        zones[name] = (hue, strength)
        if strength >= 0.1:
            any_active = True

    if not any_active:
        return rgb

    balance = max(-100.0, min(100.0, float(cfg.get("balance", 0.0))))
    shift = (balance / 100.0) * 0.22

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma = LUMA_R * srgb[:, :, 0] + LUMA_G * srgb[:, :, 1] + LUMA_B * srgb[:, :, 2]

    w_sh = np.power(smoothstep(0.58 + shift, 0.0, luma), 1.35)
    w_hi = np.power(smoothstep(0.42 + shift, 1.0, luma), 1.35)
    w_mid = np.clip(1.0 - 0.85 * (w_sh + w_hi), 0.0, 1.0)
    # Soft fade near absolute black/white prevents tinted pure white borders.
    end_guard = np.clip(4.0 * luma * (1.0 - luma), 0.15, 1.0)

    tint = np.zeros_like(srgb)
    for name, mask in (("shadows", w_sh), ("midtones", w_mid), ("highlights", w_hi)):
        hue, strength = zones[name]
        if strength >= 0.1:
            vec = _hue_to_zero_luma_tint(hue) * (strength / 100.0 * 0.24)
            tint += (mask * end_guard)[:, :, None] * vec[None, None, :]

    out_srgb = np.clip(srgb + tint, 0.0, 1.0)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="color_grade",
    label="Colour Grade",
    category="color",
    group="refine",
    order=64.0,
    is_scalar=False,
    maskable=True,
    ai_enabled=False,
    apply=apply_color_grade,
    subtitle='Tints shadows, mids, highlights',
    tip='Adds independent hue and strength casts to Shadows, Midtones, and Highlights; use it for classic cinema split-toning.',
    region='colors / shadows / highlights',
    sample_preset={'shadows': {'hue': 212, 'strength': 18}, 'highlights': {'hue': 38, 'strength': 16}},
)
