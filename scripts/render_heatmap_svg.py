"""Render data/contributions.json into an animated 53x7 dark-terminal SVG heatmap.

Uses only the Python standard library. Plays a subtle progressive diagonal
reveal once on load and freezes on the full heatmap. Set STATIC=1 for a
non-animated snapshot.

Usage:
    python scripts/render_heatmap_svg.py [input_json] [output_svg]
"""

from __future__ import annotations

import calendar
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "profile-config.json"
DEFAULT_INPUT = ROOT / "data" / "contributions.json"
DEFAULT_OUTPUT = ROOT / "contrib-heatmap.svg"

# Default crimson-red dark terminal palette (overridden by profile-config.json "theme")
DEFAULT_THEME = {
    "bg": "#101010",
    "bg_panel": "#181212",
    "border": "#3D2424",
    "cell_stroke": "#2B1A1A",
    "text_main": "#F2ECEC",
    "text_muted": "#998D8D",
    "accent_primary": "#FF3B3B",
    "accent_secondary": "#D62828",
    "accent_deep": "#8B0000",
    "accent_subtle": "#4A0E0E",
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
ACCENT_SUBTLE = THEME["accent_subtle"]
TEXT_MAIN = THEME["text_main"]
TEXT_MUTED = THEME["text_muted"]
BORDER = THEME["border"]
CELL_STROKE = THEME["cell_stroke"]

# 5-level crimson intensity scale (levels 0..4)
LEVEL_COLORS = [
    BG_PANEL,          # 0: none
    ACCENT_SUBTLE,     # 1: low
    ACCENT_DEEP,       # 2: medium-low
    ACCENT_SECONDARY,  # 3: medium-high
    ACCENT,            # 4: high
]

SVG_WIDTH = 860
SVG_HEIGHT = 222
HEADER_H = 30
CELL = 12.0
GAP = 2.8
STEP = CELL + GAP
WEEKS = 53
DAYS_PER_WEEK = 7
GRID_X = 52
GRID_Y = 72


def _build_53_week_grid(days: list[dict]) -> tuple[list[list[dict | None]], list[tuple[int, str]]]:
    """Arrange days into 53 Sunday-start columns and collect month labels."""
    by_date = {d["date"]: d for d in days}
    if days:
        end_dt = date.fromisoformat(days[-1]["date"])
    else:
        end_dt = date.today()

    # Align final week's Saturday to end_dt's week (Sunday=0 .. Saturday=6)
    end_sunday = end_dt - timedelta(days=(end_dt.weekday() + 1) % 7)
    start_sunday = end_sunday - timedelta(weeks=WEEKS - 1)

    columns: list[list[dict | None]] = []
    month_labels: list[tuple[int, str]] = []
    last_month: int | None = None

    for col in range(WEEKS):
        col_start = start_sunday + timedelta(weeks=col)
        week_cells: list[dict | None] = []
        for row in range(DAYS_PER_WEEK):
            cur = col_start + timedelta(days=row)
            if cur > end_dt:
                week_cells.append(None)
                continue
            iso = cur.isoformat()
            item = by_date.get(iso, {"date": iso, "count": 0, "level": 0})
            week_cells.append(item)

        # Place month label at the first column containing the 1st of a month
        # (or the first column if none seen yet)
        col_months = [
            (col_start + timedelta(days=r)).month
            for r in range(DAYS_PER_WEEK)
            if (col_start + timedelta(days=r)).day == 1
            and (col_start + timedelta(days=r)) <= end_dt
        ]
        if col_months:
            m = col_months[0]
            if m != last_month:
                month_labels.append((col, calendar.month_abbr[m]))
                last_month = m
        elif col == 0:
            month_labels.append((0, calendar.month_abbr[col_start.month]))
            last_month = col_start.month

        columns.append(week_cells)

    return columns, month_labels


def render_heatmap(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    static: bool | None = None,
) -> Path:
    """Render contribution JSON into a standalone animated SVG heatmap."""
    if static is None:
        static = os.environ.get("STATIC", "") == "1"

    input_path = Path(input_path)
    output_path = Path(output_path)
    data = json.loads(input_path.read_text(encoding="utf-8"))

    username = str(data.get("username", "extrakarsh"))
    days = data.get("days", [])
    total = int(data.get("total_contributions", 0))
    counts_complete = bool(data.get("counts_complete", True))
    stats = data.get("stats", {})

    columns, month_labels = _build_53_week_grid(days)
    noun = "contribution" if total == 1 else "contributions"
    summary_text = f"{total:,} {noun} in the last year"

    stats_parts: list[str] = []
    if counts_complete:
        longest = int(stats.get("longest_streak", 0))
        current = int(stats.get("current_streak", 0))
        if current > 0:
            stats_parts.append(f"current streak: {current}d")
        if longest > 0:
            stats_parts.append(f"longest: {longest}d")

    style_lines = [
        '    .mono { font-family: "JetBrains Mono", "Fira Code", "Cascadia Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }',
    ]
    if not static:
        style_lines.extend(
            [
                "    @keyframes cell-in {",
                "      from { opacity: 0; transform: translateY(-4px); }",
                "      to { opacity: 1; transform: translateY(0); }",
                "    }",
                "    .c { opacity: 0; animation: cell-in 0.32s cubic-bezier(0.2, 0.7, 0.2, 1) forwards; }",
            ]
        )
    else:
        style_lines.append("    .c { opacity: 1; }")

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" '
        f'width="{SVG_WIDTH}" height="{SVG_HEIGHT}" role="img" '
        f'aria-label="GitHub contribution heatmap for {escape(username)}: {escape(summary_text)}">',
        "  <style>",
        *style_lines,
        "  </style>",
        # Card frame
        f'  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" '
        f'fill="{BG}" stroke="{BORDER}" stroke-width="1"/>',
        # Header bar
        f'  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{HEADER_H}" rx="10" fill="{BG_PANEL}"/>',
        f'  <rect x="0.5" y="{HEADER_H - 10}" width="{SVG_WIDTH - 1}" height="10" fill="{BG_PANEL}"/>',
        f'  <line x1="0.5" y1="{HEADER_H}" x2="{SVG_WIDTH - 0.5}" y2="{HEADER_H}" stroke="{BORDER}" stroke-width="1"/>',
        f'  <circle cx="16" cy="15" r="4" fill="{BORDER}"/>',
        f'  <circle cx="30" cy="15" r="4" fill="{ACCENT_DEEP}"/>',
        f'  <circle cx="44" cy="15" r="4" fill="{ACCENT}"/>',
        f'  <text x="{SVG_WIDTH / 2:.1f}" y="19" text-anchor="middle" '
        f'class="mono" font-size="11" fill="{TEXT_MUTED}">contributions.sh — {escape(username)}</text>',
    ]

    # Month labels (skip colliding first label if second month appears immediately)
    filtered_months: list[tuple[int, str]] = []
    for col, label in month_labels:
        if filtered_months and col - filtered_months[-1][0] < 3:
            if filtered_months[-1][0] == 0:
                filtered_months[-1] = (col, label)
            continue
        filtered_months.append((col, label))

    for col, label in filtered_months:
        mx = GRID_X + col * STEP
        lines.append(
            f'  <text x="{mx:.1f}" y="{GRID_Y - 12}" class="mono" font-size="10.5" '
            f'fill="{TEXT_MUTED}">{escape(label)}</text>'
        )

    # Weekday labels
    for row, day_lbl in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        ly = GRID_Y + row * STEP + CELL * 0.78
        lines.append(
            f'  <text x="{GRID_X - 10}" y="{ly:.1f}" text-anchor="end" class="mono" '
            f'font-size="10" fill="{TEXT_MUTED}">{day_lbl}</text>'
        )

    # 53 x 7 cells with subtle diagonal stagger
    lines.append("  <g>")
    for col, week in enumerate(columns):
        cx = GRID_X + col * STEP
        for row, item in enumerate(week):
            if item is None:
                continue
            cy = GRID_Y + row * STEP
            level = max(0, min(4, int(item.get("level", 0))))
            fill = LEVEL_COLORS[level]
            stroke = CELL_STROKE if level == 0 else "none"
            stroke_attr = f' stroke="{stroke}" stroke-width="0.6"' if level == 0 else ""

            cnt = int(item.get("count", 0))
            dt = item.get("date", "")
            tip = (
                f"{cnt} contribution{'s' if cnt != 1 else ''} on {dt}"
                if counts_complete
                else f"{dt} (level {level})"
            )

            delay_attr = ""
            if not static:
                delay = round(0.08 + (col * 0.022) + (row * 0.018), 3)
                delay_attr = f' style="animation-delay:{delay}s"'

            lines.append(
                f'    <rect class="c" x="{cx:.1f}" y="{cy:.1f}" width="{CELL}" height="{CELL}" '
                f'rx="2.5" fill="{fill}"{stroke_attr}{delay_attr}>'
                f"<title>{escape(tip)}</title></rect>"
            )
    lines.append("  </g>")

    # Bottom footer divider + summary + Less-to-More legend
    footer_y = SVG_HEIGHT - 20
    lines.append(
        f'  <line x1="20" y1="{footer_y - 22}" x2="{SVG_WIDTH - 20}" y2="{footer_y - 22}" '
        f'stroke="{BORDER}" stroke-width="1"/>'
    )
    if stats_parts:
        stats_str = "  ·  " + "  ·  ".join(stats_parts)
        lines.append(
            f'  <text x="24" y="{footer_y}" class="mono" font-size="11.5">'
            f'<tspan fill="{TEXT_MAIN}">{escape(summary_text)}</tspan>'
            f'<tspan fill="{TEXT_MUTED}" font-size="11">{escape(stats_str)}</tspan>'
            f"</text>"
        )
    else:
        lines.append(
            f'  <text x="24" y="{footer_y}" class="mono" font-size="11.5" fill="{TEXT_MAIN}">'
            f"{escape(summary_text)}</text>"
        )

    # Legend right-aligned to match grid right edge
    grid_right = GRID_X + (WEEKS - 1) * STEP + CELL
    swatch_size = 10.5
    swatch_gap = 4.0
    legend_w = len(LEVEL_COLORS) * swatch_size + (len(LEVEL_COLORS) - 1) * swatch_gap
    more_x = grid_right
    swatches_end_x = more_x - 36
    swatches_start_x = swatches_end_x - legend_w
    less_x = swatches_start_x - 8

    lines.append(
        f'  <text x="{less_x:.1f}" y="{footer_y}" text-anchor="end" class="mono" '
        f'font-size="10.5" fill="{TEXT_MUTED}">Less</text>'
    )
    for i, color in enumerate(LEVEL_COLORS):
        sx = swatches_start_x + i * (swatch_size + swatch_gap)
        stroke_attr = f' stroke="{CELL_STROKE}" stroke-width="0.6"' if i == 0 else ""
        lines.append(
            f'  <rect x="{sx:.1f}" y="{footer_y - 9.5:.1f}" width="{swatch_size}" '
            f'height="{swatch_size}" rx="2" fill="{color}"{stroke_attr}/>'
        )
    lines.append(
        f'  <text x="{more_x:.1f}" y="{footer_y}" text-anchor="end" class="mono" '
        f'font-size="10.5" fill="{TEXT_MUTED}">More</text>'
    )
    lines.append("</svg>")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    src = Path(args[0]) if len(args) >= 1 else DEFAULT_INPUT
    dst = Path(args[1]) if len(args) >= 2 else DEFAULT_OUTPUT
    out = render_heatmap(src, dst)
    print(f"Heatmap SVG saved: {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
