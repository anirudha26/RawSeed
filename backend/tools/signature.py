"""Signature (PNG Watermark) plugin + private local signatures/ library.

100% pure mathematical floating-point RGBA alpha compositing (NumPy / OpenCV / Pillow).
All saved signature PNGs live inside the gitignored local `signatures/` folder.
"""

from __future__ import annotations

import io
import json
import re
import threading
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

SIGNATURES_DIR = Path(__file__).resolve().parent.parent.parent / "signatures"
_INDEX_FILE = SIGNATURES_DIR / "index.json"
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_ID_RE = re.compile(r"^sig_[a-f0-9]{16}$")
_LOCK = threading.Lock()

# Ink RGB targets in display sRGB [0, 1].
_INK_COLORS: dict[str, tuple[float, float, float]] = {
    "white": (1.0, 1.0, 1.0),
    "black": (0.0, 0.0, 0.0),
    "gold": (0.898, 0.722, 0.294),  # Warm Gold (#e5b84b)
}


class SignatureError(ValueError):
    """Raised when a signature PNG fails validation or is missing."""


def _ensure_dir() -> None:
    SIGNATURES_DIR.mkdir(parents=True, exist_ok=True)


def _read_index() -> list[dict[str, Any]]:
    _ensure_dir()
    if not _INDEX_FILE.exists():
        return []
    try:
        data = json.loads(_INDEX_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_index(items: list[dict[str, Any]]) -> None:
    _ensure_dir()
    tmp = _INDEX_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
    tmp.replace(_INDEX_FILE)


def _safe_png_path(sig_id: str) -> Path:
    """Validate sig_id format and enforce strict containment inside SIGNATURES_DIR."""
    if not _ID_RE.match(str(sig_id or "")):
        raise SignatureError("Invalid signature ID.")
    root = SIGNATURES_DIR.resolve()
    path = (root / f"{sig_id}.png").resolve()
    if path.parent != root:
        raise SignatureError("Invalid signature path.")
    return path


def _public_record(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": rec["id"],
        "name": rec["name"],
        "width": int(rec["width"]),
        "height": int(rec["height"]),
        "created_at": rec.get("created_at", 0),
        "preview_url": f"/api/signatures/{rec['id']}/image",
    }


def list_signatures() -> list[dict[str, Any]]:
    with _LOCK:
        items = _read_index()
        valid = [r for r in items if _safe_png_path(r.get("id", "")).exists()]
        return [_public_record(r) for r in valid]


def save_signature_png(raw_bytes: bytes, original_name: str) -> dict[str, Any]:
    """Validate a transparent PNG, auto-trim empty outer margin, and save locally."""
    if not raw_bytes:
        raise SignatureError("Empty file.")
    if len(raw_bytes) > _MAX_UPLOAD_BYTES:
        raise SignatureError("Signature PNG exceeds 10 MB limit.")
    if not original_name.lower().endswith(".png"):
        raise SignatureError("Only transparent .PNG signature files are supported.")
    if not raw_bytes.startswith(_PNG_MAGIC):
        raise SignatureError("File is not a valid PNG image.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            im.load()
            rgba = im.convert("RGBA")
    except Exception as exc:
        raise SignatureError(f"Could not decode PNG: {exc}") from exc

    # Auto-trim fully transparent outer margins so snap padding aligns flush to ink.
    alpha_band = rgba.getchannel("A")
    bbox = alpha_band.getbbox()
    if bbox is None:
        raise SignatureError("PNG appears completely transparent (no visible signature ink).")
    rgba = rgba.crop(bbox)

    sig_id = f"sig_{uuid.uuid4().hex[:16]}"
    target = _safe_png_path(sig_id)
    _ensure_dir()
    rgba.save(target, format="PNG", optimize=True)

    stem = Path(original_name).stem.strip()
    display_name = re.sub(r"[^\w\s.\-]", "", stem)[:48].strip() or "Signature"
    rec = {
        "id": sig_id,
        "name": display_name,
        "width": rgba.width,
        "height": rgba.height,
        "created_at": int(time.time()),
    }

    with _LOCK:
        items = _read_index()
        items.append(rec)
        _write_index(items)
    _load_signature_rgba_cached.cache_clear()
    return _public_record(rec)


def get_signature_bytes(sig_id: str) -> bytes | None:
    try:
        path = _safe_png_path(sig_id)
    except SignatureError:
        return None
    if not path.exists():
        return None
    return path.read_bytes()


def delete_signature(sig_id: str) -> bool:
    try:
        path = _safe_png_path(sig_id)
    except SignatureError:
        return False
    existed = path.exists()
    if existed:
        path.unlink()
    with _LOCK:
        items = _read_index()
        next_items = [r for r in items if r.get("id") != sig_id]
        changed = len(next_items) != len(items)
        if changed:
            _write_index(next_items)
    _load_signature_rgba_cached.cache_clear()
    return existed or changed


@lru_cache(maxsize=16)
def _load_signature_rgba_cached(sig_id: str, mtime_ns: int) -> np.ndarray:
    path = _safe_png_path(sig_id)
    with Image.open(path) as im:
        rgba = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
    return np.ascontiguousarray(rgba, dtype=np.float32)


def load_signature_rgba(sig_id: str) -> np.ndarray | None:
    try:
        path = _safe_png_path(sig_id)
    except SignatureError:
        return None
    if not path.exists():
        return None
    return _load_signature_rgba_cached(sig_id, path.stat().st_mtime_ns)


def apply_signature(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Composite a saved transparent RGBA signature over linear RGB float32."""
    if not isinstance(cfg, dict):
        return rgb
    sig_id = str(cfg.get("signature_id", "")).strip()
    if not sig_id:
        return rgb

    rgba = load_signature_rgba(sig_id)
    if rgba is None or rgba.size == 0:
        return rgb

    scale_pct = max(5.0, min(60.0, float(cfg.get("scale", 22.0))))
    opacity = max(10.0, min(100.0, float(cfg.get("opacity", 90.0)))) / 100.0
    ink_mode = str(cfg.get("ink", "original")).lower()
    x_norm = max(0.0, min(1.0, float(cfg.get("x", 0.85))))
    y_norm = max(0.0, min(1.0, float(cfg.get("y", 0.88))))

    h, w = rgb.shape[:2]
    sh_src, sw_src = rgba.shape[:2]
    if sh_src <= 0 or sw_src <= 0:
        return rgb

    # Proportional sizing relative to photo width guarantees preview/export parity.
    target_w = max(8, int(round((scale_pct / 100.0) * w)))
    target_h = max(4, int(round(target_w * (sh_src / float(sw_src)))))

    interp = cv2.INTER_AREA if target_w < sw_src else cv2.INTER_CUBIC
    resized = cv2.resize(rgba, (target_w, target_h), interpolation=interp)

    # Smooth anti-aliased alpha channel is preserved verbatim across all ink modes.
    alpha = np.clip(resized[:, :, 3:4], 0.0, 1.0) * opacity
    if ink_mode in _INK_COLORS:
        ink_rgb = np.array(_INK_COLORS[ink_mode], dtype=np.float32)[None, None, :]
        src_rgb = np.broadcast_to(ink_rgb, (target_h, target_w, 3))
    else:
        src_rgb = np.clip(resized[:, :, :3], 0.0, 1.0)

    cx = int(round(x_norm * w))
    cy = int(round(y_norm * h))
    x0 = cx - target_w // 2
    y0 = cy - target_h // 2

    dx0 = max(0, x0)
    dy0 = max(0, y0)
    dx1 = min(w, x0 + target_w)
    dy1 = min(h, y0 + target_h)
    if dx1 <= dx0 or dy1 <= dy0:
        return rgb

    sx0 = dx0 - x0
    sy0 = dy0 - y0
    sx1 = sx0 + (dx1 - dx0)
    sy1 = sy0 + (dy1 - dy0)

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    out_srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    roi = out_srgb[dy0:dy1, dx0:dx1]
    a_roi = alpha[sy0:sy1, sx0:sx1]
    s_roi = src_rgb[sy0:sy1, sx0:sx1]
    out_srgb[dy0:dy1, dx0:dx1] = np.clip(roi * (1.0 - a_roi) + s_roi * a_roi, 0.0, 1.0)

    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_signature(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="signature",
    label="Signature",
    category="style",
    group="style",
    order=93.5,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Stamps saved PNG watermark',
    tip='Composites transparent PNG watermarks using floating-point alpha blending with corner snapping and Original/White/Black/Gold ink recolor.',
    region='whole frame (corner)',
    sample_preset=None,
)
