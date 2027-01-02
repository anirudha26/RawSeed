"""Darkroom Black & White plugin: optical color filter presets + contrast + grain."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, s_curve_smooth, srgb_to_linear
from backend.tools.grain import apply_film_grain

# Classic optical glass filter RGB channel weights (sum = 1.0).
_FILTER_WEIGHTS: dict[str, tuple[float, float, float]] = {
    "neutral": (0.2126, 0.7152, 0.0722),
    "red": (0.68, 0.28, 0.04),
    "orange": (0.52, 0.40, 0.08),
    "yellow": (0.36, 0.56, 0.08),
    "green": (0.14, 0.72, 0.14),
}


def apply_bw_darkroom(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Convert to monochrome via glass filter simulation, S-curve contrast, and grain."""
    if not isinstance(cfg, dict):
        return rgb
    flt = str(cfg.get("filter", "neutral")).lower()
    if flt not in _FILTER_WEIGHTS:
        flt = "neutral"
    contrast = max(-100.0, min(100.0, float(cfg.get("contrast", 0.0)))) / 100.0
    grain = max(0.0, min(100.0, float(cfg.get("grain", 0.0))))

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    wr, wg, wb = _FILTER_WEIGHTS[flt]
    gray = np.clip(wr * srgb[:, :, 0] + wg * srgb[:, :, 1] + wb * srgb[:, :, 2], 0.0, 1.0)

    if abs(contrast) >= 1e-3:
        gray = s_curve_smooth(gray, contrast * 0.85)

    out_lin = srgb_to_linear(np.repeat(gray[:, :, None], 3, axis=2)) + hdr_excess
    if grain >= 0.5:
        out_lin = apply_film_grain(out_lin, amount=grain, size=28.0)

    return np.ascontiguousarray(out_lin, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_bw_darkroom(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="bw_darkroom",
    label="Black & White",
    category="style",
    group="style",
    order=74.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Darkroom monochrome with filters',
    tip='Converts to B&W through virtual color filters (Red, Orange, Yellow, Green) plus Contrast and Grain; use Red or Orange to darken blue skies.',
    region='whole frame / colors',
    sample_preset={'enabled': True, 'active': True, 'filter': 'orange', 'contrast': 24, 'grain': 18},
)
