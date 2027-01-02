"""Shared ToolSpec contract and pure-math helpers for RawSeed tool plugins."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
from PIL import Image

# Rec. 709 luminance weights in linear sRGB.
LUMA_R = 0.2126
LUMA_G = 0.7152
LUMA_B = 0.0722


def linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 forward sRGB transfer function on [0, 1] float32."""
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def srgb_to_linear(arr: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 inverse sRGB transfer function on [0, 1] float32."""
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp float to [lo, hi]; non-finite values fall back to 0.0."""
    if not math.isfinite(value):
        return 0.0
    return max(lo, min(hi, float(value)))


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def luminance(rgb: np.ndarray) -> np.ndarray:
    return LUMA_R * rgb[:, :, 0] + LUMA_G * rgb[:, :, 1] + LUMA_B * rgb[:, :, 2]


def apply_luma_ratio(
    rgb: np.ndarray, old_luma: np.ndarray, new_luma: np.ndarray
) -> np.ndarray:
    """Scale RGB proportionally to luminance change while preserving hue."""
    safe_old = np.maximum(old_luma, 1e-6)
    ratio = np.where(old_luma > 1e-6, new_luma / safe_old, 1.0)
    ratio = np.clip(ratio, 0.0, 16.0)
    out = rgb * ratio[:, :, None]
    zero_lift = np.where((old_luma <= 1e-6) & (new_luma > 0.0), new_luma, 0.0)
    if np.any(zero_lift > 0.0):
        out = out + zero_lift[:, :, None]
    return np.maximum(out, 0.0)


def _box_blur_1d(arr: np.ndarray, radius: int, axis: int) -> np.ndarray:
    """Symmetric edge-clamped 1D box blur in O(H*W) via float64 cumsum."""
    if radius <= 0:
        return arr
    pad_spec = [(0, 0), (0, 0)]
    pad_spec[axis] = (radius, radius)
    padded = np.pad(arr, pad_spec, mode="edge")
    win = 2 * radius + 1

    zero_shape = list(padded.shape)
    zero_shape[axis] = 1
    zeros = np.zeros(zero_shape, dtype=np.float64)
    cs = np.concatenate([zeros, np.cumsum(padded, axis=axis, dtype=np.float64)], axis=axis)

    if axis == 1:
        out = (cs[:, win:] - cs[:, :-win]) / float(win)
    else:
        out = (cs[win:, :] - cs[:-win, :]) / float(win)
    return out.astype(np.float32)


def gaussian_blur_f32(plane: np.ndarray, sigma: float) -> np.ndarray:
    """Fast resolution-independent float32 Gaussian approximation (3-pass box blur)."""
    arr = np.ascontiguousarray(plane, dtype=np.float32)
    h, w = arr.shape
    longest = max(h, w)
    eff_sigma = max(0.5, float(sigma))

    if longest > 1200 and eff_sigma > 4.0:
        scale = min(1.0, max(0.125, 4.0 / eff_sigma), 1200.0 / float(longest))
        sw = max(8, int(round(w * scale)))
        sh = max(8, int(round(h * scale)))
        small = np.asarray(
            Image.fromarray(arr, mode="F").resize((sw, sh), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )
        small_blur = gaussian_blur_f32(small, eff_sigma * scale)
        return np.asarray(
            Image.fromarray(small_blur, mode="F").resize((w, h), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )

    w_ideal = math.sqrt((4.0 * eff_sigma * eff_sigma) + 1.0)
    radius = max(1, int(round((w_ideal - 1.0) / 2.0)))
    out = arr
    for _ in range(3):
        out = _box_blur_1d(out, radius, axis=1)
        out = _box_blur_1d(out, radius, axis=0)
    return out


def gaussian_blur_rgb_f32(rgb: np.ndarray, sigma: float) -> np.ndarray:
    """Apply fast resolution-independent Gaussian blur across an RGB float32 array."""
    if sigma < 0.25:
        return rgb
    return np.stack([gaussian_blur_f32(rgb[:, :, c], sigma) for c in range(3)], axis=2)


def s_curve_smooth(x: np.ndarray, strength: float) -> np.ndarray:
    """Strictly monotonic smoothstep S-curve in [0, 1] sRGB."""
    sc = x * x * (3.0 - 2.0 * x)
    return np.clip(x + strength * (sc - x), 0.0, 1.0)


def apply_radial_vignette_srgb(srgb: np.ndarray, strength: float) -> np.ndarray:
    """Apply smooth elliptical corner darkening in sRGB space (strength in [0, 1])."""
    k = max(0.0, min(1.0, float(strength)))
    if k < 1e-4:
        return srgb
    h, w = srgb.shape[:2]
    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    r2 = xx * xx + yy * yy
    mask = smoothstep(0.35, 1.75, r2)
    gain = np.clip(1.0 - 0.78 * k * mask, 0.0, 1.0)[:, :, None]
    return np.clip(srgb * gain, 0.0, 1.0)


def blend_srgb_mode(
    base: np.ndarray, top: np.ndarray, mode: str = "normal", alpha: float | np.ndarray = 1.0
) -> np.ndarray:
    """Composite top sRGB layer over base sRGB layer using standard blend math."""
    m = (mode or "normal").lower()
    if m == "screen":
        blended = 1.0 - (1.0 - base) * (1.0 - top)
    elif m == "multiply":
        blended = base * top
    elif m == "overlay":
        blended = np.where(base <= 0.5, 2.0 * base * top, 1.0 - 2.0 * (1.0 - base) * (1.0 - top))
    elif m == "soft_light":
        blended = (1.0 - 2.0 * top) * (base * base) + 2.0 * top * base
    elif m == "lighten":
        blended = np.maximum(base, top)
    elif m == "darken":
        blended = np.minimum(base, top)
    elif m == "add":
        blended = np.clip(base + top, 0.0, 1.0)
    else:
        blended = top
    a = np.clip(alpha, 0.0, 1.0)
    return np.clip(base * (1.0 - a) + np.clip(blended, 0.0, 1.0) * a, 0.0, 1.0)


def default_scalar_active(value: Any, eps: float = 0.01) -> bool:
    return abs(float(value)) >= eps


@dataclass(frozen=True)
class ToolSpec:
    """Declarative specification and pure-math implementation of one editing tool."""

    key: str
    label: str
    category: str  # "light" | "color" | "detail" | "film" | "crop" | "heal" | "blend"
    order: int | float
    apply: Callable[[np.ndarray, Any], np.ndarray]
    group: str = "refine"  # "refine" | "fix" | "style"
    min_val: float | None = None
    max_val: float | None = None
    step: float | None = None
    default: float = 0.0
    unit: str = ""
    decimals: int = 0
    is_scalar: bool = True
    maskable: bool = True
    ai_enabled: bool = True
    ai_hint: str = ""
    subtitle: str = ""
    tip: str = ""
    region: str = ""
    sample_preset: dict[str, Any] | None = None
    active_eps: float = 0.01
    sanitize: Callable[[dict[str, Any]], Any] | None = None
    is_active: Callable[[Any], bool] | None = None

    def extract_and_clamp(self, params: dict[str, Any]) -> Any:
        if self.sanitize is not None:
            return self.sanitize(params)
        raw = float(params.get("value", self.default))
        lo = self.min_val if self.min_val is not None else -100.0
        hi = self.max_val if self.max_val is not None else 100.0
        return clamp(raw, lo, hi)

    def check_active(self, value: Any) -> bool:
        if self.is_active is not None:
            return self.is_active(value)
        return default_scalar_active(value, eps=self.active_eps)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "category": self.category,
            "group": self.group,
            "order": self.order,
            "min": self.min_val,
            "max": self.max_val,
            "step": self.step,
            "default": self.default,
            "unit": self.unit,
            "decimals": self.decimals,
            "is_scalar": self.is_scalar,
            "maskable": self.maskable,
            "ai_enabled": self.ai_enabled,
            "subtitle": self.subtitle,
            "tip": self.tip,
            "region": self.region,
            "sample_preset": self.sample_preset,
        }
