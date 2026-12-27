"""Pure mathematical image decoding, 16-bit caching, and preview generation."""

from __future__ import annotations

import io
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import rawpy
from PIL import Image, ImageOps

RAW_EXTENSIONS = frozenset({".cr3", ".dng", ".arw", ".nef"})
JPEG_EXTENSIONS = frozenset({".jpg", ".jpeg"})
SUPPORTED_EXTENSIONS = RAW_EXTENSIONS | JPEG_EXTENSIONS

MAX_PREVIEW_EDGE = 1200
PREVIEW_JPEG_QUALITY = 90


class UnsupportedFormatError(ValueError):
    """Raised when an uploaded file extension is not supported."""


class ImageDecodeError(RuntimeError):
    """Raised when an image cannot be decoded."""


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


def linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 forward sRGB transfer function on [0, 1] float32."""
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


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


def _decode_jpeg_to_linear16(data: bytes) -> np.ndarray:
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


def _render_preview_jpeg(
    linear16: np.ndarray,
    max_edge: int = MAX_PREVIEW_EDGE,
    quality: int = PREVIEW_JPEG_QUALITY,
) -> tuple[bytes, int, int]:
    """Downsample linear 16-bit RGB in floating point, apply sRGB OETF, encode JPEG."""
    height, width = linear16.shape[:2]
    preview_w, preview_h = _compute_preview_size(width, height, max_edge)

    if (preview_w, preview_h) != (width, height):
        # Resize per channel in float32 linear light to avoid 8-bit banding and gamma halos.
        channels = []
        for ch in range(3):
            plane = Image.fromarray(linear16[:, :, ch].astype(np.float32), mode="F")
            resized_plane = plane.resize((preview_w, preview_h), Image.Resampling.LANCZOS)
            channels.append(np.asarray(resized_plane, dtype=np.float32))
        linear_small = np.stack(channels, axis=-1) / 65535.0
    else:
        linear_small = linear16.astype(np.float32) / 65535.0

    # Clamp tiny Lanczos overshoot before applying the sRGB transfer function.
    srgb_small = linear_to_srgb(np.clip(linear_small, 0.0, 1.0))
    rgb8 = np.clip(np.rint(srgb_small * 255.0), 0, 255).astype(np.uint8)

    buf = io.BytesIO()
    Image.fromarray(rgb8, mode="RGB").save(
        buf, format="JPEG", quality=quality, optimize=True
    )
    return buf.getvalue(), preview_w, preview_h


@dataclass
class CachedImage:
    """Active full-resolution 16-bit image and its cached working preview."""

    image_id: str
    filename: str
    format: str
    full_image: np.ndarray
    preview_jpeg: bytes
    width: int
    height: int
    preview_width: int
    preview_height: int
    bit_depth: int
    color_space: str
    memory_mb: float
    decode_ms: int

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
            "preview_url": f"/api/preview/{self.image_id}",
        }


class ImageCache:
    """Thread-safe single-active-image cache to bound RAM consumption."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._current: Optional[CachedImage] = None

    def set(self, image: CachedImage) -> None:
        with self._lock:
            self._current = image

    def get(self, image_id: str) -> Optional[CachedImage]:
        with self._lock:
            if self._current is not None and self._current.image_id == image_id:
                return self._current
            return None

    def has_image(self) -> bool:
        with self._lock:
            return self._current is not None


cache = ImageCache()


def decode_and_cache(filename: str, data: bytes) -> CachedImage:
    """Validate, decode to 16-bit linear RGB, build 1200px preview, and cache."""
    ext = validate_extension(filename)
    if not data:
        raise ImageDecodeError("Uploaded file is empty.")

    start = time.perf_counter()
    try:
        if ext in RAW_EXTENSIONS:
            linear16 = _decode_raw_to_linear16(data)
            fmt = ext.lstrip(".").upper()
        else:
            linear16 = _decode_jpeg_to_linear16(data)
            fmt = "JPG"
    except Exception as exc:
        raise ImageDecodeError(f"Failed to decode {filename}: {exc}") from exc

    preview_bytes, preview_w, preview_h = _render_preview_jpeg(linear16)
    elapsed_ms = int(round((time.perf_counter() - start) * 1000))

    height, width = linear16.shape[:2]
    memory_mb = linear16.nbytes / (1024.0 * 1024.0)

    cached = CachedImage(
        image_id=uuid.uuid4().hex,
        filename=Path(filename).name,
        format=fmt,
        full_image=linear16,
        preview_jpeg=preview_bytes,
        width=width,
        height=height,
        preview_width=preview_w,
        preview_height=preview_h,
        bit_depth=16,
        color_space="linear-sRGB",
        memory_mb=memory_mb,
        decode_ms=elapsed_ms,
    )
    cache.set(cached)
    return cached
