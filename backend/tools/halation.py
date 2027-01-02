"""Halation optical plugin: analog red-orange glow on high-contrast bright edges."""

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


def apply_halation(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Simulate film emulsion red-orange backscatter around bright contrast edges."""
    if not isinstance(cfg, dict):
        return rgb
    amount = max(0.0, min(100.0, float(cfg.get("amount", 0.0)))) / 100.0
    if amount < 1e-3:
        return rgb
    radius_pct = max(1.0, min(100.0, float(cfg.get("radius", 30.0))))
    warmth = max(0.0, min(100.0, float(cfg.get("warmth", 75.0)))) / 100.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma = luminance(srgb)

    # Gate bright highlights AND high-contrast edges (Sobel magnitude).
    bright = smoothstep(0.62, 0.94, luma)
    gx = cv2.Sobel(luma, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(luma, cv2.CV_32F, 0, 1, ksize=3)
    edge = np.sqrt(gx * gx + gy * gy)
    edge_norm = np.clip(edge * 1.8, 0.0, 1.0)
    seed = np.clip(bright * (0.45 + 0.55 * edge_norm), 0.0, 1.0)

    longest = max(rgb.shape[0], rgb.shape[1])
    sigma_r = max(1.5, (radius_pct / 100.0) * 0.032 * longest)
    sigma_g = max(0.8, sigma_r * 0.52)

    halo_r = gaussian_blur_f32(seed, sigma_r)
    halo_g = gaussian_blur_f32(seed, sigma_g) * (0.58 - 0.28 * warmth)
    halo_b = gaussian_blur_f32(seed, sigma_g * 0.6) * (0.14 * (1.0 - warmth))

    halo = np.stack([halo_r * 2.6, halo_g * 1.6, halo_b * 1.0], axis=2)
    halo = np.clip(halo * amount * 0.95, 0.0, 1.0)

    screened = 1.0 - (1.0 - srgb) * (1.0 - halo)
    return np.ascontiguousarray(srgb_to_linear(np.clip(screened, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_halation(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="halation",
    label="Halation",
    category="style",
    group="style",
    order=82.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Red glow on bright lights',
    tip='Gates bright high-contrast Sobel edges and diffuses a warm red-orange film halo; use it on neon signs, taillights, and night portraits.',
    region='highlights / edges',
    sample_preset={'enabled': True, 'amount': 48, 'radius': 32, 'warmth': 76},
)
