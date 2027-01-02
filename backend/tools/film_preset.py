"""Classic analog film tone presets built purely with curves & 3x3 color matrices.

Encoded as integer selector 0..5 so Gemini structured JSON schemas can pick presets:
  0 = None
  1 = Warm Portrait
  2 = Crisp Daylight
  3 = Faded Vintage
  4 = Moody Cinema
  5 = Classic B&W
"""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

PRESET_LABELS: dict[int, str] = {
    0: "None",
    1: "Warm Portrait",
    2: "Crisp Daylight",
    3: "Faded Vintage",
    4: "Moody Cinema",
    5: "Classic B&W",
}


def _s_curve(x: np.ndarray, strength: float) -> np.ndarray:
    """Strictly monotonic smoothstep blend in [0, 1] perceptual sRGB."""
    sc = x * x * (3.0 - 2.0 * x)
    return np.clip(x + strength * (sc - x), 0.0, 1.0)


def _apply_matrix(srgb: np.ndarray, mat: list[list[float]]) -> np.ndarray:
    m = np.array(mat, dtype=np.float32)
    return np.clip(np.einsum("ij,hwj->hwi", m, srgb), 0.0, 1.0)


def _apply_warm_portrait(srgb: np.ndarray) -> np.ndarray:
    # Portra-inspired: soft lifted toe, warm rosy skin midtones, silky highlight shoulder.
    x = 0.02 + srgb * 0.96
    x = _s_curve(x, 0.14)
    x = _apply_matrix(
        x,
        [
            [1.04, 0.02, -0.02],
            [0.01, 1.00, 0.00],
            [-0.03, 0.01, 0.95],
        ],
    )
    # Soft highlight warmth & gentle shoulder roll-off
    x[:, :, 0] = np.clip(x[:, :, 0] + 0.02 * x[:, :, 0] * (1.0 - x[:, :, 0]), 0.0, 1.0)
    return np.clip(x, 0.0, 1.0)


def _apply_crisp_daylight(srgb: np.ndarray) -> np.ndarray:
    # Ektar/Provia-inspired: clean contrast, vibrant skies & natural foliage greens.
    x = _s_curve(srgb, 0.34)
    x = _apply_matrix(
        x,
        [
            [1.06, -0.03, -0.02],
            [-0.02, 1.05, -0.02],
            [-0.02, -0.01, 1.07],
        ],
    )
    return np.clip(x, 0.0, 1.0)


def _apply_faded_vintage(srgb: np.ndarray) -> np.ndarray:
    # Expired Kodak Gold-inspired: matte lifted blacks, warm shadow cast, muted chroma.
    x = 0.07 + srgb * 0.86
    x = _s_curve(x, 0.10)
    luma = (0.2126 * x[:, :, 0] + 0.7152 * x[:, :, 1] + 0.0722 * x[:, :, 2])[:, :, None]
    x = luma + (x - luma) * 0.82
    # Warm-yellow vintage tint in shadows/midtones
    x[:, :, 0] = np.clip(x[:, :, 0] + 0.03 * (1.0 - luma[:, :, 0]), 0.0, 1.0)
    x[:, :, 1] = np.clip(x[:, :, 1] + 0.02 * (1.0 - luma[:, :, 0]), 0.0, 1.0)
    x[:, :, 2] = np.clip(x[:, :, 2] - 0.03 * (1.0 - luma[:, :, 0]), 0.0, 1.0)
    return np.clip(x, 0.0, 1.0)


def _apply_moody_cinema(srgb: np.ndarray) -> np.ndarray:
    # Teal shadows + warm amber highlights with punchy cinematic S-curve.
    x = 0.015 + srgb * 0.97
    x = _s_curve(x, 0.48)
    luma = 0.2126 * x[:, :, 0] + 0.7152 * x[:, :, 1] + 0.0722 * x[:, :, 2]
    sh_mask = np.clip(1.0 - luma * 1.6, 0.0, 1.0)
    hi_mask = np.clip((luma - 0.35) / 0.65, 0.0, 1.0)
    # Cool cyan-teal shadows
    x[:, :, 0] -= 0.045 * sh_mask
    x[:, :, 1] += 0.012 * sh_mask
    x[:, :, 2] += 0.055 * sh_mask
    # Warm amber highlights
    x[:, :, 0] += 0.050 * hi_mask
    x[:, :, 1] += 0.015 * hi_mask
    x[:, :, 2] -= 0.045 * hi_mask
    return np.clip(x, 0.0, 1.0)


def _apply_classic_bw(srgb: np.ndarray) -> np.ndarray:
    # Panchromatic HP5/Tri-X-inspired monochrome with red-weighted sky drama.
    gray = 0.36 * srgb[:, :, 0] + 0.52 * srgb[:, :, 1] + 0.12 * srgb[:, :, 2]
    gray = _s_curve(np.clip(gray, 0.0, 1.0), 0.46)
    gray = np.clip(0.02 + gray * 0.96, 0.0, 1.0)
    return np.repeat(gray[:, :, None], 3, axis=2)


_PRESET_FUNCS = {
    1: _apply_warm_portrait,
    2: _apply_crisp_daylight,
    3: _apply_faded_vintage,
    4: _apply_moody_cinema,
    5: _apply_classic_bw,
}


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    idx = int(round(value))
    fn = _PRESET_FUNCS.get(idx)
    if fn is None:
        return rgb
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    out_srgb = fn(srgb)
    return np.ascontiguousarray(srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="film_preset",
    label="Film Preset",
    category="film",
    group="style",
    order=68,
    min_val=0.0,
    max_val=5.0,
    step=1.0,
    default=0.0,
    active_eps=0.5,
    ai_hint="0=None, 1=Warm Portrait, 2=Crisp Daylight, 3=Faded Vintage, 4=Moody Cinema, 5=Classic B&W",
    apply=apply,
    subtitle='Applies classic film stocks',
    tip='Selects one of 5 analog tone-curve and color-matrix profiles; use it as a fast starting look for Warm Portrait, Cinema, or B&W.',
    region='whole frame / colors',
    sample_preset={'value': 1},
)
