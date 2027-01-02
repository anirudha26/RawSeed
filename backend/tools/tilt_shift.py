"""Tilt-Shift Miniature optical plugin: progressive linear focal plane + toy pop.

100% pure mathematical image processing (NumPy / OpenCV). Simulates a tilted
Scheimpflug focus plane with a multi-stage progressive Gaussian blur pyramid
so out-of-focus regions soften naturally with distance, paired with an optional
saturation and micro-contrast boost that evokes painted scale-model miniatures.
"""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

from backend.tools.base import (
    ToolSpec,
    linear_to_srgb,
    luminance,
    srgb_to_linear,
)


def _blur_rgb(arr: np.ndarray, sigma: float) -> np.ndarray:
    """Fast resolution-safe Gaussian blur for 3-channel float32 sRGB arrays."""
    s = max(0.0, float(sigma))
    if s < 0.3:
        return arr
    h, w = arr.shape[:2]
    if s > 5.0 and max(h, w) > 900:
        scale = max(0.125, 4.0 / s)
        sw = max(16, int(round(w * scale)))
        sh = max(16, int(round(h * scale)))
        small = cv2.resize(arr, (sw, sh), interpolation=cv2.INTER_AREA)
        ss = s * scale
        blurred = cv2.GaussianBlur(small, (0, 0), sigmaX=ss, sigmaY=ss, borderType=cv2.BORDER_REFLECT_101)
        return cv2.resize(blurred, (w, h), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(arr, (0, 0), sigmaX=s, sigmaY=s, borderType=cv2.BORDER_REFLECT_101)


def _apply_miniature_pop(srgb: np.ndarray, pop_strength: float) -> np.ndarray:
    """Subtly elevate saturation and S-curve contrast for miniature diorama feel."""
    k = max(0.0, min(1.0, pop_strength))
    if k < 1e-3:
        return srgb
    luma = luminance(srgb)[:, :, None]
    sat_gain = 1.0 + 0.42 * k
    out = luma + (srgb - luma) * sat_gain
    # Gentle midtone S-curve contrast around 0.5 pivot.
    c = 1.0 + 0.24 * k
    out = 0.5 + (out - 0.5) * c
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def apply_tilt_shift(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply progressive tilt-shift focal-band blur and optional miniature pop."""
    if not isinstance(cfg, dict):
        return rgb

    blur_pct = max(0.0, min(100.0, float(cfg.get("blur", 0.0))))
    pop_pct = max(0.0, min(100.0, float(cfg.get("miniature_pop", 0.0))))
    if blur_pct < 0.5 and pop_pct < 0.5:
        return rgb

    position = max(10.0, min(90.0, float(cfg.get("position", 52.0)))) / 100.0
    band = max(5.0, min(55.0, float(cfg.get("band", 22.0)))) / 100.0
    feather = max(8.0, min(100.0, float(cfg.get("feather", 45.0)))) / 100.0
    angle_deg = max(-45.0, min(45.0, float(cfg.get("angle", 0.0))))

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    if pop_pct >= 0.5:
        srgb = _apply_miniature_pop(srgb, pop_pct / 100.0)

    if blur_pct < 0.5:
        return np.ascontiguousarray(srgb_to_linear(srgb) + hdr_excess, dtype=np.float32)

    h, w = srgb.shape[:2]
    longest = max(h, w)
    # Build rotated distance field measured from the focal band center.
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None] - position
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :] - 0.5
    rad = math.radians(angle_deg)
    dist = np.abs(yy * math.cos(rad) + xx * math.sin(rad))

    half_band = band * 0.5
    trans = max(0.03, feather * 0.45)
    t = np.clip((dist - half_band) / trans, 0.0, 1.0)
    # Smoothstep mask: 0 = sharp plane, 1 = deepest defocus.
    depth = t * t * (3.0 - 2.0 * t)

    # 3-level progressive Gaussian pyramid prevents unnatural sharp cutoff lines.
    max_sigma = max(1.0, (blur_pct / 100.0) * 0.016 * longest)
    b1 = _blur_rgb(srgb, max_sigma * 0.32)
    b2 = _blur_rgb(srgb, max_sigma * 0.65)
    b3 = _blur_rgb(srgb, max_sigma)

    # Piecewise linear interpolation across [0, 0.33, 0.66, 1.0] depth levels.
    d3 = depth * 3.0
    w0 = np.clip(1.0 - d3, 0.0, 1.0)[:, :, None]
    w1 = np.clip(1.0 - np.abs(d3 - 1.0), 0.0, 1.0)[:, :, None]
    w2 = np.clip(1.0 - np.abs(d3 - 2.0), 0.0, 1.0)[:, :, None]
    w3 = np.clip(d3 - 2.0, 0.0, 1.0)[:, :, None]

    blended = srgb * w0 + b1 * w1 + b2 * w2 + b3 * w3
    return np.ascontiguousarray(
        srgb_to_linear(np.clip(blended, 0.0, 1.0)) + hdr_excess,
        dtype=np.float32,
    )


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_tilt_shift(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="tilt_shift",
    label="Tilt-Shift",
    category="style",
    group="style",
    order=79.5,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Creates miniature toy-lens blur',
    tip='Applies a rotated 3-level progressive Gaussian focus band plus optional saturation/contrast pop; best on aerial cityscapes and street views.',
    region='edges / whole frame',
    sample_preset={'enabled': True, 'blur': 48, 'position': 52, 'band': 24, 'feather': 42, 'angle': 0, 'miniature_pop': 32},
)
