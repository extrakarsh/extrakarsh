"""Convert a prepped grayscale+alpha portrait into an animated ASCII SVG.

Generates a standalone dark-terminal SVG with a row-by-row SMIL clip-wipe
reveal and riding cursor block. Plays once and freezes on the completed
portrait. Set STATIC=1 to emit a non-animated snapshot.

Usage:
    python scripts/make_ascii_svg.py [input_path] [output_path]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "profile-config.json"
DEFAULT_INPUT = ROOT / "assets" / "source-prepped.png"
DEFAULT_OUTPUT = ROOT / "avi-ascii.svg"

# Default crimson-red dark terminal palette (overridden by profile-config.json "theme")
DEFAULT_THEME = {
    "bg": "#101010",
    "bg_panel": "#181212",
    "border": "#3D2424",
    "text_main": "#F2ECEC",
    "text_muted": "#998D8D",
    "accent_primary": "#FF3B3B",
    "accent_secondary": "#D62828",
    "accent_deep": "#8B0000",
    "ascii_dark": "#521212",
}


def _load_theme(config_path: Path = DEFAULT_CONFIG) -> dict[str, str]:
    theme = dict(DEFAULT_THEME)
    if config_path.exists():
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(cfg.get("theme"), dict):
            theme.update({k: str(v) for k, v in cfg["theme"].items()})
    return theme


THEME = _load_theme()
BG = THEME["bg"]
BG_PANEL = THEME["bg_panel"]
ACCENT = THEME["accent_primary"]
ACCENT_SECONDARY = THEME["accent_secondary"]
ACCENT_DEEP = THEME["accent_deep"]
ASCII_DARK = THEME["ascii_dark"]
TEXT_MAIN = THEME["text_main"]
TEXT_MUTED = THEME["text_muted"]
BORDER = THEME["border"]

# True monotonic dark-to-bright density ramp (no awkward lowercase letters).
RAMP = " .:-=+*#%@"

SVG_WIDTH = 370
SVG_HEIGHT = 420
HEADER_H = 30
PAD_X = 12
PAD_TOP = 10
PAD_BOTTOM = 10
CHAR_ASPECT = 0.60  # typical monospace glyph width / line-height ratio


def _luminance_to_char(val: float, is_subject: bool = True) -> str:
    if is_subject and val < 24:
        return ":"
    idx = int(round((val / 255.0) * (len(RAMP) - 1)))
    idx = max(0, min(len(RAMP) - 1, idx))
    return RAMP[idx]


def _luminance_to_color(val: float, theme: dict[str, str] | None = None) -> str:
    """Map brightness to cohesive crimson-red terminal tiers."""
    t = THEME if theme is None else theme
    if val < 42:
        return t["ascii_dark"]  # subtle dark crimson for curly hair & shadows
    if val < 105:
        return t["accent_deep"]
    if val < 175:
        return t["accent_secondary"]
    return t["accent_primary"]


def frame_portrait_head_shoulders(
    rgba: np.ndarray,
    vertical_fraction: float = 0.64,
    horizontal_inset: float = 0.19,
) -> np.ndarray:
    """Focus on the head, neck, and hoodie collar for crisp facial detail."""
    h, w = rgba.shape[:2]
    y1 = max(1, int(round(h * vertical_fraction)))
    x0 = int(round(w * horizontal_inset))
    x1 = max(x0 + 1, int(round(w * (1.0 - horizontal_inset))))
    return rgba[:y1, x0:x1]


def build_ascii_rows(
    rgba: np.ndarray,
    cols: int = 96,
    max_rows: int = 64,
    gamma: float = 0.92,
) -> list[list[tuple[str, str]]]:
    """Sample RGBA portrait into rows of (char, color) pairs.

    Transparent pixels become blank spaces with no fill color.
    """
    h, w = rgba.shape[:2]
    natural_rows = int(round(cols * (h / w) * CHAR_ASPECT))
    rows = max(8, min(max_rows, natural_rows))

    # Recompute cols only if capped by max_rows so aspect ratio stays true
    if natural_rows > max_rows:
        cols = max(12, int(round(max_rows / ((h / w) * CHAR_ASPECT))))

    resized = Image.fromarray(rgba, mode="RGBA").resize(
        (cols, rows), resample=Image.Resampling.LANCZOS
    )
    arr = np.array(resized, dtype=np.float32)

    alpha = arr[:, :, 3]
    luma = arr[:, :, 0]

    # Contrast-stretch opaque pixels lightly for crisp facial detail
    opaque = alpha >= 110
    if np.any(opaque):
        lo, hi = np.percentile(luma[opaque], [4, 97])
        if hi > lo + 1.0:
            norm = np.clip((luma - lo) / (hi - lo), 0.0, 1.0)
        else:
            norm = np.clip(luma / 255.0, 0.0, 1.0)
        stretched = np.power(norm, gamma) * 255.0
    else:
        stretched = luma

    grid: list[list[tuple[str, str]]] = []
    for r in range(rows):
        row_cells: list[tuple[str, str]] = []
        for c in range(cols):
            if not opaque[r, c]:
                row_cells.append((" ", BG))
            else:
                v = float(stretched[r, c])
                row_cells.append((_luminance_to_char(v, True), _luminance_to_color(v)))
        grid.append(row_cells)
    return grid


def _group_runs(row_cells: list[tuple[str, str]]) -> list[tuple[int, str, str]]:
    """Collapse adjacent same-color characters into SVG text runs.

    Returns list of (start_col, color, text), skipping pure-space runs.
    """
    runs: list[tuple[int, str, str]] = []
    c = 0
    n = len(row_cells)
    while c < n:
        ch, color = row_cells[c]
        if ch == " ":
            c += 1
            continue
        start = c
        buf = [ch]
        c += 1
        while c < n and row_cells[c][0] != " " and row_cells[c][1] == color:
            buf.append(row_cells[c][0])
            c += 1
        runs.append((start, color, "".join(buf)))
    return runs


def render_ascii_svg(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    cols: int = 96,
    static: bool | None = None,
    crop_portrait: bool = True,
) -> Path:
    """Render prepped portrait PNG into a standalone animated ASCII SVG."""
    if static is None:
        static = os.environ.get("STATIC", "") == "1"

    input_path = Path(input_path)
    output_path = Path(output_path)

    with Image.open(input_path) as im:
        rgba = np.array(im.convert("RGBA"), dtype=np.uint8)

    if crop_portrait and rgba.shape[0] >= 300 and rgba.shape[1] >= 300:
        rgba = frame_portrait_head_shoulders(rgba)

    grid = build_ascii_rows(rgba, cols=cols)
    num_rows = len(grid)
    num_cols = len(grid[0]) if grid else 0

    avail_w = SVG_WIDTH - 2 * PAD_X
    avail_h = SVG_HEIGHT - HEADER_H - PAD_TOP - PAD_BOTTOM

    # Compute uniform monospace cell size fitting cleanly inside the panel
    cell_w_by_w = avail_w / max(1, num_cols)
    cell_h_by_h = avail_h / max(1, num_rows)
    cell_h = min(cell_h_by_h, cell_w_by_w / CHAR_ASPECT)
    cell_w = cell_h * CHAR_ASPECT
    font_size = round(cell_w / 0.60, 2)

    art_w = cell_w * num_cols
    art_h = cell_h * num_rows
    origin_x = PAD_X + (avail_w - art_w) / 2.0
    origin_y = HEADER_H + PAD_TOP + (avail_h - art_h) / 2.0

    # Animation timing: smooth progressive top-to-bottom type-in (~3.0s total)
    row_dur = 0.40
    row_step = 0.040

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" '
        f'width="{SVG_WIDTH}" height="{SVG_HEIGHT}" role="img" '
        f'aria-label="Animated ASCII portrait of Akarsh Rai B">',
        "  <defs>",
    ]

    if not static:
        for r in range(num_rows):
            y = origin_y + r * cell_h
            begin = round(0.15 + r * row_step, 3)
            lines.append(
                f'    <clipPath id="r{r}">'
                f'<rect x="{origin_x:.1f}" y="{y - 1.0:.1f}" width="0" height="{cell_h + 2.0:.1f}">'
                f'<animate attributeName="width" from="0" to="{art_w + 4.0:.1f}" '
                f'begin="{begin}s" dur="{row_dur}s" fill="freeze" '
                f'calcMode="spline" keyTimes="0;1" keySplines="0.2 0.7 0.2 1"/>'
                f"</rect></clipPath>"
            )

    lines.extend(
        [
            "  </defs>",
            "  <style>",
            '    .mono { font-family: "JetBrains Mono", "Fira Code", "Cascadia Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; '
            "white-space: pre; }",
            "  </style>",
            # Outer card
            f'  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" '
            f'fill="{BG}" stroke="{BORDER}" stroke-width="1"/>',
            # Header bar
            f'  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{HEADER_H}" rx="10" '
            f'fill="{BG_PANEL}"/>',
            f'  <rect x="0.5" y="{HEADER_H - 10}" width="{SVG_WIDTH - 1}" height="10" fill="{BG_PANEL}"/>',
            f'  <line x1="0.5" y1="{HEADER_H}" x2="{SVG_WIDTH - 0.5}" y2="{HEADER_H}" stroke="{BORDER}" stroke-width="1"/>',
            # Minimal terminal dots
            f'  <circle cx="16" cy="15" r="4" fill="{BORDER}"/>',
            f'  <circle cx="30" cy="15" r="4" fill="{ACCENT_DEEP}"/>',
            f'  <circle cx="44" cy="15" r="4" fill="{ACCENT}"/>',
            f'  <text x="{SVG_WIDTH / 2:.1f}" y="19" text-anchor="middle" '
            f'class="mono" font-size="11" fill="{TEXT_MUTED}">portrait.ascii</text>',
        ]
    )

    # ASCII art rows
    lines.append('  <g class="ascii-art">')
    for r, row_cells in enumerate(grid):
        runs = _group_runs(row_cells)
        if not runs:
            continue
        y_base = origin_y + (r + 0.82) * cell_h
        clip_attr = "" if static else f' clip-path="url(#r{r})"'
        lines.append(f"    <g{clip_attr}>")
        for start_col, color, text in runs:
            x = origin_x + start_col * cell_w
            w_run = len(text) * cell_w
            lines.append(
                f'      <text x="{x:.1f}" y="{y_base:.1f}" class="mono" '
                f'font-size="{font_size}" fill="{color}" '
                f'textLength="{w_run:.1f}" lengthAdjust="spacingAndGlyphs">'
                f"{escape(text)}</text>"
            )
        lines.append("    </g>")

        if not static:
            begin = round(0.15 + r * row_step, 3)
            end = round(begin + row_dur, 3)
            cursor_y = origin_y + r * cell_h + cell_h * 0.1
            cursor_h = max(2.0, cell_h * 0.82)
            cursor_w = max(2.5, cell_w * 1.1)
            lines.append(
                f'    <rect x="{origin_x:.1f}" y="{cursor_y:.1f}" width="{cursor_w:.1f}" '
                f'height="{cursor_h:.1f}" fill="{ACCENT}" opacity="0">'
                f'<set attributeName="opacity" to="0.85" begin="{begin}s"/>'
                f'<animate attributeName="x" from="{origin_x:.1f}" to="{origin_x + art_w:.1f}" '
                f'begin="{begin}s" dur="{row_dur}s" fill="freeze"/>'
                f'<set attributeName="opacity" to="0" begin="{end}s"/>'
                f"</rect>"
            )

    lines.append("  </g>")
    lines.append("</svg>")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    src = Path(args[0]) if len(args) >= 1 else DEFAULT_INPUT
    dst = Path(args[1]) if len(args) >= 2 else DEFAULT_OUTPUT
    out = render_ascii_svg(src, dst)
    print(f"ASCII SVG saved: {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
