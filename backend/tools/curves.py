"""Curves tool plugin: Fritsch-Carlson monotone cubic Hermite spline + 4096 LUT.

Guaranteed zero overshoot between control points across RGB, Red, Green, and Blue.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

LUT_SIZE = 4096
CURVE_CHANNELS = ("rgb", "r", "g", "b")


def _clean_points(raw_pts: Any) -> tuple[np.ndarray, np.ndarray]:
    """Validate, clamp, sort, and deduplicate control points."""
    pairs: list[tuple[float, float]] = []
    if isinstance(raw_pts, (list, tuple)):
        for pt in raw_pts:
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                try:
                    x = max(0.0, min(1.0, float(pt[0])))
                    y = max(0.0, min(1.0, float(pt[1])))
                    if np.isfinite(x) and np.isfinite(y):
                        pairs.append((x, y))
                except (TypeError, ValueError):
                    continue
    if len(pairs) < 2:
        return np.array([0.0, 1.0], dtype=np.float64), np.array([0.0, 1.0], dtype=np.float64)

    pairs.sort(key=lambda p: p[0])
    # Deduplicate points with nearly identical x (keep last y).
    dedup_x: list[float] = []
    dedup_y: list[float] = []
    for x, y in pairs:
        if dedup_x and abs(x - dedup_x[-1]) < 1e-4:
            dedup_y[-1] = y
        else:
            dedup_x.append(x)
            dedup_y.append(y)

    if len(dedup_x) < 2:
        return np.array([0.0, 1.0], dtype=np.float64), np.array([0.0, 1.0], dtype=np.float64)
    return np.array(dedup_x, dtype=np.float64), np.array(dedup_y, dtype=np.float64)


def _is_identity_curve(xs: np.ndarray, ys: np.ndarray) -> bool:
    return bool(np.all(np.abs(xs - ys) < 1e-3))


def build_monotone_lut(raw_pts: Any, lut_size: int = LUT_SIZE) -> np.ndarray | None:
    """Build a 4096-entry float32 LUT using Fritsch-Carlson monotone cubic Hermite spline."""
    xs, ys = _clean_points(raw_pts)
    if _is_identity_curve(xs, ys):
        return None

    n = len(xs)
    grid = np.linspace(0.0, 1.0, lut_size, dtype=np.float64)

    if n == 2:
        lut = np.interp(grid, xs, ys)
        return np.clip(lut, 0.0, 1.0).astype(np.float32)

    h = np.diff(xs)
    deltas = np.diff(ys) / h
    m = np.zeros(n, dtype=np.float64)
    m[0] = deltas[0]
    m[-1] = deltas[-1]
    for i in range(1, n - 1):
        if deltas[i - 1] * deltas[i] > 0.0:
            m[i] = 0.5 * (deltas[i - 1] + deltas[i])
        else:
            m[i] = 0.0

    # Fritsch-Carlson monotonicity clamp prevents any overshoot between knots.
    for i in range(n - 1):
        if abs(deltas[i]) < 1e-12:
            m[i] = 0.0
            m[i + 1] = 0.0
        else:
            alpha = m[i] / deltas[i]
            beta = m[i + 1] / deltas[i]
            sq = alpha * alpha + beta * beta
            if sq > 9.0:
                tau = 3.0 / np.sqrt(sq)
                m[i] = tau * alpha * deltas[i]
                m[i + 1] = tau * beta * deltas[i]

    # Evaluate piecewise cubic Hermite spline across grid (flat outside endpoints).
    out = np.empty_like(grid)
    out[grid <= xs[0]] = ys[0]
    out[grid >= xs[-1]] = ys[-1]
    for i in range(n - 1):
        mask = (grid >= xs[i]) & (grid <= xs[i + 1])
        if not np.any(mask):
            continue
        t = (grid[mask] - xs[i]) / h[i]
        t2 = t * t
        t3 = t2 * t
        h00 = 2.0 * t3 - 3.0 * t2 + 1.0
        h10 = t3 - 2.0 * t2 + t
        h01 = -2.0 * t3 + 3.0 * t2
        h11 = t3 - t2
        out[mask] = h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]

    return np.clip(out, 0.0, 1.0).astype(np.float32)


def _apply_lut(channel: np.ndarray, lut: np.ndarray) -> np.ndarray:
    idx = np.clip(np.rint(channel * (len(lut) - 1)), 0, len(lut) - 1).astype(np.int32)
    return lut[idx]


def apply_curves(rgb: np.ndarray, curves_cfg: dict[str, Any]) -> np.ndarray:
    """Apply master RGB LUT followed by individual R, G, B channel LUTs."""
    if not isinstance(curves_cfg, dict):
        return rgb

    luts = {ch: build_monotone_lut(curves_cfg.get(ch)) for ch in CURVE_CHANNELS}
    if all(v is None for v in luts.values()):
        return rgb

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    out = srgb.copy()

    if luts["rgb"] is not None:
        out = _apply_lut(out, luts["rgb"])
    if luts["r"] is not None:
        out[:, :, 0] = _apply_lut(out[:, :, 0], luts["r"])
    if luts["g"] is not None:
        out[:, :, 1] = _apply_lut(out[:, :, 1], luts["g"])
    if luts["b"] is not None:
        out[:, :, 2] = _apply_lut(out[:, :, 2], luts["b"])

    return np.ascontiguousarray(srgb_to_linear(np.clip(out, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="curves",
    label="Curves",
    category="light",
    group="refine",
    order=59.0,
    is_scalar=False,
    maskable=True,
    ai_enabled=False,
    apply=apply_curves,
    subtitle='Shapes precise tone response',
    tip='Edits RGB, Red, Green, and Blue spline curves with zero-overshoot monotone interpolation; use it for exact contrast and color grading.',
    region='whole frame',
    sample_preset={'rgb': [[0, 0], [0.25, 0.2], [0.75, 0.82], [1, 1]]},
)
