"""Pure mathematical non-destructive photo editing pipeline (Layer 2)."""

from __future__ import annotations

import io
import math
from typing import Any, Iterable

import cv2
import numpy as np
import tifffile
from PIL import Image

# Rec. 709 luminance weights in linear sRGB.
_LUMA_R = 0.2126
_LUMA_G = 0.7152
_LUMA_B = 0.0722

_PREVIEW_JPEG_QUALITY = 88
_EXPORT_JPEG_QUALITY = 95

EDIT_TYPES = frozenset(
    {
        "exposure",
        "contrast",
        "highlights",
        "shadows",
        "whites",
        "blacks",
        "ambiance",
        "temperature",
        "tint",
        "vibrance",
        "saturation",
        "clarity",
        "vignette",
        "straighten",
        "crop",
    }
)

# Geometry stays global; local brush masks apply tone, color, and detail only.
MASKABLE_EDIT_TYPES = EDIT_TYPES - {"straighten", "crop"}


def linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 forward sRGB transfer function on [0, 1] float32."""
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def _clamp(value: float, lo: float, hi: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return max(lo, min(hi, float(value)))


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _luminance(rgb: np.ndarray) -> np.ndarray:
    return (
        _LUMA_R * rgb[:, :, 0]
        + _LUMA_G * rgb[:, :, 1]
        + _LUMA_B * rgb[:, :, 2]
    )


def _apply_luma_ratio(
    rgb: np.ndarray, old_luma: np.ndarray, new_luma: np.ndarray
) -> np.ndarray:
    """Scale RGB proportionally to luminance change while preserving hue."""
    safe_old = np.maximum(old_luma, 1e-6)
    ratio = np.where(old_luma > 1e-6, new_luma / safe_old, 1.0)
    # Prevent runaway amplification on near-black sensor noise.
    ratio = np.clip(ratio, 0.0, 16.0)
    out = rgb * ratio[:, :, None]
    # Apply pure neutral lift for strictly zero pixels being lifted.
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


def _gaussian_blur_f32(plane: np.ndarray, sigma: float) -> np.ndarray:
    """Fast resolution-independent float32 Gaussian approximation (3-pass box blur)."""
    arr = np.ascontiguousarray(plane, dtype=np.float32)
    h, w = arr.shape
    longest = max(h, w)
    eff_sigma = max(0.5, float(sigma))

    # Downsample only for large blur radii so 24-45 MP exports stay fast and low-RAM.
    if longest > 1200 and eff_sigma > 4.0:
        scale = min(1.0, max(0.125, 4.0 / eff_sigma), 1200.0 / float(longest))
        sw = max(8, int(round(w * scale)))
        sh = max(8, int(round(h * scale)))
        small = np.asarray(
            Image.fromarray(arr, mode="F").resize((sw, sh), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )
        small_blur = _gaussian_blur_f32(small, eff_sigma * scale)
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


def _normalize_active_params(edits: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Flatten enabled edit steps into validated, clamped parameter values."""
    values: dict[str, Any] = {}
    for step in edits:
        if not step.get("enabled", True):
            continue
        edit_type = step.get("type")
        params = step.get("params") or {}
        if edit_type not in EDIT_TYPES:
            continue

        if edit_type == "exposure":
            values["exposure"] = _clamp(float(params.get("value", 0.0)), -4.0, 4.0)
        elif edit_type == "straighten":
            values["straighten"] = _clamp(float(params.get("value", 0.0)), -45.0, 45.0)
        elif edit_type == "crop":
            x = _clamp(float(params.get("x", 0.0)), 0.0, 0.95)
            y = _clamp(float(params.get("y", 0.0)), 0.0, 0.95)
            w = _clamp(float(params.get("w", 1.0)), 0.05, 1.0)
            h = _clamp(float(params.get("h", 1.0)), 0.05, 1.0)
            if x + w > 1.0:
                w = max(0.05, 1.0 - x)
            if y + h > 1.0:
                h = max(0.05, 1.0 - y)
            values["crop"] = (x, y, w, h)
        else:
            values[edit_type] = _clamp(float(params.get("value", 0.0)), -100.0, 100.0)
    return values


def has_geometry_edits(edits: Iterable[dict[str, Any]]) -> bool:
    """Return True if any enabled straighten or crop step is non-default."""
    params = _normalize_active_params(edits)
    angle = params.get("straighten", 0.0)
    crop = params.get("crop")
    if abs(angle) >= 0.05:
        return True
    if crop is not None:
        x, y, w, h = crop
        if x > 1e-4 or y > 1e-4 or w < 0.9999 or h < 0.9999:
            return True
    return False


def _inscribed_crop_size(width: int, height: int, angle_deg: float) -> tuple[int, int]:
    """Largest same-aspect axis-aligned rectangle inside a rotated frame."""
    rad = math.radians(abs(angle_deg))
    if rad < 1e-4:
        return width, height
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    scale_w = width / (width * cos_a + height * sin_a)
    scale_h = height / (width * sin_a + height * cos_a)
    scale = min(scale_w, scale_h)
    # Trim 2 px safety margin on rotated frames to guarantee zero border pixels.
    crop_w = max(1, min(width, int(math.floor(width * scale)) - 2))
    crop_h = max(1, min(height, int(math.floor(height * scale)) - 2))
    return crop_w, crop_h


def _apply_geometry(
    rgb: np.ndarray, angle_deg: float, crop: tuple[float, float, float, float] | None
) -> np.ndarray:
    """Rotate with largest inscribed auto-crop, then apply normalized crop box."""
    out = rgb
    if abs(angle_deg) >= 0.05:
        height, width = out.shape[:2]
        crop_w, crop_h = _inscribed_crop_size(width, height, angle_deg)
        left = (width - crop_w) // 2
        top = (height - crop_h) // 2
        right = left + crop_w
        bottom = top + crop_h

        channels = []
        for ch in range(3):
            plane = Image.fromarray(np.ascontiguousarray(out[:, :, ch]), mode="F")
            # Rotate counter-clockwise in screen space; match slider convention.
            rotated = plane.rotate(
                -angle_deg, resample=Image.Resampling.BICUBIC, expand=False
            )
            cropped = rotated.crop((left, top, right, bottom))
            channels.append(np.asarray(cropped, dtype=np.float32))
        out = np.maximum(np.stack(channels, axis=-1), 0.0)

    if crop is not None:
        x, y, w, h = crop
        if x > 1e-4 or y > 1e-4 or w < 0.9999 or h < 0.9999:
            height, width = out.shape[:2]
            x0 = int(round(x * width))
            y0 = int(round(y * height))
            x1 = min(width, max(x0 + 1, int(round((x + w) * width))))
            y1 = min(height, max(y0 + 1, int(round((y + h) * height))))
            out = np.ascontiguousarray(out[y0:y1, x0:x1])

    return out


def compute_output_dimensions(
    width: int, height: int, edits: Iterable[dict[str, Any]]
) -> tuple[int, int]:
    """Compute exact output pixel dimensions after enabled straighten and crop."""
    params = _normalize_active_params(edits)
    out_w, out_h = width, height
    angle_deg = params.get("straighten", 0.0)
    if abs(angle_deg) >= 0.05:
        out_w, out_h = _inscribed_crop_size(out_w, out_h, angle_deg)

    crop = params.get("crop")
    if crop is not None:
        x, y, w, h = crop
        if x > 1e-4 or y > 1e-4 or w < 0.9999 or h < 0.9999:
            x0 = int(round(x * out_w))
            y0 = int(round(y * out_h))
            x1 = min(out_w, max(x0 + 1, int(round((x + w) * out_w))))
            y1 = min(out_h, max(y0 + 1, int(round((y + h) * out_h))))
            out_w = max(1, x1 - x0)
            out_h = max(1, y1 - y0)

    return out_w, out_h


def _apply_white_balance(rgb: np.ndarray, temperature: float, tint: float) -> np.ndarray:
    temp = temperature / 100.0
    tint_v = tint / 100.0
    r_gain = 2.0 ** (0.35 * temp)
    b_gain = 2.0 ** (-0.35 * temp)
    g_gain = 2.0 ** (-0.20 * tint_v)

    # Normalize gains by Rec. 709 luminance weight to keep exposure steady.
    norm = _LUMA_R * r_gain + _LUMA_G * g_gain + _LUMA_B * b_gain
    gains = np.array([r_gain / norm, g_gain / norm, b_gain / norm], dtype=np.float32)
    return rgb * gains


def _apply_tone_controls(
    rgb: np.ndarray,
    highlights: float,
    shadows: float,
    whites: float,
    blacks: float,
    contrast: float,
) -> np.ndarray:
    old_luma = np.maximum(_luminance(rgb), 0.0)
    # Extended perceptual tone space preserves HDR linear values > 1.0 for highlight recovery.
    p = np.power(old_luma, 1.0 / 2.2)
    p_clip = np.clip(p, 0.0, 1.0)

    if abs(shadows) >= 0.01:
        s = shadows / 100.0
        # Taper cleanly near absolute black to avoid amplifying noise floor.
        w_sh = np.power(1.0 - p_clip, 2.2) * np.clip(p_clip * 8.0, 0.0, 1.0)
        p = np.maximum(0.0, p + s * 0.34 * w_sh)
        p_clip = np.clip(p, 0.0, 1.0)

    if abs(highlights) >= 0.01:
        h = highlights / 100.0
        w_hi = _smoothstep(0.32, 0.98, p)
        if h < 0.0:
            # Multiplicative roll-off recovers linear values > 1.0 smoothly.
            p = p * np.power(2.0, h * 0.85 * w_hi)
        else:
            p = p * np.power(2.0, h * 0.45 * w_hi)
        p_clip = np.clip(p, 0.0, 1.0)

    if abs(whites) >= 0.01:
        w = whites / 100.0
        w_wh = _smoothstep(0.55, 1.0, p_clip)
        p = p * np.power(2.0, w * 0.60 * w_wh)
        p_clip = np.clip(p, 0.0, 1.0)

    if abs(blacks) >= 0.01:
        b = blacks / 100.0
        w_bl = _smoothstep(0.40, 0.0, p_clip)
        p = np.maximum(0.0, p + b * 0.16 * w_bl)
        p_clip = np.clip(p, 0.0, 1.0)

    if abs(contrast) >= 0.01:
        c = contrast / 100.0
        # Guaranteed strictly monotonic blend with smoothstep for c in [-1, 1].
        s_curve = p_clip * p_clip * (3.0 - 2.0 * p_clip)
        p = np.where(
            p <= 1.0,
            p + c * 0.42 * (s_curve - p_clip),
            p + c * 0.10 * (p - 1.0),
        )
        p = np.maximum(p, 0.0)

    new_luma = np.power(p, 2.2)
    return _apply_luma_ratio(rgb, old_luma, new_luma)


def _apply_local_contrast(
    rgb: np.ndarray, clarity: float, ambiance: float
) -> np.ndarray:
    height, width = rgb.shape[:2]
    longest = max(height, width)
    out = rgb

    if abs(ambiance) >= 0.01:
        amb = ambiance / 100.0
        old_luma = np.maximum(_luminance(out), 0.0)
        p = np.power(old_luma, 1.0 / 2.2)
        p_clip = np.clip(p, 0.0, 1.0)

        sigma = max(2.0, 0.065 * longest)
        p_blur = _gaussian_blur_f32(p_clip, sigma)

        midtone_mask = 4.0 * p_clip * (1.0 - p_clip)
        # Open dim local areas and balance bright local areas (Snapseed-inspired math).
        balance = (0.5 - p_blur) * 0.28 * amb * (1.0 - 0.45 * np.abs(2.0 * p_clip - 1.0))
        local = (p_clip - p_blur) * 0.24 * amb * midtone_mask
        p_new = np.maximum(0.0, p + balance + local)

        out = _apply_luma_ratio(out, old_luma, np.power(p_new, 2.2))
        # Subtle saturation balance coupled to ambiance.
        out = _apply_color_controls(out, vibrance=18.0 * amb, saturation=0.0)

    if abs(clarity) >= 0.01:
        cl = clarity / 100.0
        old_luma = np.maximum(_luminance(out), 0.0)
        p = np.power(old_luma, 1.0 / 2.2)
        p_clip = np.clip(p, 0.0, 1.0)

        sigma = max(1.0, 0.018 * longest)
        p_blur = _gaussian_blur_f32(p_clip, sigma)
        detail = p_clip - p_blur
        midtone_mask = 4.0 * p_clip * (1.0 - p_clip)
        p_new = np.maximum(0.0, p + cl * 0.65 * detail * midtone_mask)

        out = _apply_luma_ratio(out, old_luma, np.power(p_new, 2.2))

    return out


def _apply_color_controls(
    rgb: np.ndarray, vibrance: float, saturation: float
) -> np.ndarray:
    out = rgb

    if abs(vibrance) >= 0.01:
        vib = vibrance / 100.0
        luma = _luminance(out)[:, :, None]
        cmax = np.max(out, axis=-1)
        cmin = np.min(out, axis=-1)
        sat_est = np.where(cmax > 1e-6, (cmax - cmin) / np.maximum(cmax, 1e-6), 0.0)
        weight = 1.0 - np.clip(sat_est, 0.0, 1.0)

        if vib > 0.0:
            # Gently attenuate positive boost in warm orange skin-tone hues.
            r, g, b = out[:, :, 0], out[:, :, 1], out[:, :, 2]
            denom = np.maximum(cmax, 1e-6)
            warm = np.clip((r - b) / denom, 0.0, 1.0) * np.clip((r - g) / denom * 4.0, 0.0, 1.0)
            weight = weight * (1.0 - 0.45 * warm)

        gain = 1.0 + vib * 0.75 * weight
        out = np.maximum(0.0, luma + (out - luma) * gain[:, :, None])

    if abs(saturation) >= 0.01:
        sat = saturation / 100.0
        luma = _luminance(out)[:, :, None]
        out = np.maximum(0.0, luma + (out - luma) * (1.0 + sat))

    return out


def _apply_vignette(rgb: np.ndarray, vignette: float) -> np.ndarray:
    v = vignette / 100.0
    height, width = rgb.shape[:2]
    ny = np.linspace(-1.0, 1.0, height, dtype=np.float32)[:, None]
    nx = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :]
    radius = np.sqrt(nx * nx + ny * ny)
    mask = np.power(_smoothstep(0.45, 1.38, radius), 1.5)
    stops = v * (1.8 if v < 0.0 else 1.1)
    gain = np.power(2.0, stops * mask)
    return rgb * gain[:, :, None]


def apply_edit_stack(
    linear_rgb: np.ndarray, edits: Iterable[dict[str, Any]]
) -> np.ndarray:
    """Apply enabled non-destructive edits in fixed color-science order.

    Input: linear-sRGB float32 array with shape (H, W, 3) nominally in [0, 1].
    Output: edited linear-sRGB float32 array (may exceed 1.0 before final clamp).
    """
    params = _normalize_active_params(edits)
    out = np.asarray(linear_rgb, dtype=np.float32)
    if not params:
        return out

    # Work on a copy so cached source arrays are never mutated.
    out = out.copy()

    # 1. White Balance (linear light)
    temperature = params.get("temperature", 0.0)
    tint = params.get("tint", 0.0)
    if abs(temperature) >= 0.01 or abs(tint) >= 0.01:
        out = _apply_white_balance(out, temperature, tint)

    # 2. Exposure (linear light, exact stops)
    exposure = params.get("exposure", 0.0)
    if abs(exposure) >= 1e-3:
        out *= float(2.0 ** exposure)

    # 3. Geometry (straighten + crop)
    out = _apply_geometry(out, params.get("straighten", 0.0), params.get("crop"))

    # 4. Tone Mapping
    highlights = params.get("highlights", 0.0)
    shadows = params.get("shadows", 0.0)
    whites = params.get("whites", 0.0)
    blacks = params.get("blacks", 0.0)
    contrast = params.get("contrast", 0.0)
    if any(abs(v) >= 0.01 for v in (highlights, shadows, whites, blacks, contrast)):
        out = _apply_tone_controls(out, highlights, shadows, whites, blacks, contrast)

    # 5. Local Contrast (resolution-independent)
    clarity = params.get("clarity", 0.0)
    ambiance = params.get("ambiance", 0.0)
    if abs(clarity) >= 0.01 or abs(ambiance) >= 0.01:
        out = _apply_local_contrast(out, clarity, ambiance)

    # 6. Color
    vibrance = params.get("vibrance", 0.0)
    saturation = params.get("saturation", 0.0)
    if abs(vibrance) >= 0.01 or abs(saturation) >= 0.01:
        out = _apply_color_controls(out, vibrance, saturation)

    # 7. Vignette (post-crop, centered on final frame)
    vignette = params.get("vignette", 0.0)
    if abs(vignette) >= 0.01:
        out = _apply_vignette(out, vignette)

    return np.ascontiguousarray(out, dtype=np.float32)


def prepare_mask_alpha(
    mask_u8: np.ndarray,
    target_w: int,
    target_h: int,
    feather: float = 0.0,
) -> np.ndarray:
    """Resize a 0-255 uint8 mask and apply resolution-independent OpenCV feathering."""
    if mask_u8.ndim == 3:
        mask_u8 = mask_u8[:, :, 0]
    if mask_u8.shape != (target_h, target_w):
        mask_resized = cv2.resize(
            mask_u8, (target_w, target_h), interpolation=cv2.INTER_LINEAR
        )
    else:
        mask_resized = mask_u8

    alpha = mask_resized.astype(np.float32) * (1.0 / 255.0)
    clamped_feather = max(0.0, min(100.0, float(feather)))

    if clamped_feather >= 1.0:
        longest = max(target_w, target_h)
        sigma = max(0.5, (clamped_feather / 100.0) * 0.03 * longest)

        # Downsample large masks only for Gaussian blur so 24-45 MP exports stay fast.
        if longest > 1200 and sigma > 4.0:
            scale = min(1.0, max(0.125, 4.0 / sigma), 1200.0 / float(longest))
            sw = max(8, int(round(target_w * scale)))
            sh = max(8, int(round(target_h * scale)))
            small_alpha = cv2.resize(alpha, (sw, sh), interpolation=cv2.INTER_AREA)
            small_sigma = max(0.5, sigma * scale)
            small_ksize = max(3, int(round(small_sigma * 6.0)) | 1)
            small_blur = cv2.GaussianBlur(
                small_alpha, (small_ksize, small_ksize), sigmaX=small_sigma, sigmaY=small_sigma
            )
            alpha = cv2.resize(
                small_blur, (target_w, target_h), interpolation=cv2.INTER_LINEAR
            )
        else:
            ksize = max(3, int(round(sigma * 6.0)) | 1)
            alpha = cv2.GaussianBlur(alpha, (ksize, ksize), sigmaX=sigma, sigmaY=sigma)

    return np.clip(alpha, 0.0, 1.0)


def apply_masked_layer(
    base_rgb: np.ndarray,
    mask_u8: np.ndarray,
    edits: Iterable[dict[str, Any]],
    feather: float = 0.0,
) -> np.ndarray:
    """Apply tone/color/detail edits inside a feathered mask using OpenCV alpha blending."""
    local_edits = [
        step
        for step in edits
        if step.get("enabled", True) and step.get("type") in MASKABLE_EDIT_TYPES
    ]
    if not local_edits or mask_u8.size == 0:
        return base_rgb

    height, width = base_rgb.shape[:2]
    alpha = prepare_mask_alpha(mask_u8, width, height, feather=feather)
    if float(alpha.max()) < 1e-4:
        return base_rgb

    edited_rgb = apply_edit_stack(base_rgb, local_edits)
    alpha_3 = alpha[:, :, None]
    blended = base_rgb * (1.0 - alpha_3) + edited_rgb * alpha_3
    return np.ascontiguousarray(blended, dtype=np.float32)


def apply_full_pipeline(
    linear_rgb: np.ndarray,
    global_edits: Iterable[dict[str, Any]],
    mask_layers: Iterable[tuple[np.ndarray, Iterable[dict[str, Any]], float]] = (),
) -> np.ndarray:
    """Run global edits first (including geometry), then blend enabled mask layers."""
    out = apply_edit_stack(linear_rgb, global_edits)
    for mask_u8, layer_edits, feather in mask_layers:
        out = apply_masked_layer(out, mask_u8, layer_edits, feather=feather)
    return out


def encode_mask_overlay_jpeg(
    linear_rgb: np.ndarray,
    mask_u8: np.ndarray,
    feather: float = 0.0,
    quality: int = 75,
) -> bytes:
    """Encode sRGB preview with a translucent red OpenCV overlay indicating the mask."""
    srgb = linear_to_srgb(np.clip(linear_rgb, 0.0, 1.0))
    height, width = srgb.shape[:2]
    alpha = prepare_mask_alpha(mask_u8, width, height, feather=feather)
    overlay_alpha = (alpha * 0.45)[:, :, None]

    red = np.array([1.0, 0.16, 0.16], dtype=np.float32)[None, None, :]
    tinted = srgb * (1.0 - overlay_alpha) + red * overlay_alpha
    rgb8 = np.clip(np.rint(tinted * 255.0), 0, 255).astype(np.uint8)

    buf = io.BytesIO()
    Image.fromarray(rgb8, mode="RGB").save(
        buf, format="JPEG", quality=quality, optimize=False
    )
    return buf.getvalue()


def encode_preview_jpeg(
    linear_rgb: np.ndarray, quality: int = _PREVIEW_JPEG_QUALITY
) -> bytes:
    """Encode linear float32 RGB to display sRGB 8-bit JPEG for fast preview."""
    srgb = linear_to_srgb(np.clip(linear_rgb, 0.0, 1.0))
    rgb8 = np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb8, mode="RGB").save(
        buf, format="JPEG", quality=quality, optimize=False
    )
    return buf.getvalue()


def encode_export_jpeg(
    linear_rgb: np.ndarray, quality: int = _EXPORT_JPEG_QUALITY
) -> bytes:
    """Encode linear float32 RGB to full-resolution 4:4:4 sRGB JPEG."""
    srgb = linear_to_srgb(np.clip(linear_rgb, 0.0, 1.0))
    rgb8 = np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb8, mode="RGB").save(
        buf, format="JPEG", quality=quality, subsampling=0, optimize=True
    )
    return buf.getvalue()


def encode_export_tiff16(linear_rgb: np.ndarray) -> bytes:
    """Encode linear float32 RGB to lossless zlib-compressed 16-bit RGB TIFF."""
    srgb = linear_to_srgb(np.clip(linear_rgb, 0.0, 1.0))
    rgb16 = np.clip(np.rint(srgb * 65535.0), 0, 65535).astype(np.uint16)
    buf = io.BytesIO()
    tifffile.imwrite(buf, rgb16, photometric="rgb", compression="zlib")
    return buf.getvalue()
