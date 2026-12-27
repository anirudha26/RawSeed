"""Orchestrator for RawSeed's modular pure-math editing pipeline & encoders."""

from __future__ import annotations

import io
from typing import Any, Iterable

import cv2
import numpy as np
import tifffile
from PIL import Image

from backend.tools import (
    GEOMETRY_KEYS,
    MASKABLE_KEYS,
    ORDERED_TOOLS,
    TOOL_REGISTRY,
)
from backend.tools.base import linear_to_srgb
from backend.tools.denoise_luma import apply_denoise_combined
from backend.tools.double_exposure import blend_overlay_image
from backend.tools.grain import apply_film_grain
from backend.tools.heal import inpaint_strokes
from backend.tools.straighten import inscribed_crop_size

_PREVIEW_JPEG_QUALITY = 88
_EXPORT_JPEG_QUALITY = 95

EDIT_TYPES = frozenset(TOOL_REGISTRY.keys())
MASKABLE_EDIT_TYPES = MASKABLE_KEYS
_DENOISE_KEYS = frozenset({"denoise_luma", "denoise_color"})


def _normalize_active_params(edits: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Flatten enabled edit steps into validated parameter values via TOOL_REGISTRY."""
    values: dict[str, Any] = {}
    for step in edits:
        if not step.get("enabled", True):
            continue
        key = step.get("type")
        spec = TOOL_REGISTRY.get(key)
        if spec is None or key == "heal":
            continue
        values[key] = spec.extract_and_clamp(step.get("params") or {})
    return values


def has_geometry_edits(edits: Iterable[dict[str, Any]]) -> bool:
    """Return True if any enabled geometry tool (e.g. straighten/crop) is active."""
    params = _normalize_active_params(edits)
    for key in GEOMETRY_KEYS:
        if key in params and TOOL_REGISTRY[key].check_active(params[key]):
            return True
    return False


def compute_output_dimensions(
    width: int, height: int, edits: Iterable[dict[str, Any]]
) -> tuple[int, int]:
    """Compute exact output pixel dimensions after rotate, flip, straighten, and crop."""
    params = _normalize_active_params(edits)
    out_w, out_h = width, height

    rotate_deg = params.get("rotate")
    if rotate_deg is not None and (int(rotate_deg) % 360) in (90, 270):
        out_w, out_h = out_h, out_w

    angle_deg = params.get("straighten")
    if angle_deg is not None and TOOL_REGISTRY["straighten"].check_active(angle_deg):
        out_w, out_h = inscribed_crop_size(out_w, out_h, angle_deg)

    crop = params.get("crop")
    if crop is not None and TOOL_REGISTRY["crop"].check_active(crop):
        x, y, w, h = crop
        x0 = int(round(x * out_w))
        y0 = int(round(y * out_h))
        x1 = min(out_w, max(x0 + 1, int(round((x + w) * out_w))))
        y1 = min(out_h, max(y0 + 1, int(round((y + h) * out_h))))
        out_w = max(1, x1 - x0)
        out_h = max(1, y1 - y0)

    return out_w, out_h


def _run_tools_list(
    out: np.ndarray,
    active_tools: list[tuple[Any, Any]],
    grain_size: float = 25.0,
) -> np.ndarray:
    """Execute tool plugins with single-pass denoise & grain_size coupling."""
    denoise_done = False
    params_map = {t.key: v for t, v in active_tools}
    has_both_denoise = "denoise_luma" in params_map and "denoise_color" in params_map

    for tool, value in active_tools:
        if has_both_denoise and tool.key in _DENOISE_KEYS:
            if not denoise_done:
                out = apply_denoise_combined(
                    out,
                    luma_strength=float(params_map["denoise_luma"]),
                    color_strength=float(params_map["denoise_color"]),
                )
                denoise_done = True
            continue
        if tool.key == "grain":
            out = apply_film_grain(out, amount=float(value), size=grain_size)
            continue
        if tool.key == "grain_size":
            continue
        out = tool.apply(out, value)
    return out


def apply_edit_stack(
    linear_rgb: np.ndarray,
    edits: Iterable[dict[str, Any]],
    heal_layers: Iterable[dict[str, Any]] = (),
) -> np.ndarray:
    """Apply enabled tool plugins in deterministic registry order (+ heal strokes)."""
    params = _normalize_active_params(edits)
    grain_size = float(params.get("grain_size", 25.0))
    enabled_heals = [
        h for h in heal_layers if h.get("enabled", True) and h.get("strokes")
    ]
    out = np.asarray(linear_rgb, dtype=np.float32)

    active_tools = [
        (tool, params[tool.key])
        for tool in ORDERED_TOOLS
        if tool.key in params and tool.check_active(params[tool.key])
    ]
    if not active_tools and not enabled_heals:
        return out

    out = out.copy()
    heal_order = TOOL_REGISTRY["heal"].order if "heal" in TOOL_REGISTRY else 38
    pre_heal = [(t, v) for t, v in active_tools if t.order < heal_order]
    post_heal = [(t, v) for t, v in active_tools if t.order >= heal_order]

    out = _run_tools_list(out, pre_heal, grain_size=grain_size)
    for heal in enabled_heals:
        out = inpaint_strokes(
            out, heal.get("strokes") or [], method=str(heal.get("method", "telea"))
        )
    out = _run_tools_list(out, post_heal, grain_size=grain_size)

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

        if longest > 1200 and sigma > 4.0:
            scale = min(1.0, max(0.125, 4.0 / sigma), 1200.0 / float(longest))
            sw = max(8, int(round(target_w * scale)))
            sh = max(8, int(round(target_h * scale)))
            small_alpha = cv2.resize(alpha, (sw, sh), interpolation=cv2.INTER_AREA)
            small_sigma = max(0.5, sigma * scale)
            small_ksize = max(3, int(round(small_sigma * 6.0)) | 1)
            small_blur = cv2.GaussianBlur(
                small_alpha,
                (small_ksize, small_ksize),
                sigmaX=small_sigma,
                sigmaY=small_sigma,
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
    """Apply maskable tool plugins inside a feathered mask using OpenCV alpha blending."""
    local_edits = [
        step
        for step in edits
        if step.get("enabled", True) and step.get("type") in MASKABLE_KEYS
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
    heal_layers: Iterable[dict[str, Any]] = (),
    double_exposure_layers: Iterable[tuple[np.ndarray, dict[str, Any]]] = (),
) -> np.ndarray:
    """Run global + heal, brush masks, double exposures, then film preset/vignette/grain."""
    edits_list = list(global_edits)
    de_list = list(double_exposure_layers)

    if not de_list:
        out = apply_edit_stack(linear_rgb, edits_list, heal_layers=heal_layers)
        for mask_u8, layer_edits, feather in mask_layers:
            out = apply_masked_layer(out, mask_u8, layer_edits, feather=feather)
        return out

    # Split at double_exposure order so film preset, vignette & grain unify both exposures.
    split_order = TOOL_REGISTRY["double_exposure"].order
    pre_edits = [
        s
        for s in edits_list
        if s.get("type") in TOOL_REGISTRY and TOOL_REGISTRY[s["type"]].order < split_order
    ]
    post_edits = [
        s
        for s in edits_list
        if s.get("type") in TOOL_REGISTRY and TOOL_REGISTRY[s["type"]].order >= split_order
    ]

    out = apply_edit_stack(linear_rgb, pre_edits, heal_layers=heal_layers)
    for mask_u8, layer_edits, feather in mask_layers:
        out = apply_masked_layer(out, mask_u8, layer_edits, feather=feather)

    for ov_lin, cfg in de_list:
        out = blend_overlay_image(
            out,
            ov_lin,
            blend_mode=str(cfg.get("blend_mode", "screen")),
            opacity=float(cfg.get("opacity", 65.0)),
            scale=float(cfg.get("scale", 1.0)),
            rotation=float(cfg.get("rotation", 0.0)),
            offset_x=float(cfg.get("offset_x", 0.0)),
            offset_y=float(cfg.get("offset_y", 0.0)),
        )

    out = apply_edit_stack(out, post_edits)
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
