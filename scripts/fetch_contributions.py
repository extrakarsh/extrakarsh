"""Fetch authentic public GitHub contribution calendar data without a token.

Scrapes https://github.com/users/<username>/contributions using only the
Python standard library and writes validated JSON atomically to
data/contributions.json. Never fabricates counts and never overwrites an
existing valid file when the network or parser fails.

Usage:
    python scripts/fetch_contributions.py [username] [output_path]
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "profile-config.json"
DEFAULT_OUTPUT = ROOT / "data" / "contributions.json"
CONTRIB_URL = "https://github.com/users/{username}/contributions"


class _CalendarParser(HTMLParser):
    """Extract day cells and matching tool-tip text from GitHub HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cells: list[dict[str, str]] = []
        self.tooltips: dict[str, str] = {}
        self._active_tip_for: str | None = None
        self._tip_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        if tag == "td" and "ContributionCalendar-day" in attr_map.get("class", ""):
            if attr_map.get("data-date"):
                self.cells.append(attr_map)
        elif tag == "tool-tip" and attr_map.get("for"):
            self._active_tip_for = attr_map["for"]
            self._tip_chunks = []

    def handle_data(self, data: str) -> None:
        if self._active_tip_for is not None:
            self._tip_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "tool-tip" and self._active_tip_for is not None:
            self.tooltips[self._active_tip_for] = "".join(self._tip_chunks).strip()
            self._active_tip_for = None
            self._tip_chunks = []


def _parse_tooltip_count(text: str) -> int | None:
    """Parse GitHub tooltip strings like '3 contributions on ...' or 'No contributions...'."""
    if not text:
        return None
    low = text.lower().strip()
    if low.startswith("no contributions"):
        return 0
    m = re.match(r"^([\d,]+)\s+contributions?\b", low)
    if m:
        return int(m.group(1).replace(",", ""))
    return None


def _compute_stats(days: list[dict]) -> dict:
    """Compute streaks, best day, and monthly totals from sorted day records."""
    if not days:
        return {
            "active_days": 0,
            "current_streak": 0,
            "longest_streak": 0,
            "best_day": None,
            "monthly_totals": {},
        }

    monthly: dict[str, int] = defaultdict(int)
    active_days = 0
    best_day: dict | None = None

    longest = 0
    run = 0
    prev_dt: date | None = None

    for item in days:
        d = date.fromisoformat(item["date"])
        cnt = int(item["count"])
        monthly[item["date"][:7]] += cnt

        if cnt > 0:
            active_days += 1
            if best_day is None or cnt > best_day["count"]:
                best_day = {"date": item["date"], "count": cnt}
            if prev_dt is not None and (d - prev_dt).days == 1:
                run += 1
            else:
                run = 1
            longest = max(longest, run)
        else:
            run = 0
        prev_dt = d

    # Current streak: walk backwards from the latest day, allowing today to be 0
    current = 0
    end_idx = len(days) - 1
    if end_idx >= 0 and days[end_idx]["count"] == 0:
        end_idx -= 1

    prev_back: date | None = None
    for idx in range(end_idx, -1, -1):
        item = days[idx]
        d = date.fromisoformat(item["date"])
        if item["count"] <= 0:
            break
        if prev_back is not None and (prev_back - d).days != 1:
            break
        current += 1
        prev_back = d

    return {
        "active_days": active_days,
        "current_streak": current,
        "longest_streak": longest,
        "best_day": best_day,
        "monthly_totals": dict(sorted(monthly.items())),
    }


def parse_contributions_html(html: str, username: str) -> dict:
    """Parse GitHub's contributions HTML fragment into a structured dict."""
    if not html or "ContributionCalendar-day" not in html:
        raise ValueError("Contribution calendar cells not found in HTML response.")

    parser = _CalendarParser()
    parser.feed(html)
    if not parser.cells:
        raise ValueError("No valid contribution day cells could be parsed.")

    days: list[dict] = []
    seen_dates: set[str] = set()
    missing_counts = 0

    for cell in parser.cells:
        dt = cell["data-date"]
        # Validate ISO date format strictly
        date.fromisoformat(dt)
        if dt in seen_dates:
            continue
        seen_dates.add(dt)

        raw_level = cell.get("data-level", "0")
        level = max(0, min(4, int(raw_level))) if raw_level.isdigit() else 0

        cell_id = cell.get("id", "")
        tip = parser.tooltips.get(cell_id, "")
        parsed_count = _parse_tooltip_count(tip)
        if parsed_count is None:
            missing_counts += 1
            count = 0
        else:
            count = parsed_count

        days.append({"date": dt, "count": count, "level": level})

    days.sort(key=lambda x: x["date"])

    # Also read GitHub's heading total when present as a cross-check
    heading_total: int | None = None
    m_head = re.search(
        r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year",
        html,
        flags=re.IGNORECASE,
    )
    if m_head:
        heading_total = int(m_head.group(1).replace(",", ""))

    summed_total = sum(d["count"] for d in days)
    total = (
        summed_total
        if missing_counts == 0
        else (heading_total if heading_total is not None else summed_total)
    )

    return {
        "username": username,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_url": CONTRIB_URL.format(username=username),
        "range": {"start": days[0]["date"], "end": days[-1]["date"]},
        "total_contributions": total,
        "counts_complete": missing_counts == 0,
        "days": days,
        "stats": _compute_stats(days),
    }


def fetch_contributions_html(username: str, timeout: int = 20) -> str:
    """Download public contributions HTML fragment from GitHub."""
    url = CONTRIB_URL.format(username=username)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "github-profile-readme-bot/1.0 (+https://github.com)",
            "Accept": "text/html",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                raise RuntimeError(f"Unexpected HTTP {status} from {url}")
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP error {exc.code} fetching {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error fetching {url}: {exc.reason}") from exc


def write_json_atomic(path: Path, payload: dict) -> None:
    """Atomically write JSON so existing data is never truncated on error."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def _load_default_username() -> str:
    if DEFAULT_CONFIG.exists():
        cfg = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        if cfg.get("username"):
            return str(cfg["username"])
    return "extrakarsh"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    username = args[0] if len(args) >= 1 else _load_default_username()
    output_path = Path(args[1]) if len(args) >= 2 else DEFAULT_OUTPUT

    try:
        html = fetch_contributions_html(username)
        data = parse_contributions_html(html, username)
        write_json_atomic(output_path, data)
    except Exception as exc:
        print(f"ERROR: Failed to update contributions for {username}: {exc}", file=sys.stderr)
        return 1

    s = data["stats"]
    print(
        f"Saved {len(data['days'])} days for {username} -> {output_path} "
        f"(total={data['total_contributions']}, current_streak={s['current_streak']}, "
        f"longest_streak={s['longest_streak']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
