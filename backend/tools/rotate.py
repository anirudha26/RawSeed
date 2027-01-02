"""Exact lossless 90-degree rotation tool plugin."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import ToolSpec


def sanitize_rotate(params: dict[str, Any]) -> int:
    deg = int(round(float(params.get("value", 0.0)))) % 360
    # Snap strictly to nearest 90-degree quadrant (0, 90, 180, 270 clockwise).
    return (round(deg / 90) * 90) % 360


def apply(rgb: np.ndarray, value: int) -> np.ndarray:
    turns_cw = (int(value) // 90) % 4
    if turns_cw == 0:
        return rgb
    # np.rot90 rotates counter-clockwise, so negate for clockwise convention.
    return np.ascontiguousarray(np.rot90(rgb, k=-turns_cw))


TOOL = ToolSpec(
    key="rotate",
    label="Rotate 90°",
    category="crop",
    group="fix",
    order=25,
    min_val=0.0,
    max_val=270.0,
    step=90.0,
    unit="°",
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    sanitize=sanitize_rotate,
    is_active=lambda v: (int(v) % 360) != 0,
    apply=apply,
    subtitle='Turns frame in right angles',
    tip='Performs exact lossless 90-degree rotations without resampling; use it to orient vertical or sideways camera frames cleanly.',
    region='whole frame',
    sample_preset={'value': 90},
)
