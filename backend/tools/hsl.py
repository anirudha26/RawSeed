"""Colour (8-channel HSL) tool plugin: Hue, Saturation, Luminance per color band."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, smoothstep, srgb_to_linear

# Ordered hue centers (degrees in [0, 360))
HSL_CHANNELS: tuple[tuple[str, float], ...] = (
    ("red", 0.0),
    ("orange", 30.0),
    ("yellow", 60.0),
    ("green", 120.0),
    ("aqua", 180.0),
    ("blue", 240.0),
    ("purple", 280.0),
    ("magenta", 320.0),
)


def _angular_dist(hue: np.ndarray, center: float) -> np.ndarray:
    diff = np.abs(hue - center) % 360.0
    return np.minimum(diff, 360.0 - diff)


def _band_width(idx: int) -> tuple[float, float]:
    """Return left/right distance to neighboring channel centers for smooth overlap."""
    n = len(HSL_CHANNELS)
    c = HSL_CHANNELS[idx][1]
    prev_c = HSL_CHANNELS[(idx - 1) % n][1]
    next_c = HSL_CHANNELS[(idx + 1) % n][1]
    left = (c - prev_c) % 360.0
    right = (next_c - c) % 360.0
    return max(20.0, left), max(20.0, right)


def apply_hsl(rgb: np.ndarray, channels_cfg: dict[str, Any]) -> np.ndarray:
    """Apply smooth raised-cosine 8-channel HSL adjustments in OpenCV HSV space."""
    if not isinstance(channels_cfg, dict):
        return rgb

    active: list[tuple[int, str, float, float, float]] = []
    for idx, (name, _) in enumerate(HSL_CHANNELS):
        cfg = channels_cfg.get(name) or {}
        dh = max(-100.0, min(100.0, float(cfg.get("h", 0.0))))
        ds = max(-100.0, min(100.0, float(cfg.get("s", 0.0))))
        dl = max(-100.0, min(100.0, float(cfg.get("l", 0.0))))
        if abs(dh) >= 0.1 or abs(ds) >= 0.1 or abs(dl) >= 0.1:
            active.append((idx, name, dh, ds, dl))

    if not active:
        return rgb

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    hsv = cv2.cvtColor(srgb, cv2.COLOR_RGB2HSV)
    hue = hsv[:, :, 0]  # [0, 360) for float32 RGB2HSV in OpenCV
    sat = hsv[:, :, 1]  # [0, 1]
    val = hsv[:, :, 2]  # [0, 1]

    # Protect neutral greys/whites from unintended color shifts.
    chroma_gate = smoothstep(0.02, 0.14, sat)

    hue_shift = np.zeros_like(hue)
    sat_scale = np.ones_like(sat)
    lum_shift = np.zeros_like(val)

    for idx, _, dh, ds, dl in active:
        center = HSL_CHANNELS[idx][1]
        left_w, right_w = _band_width(idx)
        signed = ((hue - center + 180.0) % 360.0) - 180.0
        half_w = np.where(signed < 0.0, left_w, right_w)
        norm = np.clip(np.abs(signed) / half_w, 0.0, 1.0)
        # Raised cosine gives C1-smooth transitions with zero seams.
        w = 0.5 * (1.0 + np.cos(np.pi * norm)) * chroma_gate

        if abs(dh) >= 0.1:
            hue_shift += (dh / 100.0) * 28.0 * w
        if abs(ds) >= 0.1:
            sat_scale *= np.maximum(0.0, 1.0 + (ds / 100.0) * w)
        if abs(dl) >= 0.1:
            lum_shift += (dl / 100.0) * 0.30 * w

    hsv[:, :, 0] = (hue + hue_shift) % 360.0
    hsv[:, :, 1] = np.clip(sat * sat_scale, 0.0, 1.0)
    hsv[:, :, 2] = np.clip(val + lum_shift * np.sqrt(np.clip(val, 0.0, 1.0)), 0.0, 1.0)

    out_srgb = np.clip(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), 0.0, 1.0)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="hsl",
    label="Colour (HSL)",
    category="color",
    group="refine",
    order=62.0,
    is_scalar=False,
    maskable=True,
    ai_enabled=False,
    apply=apply_hsl,
    subtitle='Tunes eight color bands',
    tip='Shifts Hue, Saturation, and Luminance independently for Red through Magenta; use it to tweak skies, foliage, or wardrobe colors precisely.',
    region='colors',
    sample_preset={'blue': {'h': -8, 's': 22, 'l': -10}},
)
