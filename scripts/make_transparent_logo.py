#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Convert Fuse logo opaque-black background to soft-edge transparent PNG.

Reads ``src/ui/assets/fuse_logo.png`` (copy of Frank's source; never overwrite
the store original) and writes:

- ``src/ui/assets/fuse_logo_alpha.png`` - trimmed, near-black to alpha
- ``src/ui/assets/fuse_logo_icon.png`` - square crop for ``page_icon`` (optional)

Run from repo root::

    python scripts/make_transparent_logo.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "ui" / "assets"
SRC = ASSETS / "fuse_logo.png"
OUT_ALPHA = ASSETS / "fuse_logo_alpha.png"
OUT_ICON = ASSETS / "fuse_logo_icon.png"

# Soft ramp: luma below LO -> fully transparent; above HI -> keep source alpha
LUMA_LO = 18.0
LUMA_HI = 48.0


def _luma(rgb: np.ndarray) -> np.ndarray:
    r = rgb[:, :, 0].astype(np.float32)
    g = rgb[:, :, 1].astype(np.float32)
    b = rgb[:, :, 2].astype(np.float32)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def make_alpha(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba).copy()
    luma = _luma(arr)
    soft = np.clip((luma - LUMA_LO) / (LUMA_HI - LUMA_LO), 0.0, 1.0)
    src_a = arr[:, :, 3].astype(np.float32) / 255.0
    out_a = np.where(src_a < 0.02, 0.0, soft * np.maximum(src_a, soft))
    out_a = np.where(luma < LUMA_LO, 0.0, out_a)
    arr[:, :, 3] = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def trim(img: Image.Image, pad: int = 6) -> Image.Image:
    bbox = img.getbbox()
    if not bbox:
        return img
    x0, y0, x1, y1 = bbox
    x0 = max(0, x0 - pad)
    y0 = max(0, y0 - pad)
    x1 = min(img.width, x1 + pad)
    y1 = min(img.height, y1 + pad)
    return img.crop((x0, y0, x1, y1))


def square_icon(img: Image.Image, size: int = 256) -> Image.Image:
    """Center-crop to square on opaque content, then fit into size x size."""
    arr = np.asarray(img)
    ys, xs = np.where(arr[:, :, 3] > 16)
    if len(xs) == 0:
        return Image.new("RGBA", (size, size), (0, 0, 0, 0))
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    w, h = x1 - x0, y1 - y0
    side = max(w, h)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    half = (side + 1) // 2
    crop = img.crop(
        (
            max(0, cx - half),
            max(0, cy - half),
            min(img.width, cx + half),
            min(img.height, cy + half),
        )
    )
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
    return sq.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--src",
        type=Path,
        default=SRC,
        help="Source PNG (default: src/ui/assets/fuse_logo.png)",
    )
    args = parser.parse_args()
    src: Path = args.src
    if not src.is_file():
        raise SystemExit(f"Missing source logo: {src}")

    raw = Image.open(src)
    print(f"source mode={raw.mode} size={raw.size} path={src}")
    arr = np.asarray(raw.convert("RGBA"))
    print(
        f"alpha: min={arr[:,:,3].min()} max={arr[:,:,3].max()} "
        f"mean={arr[:,:,3].mean():.1f} zero_pct={(arr[:,:,3]==0).mean()*100:.1f}%"
    )
    black = (arr[:, :, 0] < 25) & (arr[:, :, 1] < 25) & (arr[:, :, 2] < 25)
    opaque_black = black & (arr[:, :, 3] > 200)
    print(f"opaque_near_black_px={int(opaque_black.sum())}")

    alpha = trim(make_alpha(raw))
    ASSETS.mkdir(parents=True, exist_ok=True)
    alpha.save(OUT_ALPHA, optimize=True)
    out_a = np.asarray(alpha)
    print(
        f"wrote {OUT_ALPHA} size={alpha.size} "
        f"zero_alpha_pct={(out_a[:,:,3]==0).mean()*100:.1f}% "
        f"bytes={OUT_ALPHA.stat().st_size}"
    )

    icon = square_icon(alpha)
    icon.save(OUT_ICON, optimize=True)
    print(f"wrote {OUT_ICON} size={icon.size} bytes={OUT_ICON.stat().st_size}")


if __name__ == "__main__":
    main()
