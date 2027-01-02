"""Text Overlay plugin: crisp vector typography rendered identically on Export."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from backend.tools.base import ToolSpec, blend_srgb_mode, linear_to_srgb, srgb_to_linear

_FONT_MAP: dict[str, tuple[Path, ...]] = {
    "sans": (
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ),
    "serif": (
        Path(r"C:\Windows\Fonts\georgiab.ttf"),
        Path(r"C:\Windows\Fonts\timesbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
    ),
    "mono": (
        Path(r"C:\Windows\Fonts\consolab.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"),
    ),
    "display": (
        Path(r"C:\Windows\Fonts\impact.ttf"),
        Path(r"C:\Windows\Fonts\bahnschrift.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ),
}


def _load_font(style: str, size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = _FONT_MAP.get(style.lower(), _FONT_MAP["sans"])
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=max(10, size))
            except Exception:
                continue
    return ImageFont.load_default()


def _parse_hex_color(value: Any) -> tuple[int, int, int]:
    s = str(value or "#ffffff").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return (255, 255, 255)


def apply_text_overlays(
    rgb: np.ndarray, items: Iterable[dict[str, Any]]
) -> np.ndarray:
    """Composite crisp vector text layers onto linear RGB with blend modes."""
    active = [
        it
        for it in items
        if isinstance(it, dict)
        and it.get("enabled", True)
        and str(it.get("text", "")).strip()
        and float(it.get("opacity", 100.0)) >= 0.5
    ]
    if not active:
        return rgb

    h, w = rgb.shape[:2]
    short_edge = min(h, w)
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    out_srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    for it in active:
        text = str(it.get("text", "")).strip()[:120]
        x_norm = max(0.0, min(1.0, float(it.get("x", 0.5))))
        y_norm = max(0.0, min(1.0, float(it.get("y", 0.5))))
        scale_pct = max(2.0, min(35.0, float(it.get("scale", 9.0))))
        opacity = max(0.0, min(100.0, float(it.get("opacity", 100.0)))) / 100.0
        rotation = float(it.get("rotation", 0.0))
        font_style = str(it.get("font", "sans")).lower()
        blend_mode = str(it.get("blend_mode", "normal")).lower()
        color_rgb = _parse_hex_color(it.get("color", "#ffffff"))

        font_px = max(12, int(round((scale_pct / 100.0) * short_edge)))
        font = _load_font(font_style, font_px)

        # Render onto a tightly cropped RGBA sprite for speed & low memory at 45MP.
        dummy = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
        d_draw = ImageDraw.Draw(dummy)
        bbox = d_draw.multiline_textbbox((0, 0), text, font=font, align="center")
        tw = max(4, bbox[2] - bbox[0])
        th = max(4, bbox[3] - bbox[1])
        pad = max(8, int(round(font_px * 0.25)))

        sprite = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
        s_draw = ImageDraw.Draw(sprite)
        s_draw.multiline_text(
            (pad - bbox[0], pad - bbox[1]),
            text,
            font=font,
            fill=(*color_rgb, 255),
            align="center",
        )
        if abs(rotation) >= 0.2:
            sprite = sprite.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)

        sw, sh = sprite.size
        cx = int(round(x_norm * w))
        cy = int(round(y_norm * h))
        x0 = cx - sw // 2
        y0 = cy - sh // 2

        # Compute intersection with canvas bounds safely.
        dx0 = max(0, x0)
        dy0 = max(0, y0)
        dx1 = min(w, x0 + sw)
        dy1 = min(h, y0 + sh)
        if dx1 <= dx0 or dy1 <= dy0:
            continue

        sx0 = dx0 - x0
        sy0 = dy0 - y0
        sx1 = sx0 + (dx1 - dx0)
        sy1 = sy0 + (dy1 - dy0)

        crop_rgba = np.asarray(sprite, dtype=np.float32)[sy0:sy1, sx0:sx1] / 255.0
        top_rgb = crop_rgba[:, :, :3]
        alpha = crop_rgba[:, :, 3:4] * opacity

        roi = out_srgb[dy0:dy1, dx0:dx1]
        out_srgb[dy0:dy1, dx0:dx1] = blend_srgb_mode(roi, top_rgb, mode=blend_mode, alpha=alpha)

    return np.ascontiguousarray(srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_text_overlays(rgb, value) if isinstance(value, list) else rgb


TOOL = ToolSpec(
    key="text_overlay",
    label="Text Overlay",
    category="style",
    group="style",
    order=92.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Adds crisp draggable titles',
    tip='Renders vector typography in Sans, Serif, Mono, or Display with drag positioning, opacity, color, and blend modes matched at full export resolution.',
    region='whole frame',
    sample_preset={'text': 'RAWSEED', 'x': 0.5, 'y': 0.5, 'scale': 10, 'opacity': 85, 'color': '#ffffff', 'font': 'sans', 'blend_mode': 'normal', 'rotation': 0, 'enabled': True},
)
