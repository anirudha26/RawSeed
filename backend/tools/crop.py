"""Crop (normalized axis-aligned rectangle) tool plugin."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import ToolSpec, clamp


def sanitize_crop(params: dict[str, Any]) -> tuple[float, float, float, float]:
    x = clamp(float(params.get("x", 0.0)), 0.0, 0.95)
    y = clamp(float(params.get("y", 0.0)), 0.0, 0.95)
    w = clamp(float(params.get("w", 1.0)), 0.05, 1.0)
    h = clamp(float(params.get("h", 1.0)), 0.05, 1.0)
    if x + w > 1.0:
        w = max(0.05, 1.0 - x)
    if y + h > 1.0:
        h = max(0.05, 1.0 - y)
    return (x, y, w, h)


def is_active(value: tuple[float, float, float, float]) -> bool:
    x, y, w, h = value
    return x > 1e-4 or y > 1e-4 or w < 0.9999 or h < 0.9999


def apply(rgb: np.ndarray, value: tuple[float, float, float, float]) -> np.ndarray:
    x, y, w, h = value
    height, width = rgb.shape[:2]
    x0 = int(round(x * width))
    y0 = int(round(y * height))
    x1 = min(width, max(x0 + 1, int(round((x + w) * width))))
    y1 = min(height, max(y0 + 1, int(round((y + h) * height))))
    return np.ascontiguousarray(rgb[y0:y1, x0:x1])


TOOL = ToolSpec(
    key="crop",
    label="Crop",
    category="crop",
    group="fix",
    order=35,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    sanitize=sanitize_crop,
    is_active=is_active,
    apply=apply,
    subtitle='Trims frame and ratio',
    tip='Crops to a free or standard aspect ratio while preserving full sensor math; use it to tighten composition or remove distractions.',
    region='whole frame',
    sample_preset={'x': 0.08, 'y': 0.08, 'w': 0.84, 'h': 0.84},
)
