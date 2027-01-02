"""Starburst / Sunburst optical diffraction plugin: 4/6/8-point aperture rays.

100% pure mathematical image processing (NumPy / OpenCV). Detects compact bright
point highlights (streetlamps, sun through trees) and convolves them with an
analytically tapered polygonal diffraction-spike kernel, Screen-blended back.
"""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

from backend.tools.base import (
    ToolSpec,
    gaussian_blur_f32,
    linear_to_srgb,
    luminance,
    smoothstep,
    srgb_to_linear,
)


def _build_star_kernel(radius: int, points: int, angle_deg: float) -> np.ndarray:
    """Build a crisp, radially tapered N-point diffraction ray kernel."""
    r = max(5, int(radius))
    k = 2 * r + 1
    kernel = np.zeros((k, k), dtype=np.float32)
    cx = float(r)
    cy = float(r)
    n_rays = max(4, int(points))
    step_deg = 360.0 / float(n_rays)

    for i in range(n_rays):
        rad = math.radians(angle_deg + i * step_deg)
        dx = math.cos(rad)
        dy = -math.sin(rad)
        # Draw tapered segments so spikes fade cleanly to 0 at tip (no abrupt cutoff).
        for seg in range(1, r + 1):
            t = seg / float(r)
            w = float(math.exp(-3.1 * t) * (1.0 - t * 0.35))
            x = int(round(cx + dx * seg))
            y = int(round(cy + dy * seg))
            if 0 <= x < k and 0 <= y < k:
                kernel[y, x] = max(kernel[y, x], w)

    # Tiny soft center core blends rays seamlessly into the light source.
    kernel[r, r] = 0.85
    kernel = cv2.GaussianBlur(kernel, (3, 3), sigmaX=0.65)
    total = float(kernel.sum())
    if total > 1e-6:
        kernel /= total
    return kernel


def apply_starburst(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Add crisp optical aperture diffraction rays around bright point lights."""
    if not isinstance(cfg, dict):
        return rgb
    intensity = max(0.0, min(100.0, float(cfg.get("intensity", 0.0)))) / 100.0
    if intensity < 1e-3:
        return rgb
    points = int(round(float(cfg.get("points", 6))))
    if points not in (4, 6, 8):
        points = 6
    length_pct = max(10.0, min(100.0, float(cfg.get("length", 48.0))))
    threshold = max(0.40, min(0.99, float(cfg.get("threshold", 82.0)) / 100.0))
    angle = float(cfg.get("angle", 15.0)) % 90.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma = luminance(srgb)

    # Isolate compact bright point lights (soft difference from wide mean avoids foggy skies).
    hi = smoothstep(max(0.2, threshold - 0.12), min(1.0, threshold + 0.04), luma)
    longest = max(rgb.shape[0], rgb.shape[1])
    local_bg = gaussian_blur_f32(luma, max(4.0, 0.04 * longest))
    compact = np.clip((luma - local_bg * 0.65) * 1.8, 0.0, 1.0)
    spark = srgb * np.clip(hi * (0.4 + 0.6 * compact), 0.0, 1.0)[:, :, None]

    # Work at capped kernel radius for snappy previews and RAM-safe 45MP exports.
    r_full = max(6, int(round((length_pct / 100.0) * 0.08 * longest)))
    max_r = 28
    if r_full > max_r:
        sc = float(max_r) / float(r_full)
        sw = max(32, int(round(rgb.shape[1] * sc)))
        sh = max(32, int(round(rgb.shape[0] * sc)))
        work = cv2.resize(spark, (sw, sh), interpolation=cv2.INTER_AREA)
        kernel = _build_star_kernel(max_r, points, angle)
        rays = cv2.filter2D(work, cv2.CV_32F, kernel, borderType=cv2.BORDER_CONSTANT)
        rays = cv2.resize(rays, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
    else:
        kernel = _build_star_kernel(r_full, points, angle)
        rays = cv2.filter2D(spark, cv2.CV_32F, kernel, borderType=cv2.BORDER_CONSTANT)

    # Boost peak spike visibility so thin optical rays shimmer naturally.
    rays = np.clip(rays * (intensity * 4.8), 0.0, 1.0)
    screened = 1.0 - (1.0 - srgb) * (1.0 - rays)
    return np.ascontiguousarray(srgb_to_linear(np.clip(screened, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_starburst(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="starburst",
    label="Starburst",
    category="style",
    group="style",
    order=82.5,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Adds diffraction light rays',
    tip='Detects compact point highlights and convolves them with a tapered 4/6/8-point aperture spike kernel; ideal for streetlamps and peeking sun.',
    region='highlights / edges',
    sample_preset={'enabled': True, 'intensity': 52, 'points': 6, 'length': 48, 'threshold': 80, 'angle': 15},
)
