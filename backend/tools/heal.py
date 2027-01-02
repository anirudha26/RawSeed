"""Healing Brush plugin using strictly non-generative OpenCV inpainting.

Supports Telea (Fast Marching) and Navier-Stokes on local padded bounding-box
patches so removing dust spots/wires stays fast even on 45 MP full-res exports.
"""

from __future__ import annotations

from typing import Any, Iterable

import cv2
import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear


def _rasterize_strokes(
    height: int, width: int, strokes: Iterable[dict[str, Any]]
) -> tuple[np.ndarray, float]:
    """Rasterize normalized vector strokes into a binary uint8 mask."""
    mask = np.zeros((height, width), dtype=np.uint8)
    short_edge = float(min(height, width))
    max_radius = 3.0

    for stroke in strokes:
        points = stroke.get("points") or []
        if not points:
            continue
        r_norm = max(0.004, min(0.25, float(stroke.get("radius_norm", 0.03))))
        radius = max(2, int(round(r_norm * short_edge * 0.5)))
        max_radius = max(max_radius, float(radius))

        px_pts = [
            (
                int(round(max(0.0, min(1.0, float(pt[0]))) * (width - 1))),
                int(round(max(0.0, min(1.0, float(pt[1]))) * (height - 1))),
            )
            for pt in points
            if len(pt) >= 2
        ]
        if not px_pts:
            continue

        if len(px_pts) == 1:
            cv2.circle(mask, px_pts[0], radius, 255, thickness=-1)
        else:
            cv2.circle(mask, px_pts[0], radius, 255, thickness=-1)
            for i in range(1, len(px_pts)):
                cv2.line(mask, px_pts[i - 1], px_pts[i], 255, thickness=radius * 2)
                cv2.circle(mask, px_pts[i], radius, 255, thickness=-1)

    return mask, max_radius


def inpaint_strokes(
    linear_rgb: np.ndarray,
    strokes: Iterable[dict[str, Any]],
    method: str = "telea",
) -> np.ndarray:
    """Apply patch-local OpenCV inpainting (Telea or Navier-Stokes) to linear RGB."""
    strokes_list = list(strokes)
    if not strokes_list:
        return linear_rgb

    height, width = linear_rgb.shape[:2]
    mask, max_radius = _rasterize_strokes(height, width, strokes_list)
    if int(mask.max()) == 0:
        return linear_rgb

    flags = cv2.INPAINT_NS if str(method).lower() == "ns" else cv2.INPAINT_TELEA
    inpaint_radius = max(3, min(24, int(round(max_radius * 0.45))))
    pad = max(24, int(round(max_radius * 3.0)))

    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out = linear_rgb.copy()

    for label_idx in range(1, num_labels):
        bx = int(stats[label_idx, cv2.CC_STAT_LEFT])
        by = int(stats[label_idx, cv2.CC_STAT_TOP])
        bw = int(stats[label_idx, cv2.CC_STAT_WIDTH])
        bh = int(stats[label_idx, cv2.CC_STAT_HEIGHT])

        x0 = max(0, bx - pad)
        y0 = max(0, by - pad)
        x1 = min(width, bx + bw + pad)
        y1 = min(height, by + bh + pad)

        patch_lin = out[y0:y1, x0:x1]
        patch_mask = mask[y0:y1, x0:x1]
        if int(patch_mask.max()) == 0:
            continue

        patch_srgb = linear_to_srgb(np.clip(patch_lin, 0.0, 1.0)).astype(np.float32)
        patch_u8 = np.clip(np.rint(patch_srgb * 255.0), 0, 255).astype(np.uint8)
        patch_bgr = cv2.cvtColor(patch_u8, cv2.COLOR_RGB2BGR)

        healed_bgr = cv2.inpaint(patch_bgr, patch_mask, inpaint_radius, flags=flags)
        healed_rgb_srgb = (
            cv2.cvtColor(healed_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        )
        healed_lin = srgb_to_linear(healed_rgb_srgb)

        # Tiny feather edge merges healed patch invisibly into surrounding grain.
        alpha = patch_mask.astype(np.float32) / 255.0
        alpha = cv2.GaussianBlur(alpha, (3, 3), sigmaX=0.8, sigmaY=0.8)
        alpha = np.clip(alpha, 0.0, 1.0)[:, :, None]

        out[y0:y1, x0:x1] = patch_lin * (1.0 - alpha) + healed_lin * alpha

    return np.ascontiguousarray(out, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    if isinstance(value, dict):
        return inpaint_strokes(
            rgb, value.get("strokes") or [], method=str(value.get("method", "telea"))
        )
    return rgb


TOOL = ToolSpec(
    key="heal",
    label="Heal",
    category="heal",
    group="fix",
    order=38,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    is_active=lambda v: bool(v and isinstance(v, dict) and v.get("strokes")),
    apply=apply,
    subtitle='Erases spots and wires',
    tip='Paints masks removed with OpenCV Telea or Navier-Stokes inpainting; use it to clean sensor dust spots, blemishes, or stray cables.',
    region='edges (local mask)',
    sample_preset=None,
)
