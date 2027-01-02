"""3D LUT (.CUBE) color grading plugin + private local luts/ library.

Pure vectorized NumPy trilinear 3D interpolation in sRGB perceptual space.
Uploaded .CUBE files live privately in the gitignored local `luts/` folder.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from backend.tools.base import ToolSpec, linear_to_srgb, srgb_to_linear

LUTS_DIR = Path(__file__).resolve().parent.parent.parent / "luts"
_INDEX_FILE = LUTS_DIR / "index.json"
_MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
_ID_RE = re.compile(r"^lut_[a-f0-9]{16}$")
_LOCK = threading.Lock()


class LutError(ValueError):
    """Raised when a .CUBE LUT file fails validation or is missing."""


def _ensure_dir() -> None:
    LUTS_DIR.mkdir(parents=True, exist_ok=True)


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


def _safe_lut_path(lut_id: str) -> Path:
    if not _ID_RE.match(str(lut_id or "")):
        raise LutError("Invalid LUT ID.")
    root = LUTS_DIR.resolve()
    path = (root / f"{lut_id}.cube").resolve()
    if path.parent != root:
        raise LutError("Invalid LUT path.")
    return path


def parse_cube_bytes(raw_bytes: bytes) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    """Parse standard Adobe/Resolve .CUBE 3D LUT bytes into (table[B,G,R,3], min, max, title)."""
    try:
        text = raw_bytes.decode("utf-8", errors="ignore")
    except Exception as exc:
        raise LutError(f"Could not decode .cube file: {exc}") from exc

    size = 0
    title = ""
    dom_min = np.array([0.0, 0.0, 0.0], dtype=np.float32)
    dom_max = np.array([1.0, 1.0, 1.0], dtype=np.float32)
    rows: list[tuple[float, float, float]] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper.startswith("TITLE"):
            title = line[5:].strip().strip('"').strip("'")
        elif upper.startswith("LUT_3D_SIZE"):
            parts = line.split()
            if len(parts) < 2:
                raise LutError("Malformed LUT_3D_SIZE header.")
            try:
                size = int(parts[1])
            except ValueError as exc:
                raise LutError("LUT_3D_SIZE must be an integer.") from exc
            if size < 2 or size > 65:
                raise LutError(f"Unsupported LUT_3D_SIZE={size} (must be 2–65).")
        elif upper.startswith("LUT_1D_SIZE"):
            raise LutError("Only 3D .CUBE LUTs (LUT_3D_SIZE) are supported.")
        elif upper.startswith("DOMAIN_MIN"):
            parts = line.split()
            if len(parts) >= 4:
                dom_min = np.array([float(parts[1]), float(parts[2]), float(parts[3])], dtype=np.float32)
        elif upper.startswith("DOMAIN_MAX"):
            parts = line.split()
            if len(parts) >= 4:
                dom_max = np.array([float(parts[1]), float(parts[2]), float(parts[3])], dtype=np.float32)
        else:
            parts = line.split()
            if len(parts) >= 3:
                try:
                    rows.append((float(parts[0]), float(parts[1]), float(parts[2])))
                except ValueError:
                    continue

    if size == 0:
        raise LutError("Missing LUT_3D_SIZE header in .CUBE file.")
    expected = size * size * size
    if len(rows) != expected:
        raise LutError(f"Expected {expected:,} RGB rows for {size}³ LUT, got {len(rows):,}.")

    # Standard .CUBE ordering: Red varies fastest, then Green, then Blue -> shape [B, G, R, 3]
    table = np.array(rows, dtype=np.float32).reshape((size, size, size, 3))
    table = np.clip(table, 0.0, 1.0)
    return table, dom_min, dom_max, title


def list_luts() -> list[dict[str, Any]]:
    with _LOCK:
        items = _read_index()
        return [r for r in items if _safe_lut_path(r.get("id", "")).exists()]


def save_cube_lut(raw_bytes: bytes, original_name: str) -> dict[str, Any]:
    if not raw_bytes:
        raise LutError("Empty file.")
    if len(raw_bytes) > _MAX_UPLOAD_BYTES:
        raise LutError("LUT file exceeds 15 MB limit.")
    if not original_name.lower().endswith(".cube"):
        raise LutError("Only .CUBE 3D LUT files are supported.")

    table, _, _, parsed_title = parse_cube_bytes(raw_bytes)
    size = int(table.shape[0])

    lut_id = f"lut_{uuid.uuid4().hex[:16]}"
    target = _safe_lut_path(lut_id)
    _ensure_dir()
    target.write_bytes(raw_bytes)

    stem = Path(original_name).stem.strip()
    display_name = re.sub(r"[^\w\s.\-]", "", parsed_title or stem)[:48].strip() or "Custom LUT"
    rec = {
        "id": lut_id,
        "name": display_name,
        "size": size,
        "created_at": int(time.time()),
    }
    with _LOCK:
        items = _read_index()
        items.append(rec)
        _write_index(items)
    _load_lut_cached.cache_clear()
    return rec


def delete_lut(lut_id: str) -> bool:
    try:
        path = _safe_lut_path(lut_id)
    except LutError:
        return False
    existed = path.exists()
    if existed:
        path.unlink()
    with _LOCK:
        items = _read_index()
        next_items = [r for r in items if r.get("id") != lut_id]
        changed = len(next_items) != len(items)
        if changed:
            _write_index(next_items)
    _load_lut_cached.cache_clear()
    return existed or changed


@lru_cache(maxsize=12)
def _load_lut_cached(lut_id: str, mtime_ns: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    path = _safe_lut_path(lut_id)
    table, dom_min, dom_max, _ = parse_cube_bytes(path.read_bytes())
    return table, dom_min, dom_max


def apply_lut3d(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply saved .CUBE 3D LUT via exact vectorized trilinear interpolation."""
    if not isinstance(cfg, dict):
        return rgb
    lut_id = str(cfg.get("lut_id", "")).strip()
    if not lut_id:
        return rgb
    strength = max(0.0, min(100.0, float(cfg.get("strength", 100.0)))) / 100.0
    if strength < 1e-3:
        return rgb

    try:
        path = _safe_lut_path(lut_id)
    except LutError:
        return rgb
    if not path.exists():
        return rgb

    table, dom_min, dom_max = _load_lut_cached(lut_id, path.stat().st_mtime_ns)
    n = table.shape[0]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    span = np.maximum(dom_max - dom_min, 1e-5)
    norm = np.clip((srgb - dom_min[None, None, :]) / span[None, None, :], 0.0, 1.0)
    coords = norm * float(n - 1)

    r0 = np.floor(coords[:, :, 0]).astype(np.int32)
    g0 = np.floor(coords[:, :, 1]).astype(np.int32)
    b0 = np.floor(coords[:, :, 2]).astype(np.int32)
    r1 = np.minimum(r0 + 1, n - 1)
    g1 = np.minimum(g0 + 1, n - 1)
    b1 = np.minimum(b0 + 1, n - 1)

    fr = (coords[:, :, 0] - r0)[:, :, None]
    fg = (coords[:, :, 1] - g0)[:, :, None]
    fb = (coords[:, :, 2] - b0)[:, :, None]

    # 8-corner trilinear lookup on table[B, G, R, 3].
    c000 = table[b0, g0, r0]
    c001 = table[b0, g0, r1]
    c010 = table[b0, g1, r0]
    c011 = table[b0, g1, r1]
    c100 = table[b1, g0, r0]
    c101 = table[b1, g0, r1]
    c110 = table[b1, g1, r0]
    c111 = table[b1, g1, r1]

    c00 = c000 * (1.0 - fr) + c001 * fr
    c01 = c010 * (1.0 - fr) + c011 * fr
    c10 = c100 * (1.0 - fr) + c101 * fr
    c11 = c110 * (1.0 - fr) + c111 * fr
    c0 = c00 * (1.0 - fg) + c01 * fg
    c1 = c10 * (1.0 - fg) + c11 * fg
    graded = np.clip(c0 * (1.0 - fb) + c1 * fb, 0.0, 1.0)

    out_srgb = np.clip(srgb * (1.0 - strength) + graded * strength, 0.0, 1.0)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_lut3d(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="lut3d",
    label="Presets & LUTs",
    category="style",
    group="style",
    order=69.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Applies saved grades & LUTs',
    tip='Runs vectorized trilinear 3D interpolation on imported .CUBE LUTs plus Signature Templates and saved presets for repeatable color grades.',
    region='whole frame / colors',
    sample_preset=None,
)
