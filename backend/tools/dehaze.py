"""Dehaze tool plugin: Dark Channel Prior + Guided Filter (He et al., 2010).

Positive values (+1..+100) cut atmospheric haze/fog.
Negative values (-50..-1) add soft, scene-aware atmospheric mist.
"""

from __future__ import annotations

import cv2
import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear


def _guided_filter(guide: np.ndarray, src: np.ndarray, radius: int, eps: float) -> np.ndarray:
    """Fast O(N) OpenCV box-filter Guided Filter for edge-preserving transmission."""
    ksize = (2 * radius + 1, 2 * radius + 1)
    mean_i = cv2.boxFilter(guide, cv2.CV_32F, ksize)
    mean_p = cv2.boxFilter(src, cv2.CV_32F, ksize)
    mean_ip = cv2.boxFilter(guide * src, cv2.CV_32F, ksize)
    cov_ip = mean_ip - mean_i * mean_p

    mean_ii = cv2.boxFilter(guide * guide, cv2.CV_32F, ksize)
    var_i = np.maximum(mean_ii - mean_i * mean_i, 0.0)

    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize)
    return mean_a * guide + mean_b


def _dark_channel(img: np.ndarray, patch_size: int) -> np.ndarray:
    min_ch = np.min(img, axis=2)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (patch_size, patch_size))
    return cv2.erode(min_ch, kernel)


def _estimate_atmospheric_light(img: np.ndarray, dark: np.ndarray) -> np.ndarray:
    flat_dark = dark.ravel()
    flat_img = img.reshape(-1, 3)
    num_pixels = flat_dark.size
    top_k = max(1, int(round(num_pixels * 0.001)))
    if top_k >= num_pixels:
        idx = np.arange(num_pixels)
    else:
        idx = np.argpartition(flat_dark, -top_k)[-top_k:]
    # Median of top 0.1% dark-channel pixels avoids single hot specular outliers.
    atmo = np.median(flat_img[idx], axis=0).astype(np.float32)
    return np.clip(atmo, 0.50, 1.0)


def _compute_transmission(img_srgb: np.ndarray, omega: float) -> tuple[np.ndarray, np.ndarray]:
    """Compute guided-filter refined transmission map and atmospheric light A."""
    h, w = img_srgb.shape[:2]
    longest = max(h, w)

    # Estimate DCP & guided filter on <=1024px working map for fast full-res exports.
    if longest > 1024:
        scale = 1024.0 / float(longest)
        sw = max(32, int(round(w * scale)))
        sh = max(32, int(round(h * scale)))
        work = cv2.resize(img_srgb, (sw, sh), interpolation=cv2.INTER_AREA)
    else:
        work = img_srgb

    wh, ww = work.shape[:2]
    work_long = max(wh, ww)
    patch_size = max(7, int(round(0.015 * work_long)) | 1)
    guide_radius = max(12, int(round(0.032 * work_long)))

    dark = _dark_channel(work, patch_size)
    atmo = _estimate_atmospheric_light(work, dark)

    norm_img = np.clip(work / atmo[None, None, :], 0.0, 2.0)
    dark_norm = _dark_channel(norm_img, patch_size)
    t_raw = np.clip(1.0 - omega * dark_norm, 0.0, 1.0)

    guide = (
        0.2126 * work[:, :, 0] + 0.7152 * work[:, :, 1] + 0.0722 * work[:, :, 2]
    ).astype(np.float32)
    t_refined = _guided_filter(guide, t_raw, radius=guide_radius, eps=1e-3)
    t_refined = np.clip(t_refined, 0.15, 1.0)

    if work is not img_srgb:
        t_refined = cv2.resize(t_refined, (w, h), interpolation=cv2.INTER_LINEAR)
        t_refined = np.clip(t_refined, 0.15, 1.0)

    return t_refined, atmo


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    if abs(value) < 0.01:
        return rgb

    img_clamped = np.clip(rgb, 0.0, 1.0)
    # Preserve any HDR linear headroom above 1.0 separately.
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    img_srgb = linear_to_srgb(img_clamped).astype(np.float32)

    if value > 0.0:
        strength = min(1.0, value / 100.0)
        omega = 0.85 * strength
        t_map, atmo = _compute_transmission(img_srgb, omega=omega)
        t_3 = np.maximum(t_map, 0.15)[:, :, None]
        recovered = (img_srgb - atmo[None, None, :]) / t_3 + atmo[None, None, :]
        recovered = np.clip(recovered, 0.0, 1.0)
        # Smooth blend prevents abrupt transition near zero.
        out_srgb = img_srgb * (1.0 - strength) + recovered * strength
    else:
        # Negative dehaze adds gentle scene-aware atmospheric mist.
        mist_strength = min(0.5, abs(value) / 100.0)
        t_map, _ = _compute_transmission(img_srgb, omega=0.75)
        mist_color = np.array([0.92, 0.94, 0.96], dtype=np.float32)[None, None, :]
        veil = np.clip(mist_strength * (1.05 - 0.55 * t_map), 0.0, 0.65)[:, :, None]
        out_srgb = img_srgb * (1.0 - veil) + mist_color * veil

    return np.ascontiguousarray(srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


TOOL = ToolSpec(
    key="dehaze",
    label="Dehaze",
    category="detail",
    order=49,
    min_val=-50.0,
    max_val=100.0,
    step=1.0,
    ai_hint="positive cuts fog/haze, negative adds soft mist",
    apply=apply,
    subtitle='Cuts fog or adds mist',
    tip='Uses Dark Channel Prior and guided filtering to strip atmospheric haze (positive) or add soft depth mist (negative).',
    region='whole frame / edges',
    sample_preset={'value': 28},
)
