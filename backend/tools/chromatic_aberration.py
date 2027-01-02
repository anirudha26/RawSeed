"""Chromatic Aberration optical plugin: radial lateral channel shift from center."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from backend.tools.base import ToolSpec


def apply_chromatic_aberration(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Shift opponent color channels radially outward proportional to radius squared."""
    if not isinstance(cfg, dict):
        return rgb
    intensity = max(-100.0, min(100.0, float(cfg.get("intensity", 0.0)))) / 100.0
    if abs(intensity) < 1e-3:
        return rgb
    mode = int(round(float(cfg.get("mode", 0)))) % 3

    h, w = rgb.shape[:2]
    cx = (w - 1) * 0.5
    cy = (h - 1) * 0.5
    norm = max(1.0, max(cx, cy))

    xs = np.arange(w, dtype=np.float32)
    ys = np.arange(h, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    dx = (gx - cx) / norm
    dy = (gy - cy) / norm
    r2 = dx * dx + dy * dy

    # Subtle authentic lateral shift up to ~1.4% of half-edge at corners.
    k = intensity * 0.014

    def _shift(ch: np.ndarray, factor: float) -> np.ndarray:
        mx = gx - (gx - cx) * (factor * r2)
        my = gy - (gy - cy) * (factor * r2)
        return cv2.remap(ch, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    out = np.ascontiguousarray(rgb, dtype=np.float32).copy()
    if mode == 0:
        # Red / Cyan fringing
        out[:, :, 0] = _shift(out[:, :, 0], k)
        out[:, :, 2] = _shift(out[:, :, 2], -k)
    elif mode == 1:
        # Blue / Yellow fringing
        out[:, :, 2] = _shift(out[:, :, 2], k * 1.15)
        out[:, :, 0] = _shift(out[:, :, 0], -k * 0.55)
        out[:, :, 1] = _shift(out[:, :, 1], -k * 0.35)
    else:
        # Green / Magenta fringing
        out[:, :, 1] = _shift(out[:, :, 1], k)
        out[:, :, 0] = _shift(out[:, :, 0], -k * 0.65)
        out[:, :, 2] = _shift(out[:, :, 2], -k * 0.65)

    return np.ascontiguousarray(np.maximum(out, 0.0), dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_chromatic_aberration(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="chromatic_aberration",
    label="Chromatic Aberration",
    category="style",
    group="style",
    order=80.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Shifts radial lens color fringes',
    tip='Remaps color channels outward from frame center across R/C, B/Y, or G/M axes; use subtly for lo-fi vintage glass imperfections.',
    region='edges / colors',
    sample_preset={'enabled': True, 'intensity': 34, 'mode': 0},
)
