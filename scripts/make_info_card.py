"""Generate a dark-terminal neofetch-style animated info card SVG.

Reads personal details from profile-config.json so everything stays
configurable without editing code. Uses only the Python standard library.
Set STATIC=1 to emit a non-animated snapshot.

Usage:
    python scripts/make_info_card.py [config_path] [output_path]
"""

from __future__ import annotations

import json
import os
import sys
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "profile-config.json"
DEFAULT_OUTPUT = ROOT / "info-card.svg"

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
    "accent_subtle": "#4A0E0E",
}

SVG_WIDTH = 490
SVG_HEIGHT = 420
HEADER_H = 30
PAD_X = 24
VALUE_X = 128
VALUE_MAX_CHARS = 40  # fits cleanly within 490 - 128 - 24 = 338px at ~12.5px mono


def _wrap_value(value: str, width: int = VALUE_MAX_CHARS) -> list[str]:
    wrapped = textwrap.wrap(value, width=width, break_long_words=False)
    return wrapped if wrapped else [value]


def render_info_card(
    config_path: Path = DEFAULT_CONFIG,
    output_path: Path = DEFAULT_OUTPUT,
    static: bool | None = None,
) -> Path:
    """Render profile-config.json into a standalone animated terminal SVG."""
    if static is None:
        static = os.environ.get("STATIC", "") == "1"

    config_path = Path(config_path)
    output_path = Path(output_path)
    cfg = json.loads(config_path.read_text(encoding="utf-8"))

    theme = dict(DEFAULT_THEME)
    if isinstance(cfg.get("theme"), dict):
        theme.update({k: str(v) for k, v in cfg["theme"].items()})
    bg = theme["bg"]
    bg_panel = theme["bg_panel"]
    accent = theme["accent_primary"]
    accent_secondary = theme["accent_secondary"]
    accent_deep = theme["accent_deep"]
    accent_subtle = theme["accent_subtle"]
    text_main = theme["text_main"]
    text_muted = theme["text_muted"]
    border = theme["border"]

    username = str(cfg.get("username", "user"))
    window_title = str(cfg.get("window_title", f"{username}@github: ~/profile"))
    command = str(cfg.get("command", f"neofetch --profile {username}"))
    fields = cfg.get("fields", [])
    projects = cfg.get("projects", [])

    # Pre-layout rows to check vertical fit cleanly
    prompt_y = 66
    divider_y = 84
    header_y = 112
    cursor_y = 136
    row_height = 23

    # Build style block (animations omitted when static=True)
    style_lines = [
        '    .mono { font-family: "JetBrains Mono", "Fira Code", "Cascadia Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }',
    ]
    if not static:
        style_lines.extend(
            [
                "    @keyframes reveal {",
                "      from { opacity: 0; transform: translateY(5px); }",
                "      to { opacity: 1; transform: translateY(0); }",
                "    }",
                "    @keyframes blink {",
                "      0%, 49% { opacity: 1; }",
                "      50%, 100% { opacity: 0; }",
                "    }",
                "    .line { opacity: 0; animation: reveal 0.42s cubic-bezier(0.2, 0.7, 0.2, 1) forwards; }",
                "    .cursor-idle { animation: blink 1.1s step-end infinite; }",
            ]
        )
    else:
        style_lines.append("    .line { opacity: 1; }")

    cmd_text = f"$ {command}"
    cmd_char_w = 7.5
    cmd_x = PAD_X
    cmd_total_w = int(round(len(cmd_text) * cmd_char_w)) + 16
    typing_dur = 0.85

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" '
        f'width="{SVG_WIDTH}" height="{SVG_HEIGHT}" role="img" '
        f'aria-label="Animated terminal profile card for {escape(username)}">',
    ]

    if not static:
        lines.extend(
            [
                "  <defs>",
                '    <clipPath id="cmd-clip">',
                f'      <rect x="{cmd_x}" y="{prompt_y - 16}" width="0" height="24">',
                f'        <animate attributeName="width" from="0" to="{cmd_total_w}" '
                f'begin="0.15s" dur="{typing_dur}s" fill="freeze"/>',
                "      </rect>",
                "    </clipPath>",
                "  </defs>",
            ]
        )

    lines.extend(
        [
            "  <style>",
            *style_lines,
            "  </style>",
            # Card frame
            f'  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" '
            f'fill="{bg}" stroke="{border}" stroke-width="1"/>',
            # Header bar
            f'  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{HEADER_H}" rx="10" fill="{bg_panel}"/>',
            f'  <rect x="0.5" y="{HEADER_H - 10}" width="{SVG_WIDTH - 1}" height="10" fill="{bg_panel}"/>',
            f'  <line x1="0.5" y1="{HEADER_H}" x2="{SVG_WIDTH - 0.5}" y2="{HEADER_H}" stroke="{border}" stroke-width="1"/>',
            # Window controls
            f'  <circle cx="16" cy="15" r="4" fill="{border}"/>',
            f'  <circle cx="30" cy="15" r="4" fill="{accent_deep}"/>',
            f'  <circle cx="44" cy="15" r="4" fill="{accent}"/>',
            f'  <text x="{SVG_WIDTH / 2:.1f}" y="19" text-anchor="middle" '
            f'class="mono" font-size="11" fill="{text_muted}">{escape(window_title)}</text>',
            # Animated command prompt line
            f'  <g{"" if static else " clip-path=\"url(#cmd-clip)\""}>',
            f'    <text x="{cmd_x}" y="{prompt_y}" class="mono" font-size="12.5" font-weight="600">'
            f'<tspan fill="{accent}">$</tspan>'
            f'<tspan fill="{text_main}"> {escape(command)}</tspan>'
            f"</text>",
            "  </g>",
            f'  <line x1="{PAD_X}" y1="{divider_y}" x2="{SVG_WIDTH - PAD_X}" y2="{divider_y}" '
            f'stroke="{border}" stroke-width="1"/>',
        ]
    )

    if not static:
        lines.append(
            f'  <rect x="{cmd_x}" y="{prompt_y - 12}" width="7" height="14" fill="{accent}">'
            f'<animate attributeName="x" from="{cmd_x}" to="{cmd_x + cmd_total_w - 14}" '
            f'begin="0.15s" dur="{typing_dur}s" fill="freeze"/>'
            f'<set attributeName="opacity" to="0" begin="{0.15 + typing_dur + 0.15:.2f}s"/>'
            f"</rect>"
        )

    # Neofetch identity heading
    delay = 0.0 if static else 1.05
    step = 0.14

    def _line_tag(d: float) -> str:
        if static:
            return '  <g class="line">'
        return f'  <g class="line" style="animation-delay:{d:.2f}s">'

    handle_line = f"{username}@github"
    lines.append(_line_tag(delay))
    lines.append(
        f'    <text x="{PAD_X}" y="{header_y}" class="mono" font-size="13.5" font-weight="700">'
        f'<tspan fill="{accent}">{escape(username)}</tspan>'
        f'<tspan fill="{text_muted}">@</tspan>'
        f'<tspan fill="{accent_secondary}">github</tspan>'
        f"</text>"
    )
    lines.append(
        f'    <line x1="{PAD_X}" y1="{header_y + 10}" x2="{PAD_X + len(handle_line) * 8 + 14}" '
        f'y2="{header_y + 10}" stroke="{border}" stroke-width="1"/>'
    )
    lines.append("  </g>")
    delay += step

    y = cursor_y + 10
    for field in fields:
        label = str(field.get("label", "")).upper()
        value = str(field.get("value", ""))
        wrapped = _wrap_value(value)

        lines.append(_line_tag(delay))
        lines.append(
            f'    <text x="{PAD_X}" y="{y}" class="mono" font-size="12" '
            f'font-weight="600" fill="{accent}">{escape(label)}</text>'
        )
        for i, chunk in enumerate(wrapped):
            lines.append(
                f'    <text x="{VALUE_X}" y="{y + i * 19}" class="mono" '
                f'font-size="12" fill="{text_main}">{escape(chunk)}</text>'
            )
        lines.append("  </g>")
        y += row_height + max(0, len(wrapped) - 1) * 19
        delay += step

    # Projects block
    y += 10
    lines.append(_line_tag(delay))
    lines.append(
        f'    <line x1="{PAD_X}" y1="{y - 12}" x2="{SVG_WIDTH - PAD_X}" y2="{y - 12}" '
        f'stroke="{border}" stroke-width="1"/>'
    )
    lines.append(
        f'    <text x="{PAD_X}" y="{y + 8}" class="mono" font-size="12" '
        f'font-weight="600" fill="{accent}">PROJECTS</text>'
    )
    lines.append("  </g>")
    y += 30
    delay += step

    for proj in projects:
        name = str(proj.get("name", proj)) if isinstance(proj, dict) else str(proj)
        lines.append(_line_tag(delay))
        lines.append(
            f'    <text x="{PAD_X + 6}" y="{y}" class="mono" font-size="12">'
            f'<tspan fill="{accent_secondary}">&#9656;</tspan>'
            f'<tspan fill="{text_main}">  {escape(name)}</tspan>'
            f"</text>"
        )
        lines.append("  </g>")
        y += 22
        delay += step

    # Subtle bottom palette strip & idle prompt
    footer_y = SVG_HEIGHT - 24
    swatch_colors = [bg_panel, accent_subtle, accent_deep, accent_secondary, accent, text_main]
    lines.append(_line_tag(delay))
    lines.append(
        f'    <text x="{PAD_X}" y="{footer_y}" class="mono" font-size="12" '
        f'fill="{accent}">&#10095;</text>'
    )
    lines.append(
        f'    <rect x="{PAD_X + 14}" y="{footer_y - 10}" width="7" height="12" '
        f'fill="{accent}" class="cursor-idle"/>'
    )
    swatch_w = 18
    swatch_gap = 6
    swatch_start_x = SVG_WIDTH - PAD_X - len(swatch_colors) * swatch_w - (len(swatch_colors) - 1) * swatch_gap
    for i, color in enumerate(swatch_colors):
        sx = swatch_start_x + i * (swatch_w + swatch_gap)
        lines.append(
            f'    <rect x="{sx}" y="{footer_y - 10}" width="{swatch_w}" height="10" rx="2" '
            f'fill="{color}" stroke="{border}" stroke-width="0.6"/>'
        )
    lines.append("  </g>")
    lines.append("</svg>")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cfg = Path(args[0]) if len(args) >= 1 else DEFAULT_CONFIG
    dst = Path(args[1]) if len(args) >= 2 else DEFAULT_OUTPUT
    out = render_info_card(cfg, dst)
    print(f"Info card SVG saved: {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
