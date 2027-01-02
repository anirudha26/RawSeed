"""Exact lossless horizontal and vertical flip tool plugin."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import ToolSpec


def sanitize_flip(params: dict[str, Any]) -> tuple[bool, bool]:
    h = bool(round(float(params.get("h", 0))))
    v = bool(round(float(params.get("v", 0))))
    return (h, v)


def apply(rgb: np.ndarray, value: tuple[bool, bool]) -> np.ndarray:
    flip_h, flip_v = value
    out = rgb
    if flip_h:
        out = out[:, ::-1, :]
    if flip_v:
        out = out[::-1, :, :]
    if flip_h or flip_v:
        return np.ascontiguousarray(out)
    return out


TOOL = ToolSpec(
    key="flip",
    label="Flip",
    category="crop",
    group="fix",
    order=26,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    sanitize=sanitize_flip,
    is_active=lambda v: bool(v[0] or v[1]),
    apply=apply,
    subtitle='Mirrors image across axes',
    tip='Flips pixels losslessly horizontally or vertically; use it to correct mirrored reflections or re-balance subject direction.',
    region='whole frame',
    sample_preset={'h': True, 'v': False},
)
