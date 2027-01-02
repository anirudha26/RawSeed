"""HDR-scape style plugin: two-scale local contrast & tone compression."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import (
    ToolSpec,
    gaussian_blur_f32,
    linear_to_srgb,
    luminance,
    srgb_to_linear,
)


def apply_hdr_scape(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Create crisp local HDR-like tonal separation without severe edge halos."""
    if not isinstance(cfg, dict):
        return rgb
    strength = max(0.0, min(100.0, float(cfg.get("strength", 0.0)))) / 100.0
    if strength < 1e-3:
        return rgb
    sat = max(-100.0, min(100.0, float(cfg.get("saturation", 15.0)))) / 100.0
    bright = max(-50.0, min(50.0, float(cfg.get("brightness", 0.0)))) / 100.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma = luminance(srgb)

    longest = max(rgb.shape[0], rgb.shape[1])
    coarse = gaussian_blur_f32(luma, max(4.0, 0.055 * longest))
    fine = gaussian_blur_f32(luma, max(1.2, 0.005 * longest))

    # Soft tanh clamps extreme step edges to avoid ugly HDR ringing halos.
    detail_c = np.tanh((fine - coarse) * 4.0) * 0.25
    detail_f = np.tanh((luma - fine) * 6.0) * 0.16

    # Lift deep shadows and compress bright highlights toward midtone range.
    mapped = luma + (0.48 - coarse) * (0.52 * strength)
    mapped = mapped + (detail_c * 1.15 + detail_f * 0.95) * strength + bright * 0.35
    mapped = np.clip(mapped, 0.0, 1.0)

    safe_l = np.maximum(luma, 1e-4)
    ratio = np.clip(mapped / safe_l, 0.0, 4.5)
    out_srgb = np.clip(srgb * ratio[:, :, None], 0.0, 1.0)

    if abs(sat) >= 1e-3:
        nl = luminance(out_srgb)[:, :, None]
        out_srgb = np.clip(nl + (out_srgb - nl) * max(0.0, 1.0 + sat * 0.9), 0.0, 1.0)

    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_hdr_scape(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="hdr_scape",
    label="HDR-scape",
    category="style",
    group="style",
    order=72.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Expands local tonal detail',
    tip='Uses two-scale local contrast with soft tanh halo suppression to lift shadows and tame highlights for crisp architectural or landscape pop.',
    region='shadows / highlights',
    sample_preset={'enabled': True, 'strength': 38, 'saturation': 16, 'brightness': 0},
)
