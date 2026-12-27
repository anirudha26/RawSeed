"""Pure mathematical image decoding, 16-bit caching, and preview/export rendering."""

from __future__ import annotations

import base64
import io
import os
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional

import cv2
import numpy as np
import rawpy
from PIL import Image, ImageOps

from backend.edit_pipeline import (
    apply_full_pipeline,
    encode_export_jpeg,
    encode_export_tiff16,
    encode_mask_overlay_jpeg,
    encode_preview_jpeg,
    has_geometry_edits,
    linear_to_srgb,
)

RAW_EXTENSIONS = frozenset(
    {".cr3", ".cr2", ".dng", ".arw", ".nef", ".raf", ".orf", ".rw2", ".pef", ".srw", ".raw"}
)
JPEG_EXTENSIONS = frozenset({".jpg", ".jpeg"})
PNG_EXTENSIONS = frozenset({".png"})
SUPPORTED_EXTENSIONS = RAW_EXTENSIONS | JPEG_EXTENSIONS
OVERLAY_EXTENSIONS = SUPPORTED_EXTENSIONS | PNG_EXTENSIONS

MAX_PREVIEW_EDGE = 1200
ORIGINAL_PREVIEW_JPEG_QUALITY = 90


class UnsupportedFormatError(ValueError):
    """Raised when an uploaded file extension is not supported."""


class ImageDecodeError(RuntimeError):
    """Raised when an image cannot be decoded."""


class RawSensorParamsRequiredError(RuntimeError):
    """Raised when a .raw file lacks camera headers and needs sensor dimensions/layout."""


_BAYER_TO_CV2: dict[str, int] = {
    # OpenCV names Bayer codes after the (1,1) bottom-right sub-block (verified against cv2 5.x):
    "RGGB": cv2.COLOR_BayerBG2RGB,  # (0,0) = R
    "BGGR": cv2.COLOR_BayerRG2RGB,  # (0,0) = B
    "GRBG": cv2.COLOR_BayerGB2RGB,  # (0,1) = R
    "GBRG": cv2.COLOR_BayerGR2RGB,  # (0,1) = B
}


def get_libraw_version() -> str:
    """Return the bundled LibRaw version string from rawpy."""
    version = rawpy.libraw_version
    return ".".join(str(part) for part in version)


def validate_extension(filename: str) -> str:
    """Return normalized lowercase extension or raise UnsupportedFormatError."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(e.upper() for e in SUPPORTED_EXTENSIONS))
        raise UnsupportedFormatError(
            f"Unsupported file type '{ext or '(none)'}'. Supported formats: {allowed}."
        )
    return ext


def srgb_to_linear(arr: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 inverse sRGB transfer function on [0, 1] float32."""
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def _decode_raw_to_linear16(data: bytes) -> np.ndarray:
    """Decode camera RAW bytes to a full-resolution linear sRGB uint16 array."""
    with rawpy.imread(io.BytesIO(data)) as raw:
        rgb16 = raw.postprocess(
            use_camera_wb=True,
            no_auto_bright=True,
            output_color=rawpy.ColorSpace.sRGB,
            output_bps=16,
            gamma=(1, 1),
        )
    return np.ascontiguousarray(rgb16, dtype=np.uint16)


def validate_overlay_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in OVERLAY_EXTENSIONS:
        allowed = ", ".join(sorted(e.upper() for e in OVERLAY_EXTENSIONS))
        raise UnsupportedFormatError(
            f"Unsupported overlay type '{ext or '(none)'}'. Supported: {allowed}."
        )
    return ext


def _decode_raster_to_linear16(data: bytes) -> np.ndarray:
    """Decode JPEG bytes (with EXIF rotation) to linear sRGB uint16 array."""
    with Image.open(io.BytesIO(data)) as img:
        transposed = ImageOps.exif_transpose(img)
        rgb8 = transposed.convert("RGB")
        arr_srgb = np.asarray(rgb8, dtype=np.float32) / 255.0
    arr_linear = srgb_to_linear(arr_srgb)
    rgb16 = np.clip(np.rint(arr_linear * 65535.0), 0, 65535).astype(np.uint16)
    return np.ascontiguousarray(rgb16, dtype=np.uint16)


def _compute_preview_size(width: int, height: int, max_edge: int) -> tuple[int, int]:
    """Compute aspect-preserving dimensions capped at max_edge (never upscales)."""
    longest = max(width, height)
    if longest <= max_edge:
        return width, height
    scale = max_edge / float(longest)
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    return new_w, new_h


def _downsample_linear_f32(linear_f32: np.ndarray, max_edge: int) -> np.ndarray:
    """Downsample float32 linear RGB per channel with LANCZOS (never upscales)."""
    height, width = linear_f32.shape[:2]
    preview_w, preview_h = _compute_preview_size(width, height, max_edge)
    if (preview_w, preview_h) == (width, height):
        return np.ascontiguousarray(linear_f32, dtype=np.float32)

    channels = []
    for ch in range(3):
        plane = Image.fromarray(np.ascontiguousarray(linear_f32[:, :, ch]), mode="F")
        resized_plane = plane.resize((preview_w, preview_h), Image.Resampling.LANCZOS)
        channels.append(np.asarray(resized_plane, dtype=np.float32))
    return np.maximum(np.stack(channels, axis=-1), 0.0)


def _build_preview_base_f32(
    linear16: np.ndarray, max_edge: int = MAX_PREVIEW_EDGE
) -> np.ndarray:
    """Build cached 1200px linear-sRGB float32 working buffer from full uint16."""
    height, width = linear16.shape[:2]
    preview_w, preview_h = _compute_preview_size(width, height, max_edge)
    if (preview_w, preview_h) != (width, height):
        channels = []
        for ch in range(3):
            plane = Image.fromarray(linear16[:, :, ch].astype(np.float32), mode="F")
            resized_plane = plane.resize((preview_w, preview_h), Image.Resampling.LANCZOS)
            channels.append(np.asarray(resized_plane, dtype=np.float32))
        linear_small = np.stack(channels, axis=-1) / 65535.0
    else:
        linear_small = linear16.astype(np.float32) / 65535.0
    return np.ascontiguousarray(np.maximum(linear_small, 0.0), dtype=np.float32)


def _encode_original_preview(linear_small: np.ndarray) -> bytes:
    """Encode the unedited 1200px linear float32 preview buffer to JPEG."""
    srgb_small = linear_to_srgb(np.clip(linear_small, 0.0, 1.0))
    rgb8 = np.clip(np.rint(srgb_small * 255.0), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb8, mode="RGB").save(
        buf, format="JPEG", quality=ORIGINAL_PREVIEW_JPEG_QUALITY, optimize=True
    )
    return buf.getvalue()


def _format_exif_caption(
    model: str = "",
    focal: float | None = None,
    aperture: float | None = None,
    shutter: str = "",
    iso: str = "",
) -> str:
    parts: list[str] = []
    if model:
        parts.append(model.strip())
    if focal and focal > 0:
        f_txt = f"{int(round(focal))}mm" if abs(focal - round(focal)) < 0.05 else f"{focal:.1f}mm"
        parts.append(f_txt)
    if aperture and aperture > 0:
        a_txt = f"f/{int(round(aperture))}" if abs(aperture - round(aperture)) < 0.05 else f"f/{aperture:.1f}"
        parts.append(a_txt)
    if shutter:
        parts.append(shutter)
    if iso:
        parts.append(f"ISO {iso}")
    return " · ".join(parts)


def _extract_exif_caption(data: bytes, ext: str) -> str:
    """Best-effort camera EXIF caption via Pillow (JPEG) or exifread (RAW)."""
    # 1. Try Pillow for JPEG
    if ext in JPEG_EXTENSIONS:
        try:
            with Image.open(io.BytesIO(data)) as img:
                exif = img.getexif()
                if exif:
                    model = str(exif.get(272, "") or "").strip()
                    sub = exif.get_ifd(0x8769) if hasattr(exif, "get_ifd") else {}
                    focal_raw = sub.get(37386)
                    fnum_raw = sub.get(33437)
                    exp_raw = sub.get(33434)
                    iso_raw = sub.get(34855)
                    focal = float(focal_raw) if focal_raw else None
                    ap = float(fnum_raw) if fnum_raw else None
                    sh = ""
                    if exp_raw:
                        ev = float(exp_raw)
                        sh = f"1/{int(round(1.0 / ev))}s" if 0 < ev < 0.5 else f"{ev:.1f}s"
                    iso = str(iso_raw[0] if isinstance(iso_raw, (list, tuple)) else iso_raw) if iso_raw else ""
                    cap = _format_exif_caption(model, focal, ap, sh, iso)
                    if cap:
                        return cap
        except Exception:
            pass

    # 2. Try exifread for RAW / TIFF / fallback
    try:
        import exifread

        tags = exifread.process_file(io.BytesIO(data), details=False)
        model = str(tags.get("Image Model", "") or "").strip()
        focal = None
        if "EXIF FocalLength" in tags:
            v = tags["EXIF FocalLength"].values[0]
            focal = float(v.num) / float(v.den) if getattr(v, "den", 0) else float(v)
        ap = None
        if "EXIF FNumber" in tags:
            v = tags["EXIF FNumber"].values[0]
            ap = float(v.num) / float(v.den) if getattr(v, "den", 0) else float(v)
        sh = ""
        if "EXIF ExposureTime" in tags:
            v = tags["EXIF ExposureTime"].values[0]
            ev = float(v.num) / float(v.den) if getattr(v, "den", 0) else float(v)
            sh = f"1/{int(round(1.0 / ev))}s" if 0 < ev < 0.5 else f"{ev:.1f}s"
        iso = str(tags.get("EXIF ISOSpeedRatings", "") or "").strip()
        return _format_exif_caption(model, focal, ap, sh, iso)
    except Exception:
        return ""


@dataclass
class CachedImage:
    """Active full-resolution 16-bit image, linear preview base, and original JPEG."""

    image_id: str
    filename: str
    format: str
    full_image: np.ndarray
    preview_base: np.ndarray
    preview_jpeg: bytes
    width: int
    height: int
    preview_width: int
    preview_height: int
    bit_depth: int
    color_space: str
    memory_mb: float
    decode_ms: int
    exif_caption: str = ""

    def to_metadata(self) -> dict:
        return {
            "image_id": self.image_id,
            "filename": self.filename,
            "format": self.format,
            "width": self.width,
            "height": self.height,
            "preview_width": self.preview_width,
            "preview_height": self.preview_height,
            "bit_depth": self.bit_depth,
            "color_space": self.color_space,
            "memory_mb": round(self.memory_mb, 1),
            "decode_ms": self.decode_ms,
            "exif_caption": self.exif_caption,
            "preview_url": f"/api/preview/{self.image_id}",
            "original_preview_url": f"/api/preview/{self.image_id}",
        }


class ImageCache:
    """Thread-safe multi-user LRU image cache (up to 6 images / bounded RAM)."""

    def __init__(self, max_items: int = 6) -> None:
        self._lock = threading.Lock()
        self._max_items = max(1, int(max_items))
        self._items: dict[str, CachedImage] = {}

    def set(self, image: CachedImage) -> None:
        with self._lock:
            self._items.pop(image.image_id, None)
            self._items[image.image_id] = image
            while len(self._items) > self._max_items:
                oldest_id = next(iter(self._items))
                self._items.pop(oldest_id, None)
                masks.clear_for_image(oldest_id)
                overlays.clear_for_image(oldest_id)

    def get(self, image_id: str) -> Optional[CachedImage]:
        with self._lock:
            img = self._items.get(image_id)
            if img is not None:
                # Refresh LRU position
                self._items.pop(image_id, None)
                self._items[image_id] = img
            return img

    def has_image(self) -> bool:
        with self._lock:
            return bool(self._items)


class MaskStore:
    """Thread-safe in-memory store for 0-255 uint8 brush masks tied to active image."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._masks: dict[str, tuple[str, np.ndarray]] = {}

    def create(self, image_id: str, mask_u8: np.ndarray) -> str:
        mask_id = f"m-{uuid.uuid4().hex[:16]}"
        with self._lock:
            self._masks[mask_id] = (image_id, np.ascontiguousarray(mask_u8, dtype=np.uint8))
        return mask_id

    def update(self, mask_id: str, mask_u8: np.ndarray) -> bool:
        with self._lock:
            entry = self._masks.get(mask_id)
            if entry is None:
                return False
            self._masks[mask_id] = (entry[0], np.ascontiguousarray(mask_u8, dtype=np.uint8))
            return True

    def get(self, mask_id: str, image_id: str | None = None) -> Optional[np.ndarray]:
        with self._lock:
            entry = self._masks.get(mask_id)
            if entry is None:
                return None
            if image_id is not None and entry[0] != image_id:
                return None
            return entry[1]

    def delete(self, mask_id: str) -> bool:
        with self._lock:
            return self._masks.pop(mask_id, None) is not None

    def clear_for_image(self, image_id: str) -> None:
        with self._lock:
            dead = [k for k, v in self._masks.items() if v[0] == image_id]
            for k in dead:
                self._masks.pop(k, None)

    def clear_all(self) -> None:
        with self._lock:
            self._masks.clear()


def decode_mask_png(mask_png_b64: str) -> tuple[np.ndarray, float]:
    """Decode base64 PNG (grayscale/RGBA/RGB) into a 0-255 uint8 mask and coverage %."""
    raw_b64 = (mask_png_b64 or "").strip()
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    if not raw_b64:
        raise ImageDecodeError("Mask PNG payload is empty.")

    try:
        png_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception as exc:
        raise ImageDecodeError(f"Invalid base64 mask payload: {exc}") from exc

    arr = np.frombuffer(png_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if decoded is None:
        raise ImageDecodeError("Failed to decode mask PNG.")

    if decoded.ndim == 2:
        mask_u8 = decoded
    elif decoded.ndim == 3 and decoded.shape[2] == 4:
        # HTML5 canvas masks commonly store opacity in alpha channel.
        alpha_ch = decoded[:, :, 3]
        if int(alpha_ch.min()) == 255 and int(decoded[:, :, 0].min()) < 255:
            mask_u8 = cv2.cvtColor(decoded[:, :, :3], cv2.COLOR_BGR2GRAY)
        else:
            mask_u8 = alpha_ch
    elif decoded.ndim == 3 and decoded.shape[2] == 3:
        mask_u8 = cv2.cvtColor(decoded, cv2.COLOR_BGR2GRAY)
    else:
        raise ImageDecodeError(f"Unexpected mask shape: {decoded.shape}")

    mask_u8 = np.ascontiguousarray(mask_u8, dtype=np.uint8)
    coverage_pct = round(float(np.count_nonzero(mask_u8 > 8)) * 100.0 / max(1, mask_u8.size), 1)
    return mask_u8, coverage_pct


@dataclass
class CachedOverlay:
    """Cached second image for Double Exposure (16-bit full-res + 1200px preview)."""

    overlay_id: str
    image_id: str
    filename: str
    full_image: np.ndarray
    preview_base: np.ndarray
    preview_jpeg: bytes
    width: int
    height: int


class OverlayStore:
    """Thread-safe store of overlay photos tied to the active base image."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._overlays: dict[str, CachedOverlay] = {}

    def add(self, overlay: CachedOverlay) -> None:
        with self._lock:
            self._overlays[overlay.overlay_id] = overlay

    def get(self, overlay_id: str, image_id: str | None = None) -> Optional[CachedOverlay]:
        with self._lock:
            ov = self._overlays.get(overlay_id)
            if ov is None:
                return None
            if image_id is not None and ov.image_id != image_id:
                return None
            return ov

    def delete(self, overlay_id: str) -> bool:
        with self._lock:
            return self._overlays.pop(overlay_id, None) is not None

    def clear_for_image(self, image_id: str) -> None:
        with self._lock:
            dead = [k for k, v in self._overlays.items() if v.image_id == image_id]
            for k in dead:
                self._overlays.pop(k, None)

    def clear_all(self) -> None:
        with self._lock:
            self._overlays.clear()


def decode_and_cache_overlay(image_id: str, filename: str, data: bytes) -> CachedOverlay:
    """Decode overlay RAW/JPEG/PNG to 16-bit full-res + 1200px linear preview."""
    ext = validate_overlay_extension(filename)
    if not data:
        raise ImageDecodeError("Uploaded overlay file is empty.")

    try:
        if ext in RAW_EXTENSIONS:
            linear16 = _decode_raw_to_linear16(data)
        else:
            linear16 = _decode_raster_to_linear16(data)
    except Exception as exc:
        raise ImageDecodeError(f"Failed to decode overlay {filename}: {exc}") from exc

    preview_base = _build_preview_base_f32(linear16, MAX_PREVIEW_EDGE)
    preview_jpeg = _encode_original_preview(preview_base)
    h, w = linear16.shape[:2]
    ov = CachedOverlay(
        overlay_id=f"ov-{uuid.uuid4().hex[:16]}",
        image_id=image_id,
        filename=Path(filename).name,
        full_image=linear16,
        preview_base=preview_base,
        preview_jpeg=preview_jpeg,
        width=w,
        height=h,
    )
    overlays.add(ov)
    return ov


cache = ImageCache()
masks = MaskStore()
overlays = OverlayStore()


def decode_and_cache(filename: str, data: bytes) -> CachedImage:
    """Validate, decode to 16-bit linear RGB, build 1200px preview base, and cache."""
    ext = validate_extension(filename)
    if not data:
        raise ImageDecodeError("Uploaded file is empty.")

    start = time.perf_counter()
    try:
        if ext in RAW_EXTENSIONS:
            try:
                linear16 = _decode_raw_to_linear16(data)
            except rawpy.LibRawFileUnsupportedError as exc:
                if ext == ".raw":
                    raise RawSensorParamsRequiredError(
                        f"'{Path(filename).name}' has no camera RAW header. Enter sensor parameters to decode it."
                    ) from exc
                raise
            fmt = ext.lstrip(".").upper()
        else:
            linear16 = _decode_raster_to_linear16(data)
            fmt = "JPG"
    except RawSensorParamsRequiredError:
        raise
    except Exception as exc:
        raise ImageDecodeError(f"Failed to decode {filename}: {exc}") from exc

    preview_base = _build_preview_base_f32(linear16, MAX_PREVIEW_EDGE)
    preview_bytes = _encode_original_preview(preview_base)
    exif_caption = _extract_exif_caption(data, ext)
    elapsed_ms = int(round((time.perf_counter() - start) * 1000))

    height, width = linear16.shape[:2]
    preview_h, preview_w = preview_base.shape[:2]
    memory_mb = (linear16.nbytes + preview_base.nbytes) / (1024.0 * 1024.0)

    cached = CachedImage(
        image_id=uuid.uuid4().hex,
        filename=Path(filename).name,
        format=fmt,
        full_image=linear16,
        preview_base=preview_base,
        preview_jpeg=preview_bytes,
        width=width,
        height=height,
        preview_width=preview_w,
        preview_height=preview_h,
        bit_depth=16,
        color_space="linear-sRGB",
        memory_mb=memory_mb,
        decode_ms=elapsed_ms,
        exif_caption=exif_caption,
    )
    cache.set(cached)
    return cached


def decode_raw_sensor_and_cache(
    filename: str,
    data: bytes,
    *,
    width: int,
    height: int,
    bit_depth: int = 16,
    endianness: str = "little",
    bayer_pattern: str = "RGGB",
) -> CachedImage:
    """Decode a headerless raw sensor binary dump via numpy.fromfile + cv2 demosaic."""
    if not data:
        raise ImageDecodeError("Uploaded file is empty.")
    if width <= 0 or height <= 0:
        raise ImageDecodeError("Width and Height must be positive integers.")
    if width * height > 120_000_000:
        raise ImageDecodeError("Image dimensions exceed 120 MP safety limit.")
    if bit_depth not in (8, 10, 12, 16):
        raise ImageDecodeError("Bit depth must be 8, 10, 12, or 16.")

    pattern = (bayer_pattern or "RGGB").upper()
    if pattern not in _BAYER_TO_CV2 and pattern != "MONO":
        raise ImageDecodeError("Bayer pattern must be RGGB, BGGR, GRBG, GBRG, or MONO.")

    endian = (endianness or "little").lower()
    if endian not in ("little", "big"):
        raise ImageDecodeError("Endianness must be 'little' or 'big'.")

    bytes_per_px = 1 if bit_depth == 8 else 2
    expected_bytes = width * height * bytes_per_px
    if len(data) < expected_bytes:
        raise ImageDecodeError(
            f"File is too small for {width}×{height} {bit_depth}-bit ({len(data):,} bytes vs {expected_bytes:,} expected)."
        )

    start = time.perf_counter()
    if bit_depth == 8:
        dtype = np.dtype(np.uint8)
    else:
        dtype = np.dtype("<u2" if endian == "little" else ">u2")

    # Write buffer briefly so decoding uses numpy.fromfile as specified.
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".raw") as tmp:
            tmp.write(data[:expected_bytes])
            tmp_path = tmp.name
        samples = np.fromfile(tmp_path, dtype=dtype, count=width * height)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    if samples.size != width * height:
        raise ImageDecodeError(
            f"Could not read {width * height:,} pixels from buffer (got {samples.size:,})."
        )

    plane = samples.reshape((height, width))
    max_val = float((1 << bit_depth) - 1)
    if bit_depth == 16:
        bayer16 = np.ascontiguousarray(plane, dtype=np.uint16)
    else:
        scaled = np.clip(plane.astype(np.float32), 0.0, max_val) * (65535.0 / max_val)
        bayer16 = np.ascontiguousarray(np.rint(scaled), dtype=np.uint16)

    if pattern == "MONO":
        linear16 = np.ascontiguousarray(np.repeat(bayer16[:, :, None], 3, axis=2), dtype=np.uint16)
    else:
        linear16 = np.ascontiguousarray(
            cv2.cvtColor(bayer16, _BAYER_TO_CV2[pattern]), dtype=np.uint16
        )

    preview_base = _build_preview_base_f32(linear16, MAX_PREVIEW_EDGE)
    preview_bytes = _encode_original_preview(preview_base)
    elapsed_ms = int(round((time.perf_counter() - start) * 1000))
    memory_mb = (linear16.nbytes + preview_base.nbytes) / (1024.0 * 1024.0)

    cached = CachedImage(
        image_id=uuid.uuid4().hex,
        filename=Path(filename).name,
        format=f"RAW-{bit_depth}b-{pattern}",
        full_image=linear16,
        preview_base=preview_base,
        preview_jpeg=preview_bytes,
        width=width,
        height=height,
        preview_width=preview_base.shape[1],
        preview_height=preview_base.shape[0],
        bit_depth=16,
        color_space="linear-sRGB",
        memory_mb=memory_mb,
        decode_ms=elapsed_ms,
        exif_caption=f"Sensor RAW · {width}×{height} · {bit_depth}-bit · {pattern}",
    )
    cache.set(cached)
    return cached


def _resolve_mask_layers(
    image_id: str, mask_layers: Iterable[dict[str, Any]]
) -> list[tuple[np.ndarray, list[dict[str, Any]], float]]:
    """Resolve enabled mask layer dicts into (mask_u8, edits, feather) tuples."""
    resolved: list[tuple[np.ndarray, list[dict[str, Any]], float]] = []
    for layer in mask_layers:
        if not layer.get("enabled", True):
            continue
        mask_id = layer.get("mask_id")
        if not mask_id:
            continue
        mask_u8 = masks.get(mask_id, image_id=image_id)
        if mask_u8 is None:
            continue
        layer_edits = list(layer.get("edits") or [])
        feather = float(layer.get("feather", 0.0))
        resolved.append((mask_u8, layer_edits, feather))
    return resolved


def _resolve_double_exposure_layers(
    image_id: str,
    de_layers: Iterable[dict[str, Any]],
    *,
    full_res: bool = False,
) -> list[tuple[np.ndarray, dict[str, Any]]]:
    resolved: list[tuple[np.ndarray, dict[str, Any]]] = []
    for layer in de_layers:
        if not layer.get("enabled", True):
            continue
        ov_id = layer.get("overlay_id")
        if not ov_id:
            continue
        ov = overlays.get(ov_id, image_id=image_id)
        if ov is None:
            continue
        if full_res:
            ov_lin = ov.full_image.astype(np.float32) / 65535.0
        else:
            ov_lin = ov.preview_base
        resolved.append((ov_lin, layer))
    return resolved


def render_preview(
    cached: CachedImage,
    edits: Iterable[dict[str, Any]],
    mask_layers: Iterable[dict[str, Any]] = (),
    heal_layers: Iterable[dict[str, Any]] = (),
    double_exposure_layers: Iterable[dict[str, Any]] = (),
    extra_layers: dict[str, Any] | None = None,
) -> tuple[bytes, int, int, int]:
    """Apply full pro pipeline to 1200px preview base."""
    edits_list = list(edits)
    resolved_masks = _resolve_mask_layers(cached.image_id, mask_layers)
    resolved_de = _resolve_double_exposure_layers(
        cached.image_id, double_exposure_layers, full_res=False
    )
    start = time.perf_counter()

    edited = apply_full_pipeline(
        cached.preview_base,
        edits_list,
        resolved_masks,
        heal_layers=heal_layers,
        double_exposure_layers=resolved_de,
        extra_layers=extra_layers,
        exif_caption=cached.exif_caption or f"{cached.width}×{cached.height} · {cached.format}",
    )
    if has_geometry_edits(edits_list):
        edited = _downsample_linear_f32(edited, MAX_PREVIEW_EDGE)

    jpeg_bytes = encode_preview_jpeg(edited)
    elapsed_ms = int(round((time.perf_counter() - start) * 1000))
    out_h, out_w = edited.shape[:2]
    return jpeg_bytes, out_w, out_h, elapsed_ms


def render_ai_preview_jpegs(
    cached: CachedImage,
    edits: Iterable[dict[str, Any]],
    mask_layers: Iterable[dict[str, Any]] = (),
    active_mask_id: str | None = None,
    active_mask_feather: float = 0.0,
    max_edge: int = 1024,
    quality: int = 75,
    heal_layers: Iterable[dict[str, Any]] = (),
    double_exposure_layers: Iterable[dict[str, Any]] = (),
    extra_layers: dict[str, Any] | None = None,
) -> tuple[bytes, Optional[bytes]]:
    """Render clean <=1024px preview and optional red-overlay mask preview for Gemini."""
    resolved_masks = _resolve_mask_layers(cached.image_id, mask_layers)
    resolved_de = _resolve_double_exposure_layers(
        cached.image_id, double_exposure_layers, full_res=False
    )
    # Exclude frames from AI analysis so borders don't bias exposure/WB readings.
    ai_extra = dict(extra_layers or {})
    ai_extra.pop("frames", None)
    edited = apply_full_pipeline(
        cached.preview_base,
        list(edits),
        resolved_masks,
        heal_layers=heal_layers,
        double_exposure_layers=resolved_de,
        extra_layers=ai_extra,
    )
    compact = _downsample_linear_f32(edited, max_edge)
    clean_jpeg = encode_preview_jpeg(compact, quality=quality)

    overlay_jpeg: Optional[bytes] = None
    if active_mask_id:
        active_mask = masks.get(active_mask_id, image_id=cached.image_id)
        if active_mask is not None:
            overlay_jpeg = encode_mask_overlay_jpeg(
                compact, active_mask, feather=active_mask_feather, quality=quality
            )
    return clean_jpeg, overlay_jpeg


def export_full_resolution(
    cached: CachedImage,
    edits: Iterable[dict[str, Any]],
    fmt: str,
    mask_layers: Iterable[dict[str, Any]] = (),
    heal_layers: Iterable[dict[str, Any]] = (),
    double_exposure_layers: Iterable[dict[str, Any]] = (),
    extra_layers: dict[str, Any] | None = None,
) -> tuple[bytes, str, str, int, int, int]:
    """Apply full stack (incl. curves/hsl/grade/selective/perspective/frames) at full res."""
    resolved_masks = _resolve_mask_layers(cached.image_id, mask_layers)
    resolved_de = _resolve_double_exposure_layers(
        cached.image_id, double_exposure_layers, full_res=True
    )
    start = time.perf_counter()
    full_f32 = cached.full_image.astype(np.float32) / 65535.0
    edited = apply_full_pipeline(
        full_f32,
        edits,
        resolved_masks,
        heal_layers=heal_layers,
        double_exposure_layers=resolved_de,
        extra_layers=extra_layers,
        exif_caption=cached.exif_caption or f"{cached.width}×{cached.height} · {cached.format}",
    )
    del full_f32
    del resolved_de

    out_h, out_w = edited.shape[:2]
    stem = Path(cached.filename).stem or "rawseed"

    if fmt == "tiff":
        payload = encode_export_tiff16(edited)
        media_type = "image/tiff"
        out_name = f"{stem}_edited.tif"
    else:
        payload = encode_export_jpeg(edited)
        media_type = "image/jpeg"
        out_name = f"{stem}_edited.jpg"

    del edited
    elapsed_ms = int(round((time.perf_counter() - start) * 1000))
    return payload, media_type, out_name, out_w, out_h, elapsed_ms
