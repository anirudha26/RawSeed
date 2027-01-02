"""Anamorphic Lens Flare & Streak optical plugin: cinema horizontal/angled streaks.

100% pure mathematical image processing (NumPy / OpenCV). Isolates compact bright
point highlights above a threshold, convolves them with an elongated anamorphic
exponential streak kernel (optionally angled), applies cinema tinting (Blue,
Amber, or Neutral), and Screen-blends back in linear-safe sRGB space.
"""

from __future__ import annotations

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

_TINT_RGB: dict[str, tuple[float, float, float]] = {
    "blue": (0.28, 0.72, 1.00),
    "amber": (1.00, 0.68, 0.26),
    "neutral": (0.96, 0.97, 1.00),
}


def _build_streak_kernel(half_len: int) -> np.ndarray:
    """Build a crisp 1D horizontal exponential anamorphic diffraction streak kernel."""
    r = max(6, int(half_len))
    x = np.abs(np.arange(-r, r + 1, dtype=np.float32)) / float(r)
    # Sharp bright central streak with long smooth cinema falloff.
    core = np.exp(-2.1 * x) * (1.0 - 0.18 * x)
    # Tiny secondary gaussian glow right around the source.
    glow = 0.32 * np.exp(-np.square(x * 5.0))
    row = (core + glow).astype(np.float32)
    # Slight vertical thickness (5px) so streaks read cleanly without aliasing.
    v = np.array([0.14, 0.62, 1.0, 0.62, 0.14], dtype=np.float32)[:, None]
    kernel = v * row[None, :]
    total = float(kernel.sum())
    if total > 1e-6:
        kernel /= total
    return kernel


def _rotate_image(img: np.ndarray, angle_deg: float) -> np.ndarray:
    if abs(angle_deg) < 0.15:
        return img
    h, w = img.shape[:2]
    mat = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), angle_deg, 1.0)
    return cv2.warpAffine(
        img,
        mat,
        (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0.0,
    )


def apply_anamorphic_flare(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply optical anamorphic horizontal/angled lens flare streaks to highlights."""
    if not isinstance(cfg, dict):
        return rgb
    intensity = max(0.0, min(100.0, float(cfg.get("intensity", 0.0)))) / 100.0
    if intensity < 1e-3:
        return rgb

    stretch = max(10.0, min(100.0, float(cfg.get("stretch", 62.0))))
    threshold = max(0.40, min(0.99, float(cfg.get("threshold", 78.0)) / 100.0))
    angle = max(-35.0, min(35.0, float(cfg.get("angle", 0.0))))
    tint_key = str(cfg.get("tint", "blue")).lower()
    tint = np.array(_TINT_RGB.get(tint_key, _TINT_RGB["blue"]), dtype=np.float32)

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma = luminance(srgb)

    h, w = srgb.shape[:2]
    longest = max(h, w)
    # Isolate bright highlight sources while suppressing broad flat skies.
    hi = smoothstep(max(0.20, threshold - 0.14), min(1.0, threshold + 0.05), luma)
    local_bg = gaussian_blur_f32(luma, max(5.0, 0.045 * longest))
    compact = np.clip((luma - local_bg * 0.55) * 1.9, 0.0, 1.0)
    energy = np.clip(hi * (0.45 + 0.55 * compact), 0.0, 1.0).astype(np.float32)

    # Compute streak on a width-capped work buffer for snappy preview & RAM-safe exports.
    work_max = 640
    scale = min(1.0, float(work_max) / float(longest))
    sw = max(32, int(round(w * scale)))
    sh = max(32, int(round(h * scale)))
    work = cv2.resize(energy, (sw, sh), interpolation=cv2.INTER_AREA) if scale < 1.0 else energy

    if abs(angle) >= 0.15:
        work = _rotate_image(work, -angle)

    half_len = max(8, min(sw, int(round((stretch / 100.0) * 0.55 * sw))))
    kernel = _build_streak_kernel(half_len)
    streak = cv2.filter2D(work, cv2.CV_32F, kernel, borderType=cv2.BORDER_CONSTANT)

    # Add a soft wide secondary halo across the flare line.
    wide = cv2.GaussianBlur(streak, (0, 0), sigmaX=max(2.0, half_len * 0.16), sigmaY=max(1.2, sh * 0.008))
    streak = np.maximum(streak, wide * 0.65)

    if abs(angle) >= 0.15:
        streak = _rotate_image(streak, angle)

    if scale < 1.0:
        streak = cv2.resize(streak, (w, h), interpolation=cv2.INTER_LINEAR)

    # Normalize relative to the detected peak so even compact streetlamps produce crisp cinema streaks.
    peak = float(streak.max())
    if peak > 1e-6:
        energy_peak = float(energy.max())
        norm = streak / peak
        streak = np.clip(norm * energy_peak * intensity * 0.96, 0.0, 1.0)
    else:
        return rgb

    colored = np.clip(streak[:, :, None] * tint[None, None, :], 0.0, 1.0)
    screened = 1.0 - (1.0 - srgb) * (1.0 - colored)
    return np.ascontiguousarray(
        srgb_to_linear(np.clip(screened, 0.0, 1.0)) + hdr_excess,
        dtype=np.float32,
    )


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_anamorphic_flare(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="anamorphic_flare",
    label="Anamorphic Flare",
    category="style",
    group="style",
    order=82.8,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Cinema streaks on bright lights',
    tip='Stretches compact bright highlights along a horizontal or angled exponential diffraction streak in Blue, Amber, or Silver White for cinematic night scenes.',
    region='highlights',
    sample_preset={'enabled': True, 'intensity': 54, 'stretch': 68, 'threshold': 74, 'angle': 0, 'tint': 'blue'},
)
