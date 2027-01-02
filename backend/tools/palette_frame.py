"""Color Palette Extractor Gallery Frame plugin: dominant k-means swatches + hex codes.

100% pure mathematical image processing (OpenCV k-means + NumPy + PIL). Extracts
3, 5, or 6 dominant colors deterministically from the image's sRGB pixels, sorts
them by perceptual luminance, and renders a crisp Pantone/museum-style gallery
border containing the swatches, optional monospace #RRGGBB hex labels, and
optional EXIF camera metadata caption at full resolution on Export.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

_MONO_FONTS = (
    Path(r"C:\Windows\Fonts\consola.ttf"),
    Path(r"C:\Windows\Fonts\cour.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
)


def _load_mono_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for p in _MONO_FONTS:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=max(9, size))
            except Exception:
                continue
    return ImageFont.load_default()


def extract_dominant_palette(srgb: np.ndarray, count: int = 5) -> list[tuple[int, int, int]]:
    """Deterministically extract `count` dominant RGB (0..255) colors via k-means."""
    k = max(3, min(6, int(count)))
    h, w = srgb.shape[:2]
    # Downsample aggressively so k-means runs in a few milliseconds even on 45MP exports.
    max_side = 96
    scale = min(1.0, float(max_side) / float(max(h, w)))
    sw = max(8, int(round(w * scale)))
    sh = max(8, int(round(h * scale)))
    small = cv2.resize(srgb, (sw, sh), interpolation=cv2.INTER_AREA) if scale < 1.0 else srgb
    samples = np.clip(small.reshape(-1, 3) * 255.0, 0.0, 255.0).astype(np.float32)

    if len(samples) < k:
        avg = tuple(int(round(float(c))) for c in samples.mean(axis=0))
        return [avg] * k

    cv2.setRNGSeed(42)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 1.0)
    _, labels, centers = cv2.kmeans(
        samples,
        k,
        None,
        criteria,
        2,
        cv2.KMEANS_PP_CENTERS,
    )
    # Sort swatches left-to-right by perceptual luminance (dark -> light).
    colors = [
        (int(round(float(c[0]))), int(round(float(c[1]))), int(round(float(c[2]))))
        for c in centers
    ]
    colors.sort(key=lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
    return colors


def apply_palette_frame(
    rgb: np.ndarray,
    cfg: dict[str, Any],
    exif_caption: str = "",
) -> np.ndarray:
    """Wrap image in a gallery matte featuring dominant extracted color swatches."""
    if not isinstance(cfg, dict):
        return rgb

    style = str(cfg.get("style", "none")).lower()
    if style == "none":
        return rgb
    width_pct = max(0.0, min(18.0, float(cfg.get("width", 5.0))))
    if width_pct < 0.5:
        return rgb

    swatch_count = int(round(float(cfg.get("swatches", 5))))
    if swatch_count not in (3, 5, 6):
        swatch_count = 5
    show_hex = bool(cfg.get("show_hex", True))
    show_caption = bool(cfg.get("caption", False)) and bool(exif_caption.strip())
    is_black = style == "black"

    h, w = rgb.shape[:2]
    short_edge = min(w, h)
    border = max(6, int(round((width_pct / 100.0) * short_edge)))

    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    palette = extract_dominant_palette(srgb, count=swatch_count)

    swatch_h = max(18, int(round(short_edge * 0.085)))
    hex_h = max(16, int(round(short_edge * 0.032))) if show_hex else 0
    cap_h = max(18, int(round(short_edge * 0.036))) if show_caption else 0
    gap = max(3, int(round(border * 0.28)))
    strip_h = border + swatch_h + hex_h + cap_h + max(6, int(round(border * 0.65)))

    new_w = w + border * 2
    new_h = h + border + strip_h

    # Warm manga paper white (#F7F6F2) or sumi black (#111111) matte.
    bg_u8 = (17, 17, 17) if is_black else (247, 246, 242)
    ink_u8 = (247, 246, 242) if is_black else (17, 17, 17)
    muted_u8 = (185, 185, 180) if is_black else (68, 68, 64)

    bg_f = np.array(bg_u8, dtype=np.float32) / 255.0
    framed = np.empty((new_h, new_w, 3), dtype=np.float32)
    framed[:, :, :] = bg_f[None, None, :]
    framed[border : border + h, border : border + w, :] = srgb

    # Render bottom swatch strip with PIL for crisp borders & monospace hex text.
    strip_img = Image.new("RGB", (new_w, strip_h), color=bg_u8)
    draw = ImageDraw.Draw(strip_img)

    usable_w = w
    total_gaps = gap * (swatch_count - 1)
    sw_w = max(8, (usable_w - total_gaps) // swatch_count)
    # Center the row exactly under the photo width.
    row_w = sw_w * swatch_count + total_gaps
    start_x = border + max(0, (usable_w - row_w) // 2)
    top_y = max(6, int(round(border * 0.55)))
    outline_w = max(1, int(round(short_edge * 0.002)))

    hex_font = _load_mono_font(int(round(min(hex_h * 0.62, sw_w * 0.21)))) if show_hex else None
    for idx, col in enumerate(palette):
        x0 = start_x + idx * (sw_w + gap)
        x1 = x0 + sw_w
        y0 = top_y
        y1 = y0 + swatch_h
        draw.rectangle((x0, y0, x1, y1), fill=col, outline=ink_u8, width=outline_w)
        if show_hex and hex_font is not None:
            label = f"#{col[0]:02X}{col[1]:02X}{col[2]:02X}"
            bbox = draw.textbbox((0, 0), label, font=hex_font)
            tw = bbox[2] - bbox[0]
            tx = x0 + max(0, (sw_w - tw) // 2)
            ty = y1 + max(3, int(round(hex_h * 0.16)))
            draw.text((tx, ty), label, fill=ink_u8, font=hex_font)

    if show_caption:
        cap_font = _load_mono_font(int(round(min(cap_h * 0.56, new_w * 0.019))))
        text = exif_caption.strip()
        bbox = draw.textbbox((0, 0), text, font=cap_font)
        tw = bbox[2] - bbox[0]
        tx = max(border, (new_w - tw) // 2)
        ty = top_y + swatch_h + hex_h + max(4, int(round(cap_h * 0.22)))
        draw.text((tx, ty), text, fill=muted_u8, font=cap_font)

    framed[border + h :, :, :] = np.asarray(strip_img, dtype=np.float32) / 255.0
    return np.ascontiguousarray(srgb_to_linear(np.clip(framed, 0.0, 1.0)), dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    if isinstance(value, dict):
        return apply_palette_frame(rgb, value, exif_caption=str(value.get("exif_caption", "")))
    return rgb


TOOL = ToolSpec(
    key="palette_frame",
    label="Palette Frame",
    category="style",
    group="style",
    order=96.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Gallery border with color swatches',
    tip='Extracts 3, 5, or 6 dominant colors via deterministic OpenCV k-means and displays them along the bottom matte with optional hex codes and EXIF.',
    region='edges / colors',
    sample_preset={'enabled': True, 'style': 'white', 'width': 5, 'swatches': 5, 'show_hex': 1, 'caption': 0},
)
