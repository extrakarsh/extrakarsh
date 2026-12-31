# Animated GitHub Profile Implementation Plan

> **For agentic workers:** Executing inline per user request ("Do not stop after creating the implementation plan. Proceed with implementation wherever required inputs are available.") with TDD and final `ponytail-review`.

**Goal:** Build and verify a complete dark-terminal animated GitHub profile README for `extrakarsh` with ASCII portrait, neofetch card, live contribution heatmap, GitHub Actions automation, and tests.

**Architecture:** Python 3.12 scripts generate three self-contained animated SVGs (`avi-ascii.svg`, `info-card.svg`, `contrib-heatmap.svg`). Local portrait scripts use Pillow/NumPy/OpenCV; daily CI scripts use Python stdlib only. `README.md` embeds all SVGs in an aligned 860px terminal layout.

**Tech Stack:** Python 3.12, stdlib (`urllib`, `html.parser`, `xml.etree.ElementTree`, `unittest`), Pillow, NumPy, OpenCV, SVG (SMIL + CSS keyframes), GitHub Actions YAML.

**Spec:** `docs/superpowers/specs/2026-12-31-github-profile-design.md`

## Global Constraints

- Exact palette: `#101410`, `#172019`, `#32CD65`, `#A2F5B4`, `#E8F2E9`, `#8B998D`, `#344638`.
- No JavaScript, no external CSS, no third-party widgets, no Personal Access Token.
- Keep `assets/profile-photo.png` and `assets/source-prepped.png` out of git (`.gitignore`).
- Never fabricate contribution counts, metrics, certifications, experience, or URLs.
- Never run `git init`, `git commit`, `git push`, or touch `veynox_voice_agent_mvp`.
- Support `STATIC=1` env var for deterministic frozen preview frames.

## Review Focus

1. Transparent PNG input vs solid dark-background JPG/PNG input in `prep_photo.py` must both isolate the subject without erasing dark hair or crashing.
2. Malformed, empty, or HTTP-error responses from GitHub's contributions endpoint must fail cleanly without overwriting existing `data/contributions.json`.
3. Special XML characters (`&`, `<`, `>`, `"`) in `profile-config.json` values must be escaped so generated SVGs remain valid XML.
4. Contribution streaks must compute accurately across year boundaries, trailing zero-contribution today, and all-zero datasets.
5. `README.md` image paths must resolve to real files in the repo root, and `update-profile-art.yml` must only commit when `data/contributions.json` or `contrib-heatmap.svg` actually changed.

---

### Task 1: Workspace Hygiene & Configuration
- Create `.gitignore`, `profile-config.json`, `scripts/requirements.txt`.
- Copy user-uploaded portrait into local `assets/profile-photo.png` (without modifying original).
- Verify config parses as valid JSON and contains exact required fields.

### Task 2: ASCII Portrait Pipeline
- Write tests in `tests/test_profile.py` for `prep_photo` (solid background removal + alpha PNG transparency + grayscale/CLAHE output) and `make_ascii_svg` (XML validity, row-by-row animation, `STATIC=1`, background blanking).
- Implement `scripts/prep_photo.py` and `scripts/make_ascii_svg.py`.
- Run pipeline on `assets/profile-photo.png` → `assets/source-prepped.png` → `avi-ascii.svg`.
- Render a PNG preview of `avi-ascii.svg` and inspect visually with `read_file` to tune contrast/ramp for maximum facial recognizability.

### Task 3: Animated Terminal Information Card
- Add tests for `make_info_card.py` (XML validity, XML escaping of `&`/`<`, config-driven rendering, typing/line reveal animations, `STATIC=1`).
- Implement `scripts/make_info_card.py` → `info-card.svg`.
- Render a PNG preview and inspect visually.

### Task 4: Live GitHub Contribution Heatmap
- Add tests using local HTML fixture mimicking GitHub's `<td class="ContributionCalendar-day">` + `<tool-tip>` format (parsing counts, year-boundary/current/longest streaks, all-zero edge case, malformed HTML raises without corrupting existing file, SVG 53×7 grid, 5-level palette, Less→More legend, diagonal reveal).
- Implement `scripts/fetch_contributions.py` and `scripts/render_heatmap_svg.py`.
- Run against live `https://github.com/users/extrakarsh/contributions` → `data/contributions.json` → `contrib-heatmap.svg`.

### Task 5: GitHub Actions Workflow & README
- Create `.github/workflows/update-profile-art.yml` (daily cron + `workflow_dispatch`, minimal `contents: write`, stdlib execution, diff-guarded commit with `[skip ci]`).
- Create `README.md` with aligned 860px terminal layout, accessible `alt` text, featured projects (linking only verified URLs), and GitHub link.
- Add tests validating workflow YAML essentials and README image references.

### Task 6: Full Validation & `ponytail-review`
- Run `python -m unittest discover -s tests -v`.
- Compile-check all Python scripts (`py_compile`), validate all SVGs as XML, check file sizes, visually inspect rendered previews of all 3 SVGs.
- Run a thorough `ponytail-review` pass over all generated code and report findings cleanly.
