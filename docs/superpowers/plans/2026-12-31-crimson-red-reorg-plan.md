# Crimson-Red Theme & README Layout Plan

**Goal:** Reorganize `README.md` to put Contribution Activity at the very bottom and migrate the complete profile theme from terminal green to crimson red at the source-generator level.

**Global Constraints:**
- Exact palette: primary `#FF3B3B`, secondary `#D62828`, deep crimson `#8B0000`, near-black `#101010`, panel `#181212`, border `#3D2424`, off-white `#F2ECEC`, muted grey `#998D8D`.
- Preserve animations, dimensions (`860`, `370`, `490`, `420`, `222`), portrait crop, project content, verified links, and `.github/workflows/update-profile-art.yml`.
- Do not commit, push, or modify repo settings or `veynox_voice_agent_mvp`.

## Tasks
1. Add `"theme"` palette block to `profile-config.json`.
2. Update `scripts/make_ascii_svg.py`, `scripts/make_info_card.py`, and `scripts/render_heatmap_svg.py` to load `"theme"` from `profile-config.json` with matching crimson-red fallback defaults.
3. Reorganize `README.md` strictly as: Section 1 (Terminal Introduction) → Section 2 (WHOAMI: ASCII portrait + info card) → Section 3 (Projects) → Section 4 (Contribution Activity heatmap at bottom).
4. Regenerate `avi-ascii.svg`, `info-card.svg`, and `contrib-heatmap.svg` from updated scripts.
5. Update `tests/test_profile.py` to verify crimson palette, zero remaining old green hex codes, preserved animations, and exact README section order.
6. Run `py_compile`, `unittest`, and headless Chrome desktop + mobile previews; inspect screenshots visually.
7. Run `ponytail-review` over the diff.
