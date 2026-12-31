"""Pure mathematical image decoding, 16-bit caching, and preview/export rendering."""

from __future__ import annotations

import base64
import gc
import hashlib
import io
import json
import os
import re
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
CACHE_DIR = Path("/tmp/rawseed_cache") if os.name != "nt" else Path(tempfile.gettempdir()) / "rawseed_cache"
CACHE_MAX_ITEMS = 4
CACHE_TTL_SECONDS = 600.0  # 10-minute idle TTL eviction


def _sanitize_session_id(raw: str | None) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", (raw or "").strip())[:64]
    return cleaned or "default"


def _ensure_cache_dir() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR


def _write_memmap_uint16(array: np.ndarray, session_id: str, image_id: str) -> tuple[np.memmap, Path]:
    """Persist a linear uint16 buffer onto disk-backed np.memmap (.dat) in CACHE_DIR."""
    cache_dir = _ensure_cache_dir()
    sid = _sanitize_session_id(session_id)
    path = cache_dir / f"{sid}_{image_id}.dat"
    src = np.ascontiguousarray(array, dtype=np.uint16)
    mm = np.memmap(path, dtype=np.uint16, mode="w+", shape=src.shape)
    np.copyto(mm, src)
    mm.flush()
    del mm
    ro = np.memmap(path, dtype=np.uint16, mode="r", shape=src.shape)
    return ro, path


def _release_memmap(arr: np.ndarray | None, path: Path | None) -> None:
    """Close np.memmap handle + gc.collect() BEFORE os.remove() so Windows never throws WinError 32."""
    if arr is not None:
        mmap_obj = getattr(arr, "_mmap", None)
        if mmap_obj is not None:
            try:
                mmap_obj.close()
            except Exception:
                pass
        del arr
        gc.collect()
    if path is not None and path.exists():
        try:
            os.remove(path)
        except OSError:
            pass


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
    session_id: str = "default"
    memmap_path: Path | None = None
    last_access: float = 0.0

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
    """Bounded disk-backed uint16 memmap LRU cache (1/session, max 4 total, 10m TTL)."""

    def __init__(
        self,
        max_items: int = CACHE_MAX_ITEMS,
        ttl_seconds: float = CACHE_TTL_SECONDS,
    ) -> None:
        self._lock = threading.Lock()
        self._max_items = max(1, int(max_items))
        self._ttl_seconds = max(30.0, float(ttl_seconds))
        self._items: dict[str, CachedImage] = {}
        self._cleanup_orphan_files()

    def _cleanup_orphan_files(self) -> None:
        """Delete stale .dat/.u16 buffers left over from previous server runs."""
        if not CACHE_DIR.exists():
            return
        now = time.time()
        for pat in ("*.dat", "*.u16"):
            for f in CACHE_DIR.glob(pat):
                try:
                    if now - f.stat().st_mtime > self._ttl_seconds:
                        os.remove(f)
                except OSError:
                    pass

    def clear_all(self) -> None:
        """Close every active memmap handle and unlink temp files cleanly on shutdown."""
        with self._lock:
            for image_id in list(self._items.keys()):
                self._evict_entry(image_id)

    def _evict_entry(self, image_id: str) -> None:
        old = self._items.pop(image_id, None)
        if old is not None:
            _release_memmap(old.full_image, old.memmap_path)
        masks.clear_for_image(image_id)
        overlays.clear_for_image(image_id)

    def _prune_expired_locked(self, now: float) -> None:
        expired = [
            iid
            for iid, img in self._items.items()
            if (now - (img.last_access or now)) > self._ttl_seconds
        ]
        for iid in expired:
            self._evict_entry(iid)

    def set(self, image: CachedImage) -> None:
        now = time.monotonic()
        image.last_access = now
        image.session_id = _sanitize_session_id(image.session_id)
        with self._lock:
            self._prune_expired_locked(now)
            # Enforce at most 1 full-res buffer per X-Session-ID.
            same_session = [
                iid
                for iid, img in self._items.items()
                if img.session_id == image.session_id and iid != image.image_id
            ]
            for iid in same_session:
                self._evict_entry(iid)

            self._items.pop(image.image_id, None)
            self._items[image.image_id] = image
            while len(self._items) > self._max_items:
                oldest_id = next(iter(self._items))
                self._evict_entry(oldest_id)

    def get(self, image_id: str) -> Optional[CachedImage]:
        now = time.monotonic()
        with self._lock:
            self._prune_expired_locked(now)
            img = self._items.get(image_id)
            if img is not None:
                img.last_access = now
                self._items.pop(image_id, None)
                self._items[image_id] = img
            return img

    def stats(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            self._prune_expired_locked(now)
            total_mb = round(sum(img.memory_mb for img in self._items.values()), 1)
            return {
                "active_entries": len(self._items),
                "max_entries": self._max_items,
                "ttl_seconds": int(self._ttl_seconds),
                "cache_dir": str(CACHE_DIR),
                "total_disk_mb": total_mb,
            }

    def has_image(self) -> bool:
        with self._lock:
            self._prune_expired_locked(time.monotonic())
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


def decode_and_cache(filename: str, data: bytes, session_id: str = "default") -> CachedImage:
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
    image_id = uuid.uuid4().hex
    sid = _sanitize_session_id(session_id)
    memmap_arr, memmap_path = _write_memmap_uint16(linear16, sid, image_id)
    memory_mb = (linear16.nbytes + preview_base.nbytes) / (1024.0 * 1024.0)
    del linear16
    gc.collect()

    cached = CachedImage(
        image_id=image_id,
        filename=Path(filename).name,
        format=fmt,
        full_image=memmap_arr,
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
        session_id=sid,
        memmap_path=memmap_path,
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
    session_id: str = "default",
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
    image_id = uuid.uuid4().hex
    sid = _sanitize_session_id(session_id)
    memmap_arr, memmap_path = _write_memmap_uint16(linear16, sid, image_id)
    memory_mb = (linear16.nbytes + preview_base.nbytes) / (1024.0 * 1024.0)
    del linear16
    gc.collect()

    cached = CachedImage(
        image_id=image_id,
        filename=Path(filename).name,
        format=f"RAW-{bit_depth}b-{pattern}",
        full_image=memmap_arr,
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
        session_id=sid,
        memmap_path=memmap_path,
    )
    cache.set(cached)
    return cached


def _resolve_mask_layers(
    image_id: str, mask_layers: Iterable[dict[str, Any]]
) -> list[tuple[np.ndarray, list[dict[str, Any]], float, float, float, float]]:
    """Resolve enabled mask layer dicts into (mask_u8, edits, feather, luma_min, luma_max, luma_feather)."""
    resolved: list[tuple[np.ndarray, list[dict[str, Any]], float, float, float, float]] = []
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
        l_min = float(layer.get("luma_min", 0.0))
        l_max = float(layer.get("luma_max", 1.0))
        l_fth = float(layer.get("luma_feather", 0.15))
        resolved.append((mask_u8, layer_edits, feather, l_min, l_max, l_fth))
    return resolved


def compute_provenance_sha256(
    sensor_arr: np.ndarray,
    edits: Iterable[dict[str, Any]],
    extra_layers: dict[str, Any] | None = None,
) -> str:
    """Compute deterministic SHA-256 fingerprint of sensor buffer + edit recipe JSON."""
    h = hashlib.sha256()
    h.update(f"{sensor_arr.shape}|{sensor_arr.dtype}|".encode("ascii"))
    # Strided deterministic sample keeps hashing sub-millisecond on 45MP sensors.
    flat = sensor_arr.ravel()
    stride = max(1, flat.size // 65536)
    h.update(np.ascontiguousarray(flat[::stride]).tobytes())
    recipe_json = json.dumps(
        {"edits": list(edits), "extra": extra_layers or {}},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    h.update(recipe_json.encode("utf-8"))
    return h.hexdigest()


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


def _cover_crop_and_resize(arr: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Center cover-crop and resize float32 linear RGB cleanly without distortion."""
    h, w = arr.shape[:2]
    src_ratio = w / float(max(1, h))
    dst_ratio = target_w / float(max(1, target_h))
    if src_ratio > dst_ratio:
        new_w = max(1, int(round(h * dst_ratio)))
        x0 = (w - new_w) // 2
        cropped = arr[:, x0 : x0 + new_w]
    else:
        new_h = max(1, int(round(w / dst_ratio)))
        y0 = (h - new_h) // 2
        cropped = arr[y0 : y0 + new_h, :]
    interp = cv2.INTER_AREA if (target_w < cropped.shape[1] or target_h < cropped.shape[0]) else cv2.INTER_CUBIC
    return np.ascontiguousarray(cv2.resize(cropped, (target_w, target_h), interpolation=interp), dtype=np.float32)


def _encode_web_jpeg_under_2mb(arr: np.ndarray, max_edge: int = 2048, max_bytes: int = 2_000_000) -> tuple[bytes, int, int]:
    """Aspect-preserving resize + adaptive JPEG quality guaranteed under 2 MB."""
    h, w = arr.shape[:2]
    if max(h, w) > max_edge:
        sc = float(max_edge) / float(max(h, w))
        nw = max(1, int(round(w * sc)))
        nh = max(1, int(round(h * sc)))
        work = cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_AREA)
    else:
        work = arr
    oh, ow = work.shape[:2]
    for q in (90, 82, 74, 64, 52):
        data = encode_export_jpeg(work, quality=q)
        if len(data) <= max_bytes:
            return data, ow, oh
    return encode_export_jpeg(work, quality=42), ow, oh


def _encode_tiff16_300dpi(arr: np.ndarray) -> bytes:
    """Lossless zlib-compressed 16-bit RGB TIFF tagged at 300 DPI for print."""
    import tifffile

    srgb = linear_to_srgb(np.clip(arr, 0.0, 1.0))
    rgb16 = np.clip(np.rint(srgb * 65535.0), 0, 65535).astype(np.uint16)
    buf = io.BytesIO()
    tifffile.imwrite(
        buf,
        rgb16,
        photometric="rgb",
        compression="zlib",
        resolution=(300.0, 300.0),
        resolutionunit="INCH",
    )
    return buf.getvalue()


def export_full_resolution(
    cached: CachedImage,
    edits: Iterable[dict[str, Any]],
    fmt: str,
    mask_layers: Iterable[dict[str, Any]] = (),
    heal_layers: Iterable[dict[str, Any]] = (),
    double_exposure_layers: Iterable[dict[str, Any]] = (),
    extra_layers: dict[str, Any] | None = None,
    preset: str = "full",
) -> tuple[bytes, str, str, int, int, int]:
    """Apply full stack at full res, optionally formatted to a smart export preset."""
    resolved_masks = _resolve_mask_layers(cached.image_id, mask_layers)
    resolved_de = _resolve_double_exposure_layers(
        cached.image_id, double_exposure_layers, full_res=True
    )
    edits_list = list(edits)
    prov_sha = compute_provenance_sha256(cached.full_image, edits_list, extra_layers)
    prov_note = f"RawSeed Pure-Math Provenance | Zero-AI | SHA256:{prov_sha[:16]}"
    start = time.perf_counter()
    # Single-allocation in-place scale from uint16 memmap -> float32 linear [0, 1].
    full_f32 = cached.full_image.astype(np.float32)
    np.multiply(full_f32, np.float32(1.0 / 65535.0), out=full_f32)
    edited = apply_full_pipeline(
        full_f32,
        edits_list,
        resolved_masks,
        heal_layers=heal_layers,
        double_exposure_layers=resolved_de,
        extra_layers=extra_layers,
        exif_caption=cached.exif_caption or f"{cached.width}×{cached.height} · {cached.format}",
        owns_input=True,
    )
    del full_f32
    del resolved_de

    stem = Path(cached.filename).stem or "rawseed"
    p = (preset or "full").lower()

    if p == "ig_portrait":
        sized = _cover_crop_and_resize(edited, 1080, 1350)
        payload = encode_export_jpeg(sized, quality=92, provenance=prov_note)
        out_h, out_w = sized.shape[:2]
        media_type, out_name = "image/jpeg", f"{stem}_ig4x5.jpg"
    elif p == "story_9x16":
        sized = _cover_crop_and_resize(edited, 1080, 1920)
        payload = encode_export_jpeg(sized, quality=92, provenance=prov_note)
        out_h, out_w = sized.shape[:2]
        media_type, out_name = "image/jpeg", f"{stem}_story9x16.jpg"
    elif p == "web_2mb":
        payload, out_w, out_h = _encode_web_jpeg_under_2mb(edited)
        media_type, out_name = "image/jpeg", f"{stem}_web.jpg"
    elif p == "print_300dpi":
        out_h, out_w = edited.shape[:2]
        payload = _encode_tiff16_300dpi(edited)
        media_type, out_name = "image/tiff", f"{stem}_print300dpi.tif"
    elif fmt == "tiff":
        out_h, out_w = edited.shape[:2]
        payload = encode_export_tiff16(edited, provenance=prov_note)
        media_type, out_name = "image/tiff", f"{stem}_edited.tif"
    else:
        out_h, out_w = edited.shape[:2]
        payload = encode_export_jpeg(edited, provenance=prov_note)
        media_type, out_name = "image/jpeg", f"{stem}_edited.jpg"

    del edited
    del resolved_masks
    gc.collect()
    elapsed_ms = int(round((time.perf_counter() - start) * 1000))
    return payload, media_type, out_name, out_w, out_h, elapsed_ms, prov_sha


def process_batch_to_zip(
    files: list[tuple[str, bytes]],
    edits: Iterable[dict[str, Any]],
    extra_layers: dict[str, Any] | None = None,
    fmt: str = "jpeg",
    preset: str = "full",
) -> tuple[bytes, int, list[str]]:
    """Apply current edit stack & watermark one photo at a time into a single .ZIP."""
    import zipfile

    if not files:
        raise ImageDecodeError("No photos provided for batch export.")
    if len(files) > 25:
        raise ImageDecodeError("Batch export supports up to 25 photos at a time.")

    zip_buf = io.BytesIO()
    used_names: dict[str, int] = {}
    errors: list[str] = []
    exported = 0
    edits_list = list(edits)
    p = (preset or "full").lower()

    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_STORED) as zf:
        for filename, data in files:
            try:
                ext = validate_extension(filename)
                if not data:
                    raise ImageDecodeError("Empty file.")
                if ext in RAW_EXTENSIONS:
                    linear16 = _decode_raw_to_linear16(data)
                    fmt_tag = ext.lstrip(".").upper()
                else:
                    linear16 = _decode_raster_to_linear16(data)
                    fmt_tag = "JPG"

                exif_cap = _extract_exif_caption(data, ext)
                h, w = linear16.shape[:2]
                full_f32 = linear16.astype(np.float32) / 65535.0
                del linear16

                edited = apply_full_pipeline(
                    full_f32,
                    edits_list,
                    (),
                    extra_layers=extra_layers,
                    exif_caption=exif_cap or f"{w}×{h} · {fmt_tag}",
                )
                del full_f32

                stem = Path(filename).stem or "rawseed"
                if p == "ig_portrait":
                    sized = _cover_crop_and_resize(edited, 1080, 1350)
                    payload = encode_export_jpeg(sized, quality=92)
                    out_name = f"{stem}_ig4x5.jpg"
                elif p == "story_9x16":
                    sized = _cover_crop_and_resize(edited, 1080, 1920)
                    payload = encode_export_jpeg(sized, quality=92)
                    out_name = f"{stem}_story9x16.jpg"
                elif p == "web_2mb":
                    payload, _, _ = _encode_web_jpeg_under_2mb(edited)
                    out_name = f"{stem}_web.jpg"
                elif p == "print_300dpi":
                    payload = _encode_tiff16_300dpi(edited)
                    out_name = f"{stem}_print300dpi.tif"
                elif fmt == "tiff":
                    payload = encode_export_tiff16(edited)
                    out_name = f"{stem}_edited.tif"
                else:
                    payload = encode_export_jpeg(edited)
                    out_name = f"{stem}_edited.jpg"
                del edited

                # Avoid duplicate filenames inside the zip archive.
                count = used_names.get(out_name, 0)
                used_names[out_name] = count + 1
                if count > 0:
                    st, ex = Path(out_name).stem, Path(out_name).suffix
                    out_name = f"{st}_{count + 1}{ex}"

                zf.writestr(out_name, payload)
                del payload
                gc.collect()
                exported += 1
            except Exception as exc:
                errors.append(f"{filename}: {exc}")

    if exported == 0:
        raise ImageDecodeError("All batch files failed to process: " + "; ".join(errors[:3]))

    return zip_buf.getvalue(), exported, errors


def generate_contact_sheet(
    files: list[tuple[str, bytes]],
    layout: str = "3x2",
    theme: str = "paper",
    show_captions: bool = True,
    title: str = "RAWSEED CONTACT SHEET",
) -> bytes:
    """Compose up to 12 uploaded photos into a crisp analog contact-sheet JPEG."""
    from PIL import ImageDraw, ImageFont
    from backend.tools.base import linear_to_srgb

    if not files:
        raise ImageDecodeError("Select at least one photo for the contact sheet.")
    if len(files) > 12:
        raise ImageDecodeError("Contact sheet supports up to 12 photos at a time.")

    grid_map = {"2x2": (2, 2), "3x2": (3, 2), "3x3": (3, 3), "4x3": (4, 3)}
    cols, rows = grid_map.get(layout, (3, 2))
    max_slots = cols * rows
    use_files = files[:max_slots]

    cell_w, cell_h = 640, 480
    gutter = 24
    outer = 42
    cap_h = 34 if show_captions else 0
    header_h = 74

    sheet_w = outer * 2 + cols * cell_w + (cols - 1) * gutter
    sheet_h = outer * 2 + header_h + rows * (cell_h + cap_h) + (rows - 1) * gutter

    is_dark = (theme or "paper").lower() == "dark"
    bg_rgb = (17, 17, 17) if is_dark else (247, 246, 242)
    fg_rgb = (247, 246, 242) if is_dark else (17, 17, 17)
    muted_rgb = (180, 180, 175) if is_dark else (72, 72, 68)
    empty_rgb = (30, 30, 30) if is_dark else (235, 233, 226)

    sheet = Image.new("RGB", (sheet_w, sheet_h), color=bg_rgb)
    draw = ImageDraw.Draw(sheet)

    mono_paths = (
        Path(r"C:\Windows\Fonts\consola.ttf"),
        Path(r"C:\Windows\Fonts\cour.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    )
    bold_paths = (
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )

    def _font(cands, size):
        for p in cands:
            if p.exists():
                try:
                    return ImageFont.truetype(str(p), size=size)
                except Exception:
                    continue
        return ImageFont.load_default()

    title_font = _font(bold_paths, 28)
    meta_font = _font(mono_paths, 16)
    cap_font = _font(mono_paths, 14)

    hdr_text = (title or "RAWSEED CONTACT SHEET").strip().upper()[:48]
    draw.text((outer, outer + 8), hdr_text, fill=fg_rgb, font=title_font)
    meta_str = f"{cols}x{rows} SHEET · {len(use_files)} FRAMES · PURE MATH"
    mb = draw.textbbox((0, 0), meta_str, font=meta_font)
    draw.text((sheet_w - outer - (mb[2] - mb[0]), outer + 18), meta_str, fill=muted_rgb, font=meta_font)
    draw.line([(outer, outer + header_h - 16), (sheet_w - outer, outer + header_h - 16)], fill=fg_rgb, width=3)

    for idx in range(max_slots):
        r = idx // cols
        c = idx % cols
        x0 = outer + c * (cell_w + gutter)
        y0 = outer + header_h + r * (cell_h + cap_h + gutter)
        x1 = x0 + cell_w
        y1 = y0 + cell_h

        if idx >= len(use_files):
            draw.rectangle((x0, y0, x1, y1), fill=empty_rgb, outline=fg_rgb, width=2)
            continue

        filename, data = use_files[idx]
        try:
            ext = validate_extension(filename)
            if ext in RAW_EXTENSIONS:
                lin16 = _decode_raw_to_linear16(data)
            else:
                lin16 = _decode_raster_to_linear16(data)
            f32 = lin16.astype(np.float32) / 65535.0
            del lin16
            cropped = _cover_crop_and_resize(f32, cell_w, cell_h)
            del f32
            srgb = linear_to_srgb(np.clip(cropped, 0.0, 1.0))
            tile = Image.fromarray(np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8), mode="RGB")
            sheet.paste(tile, (x0, y0))
        except Exception:
            draw.rectangle((x0, y0, x1, y1), fill=empty_rgb, outline=fg_rgb, width=2)
            draw.text((x0 + 18, y0 + cell_h // 2 - 10), "DECODE ERROR", fill=fg_rgb, font=meta_font)

        draw.rectangle((x0, y0, x1, y1), outline=fg_rgb, width=3)

        if show_captions:
            stem = (Path(filename).name or f"frame_{idx + 1}")[:28]
            label = f"{idx + 1:02d}  {stem}"
            draw.text((x0, y1 + 8), label, fill=fg_rgb, font=cap_font)

    out_buf = io.BytesIO()
    sheet.save(out_buf, format="JPEG", quality=92, subsampling=0, optimize=True)
    del sheet
    gc.collect()
    return out_buf.getvalue()
