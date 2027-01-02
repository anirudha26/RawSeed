"""Drama style plugin: multi-scale local tone mapping & punchy micro-contrast."""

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


def apply_drama(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply multi-scale local tone mapping with dramatic grit and saturation control."""
    if not isinstance(cfg, dict):
        return rgb
    strength = max(0.0, min(100.0, float(cfg.get("strength", 0.0)))) / 100.0
    if strength < 1e-3:
        return rgb
    sat = max(-100.0, min(100.0, float(cfg.get("saturation", -25.0)))) / 100.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    luma = luminance(srgb)

    longest = max(rgb.shape[0], rgb.shape[1])
    base_macro = gaussian_blur_f32(luma, max(4.0, 0.045 * longest))
    base_mid = gaussian_blur_f32(luma, max(1.5, 0.008 * longest))

    # Compress global dynamic range while boosting medium + fine local detail.
    compressed = np.clip(luma + (0.5 - base_macro) * (0.42 * strength), 0.0, 1.0)
    detail_mid = base_mid - base_macro
    detail_fine = luma - base_mid
    dramatic_luma = np.clip(
        compressed + detail_mid * (0.72 * strength) + detail_fine * (0.85 * strength),
        0.0,
        1.0,
    )

    # Mild gritty toe anchor so blacks remain deep and punchy.
    dramatic_luma = np.clip(
        dramatic_luma - 0.04 * strength * (1.0 - dramatic_luma) * dramatic_luma, 0.0, 1.0
    )

    # Reapply luminance ratio smoothly while keeping hues intact.
    safe_l = np.maximum(luma, 1e-4)
    ratio = np.clip(dramatic_luma / safe_l, 0.0, 4.0)
    out_srgb = np.clip(srgb * ratio[:, :, None], 0.0, 1.0)
    out_srgb = np.clip(srgb * (1.0 - strength) + out_srgb * strength, 0.0, 1.0)

    # Drama naturally benefits from slightly restrained chroma unless lifted.
    new_luma = luminance(out_srgb)[:, :, None]
    sat_gain = max(0.0, 1.0 + sat * 0.85)
    out_srgb = np.clip(new_luma + (out_srgb - new_luma) * sat_gain, 0.0, 1.0)

    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_drama(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="drama",
    label="Drama",
    category="style",
    group="style",
    order=71.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Adds gritty punchy contrast',
    tip='Compresses global dynamic range while boosting multi-scale local detail and deep toe blacks; ideal for moody skies and urban grit.',
    region='whole frame / edges',
    sample_preset={'enabled': True, 'strength': 42, 'saturation': -22},
)
