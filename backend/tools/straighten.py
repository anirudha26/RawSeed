"""Straighten (rotation with largest inscribed auto-crop) tool plugin."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from backend.tools.base import ToolSpec


def inscribed_crop_size(width: int, height: int, angle_deg: float) -> tuple[int, int]:
    """Largest same-aspect axis-aligned rectangle inside a rotated frame."""
    rad = math.radians(abs(angle_deg))
    if rad < 1e-4:
        return width, height
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    scale_w = width / (width * cos_a + height * sin_a)
    scale_h = height / (width * sin_a + height * cos_a)
    scale = min(scale_w, scale_h)
    crop_w = max(1, min(width, int(math.floor(width * scale)) - 2))
    crop_h = max(1, min(height, int(math.floor(height * scale)) - 2))
    return crop_w, crop_h


def apply(rgb: np.ndarray, angle_deg: float) -> np.ndarray:
    height, width = rgb.shape[:2]
    crop_w, crop_h = inscribed_crop_size(width, height, angle_deg)
    left = (width - crop_w) // 2
    top = (height - crop_h) // 2
    right = left + crop_w
    bottom = top + crop_h

    channels = []
    for ch in range(3):
        plane = Image.fromarray(np.ascontiguousarray(rgb[:, :, ch]), mode="F")
        rotated = plane.rotate(
            -angle_deg, resample=Image.Resampling.BICUBIC, expand=False
        )
        channels.append(np.asarray(rotated.crop((left, top, right, bottom)), dtype=np.float32))
    return np.maximum(np.stack(channels, axis=-1), 0.0)


TOOL = ToolSpec(
    key="straighten",
    label="Straighten",
    category="crop",
    group="fix",
    order=30,
    min_val=-45.0,
    max_val=45.0,
    step=0.1,
    unit="°",
    decimals=1,
    active_eps=0.05,
    maskable=False,
    ai_enabled=True,
    ai_hint="degrees; positive rotates clockwise, negative counter-clockwise",
    apply=apply,
    subtitle='Levels tilted horizon lines',
    tip='Rotates up to ±45° and auto-crops to the largest clean rectangle; use it to level slanted horizons and ocean lines.',
    region='whole frame',
    sample_preset={'value': 3.5},
)
