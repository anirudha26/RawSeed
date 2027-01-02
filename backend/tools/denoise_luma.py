"""Luminance Denoise plugin using OpenCV fastNlMeansDenoisingColored.

Transfers only the Y-channel residual in float32 YCrCb space to preserve 16-bit gradients.
"""

from __future__ import annotations

import cv2
import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear


def apply_denoise_combined(
    rgb: np.ndarray, luma_strength: float = 0.0, color_strength: float = 0.0
) -> np.ndarray:
    """Single-pass OpenCV NLM denoising applying luma and/or chroma deltas."""
    l_s = max(0.0, min(100.0, float(luma_strength)))
    c_s = max(0.0, min(100.0, float(color_strength)))
    if l_s < 0.01 and c_s < 0.01:
        return rgb

    height, width = rgb.shape[:2]
    longest = max(height, width)

    # Preserve HDR linear headroom above 1.0.
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb_f32 = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    srgb_u8 = np.clip(np.rint(srgb_f32 * 255.0), 0, 255).astype(np.uint8)
    bgr_u8 = cv2.cvtColor(srgb_u8, cv2.COLOR_RGB2BGR)

    h_val = (l_s / 100.0) * 14.0 if l_s >= 0.01 else 0.001
    h_color = (c_s / 100.0) * 16.0 if c_s >= 0.01 else 0.001

    # Fast window on 1200px previews; full-quality window on exports.
    if longest <= 1200:
        template_win, search_win = 5, 15
    else:
        template_win, search_win = 7, 21

    denoised_bgr = cv2.fastNlMeansDenoisingColored(
        bgr_u8, None, h_val, h_color, template_win, search_win
    )
    denoised_rgb_u8 = cv2.cvtColor(denoised_bgr, cv2.COLOR_BGR2RGB)

    # Transfer float32 YCrCb residuals so 16-bit smooth tones avoid 8-bit banding.
    orig_ycrcb = cv2.cvtColor(srgb_f32, cv2.COLOR_RGB2YCrCb)
    orig_u8_ycrcb = cv2.cvtColor(srgb_u8, cv2.COLOR_RGB2YCrCb).astype(np.float32) / 255.0
    den_u8_ycrcb = cv2.cvtColor(denoised_rgb_u8, cv2.COLOR_RGB2YCrCb).astype(np.float32) / 255.0
    delta = den_u8_ycrcb - orig_u8_ycrcb

    out_ycrcb = orig_ycrcb.copy()
    if l_s >= 0.01:
        out_ycrcb[:, :, 0] = np.clip(out_ycrcb[:, :, 0] + delta[:, :, 0], 0.0, 1.0)
    if c_s >= 0.01:
        out_ycrcb[:, :, 1] = np.clip(out_ycrcb[:, :, 1] + delta[:, :, 1], 0.0, 1.0)
        out_ycrcb[:, :, 2] = np.clip(out_ycrcb[:, :, 2] + delta[:, :, 2], 0.0, 1.0)

    out_srgb = np.clip(cv2.cvtColor(out_ycrcb, cv2.COLOR_YCrCb2RGB), 0.0, 1.0)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return apply_denoise_combined(rgb, luma_strength=value, color_strength=0.0)


TOOL = ToolSpec(
    key="denoise_luma",
    label="Luma Denoise",
    category="detail",
    order=52,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, reduces grainy brightness noise",
    apply=apply,
    subtitle='Smooths grainy brightness noise',
    tip='Applies Non-Local Means filtering only to the Y luminance channel to quiet high-ISO speckle while keeping color intact.',
    region='whole frame',
    sample_preset={'value': 35},
)
