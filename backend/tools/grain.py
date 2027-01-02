"""Organic Grainy Film plugin (luminance + subtle correlated dye-cloud chroma).

Resolution-independent clump size controlled by grain_size (1..100).
"""

from __future__ import annotations

import cv2
import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear


def apply_film_grain(
    rgb: np.ndarray, amount: float, size: float = 25.0
) -> np.ndarray:
    """Apply deterministic organic silver-halide/dye film grain."""
    strength = max(0.0, min(1.0, float(amount) / 100.0))
    if strength < 1e-4:
        return rgb

    sz = max(1.0, min(100.0, float(size)))
    height, width = rgb.shape[:2]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    # Resolution-independent clump scaling relative to a 1200px reference frame.
    # Low size (~1-20) -> crisp ISO 400 grain; high size (~70-100) -> coarse 3200 clumps.
    clump_factor = 1.0 + ((sz - 1.0) / 99.0) * 3.2
    ref_scale = max(1.0, max(height, width) / 1200.0) * clump_factor
    gh = max(16, int(round(height / ref_scale)))
    gw = max(16, int(round(width / ref_scale)))

    rng = np.random.default_rng(198401)
    luma_noise = rng.normal(0.0, 1.0, size=(gh, gw)).astype(np.float32)
    # Subtle correlated chroma noise mimics analog dye clouds without RGB confetti.
    chroma_r = rng.normal(0.0, 0.14, size=(gh, gw)).astype(np.float32)
    chroma_b = rng.normal(0.0, 0.16, size=(gh, gw)).astype(np.float32)
    chroma_g = -0.35 * (chroma_r + chroma_b)

    grain_small = np.stack(
        [luma_noise + chroma_r, luma_noise + chroma_g, luma_noise + chroma_b],
        axis=-1,
    )

    if (gh, gw) != (height, width):
        grain_rgb = cv2.resize(
            grain_small, (width, height), interpolation=cv2.INTER_CUBIC
        )
    else:
        grain_rgb = grain_small

    # Mild softening keeps grain organic rather than harshly digital.
    grain_rgb = cv2.GaussianBlur(grain_rgb, (3, 3), sigmaX=0.55, sigmaY=0.55)

    # Film density curve: peaks in lower midtones/shadows, tapers in specular whites.
    luma = 0.2126 * srgb[:, :, 0] + 0.7152 * srgb[:, :, 1] + 0.0722 * srgb[:, :, 2]
    density = 0.24 + 0.76 * np.exp(-np.square((luma - 0.38) / 0.33))
    amp = strength * 0.095

    out_srgb = np.clip(srgb + grain_rgb * (density * amp)[:, :, None], 0.0, 1.0)
    return np.ascontiguousarray(
        srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32
    )


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return apply_film_grain(rgb, amount=value, size=25.0)


TOOL = ToolSpec(
    key="grain",
    label="Grain",
    category="film",
    group="style",
    order=72,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, organic luminance & subtle color film grain amount",
    apply=apply,
    subtitle='Adds organic film grain',
    tip='Generates luminance grain with subtle correlated dye-cloud chroma in NumPy; use it to add analog warmth or unify digital noise.',
    region='whole frame',
    sample_preset={'value': 28},
)
