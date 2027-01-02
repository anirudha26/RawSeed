"""Gallery Frames plugin: crisp white/black borders + optional EXIF metadata caption."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\segoeui.ttf"),
    Path(r"C:\Windows\Fonts\arial.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for path in _FONT_CANDIDATES:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=max(10, size))
            except Exception:
                continue
    return ImageFont.load_default()


def apply_frame(
    rgb: np.ndarray,
    cfg: dict[str, Any],
    exif_caption: str = "",
) -> np.ndarray:
    """Wrap image in a gallery border with optional bottom EXIF caption."""
    if not isinstance(cfg, dict):
        return rgb

    width_pct = max(0.0, min(20.0, float(cfg.get("width", 0.0))))
    if width_pct < 0.2:
        return rgb

    style = str(cfg.get("style", "white")).lower()
    is_black = style == "black"
    show_caption = bool(cfg.get("caption", False)) and bool(exif_caption.strip())

    h, w = rgb.shape[:2]
    short_edge = min(w, h)
    border = max(4, int(round((width_pct / 100.0) * short_edge)))
    bottom_extra = int(round(border * 1.1)) if show_caption else 0

    new_w = w + border * 2
    new_h = h + border * 2 + bottom_extra

    bg_val = 0.04 if is_black else 0.985
    text_rgb = (212, 212, 220) if is_black else (42, 42, 48)

    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    framed_srgb = np.full((new_h, new_w, 3), bg_val, dtype=np.float32)
    framed_srgb[border : border + h, border : border + w, :] = srgb

    if show_caption:
        # Render caption onto a small strip for crisp typography & low RAM usage.
        strip_h = border + bottom_extra
        strip_rgb = np.full((strip_h, new_w, 3), int(round(bg_val * 255)), dtype=np.uint8)
        pil_strip = Image.fromarray(strip_rgb, mode="RGB")
        draw = ImageDraw.Draw(pil_strip)
        font_size = max(12, int(round(min(strip_h * 0.34, new_w * 0.022))))
        font = _load_font(font_size)
        text = exif_caption.strip()
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = max(border, (new_w - tw) // 2)
        ty = max(2, (strip_h - th) // 2)
        draw.text((tx, ty), text, fill=text_rgb, font=font)
        framed_srgb[border + h :, :, :] = np.asarray(pil_strip, dtype=np.float32) / 255.0

    return np.ascontiguousarray(srgb_to_linear(np.clip(framed_srgb, 0.0, 1.0)), dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    if isinstance(value, dict):
        return apply_frame(rgb, value, exif_caption=str(value.get("exif_caption", "")))
    return rgb


TOOL = ToolSpec(
    key="frames",
    label="Frames",
    category="style",
    group="style",
    order=95.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Wraps photo in gallery border',
    tip='Adds crisp White or Black matte borders with adjustable width and an optional bottom EXIF camera caption at full resolution.',
    region='edges / whole frame',
    sample_preset={'enabled': True, 'style': 'white', 'width': 5, 'caption': True},
)
