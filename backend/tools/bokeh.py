"""Portrait Bokeh optical plugin: real aperture disc/blade blur + highlight orbs.

100% pure mathematical image processing (NumPy / OpenCV). Uses a circular or
polygonal 7-blade aperture kernel with linear-space highlight boost so out-of-focus
specular lights bloom into creamy bokeh balls, masked by a smooth tap-to-focus
depth falloff (Portrait Oval, Circle, or Tilt-Shift).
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
    smoothstep,
    srgb_to_linear,
)


def _build_aperture_kernel(radius: int, shape: str = "round") -> np.ndarray:
    """Build an antialiased normalized disc or 7-blade iris bokeh PSF kernel."""
    r = max(2, int(radius))
    k = 2 * r + 1
    yy, xx = np.ogrid[-r : r + 1, -r : r + 1]

    if shape == "heptagon":
        # 7-blade cinema aperture polygon using polar cosine distance.
        theta = np.arctan2(yy, xx)
        n = 7.0
        sector = (2.0 * math.pi) / n
        ang = np.mod(theta + math.pi / 2.0 + sector * 0.5, sector) - sector * 0.5
        dist = np.sqrt(xx * xx + yy * yy) * np.cos(ang) / math.cos(sector * 0.5)
        # Soft 1px antialiasing edge + slight outer bright rim like real glass lens.
        mask = np.clip((r - dist) + 0.5, 0.0, 1.0).astype(np.float32)
    else:
        dist = np.sqrt(xx * xx + yy * yy)
        mask = np.clip((r - dist) + 0.5, 0.0, 1.0).astype(np.float32)

    # Subtle spherical-aberration edge lip gives creamy disc definition.
    edge_ring = np.exp(-np.square((dist - (r - 0.8)) / 1.1)).astype(np.float32)
    kernel = mask * (0.90 + 0.16 * edge_ring)
    total = float(kernel.sum())
    if total <= 1e-6:
        kernel[r, r] = 1.0
    else:
        kernel /= total
    return kernel


def _render_bokeh_buffer(
    lin_rgb: np.ndarray,
    blur_strength: float,
    highlight_boost: float,
    aperture: str,
) -> np.ndarray:
    """Compute full-frame aperture-convolved bokeh layer in resolution-safe speed."""
    h, w = lin_rgb.shape[:2]
    longest = max(h, w)
    # Max disc radius ~2.6% of longest edge (~31px at 1200px, creamy DSLR look).
    r_full = max(2, int(round((blur_strength / 100.0) * 0.026 * longest)))

    # Work at reduced resolution when radius is large so 45MP exports stay fast & RAM-safe.
    max_kernel_r = 16
    scale = 1.0
    if r_full > max_kernel_r:
        scale = float(max_kernel_r) / float(r_full)
        sw = max(32, int(round(w * scale)))
        sh = max(32, int(round(h * scale)))
        work = cv2.resize(lin_rgb, (sw, sh), interpolation=cv2.INTER_AREA)
        r_work = max_kernel_r
    else:
        work = lin_rgb
        r_work = r_full

    # Boost specular highlights before convolution so point lights form glowing orbs.
    boost_k = max(0.0, min(1.0, highlight_boost / 100.0))
    if boost_k >= 0.01:
        luma = luminance(np.clip(work, 0.0, 4.0))
        hi = smoothstep(0.42, 0.92, luma)
        gain = 1.0 + boost_k * 2.8 * (hi * hi)
        work_in = work * gain[:, :, None]
    else:
        work_in = work

    kernel = _build_aperture_kernel(r_work, shape=aperture)
    convolved = cv2.filter2D(work_in, cv2.CV_32F, kernel, borderType=cv2.BORDER_REFLECT_101)
    convolved = np.maximum(convolved, 0.0)

    # Gentle highlight roll-off keeps bright bokeh orbs creamy rather than harshly clipped.
    if boost_k >= 0.01:
        convolved = convolved / (1.0 + 0.35 * boost_k * np.maximum(convolved - 0.85, 0.0))

    if scale < 1.0:
        convolved = cv2.resize(convolved, (w, h), interpolation=cv2.INTER_LINEAR)

    return np.ascontiguousarray(convolved, dtype=np.float32)


def _build_depth_mask(
    h: int,
    w: int,
    fx: float,
    fy: float,
    focus_size: float,
    feather: float,
    mode: str,
) -> np.ndarray:
    """Return float32 blur mask in [0, 1] where 0 = sharp subject, 1 = full bokeh."""
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    aspect = w / float(max(1, h))

    # Aspect-corrected coordinates so focus shape feels natural on portrait & landscape.
    dx = (xx - fx) * (aspect if aspect > 1.0 else 1.0)
    dy = (yy - fy) * (1.0 / aspect if aspect < 1.0 else 1.0)

    size_norm = max(0.08, min(0.85, focus_size / 100.0))
    falloff = max(0.06, min(0.75, (feather / 100.0) * 0.52 + 0.05))

    m = (mode or "portrait").lower()
    if m == "tilt":
        dist = np.abs(yy - fy)
        inner = size_norm * 0.35
    elif m == "circle":
        dist = np.sqrt(dx * dx + dy * dy)
        inner = size_norm * 0.48
    else:
        # Portrait Oval: vertically elongated ellipse covering head + shoulders naturally.
        dist = np.sqrt((dx / 0.78) ** 2 + (dy / 1.18) ** 2)
        inner = size_norm * 0.48

    outer = inner + falloff
    mask = smoothstep(inner, max(inner + 1e-3, outer), dist)
    return np.clip(mask, 0.0, 1.0).astype(np.float32)


def apply_bokeh(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply optical portrait bokeh depth-of-field blur around focus point (x, y)."""
    if not isinstance(cfg, dict):
        return rgb
    blur = max(0.0, min(100.0, float(cfg.get("blur", 0.0))))
    if blur < 0.5:
        return rgb

    fx = max(0.0, min(1.0, float(cfg.get("x", 0.5))))
    fy = max(0.0, min(1.0, float(cfg.get("y", 0.42))))
    focus_size = max(10.0, min(85.0, float(cfg.get("focus_size", 38.0))))
    feather = max(5.0, min(100.0, float(cfg.get("feather", 55.0))))
    highlight_boost = max(0.0, min(100.0, float(cfg.get("highlight_bokeh", 50.0))))
    mode = str(cfg.get("mode", "portrait")).lower()
    aperture = str(cfg.get("aperture", "round")).lower()

    lin = np.asarray(rgb, dtype=np.float32)
    h, w = lin.shape[:2]

    bokeh_lin = _render_bokeh_buffer(lin, blur, highlight_boost, aperture)
    mask = _build_depth_mask(h, w, fx, fy, focus_size, feather, mode)

    # Blend in display sRGB perception for smooth natural focus transition edges.
    hdr_excess = np.maximum(lin - 1.0, 0.0)
    base_srgb = linear_to_srgb(np.clip(lin, 0.0, 1.0)).astype(np.float32)
    blur_srgb = linear_to_srgb(np.clip(bokeh_lin, 0.0, 1.0)).astype(np.float32)
    m3 = mask[:, :, None]
    out_srgb = np.clip(base_srgb * (1.0 - m3) + blur_srgb * m3, 0.0, 1.0)

    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_bokeh(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="bokeh",
    label="Bokeh (Portrait)",
    category="style",
    group="style",
    order=78.5,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Softens background with orbs',
    tip='Convolves out-of-focus regions with a round or 7-blade aperture kernel and highlight boost; tap a face to keep subjects sharp with creamy blur.',
    region='edges / highlights',
    sample_preset={'enabled': True, 'blur': 48, 'focus_size': 40, 'feather': 55, 'highlight_bokeh': 65, 'mode': 'portrait', 'aperture': 'round', 'x': 0.5, 'y': 0.42},
)
