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
from backend.tools.bloom import apply_bloom
from backend.tools.bokeh import apply_bokeh
from backend.tools.bw_darkroom import apply_bw_darkroom
from backend.tools.chromatic_aberration import apply_chromatic_aberration
from backend.tools.color_grade import apply_color_grade
from backend.tools.curves import apply_curves
from backend.tools.denoise_luma import apply_denoise_combined
from backend.tools.double_exposure import blend_overlay_image
from backend.tools.drama import apply_drama
from backend.tools.frames import apply_frame
from backend.tools.glamour_glow import apply_glamour_glow
from backend.tools.grain import apply_film_grain
from backend.tools.grunge import apply_grunge
from backend.tools.halation import apply_halation
from backend.tools.hdr_scape import apply_hdr_scape
from backend.tools.heal import inpaint_strokes
from backend.tools.hsl import apply_hsl
from backend.tools.motion_blur import apply_motion_blur
from backend.tools.noir import apply_noir
from backend.tools.perspective import apply_perspective
from backend.tools.retrolux import apply_retrolux
from backend.tools.selective import apply_selective_pins
from backend.tools.signature import apply_signature
from backend.tools.straighten import inscribed_crop_size
from backend.tools.text_overlay import apply_text_overlays
from backend.tools.tonal_mid import apply_tonal_contrast_combined
from backend.tools.vintage import apply_vintage

_PREVIEW_JPEG_QUALITY = 88
_EXPORT_JPEG_QUALITY = 95

EDIT_TYPES = frozenset(TOOL_REGISTRY.keys())
MASKABLE_EDIT_TYPES = MASKABLE_KEYS
_DENOISE_KEYS = frozenset({"denoise_luma", "denoise_color"})
_TONAL_KEYS = frozenset({"tonal_low", "tonal_mid", "tonal_high"})
_COMPLEX_KEYS = frozenset(
    {
        "curves", "hsl", "color_grade", "selective", "perspective", "frames", "heal", "double_exposure",
        "bloom", "bokeh", "halation", "chromatic_aberration", "glamour_glow", "motion_blur",
        "bw_darkroom", "drama", "hdr_scape", "vintage", "retrolux", "noir", "grunge", "text_overlay", "signature",
    }
)


def _normalize_active_params(edits: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Flatten enabled edit steps into validated parameter values via TOOL_REGISTRY."""
    values: dict[str, Any] = {}
    for step in edits:
        if not step.get("enabled", True):
            continue
        key = step.get("type")
        spec = TOOL_REGISTRY.get(key)
        if spec is None or key in _COMPLEX_KEYS:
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
    """Execute tool plugins with single-pass denoise, tonal contrast, and grain_size."""
    denoise_done = False
    tonal_done = False
    params_map = {t.key: v for t, v in active_tools}
    has_both_denoise = "denoise_luma" in params_map and "denoise_color" in params_map
    tonal_count = sum(1 for k in _TONAL_KEYS if k in params_map)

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
        if tonal_count > 1 and tool.key in _TONAL_KEYS:
            if not tonal_done:
                out = apply_tonal_contrast_combined(
                    out,
                    low=float(params_map.get("tonal_low", 0.0)),
                    mid=float(params_map.get("tonal_mid", 0.0)),
                    high=float(params_map.get("tonal_high", 0.0)),
                )
                tonal_done = True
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
    extra_layers: dict[str, Any] | None = None,
    exif_caption: str = "",
) -> np.ndarray:
    """Run global + perspective + heal, curves/hsl/grade/selective, masks, double exp, film, frames."""
    edits_list = list(global_edits)
    de_list = list(double_exposure_layers)
    extra = extra_layers or {}

    perspective_cfg = extra.get("perspective")
    curves_cfg = extra.get("curves")
    hsl_cfg = extra.get("hsl")
    color_grade_cfg = extra.get("color_grade")
    selective_pins = extra.get("selective") or []
    frame_cfg = extra.get("frames")

    def _split(lo: float, hi: float) -> list[dict[str, Any]]:
        return [
            s
            for s in edits_list
            if s.get("type") in TOOL_REGISTRY
            and lo <= TOOL_REGISTRY[s["type"]].order < hi
        ]

    # Stage 1: WB, exposure, rotate, flip, straighten
    out = apply_edit_stack(linear_rgb, _split(-1000.0, 32.0))
    # Stage 2: Perspective homography keystone correction
    if perspective_cfg:
        out = apply_perspective(out, perspective_cfg)
    # Stage 3: Crop + Heal strokes + pre-curve tone/dehaze/denoise/clarity/structure/sharpness
    out = apply_edit_stack(out, _split(32.0, 59.0), heal_layers=heal_layers)
    # Stage 4: Curves (monotone cubic 4096 LUT)
    if curves_cfg:
        out = apply_curves(out, curves_cfg)
    # Stage 5: Vibrance, Saturation, HSL
    out = apply_edit_stack(out, _split(59.0, 62.0))
    if hsl_cfg:
        out = apply_hsl(out, hsl_cfg)
    # Stage 6: Colour Grade (3-way) + B&W
    if color_grade_cfg:
        out = apply_color_grade(out, color_grade_cfg)
    out = apply_edit_stack(out, _split(62.0, 67.0))
    # Stage 7: Selective Tap-Point (CIE Lab + radial U-Point pins)
    if selective_pins:
        out = apply_selective_pins(out, selective_pins)
    # Stage 8: Brush Masks (OpenCV feathered alpha blend)
    for mask_u8, layer_edits, feather in mask_layers:
        out = apply_masked_layer(out, mask_u8, layer_edits, feather=feather)
    # Stage 9: Double Exposure layers (unified under Film Preset, Vignette & Grain)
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
    # Stage 10a: Existing Film Preset & Vignette + Layer 9 Look & Tone plugins
    out = apply_edit_stack(out, _split(67.0, 71.0))
    if extra.get("drama"):
        out = apply_drama(out, extra["drama"])
    if extra.get("hdr_scape"):
        out = apply_hdr_scape(out, extra["hdr_scape"])
    if extra.get("bw_darkroom"):
        out = apply_bw_darkroom(out, extra["bw_darkroom"])
    if extra.get("vintage"):
        out = apply_vintage(out, extra["vintage"])
    if extra.get("retrolux"):
        out = apply_retrolux(out, extra["retrolux"])
    if extra.get("noir"):
        out = apply_noir(out, extra["noir"])
    # Stage 10b: Optical & Lens Effects
    if extra.get("bokeh"):
        out = apply_bokeh(out, extra["bokeh"])
    if extra.get("motion_blur"):
        out = apply_motion_blur(out, extra["motion_blur"])
    if extra.get("chromatic_aberration"):
        out = apply_chromatic_aberration(out, extra["chromatic_aberration"])
    if extra.get("bloom"):
        out = apply_bloom(out, extra["bloom"])
    if extra.get("halation"):
        out = apply_halation(out, extra["halation"])
    if extra.get("glamour_glow"):
        out = apply_glamour_glow(out, extra["glamour_glow"])
    # Stage 10c: Organic Film Grain & Procedural Grunge Texture
    out = apply_edit_stack(out, _split(71.0, 95.0))
    if extra.get("grunge"):
        out = apply_grunge(out, extra["grunge"])
    # Stage 10d: Crisp Vector Text Overlays
    if extra.get("text_overlay"):
        out = apply_text_overlays(out, extra["text_overlay"])
    # Stage 10e: Signature (PNG Watermark RGBA alpha composite)
    if extra.get("signature"):
        out = apply_signature(out, extra["signature"])
    # Stage 11: Gallery Frames + optional EXIF caption (always last)
    if frame_cfg:
        out = apply_frame(out, frame_cfg, exif_caption=exif_caption)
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
