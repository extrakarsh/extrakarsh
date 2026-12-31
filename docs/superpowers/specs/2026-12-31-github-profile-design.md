# Animated GitHub Profile Design — Akarsh Rai B (`extrakarsh`)

**Date:** 2026-12-31
**Author:** Antigravity (using `brainstorming` principles, proceeding directly per user instruction)

## Intent & Why

Build a complete, polished, dark-terminal animated GitHub profile README for **Akarsh Rai B** (`extrakarsh`), **AI Engineer @ Veynox**, modeled on the standalone-SVG architecture from Avi Vashishta's guide (`https://www.avivashishta.com/blog/build-animated-github-profile-readme`).

Everything animates inside self-contained SVGs (SMIL / CSS keyframes) so GitHub renders it natively with **no JavaScript**, **no external CSS**, **no third-party stat services**, and **no Personal Access Token**.

## Goals

- Recognizable monochrome/terminal-green ASCII portrait (`avi-ascii.svg`) generated from the user-supplied portrait (`assets/profile-photo.png`, kept local and git-ignored).
- Animated neofetch-style terminal info card (`info-card.svg`) driven by `profile-config.json`.
- Live 53-week × 7-day GitHub contribution heatmap (`contrib-heatmap.svg`) built from real public GitHub data (`https://github.com/users/extrakarsh/contributions`) stored in `data/contributions.json`.
- Daily automated refresh via `.github/workflows/update-profile-art.yml` with minimal permissions and loop protection.
- Balanced, mobile-friendly `README.md` with accessible `alt` text and verified links only.
- Automated unit tests using local fixtures (`tests/`).

## Non-Goals & Anti-Goals

- Do not use placeholder portraits or fabricated contribution data.
- Do not invent metrics, certifications, experience, or unverified repo/LinkedIn URLs.
- Do not add excessive neon glows, heavy gradients, or unnecessary badges.
- Do not touch `veynox_voice_agent_mvp`, create/push GitHub repos, or run `git commit` / `git push` without explicit approval.
- Do not commit `assets/profile-photo.png` or `assets/source-prepped.png` to version control.

## Constraints

- **Palette:**
  - Background: `#101410`
  - Secondary background: `#172019`
  - Primary accent: `#32CD65`
  - Secondary accent: `#A2F5B4`
  - Main text: `#E8F2E9`
  - Muted text: `#8B998D`
  - Borders: `#344638`
- **Heatmap 5-level scale (levels 0–4):** `#172019`, `#194D2B`, `#1F7A3E`, `#32CD65`, `#A2F5B4`.
- **Repository check result:** `extrakarsh/extrakarsh` returns HTTP 404 (not created yet). Workspace `d:\Claude projects\github profile` is not a git repo yet.
- **Verified public repo:** `https://github.com/extrakarsh/veynox_voice_agent_mvp`. (`Wastix` and `Bone Age Detection` are not public under `extrakarsh`, so they are displayed without fabricated links.)
- **Dependencies:** Daily heatmap scripts use Python 3.12 **standard library only** (`urllib.request`, `html.parser`, `xml.etree.ElementTree`, `json`, `datetime`). Portrait scripts use `pillow`, `numpy`, and `opencv-python` (already installed locally).

## Approaches Considered

1. **All-Python stdlib for CI + OpenCV/NumPy/Pillow locally for portrait** *(Selected)*
   - Zero third-party installs in GitHub Actions (faster, fewer failure modes, no supply-chain churn).
   - Corner-sampled background segmentation + flood-fill isolates the solid maroon backdrop cleanly without downloading the heavy `rembg` ONNX model; transparent PNG alpha inputs are also supported directly.
2. **Mirror reference article exactly (`requests`, `beautifulsoup4`, `rembg`)**
   - Adds ~150MB+ ONNX download locally and extra CI installs without improving output quality on this clean solid-background portrait.
3. **Hosted SVG card services**
   - Rejected: violates self-contained, no-third-party-widget requirement.

## Architecture & File Map

| File | Responsibility |
| --- | --- |
| `profile-config.json` | Configurable identity, headline, interests, stack, projects, and links |
| `scripts/requirements.txt` | Portrait-only local dependencies (daily workflow uses stdlib) |
| `scripts/prep_photo.py` | Background removal (alpha or corner-color mask), grayscale, CLAHE contrast boost, tight subject crop |
| `scripts/make_ascii_svg.py` | Luminance-to-ASCII mapping + standalone row-by-row animated SVG (`avi-ascii.svg`) |
| `scripts/make_info_card.py` | Config-driven neofetch terminal SVG with typing cursor and line-by-line reveal (`info-card.svg`) |
| `scripts/fetch_contributions.py` | Fetches & parses GitHub public contributions HTML into `data/contributions.json` with streaks/totals |
| `scripts/render_heatmap_svg.py` | Renders 53×7 animated SVG heatmap with Less→More legend (`contrib-heatmap.svg`) |
| `.github/workflows/update-profile-art.yml` | Daily cron + manual dispatch, stdlib only, commits only on diff |
| `README.md` | Aligned 860px terminal layout (heatmap + 370px portrait + 490px card + projects + links) |
| `tests/test_profile.py` | Fixture-based unit tests covering all scripts, SVG validity, YAML structure, and README links |

## Alignment & Dimensions

- `contrib-heatmap.svg`: `viewBox="0 0 860 222"`
- `avi-ascii.svg`: `viewBox="0 0 370 420"`
- `info-card.svg`: `viewBox="0 0 490 420"`
- `370 + 490 = 860` so side-by-side table edges align directly beneath the heatmap.

## Design Decisions (Agent Calls)

- **Portrait ASCII rendering on dark background:** Use a soft `#141c15` subject silhouette tint or calibrated dark-to-bright density ramp so jet-black hair stays visibly distinct from the `#101410` background while skin highlights and facial planes stay crisp and recognizable. Verified visually via a Pillow raster preview.
- **Animation mode:** Play once and freeze (`fill="freeze"` / CSS `animation-fill-mode: forwards`) for calm, polished presentation without infinite looping clutter. Support `STATIC=1` env var in all SVG generators for static snapshots.
- **Error handling:** `fetch_contributions.py` writes atomically only after validating parsed days and never fabricates data on network/parse failures.
