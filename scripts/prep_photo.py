"""Prepare a user portrait for ASCII SVG generation.

Supports transparent PNG/RGBA inputs as well as solid-background photos.
Removes the background, converts to grayscale, enhances local contrast via
OpenCV CLAHE inside the subject mask, and crops cleanly around the subject.

Usage:
    python scripts/prep_photo.py [input_path] [output_path]
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "assets" / "profile-photo.png"
DEFAULT_OUTPUT = ROOT / "assets" / "source-prepped.png"


def _has_meaningful_alpha(alpha: np.ndarray, threshold: float = 0.05) -> bool:
    """Return True if at least `threshold` fraction of pixels are transparent."""
    transparent_ratio = float(np.mean(alpha < 250))
    return transparent_ratio >= threshold


def remove_background_to_alpha(
    rgba: np.ndarray,
    tolerance: float = 32.0,
) -> np.ndarray:
    """Isolate the foreground subject and return an RGBA uint8 array.

    If the input already carries meaningful transparency, its alpha channel is
    preserved. Otherwise, border pixels are sampled to estimate the background
    color and only border-connected matching regions are cleared so dark hair
    or interior shadows are never erased.
    """
    out = rgba.copy()
    alpha = out[:, :, 3]
    if _has_meaningful_alpha(alpha):
        return out

    rgb = out[:, :, :3].astype(np.float32)
    h, w = rgb.shape[:2]

    # Sample top, left, and right outer margins (skipping bottom where torso sits)
    strip = max(2, min(h, w) // 40)
    border_samples = np.concatenate(
        [
            rgb[:strip, :, :].reshape(-1, 3),
            rgb[:, :strip, :].reshape(-1, 3),
            rgb[:, w - strip :, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_color = np.median(border_samples, axis=0)

    dist = np.linalg.norm(rgb - bg_color, axis=2)
    candidate_bg = (dist <= tolerance).astype(np.uint8)

    # Keep only background components connected to top, left, or right borders
    num_labels, labels = cv2.connectedComponents(candidate_bg, connectivity=4)
    border_labels = set()
    border_labels.update(np.unique(labels[0, :]).tolist())
    border_labels.update(np.unique(labels[:, 0]).tolist())
    border_labels.update(np.unique(labels[:, -1]).tolist())
    border_labels.discard(0)

    if not border_labels:
        # Fallback: leave original alpha untouched rather than wiping the subject
        return out

    bg_mask = np.isin(labels, list(border_labels))
    fg_mask = (~bg_mask).astype(np.uint8) * 255

    # Remove tiny isolated specks in the background and smooth the silhouette edge
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel, iterations=1)
    fg_mask = cv2.GaussianBlur(fg_mask, (3, 3), 0)

    out[:, :, 3] = fg_mask
    return out


def enhance_grayscale(
    rgba: np.ndarray,
    clahe_clip: float = 2.2,
    tile_grid: tuple[int, int] = (8, 8),
) -> np.ndarray:
    """Convert RGBA image to grayscale with local CLAHE contrast boost."""
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    # Neutralize transparent background before CLAHE so edge tiles stay clean
    opaque_pixels = gray[alpha > 24]
    if opaque_pixels.size > 0:
        gray_for_clahe = gray.copy()
        gray_for_clahe[alpha <= 24] = int(np.median(opaque_pixels))
    else:
        gray_for_clahe = gray

    clahe = cv2.createCLAHE(clipLimit=clahe_clip, tileGridSize=tile_grid)
    boosted = clahe.apply(gray_for_clahe)

    # Blend mildly with original grayscale so stylized low-poly planes stay clean
    blended = cv2.addWeighted(boosted, 0.72, gray, 0.28, 0)

    # Zero out fully transparent pixels for neat compression
    blended[alpha == 0] = 0

    out = np.zeros_like(rgba)
    out[:, :, 0] = blended
    out[:, :, 1] = blended
    out[:, :, 2] = blended
    out[:, :, 3] = alpha
    return out


def crop_to_subject(rgba: np.ndarray, pad_ratio: float = 0.04) -> np.ndarray:
    """Crop tightly around opaque pixels with modest padding."""
    ys, xs = np.where(rgba[:, :, 3] > 24)
    if len(xs) == 0 or len(ys) == 0:
        return rgba

    h, w = rgba.shape[:2]
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1

    pad_y = max(2, int((y1 - y0) * pad_ratio))
    pad_x = max(2, int((x1 - x0) * pad_ratio))

    # Leave bottom flush if subject already reaches the bottom edge
    top = max(0, y0 - pad_y)
    bottom = h if y1 >= h - 2 else min(h, y1 + pad_y)
    left = max(0, x0 - pad_x)
    right = min(w, x1 + pad_x)
    return rgba[top:bottom, left:right]


def prep_portrait(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    tolerance: float = 32.0,
    clahe_clip: float = 2.2,
) -> Path:
    """Run the full background-removal, grayscale, contrast, and crop pipeline."""
    input_path = Path(input_path)
    output_path = Path(output_path)
    if not input_path.exists():
        raise FileNotFoundError(
            f"Portrait not found at {input_path}. "
            "Supply your portrait photo before running prep_photo.py."
        )

    with Image.open(input_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        rgba = np.array(im, dtype=np.uint8)

    isolated = remove_background_to_alpha(rgba, tolerance=tolerance)
    prepped = enhance_grayscale(isolated, clahe_clip=clahe_clip)
    cropped = crop_to_subject(prepped)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(cropped, mode="RGBA").save(output_path)
    return output_path


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    src = Path(args[0]) if len(args) >= 1 else DEFAULT_INPUT
    dst = Path(args[1]) if len(args) >= 2 else DEFAULT_OUTPUT
    out = prep_portrait(src, dst)
    with Image.open(out) as im:
        print(f"Prepped portrait saved: {out} ({im.size[0]}x{im.size[1]} {im.mode})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
