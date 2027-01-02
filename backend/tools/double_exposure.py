"""Double Exposure tool plugin: affine warp + 7 pure-math blend modes."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

BLEND_MODES = ("normal", "screen", "add", "multiply", "overlay", "lighten", "darken")


def _blend_srgb(base: np.ndarray, top: np.ndarray, mode: str) -> np.ndarray:
    """Evaluate textbook pure-math blend mode in perceptual sRGB [0, 1]."""
    m = mode.lower()
    if m == "screen":
        return 1.0 - (1.0 - base) * (1.0 - top)
    if m == "add":
        return np.clip(base + top, 0.0, 1.0)
    if m == "multiply":
        return base * top
    if m == "overlay":
        return np.where(
            base < 0.5,
            2.0 * base * top,
            1.0 - 2.0 * (1.0 - base) * (1.0 - top),
        )
    if m == "lighten":
        return np.maximum(base, top)
    if m == "darken":
        return np.minimum(base, top)
    return top  # "normal"


def blend_overlay_image(
    base_lin: np.ndarray,
    overlay_lin: np.ndarray,
    *,
    blend_mode: str = "screen",
    opacity: float = 65.0,
    scale: float = 1.0,
    rotation: float = 0.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> np.ndarray:
    """Warp overlay via OpenCV similarity affine transform & blend over base."""
    op = max(0.0, min(1.0, float(opacity) / 100.0))
    if op < 1e-4 or overlay_lin.size == 0:
        return base_lin

    base_h, base_w = base_lin.shape[:2]
    ov_h, ov_w = overlay_lin.shape[:2]

    # Fit overlay to cover base frame at scale=1.0 for resolution parity.
    base_fit = max(base_w / float(ov_w), base_h / float(ov_h))
    total_scale = base_fit * max(0.2, min(3.0, float(scale)))

    # Rotate clockwise to match UI convention.
    mat = cv2.getRotationMatrix2D((ov_w / 2.0, ov_h / 2.0), -float(rotation), total_scale)
    target_cx = base_w / 2.0 + float(offset_x) * base_w
    target_cy = base_h / 2.0 + float(offset_y) * base_h
    mat[0, 2] += target_cx - ov_w / 2.0
    mat[1, 2] += target_cy - ov_h / 2.0

    ov_srgb = linear_to_srgb(np.clip(overlay_lin, 0.0, 1.0)).astype(np.float32)
    warped = cv2.warpAffine(
        ov_srgb,
        mat,
        (base_w, base_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0.0, 0.0, 0.0),
    )
    valid_src = np.ones((ov_h, ov_w), dtype=np.float32)
    valid_mask = cv2.warpAffine(
        valid_src,
        mat,
        (base_w, base_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0.0,
    )
    alpha = np.clip(valid_mask * op, 0.0, 1.0)[:, :, None]

    hdr_excess = np.maximum(base_lin - 1.0, 0.0)
    base_srgb = linear_to_srgb(np.clip(base_lin, 0.0, 1.0)).astype(np.float32)
    blended_srgb = _blend_srgb(base_srgb, np.clip(warped, 0.0, 1.0), blend_mode)
    out_srgb = base_srgb * (1.0 - alpha) + blended_srgb * alpha

    return np.ascontiguousarray(
        srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32
    )


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return rgb


TOOL = ToolSpec(
    key="double_exposure",
    label="Double Exposure",
    category="blend",
    group="style",
    order=67,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Blends two photos together',
    tip='Warps and composites a second uploaded photo using 7 mathematical blend modes; use it for layered creative silhouettes and textures.',
    region='whole frame',
    sample_preset=None,
)
