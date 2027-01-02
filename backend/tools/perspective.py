"""Perspective (keystone tilt correction) plugin via OpenCV homography warping."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from backend.tools.base import ToolSpec


def _largest_valid_crop(valid_mask: np.ndarray) -> tuple[int, int, int, int]:
    """Find a tight edge-safe centered axis-aligned rectangle with zero black pixels."""
    h, w = valid_mask.shape
    cx, cy = w // 2, h // 2
    # Binary search maximum centered aspect-preserving scale strictly inside mask.
    lo, hi = 0.20, 1.0
    best = (0, 0, w, h)
    for _ in range(14):
        mid = 0.5 * (lo + hi)
        cw = max(16, int(round(w * mid)) - 2)
        ch = max(16, int(round(h * mid)) - 2)
        x0 = max(0, cx - cw // 2)
        y0 = max(0, cy - ch // 2)
        x1 = min(w, x0 + cw)
        y1 = min(h, y0 + ch)
        # Check border strips of candidate rectangle are completely valid.
        sub = valid_mask[y0:y1, x0:x1]
        if (
            sub.size > 0
            and int(sub[0, :].min()) > 250
            and int(sub[-1, :].min()) > 250
            and int(sub[:, 0].min()) > 250
            and int(sub[:, -1].min()) > 250
        ):
            best = (x0, y0, x1, y1)
            lo = mid
        else:
            hi = mid
    return best


def apply_perspective(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply vertical/horizontal keystone tilt & roll correction via cv2 homography."""
    if not isinstance(cfg, dict):
        return rgb

    vertical = max(-100.0, min(100.0, float(cfg.get("vertical", 0.0)))) / 100.0
    horizontal = max(-100.0, min(100.0, float(cfg.get("horizontal", 0.0)))) / 100.0
    rotate_deg = max(-45.0, min(45.0, float(cfg.get("rotate", 0.0))))

    if abs(vertical) < 1e-3 and abs(horizontal) < 1e-3 and abs(rotate_deg) < 0.05:
        return rgb

    h, w = rgb.shape[:2]
    src = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)

    # Keystone shifts move top/bottom or left/right corners symmetrically around center.
    dv = vertical * 0.22 * w
    dh = horizontal * 0.22 * h
    dst = np.array(
        [
            [0 + dv, 0 + dh],
            [w - dv, 0 - dh],
            [w + dv, h + dh],
            [0 - dv, h - dh],
        ],
        dtype=np.float32,
    )

    # Compose optional fine rotation around frame center.
    if abs(rotate_deg) >= 0.05:
        rot_m = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), -rotate_deg, 1.0)
        pts_h = np.hstack([dst, np.ones((4, 1), dtype=np.float32)])
        dst = (pts_h @ rot_m.T).astype(np.float32)

    homography = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(
        np.ascontiguousarray(rgb, dtype=np.float32),
        homography,
        (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0.0, 0.0, 0.0),
    )
    valid = cv2.warpPerspective(
        np.full((h, w), 255, dtype=np.uint8),
        homography,
        (w, h),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    x0, y0, x1, y1 = _largest_valid_crop(valid)
    return np.ascontiguousarray(np.maximum(warped[y0:y1, x0:x1], 0.0), dtype=np.float32)


TOOL = ToolSpec(
    key="perspective",
    label="Perspective",
    category="fix",
    group="fix",
    order=32.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply_perspective,
    subtitle='Fixes leaning building walls',
    tip='Applies OpenCV homography warping for vertical and horizontal keystone tilt; use it to straighten converging architecture lines.',
    region='whole frame / edges',
    sample_preset={'vertical': -16, 'horizontal': 0, 'rotate': 0},
)
