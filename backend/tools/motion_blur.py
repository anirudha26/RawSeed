"""Motion Blur optical plugin: antialiased directional linear PSF convolution."""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

from backend.tools.base import ToolSpec


def _build_linear_kernel(length: int, angle_deg: float) -> np.ndarray:
    k = max(3, int(length) | 1)
    kernel = np.zeros((k, k), dtype=np.float32)
    rad = math.radians(angle_deg)
    cx = (k - 1) * 0.5
    cy = (k - 1) * 0.5
    r = (k - 1) * 0.5
    dx = math.cos(rad) * r
    dy = -math.sin(rad) * r
    p1 = (int(round(cx - dx)), int(round(cy - dy)))
    p2 = (int(round(cx + dx)), int(round(cy + dy)))
    cv2.line(kernel, p1, p2, 1.0, thickness=1, lineType=cv2.LINE_AA)
    total = float(kernel.sum())
    if total <= 1e-6:
        kernel[k // 2, k // 2] = 1.0
    else:
        kernel /= total
    return kernel


def apply_motion_blur(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply directional linear motion blur with resolution-independent distance."""
    if not isinstance(cfg, dict):
        return rgb
    distance = max(0.0, min(100.0, float(cfg.get("distance", 0.0))))
    if distance < 0.5:
        return rgb
    angle = float(cfg.get("angle", 0.0)) % 180.0

    h, w = rgb.shape[:2]
    longest = max(h, w)
    k_full = max(3, int(round((distance / 100.0) * 0.09 * longest)) | 1)

    # Keep large full-res exports snappy & RAM-safe by capping kernel at 45px.
    if k_full > 45:
        scale = 45.0 / float(k_full)
        sw = max(16, int(round(w * scale)))
        sh = max(16, int(round(h * scale)))
        small = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA)
        kernel = _build_linear_kernel(45, angle)
        blurred = cv2.filter2D(small, cv2.CV_32F, kernel, borderType=cv2.BORDER_REFLECT_101)
        out = cv2.resize(blurred, (w, h), interpolation=cv2.INTER_LINEAR)
        return np.ascontiguousarray(np.maximum(out, 0.0), dtype=np.float32)

    kernel = _build_linear_kernel(k_full, angle)
    out = cv2.filter2D(rgb, cv2.CV_32F, kernel, borderType=cv2.BORDER_REFLECT_101)
    return np.ascontiguousarray(np.maximum(out, 0.0), dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_motion_blur(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="motion_blur",
    label="Motion Blur",
    category="style",
    group="style",
    order=79.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Adds directional speed streaks',
    tip='Convolves the image along an angled antialiased linear kernel; use it to convey panning energy or dynamic movement in still shots.',
    region='edges / whole frame',
    sample_preset={'enabled': True, 'angle': 0, 'distance': 26},
)
