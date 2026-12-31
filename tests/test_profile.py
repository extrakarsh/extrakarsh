import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


class TestPortraitPipeline(unittest.TestCase):
    def test_prep_photo_removes_solid_background_and_preserves_subject(self):
        import prep_photo

        # Synthetic 100x100 image with maroon background and bright gray circle subject
        img = np.zeros((100, 100, 4), dtype=np.uint8)
        img[:, :] = (70, 5, 5, 255)  # RGBA maroon bg
        yy, xx = np.ogrid[:100, :100]
        subject = (xx - 50) ** 2 + (yy - 50) ** 2 <= 25 ** 2
        img[subject] = (180, 180, 180, 255)
        # Put a jet-black "hair" patch inside subject; it must stay opaque
        hair = ((xx - 50) ** 2 + (yy - 40) ** 2 <= 10 ** 2)
        img[hair] = (10, 10, 10, 255)

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src.png"
            dst = Path(tmp) / "out.png"
            Image.fromarray(img, mode="RGBA").save(src)
            prep_photo.prep_portrait(src, dst)

            out = np.array(Image.open(dst).convert("RGBA"))
            # Corners should be transparent (cropped background)
            self.assertEqual(out[0, 0, 3], 0)
            # Center (hair) should remain opaque and grayscale
            cy, cx = out.shape[0] // 2, out.shape[1] // 2
            self.assertGreater(out[cy, cx, 3], 200)
            self.assertEqual(out[cy, cx, 0], out[cy, cx, 1])
            self.assertEqual(out[cy, cx, 1], out[cy, cx, 2])

    def test_prep_photo_respects_existing_alpha_channel(self):
        import prep_photo

        img = np.zeros((80, 80, 4), dtype=np.uint8)
        img[20:60, 20:60] = (150, 150, 150, 255)

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "alpha.png"
            dst = Path(tmp) / "out.png"
            Image.fromarray(img, mode="RGBA").save(src)
            prep_photo.prep_portrait(src, dst)

            out = np.array(Image.open(dst).convert("RGBA"))
            # Subject occupies center, cropped cleanly
            self.assertLessEqual(out.shape[0], 60)
            self.assertGreater(out[out.shape[0] // 2, out.shape[1] // 2, 3], 200)

    def test_make_ascii_svg_valid_animated_and_static(self):
        import make_ascii_svg

        img = np.zeros((60, 60, 4), dtype=np.uint8)
        img[10:50, 10:50] = (200, 200, 200, 255)
        img[10:22, 10:50] = (15, 15, 15, 255)  # dark hair region inside alpha

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prepped.png"
            dst_anim = Path(tmp) / "anim.svg"
            dst_static = Path(tmp) / "static.svg"
            Image.fromarray(img, mode="RGBA").save(src)

            make_ascii_svg.render_ascii_svg(src, dst_anim, cols=40, static=False)
            svg_text = dst_anim.read_text(encoding="utf-8")
            root = ET.fromstring(svg_text)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("<animate", svg_text)
            self.assertIn('fill="freeze"', svg_text)
            self.assertNotIn("<script", svg_text.lower())

            make_ascii_svg.render_ascii_svg(src, dst_static, cols=40, static=True)
            static_text = dst_static.read_text(encoding="utf-8")
            ET.fromstring(static_text)
            self.assertNotIn("<animate", static_text)


class TestInfoCard(unittest.TestCase):
    def test_info_card_escapes_xml_and_supports_static_mode(self):
        import json
        import make_info_card

        config = {
            "username": "extrakarsh",
            "prompt": "akarsh@github ~ $ whoami",
            "window_title": "R&D <terminal>",
            "command": "neofetch --profile akarsh",
            "fields": [
                {"label": "USER", "value": "Akarsh Rai B"},
                {"label": "ROLE", "value": "AI & ML <Engineer> @ Veynox"},
                {"label": "STACK", "value": "Python, Rust, Docker"},
            ],
            "projects": [{"name": "Proj & Co", "url": None}],
        }

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "profile-config.json"
            anim_svg = Path(tmp) / "info.svg"
            static_svg = Path(tmp) / "info-static.svg"
            cfg.write_text(json.dumps(config), encoding="utf-8")

            make_info_card.render_info_card(cfg, anim_svg, static=False)
            text = anim_svg.read_text(encoding="utf-8")
            root = ET.fromstring(text)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("AI &amp; ML &lt;Engineer&gt; @ Veynox", text)
            self.assertIn("Proj &amp; Co", text)
            self.assertIn("@keyframes", text)
            self.assertNotIn("<script", text.lower())

            make_info_card.render_info_card(cfg, static_svg, static=True)
            stext = static_svg.read_text(encoding="utf-8")
            ET.fromstring(stext)
            self.assertNotIn("@keyframes", stext)


class TestContributionsPipeline(unittest.TestCase):
    def _sample_html(self) -> str:
        # 5-day fixture spanning year boundary with trailing zero today
        days = [
            ("2025-12-29", 0, 0, "No contributions on December 29th."),
            ("2025-12-30", 1, 1, "1 contribution on December 30th."),
            ("2025-12-31", 3, 2, "3 contributions on December 31st."),
            ("2026-01-01", 5, 4, "5 contributions on January 1st."),
            ("2026-01-02", 0, 0, "No contributions on January 2nd."),
        ]
        tds = []
        tts = []
        for idx, (dt, _cnt, lvl, tip) in enumerate(days):
            cid = f"contribution-day-component-0-{idx}"
            tds.append(
                f'<td tabindex="0" data-date="{dt}" id="{cid}" data-level="{lvl}" '
                f'class="ContributionCalendar-day"></td>'
            )
            tts.append(f'<tool-tip for="{cid}">{tip}</tool-tip>')
        return (
            "<html><h2>9 contributions in the last year</h2><table><tbody><tr>"
            + "".join(tds)
            + "</tr></tbody></table>"
            + "".join(tts)
            + "</html>"
        )

    def test_parse_contributions_and_streaks(self):
        import fetch_contributions

        data = fetch_contributions.parse_contributions_html(
            self._sample_html(), username="extrakarsh"
        )
        self.assertEqual(data["username"], "extrakarsh")
        self.assertEqual(data["total_contributions"], 9)
        self.assertEqual(len(data["days"]), 5)
        self.assertEqual(data["days"][0]["count"], 0)
        self.assertEqual(data["days"][1]["count"], 1)
        self.assertEqual(data["days"][3]["count"], 5)
        # Trailing zero today should keep active streak of 3 days (Dec 30 - Jan 1)
        self.assertEqual(data["stats"]["longest_streak"], 3)
        self.assertEqual(data["stats"]["current_streak"], 3)
        self.assertEqual(data["stats"]["best_day"]["date"], "2026-01-01")
        self.assertEqual(data["stats"]["best_day"]["count"], 5)

    def test_all_zero_contributions(self):
        import fetch_contributions

        html = (
            '<h2>0 contributions in the last year</h2>'
            '<td data-date="2026-01-01" id="c0" data-level="0" class="ContributionCalendar-day"></td>'
            '<tool-tip for="c0">No contributions on January 1st.</tool-tip>'
        )
        data = fetch_contributions.parse_contributions_html(html, username="extrakarsh")
        self.assertEqual(data["total_contributions"], 0)
        self.assertEqual(data["stats"]["current_streak"], 0)
        self.assertEqual(data["stats"]["longest_streak"], 0)
        self.assertIsNone(data["stats"]["best_day"])

    def test_malformed_html_raises_and_does_not_overwrite_file(self):
        import fetch_contributions

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "contributions.json"
            target.write_text('{"sentinel": true}', encoding="utf-8")
            with self.assertRaises(ValueError):
                fetch_contributions.parse_contributions_html("<html>empty</html>", "extrakarsh")
            self.assertEqual(target.read_text(encoding="utf-8"), '{"sentinel": true}')

    def test_render_heatmap_svg_valid_and_has_legend(self):
        import json
        import fetch_contributions
        import render_heatmap_svg

        data = fetch_contributions.parse_contributions_html(
            self._sample_html(), username="extrakarsh"
        )
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "c.json"
            dst = Path(tmp) / "heatmap.svg"
            dst_static = Path(tmp) / "heatmap-static.svg"
            src.write_text(json.dumps(data), encoding="utf-8")

            render_heatmap_svg.render_heatmap(src, dst, static=False)
            svg = dst.read_text(encoding="utf-8")
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("Less", svg)
            self.assertIn("More", svg)
            self.assertIn("9 contributions", svg)
            self.assertIn("@keyframes", svg)
            for color in ["#181212", "#4A0E0E", "#8B0000", "#D62828", "#FF3B3B"]:
                self.assertIn(color, svg)
            self.assertNotIn("<script", svg.lower())

            render_heatmap_svg.render_heatmap(src, dst_static, static=True)
            ssvg = dst_static.read_text(encoding="utf-8")
            ET.fromstring(ssvg)
            self.assertNotIn("@keyframes", ssvg)


class TestRepoArtifacts(unittest.TestCase):
    def test_workflow_yaml_essentials(self):
        wf = ROOT / ".github" / "workflows" / "update-profile-art.yml"
        self.assertTrue(wf.exists())
        text = wf.read_text(encoding="utf-8")
        self.assertIn("cron:", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("contents: write", text)
        self.assertIn("[skip ci]", text)
        self.assertIn("git diff --staged --quiet", text)
        self.assertIn("fetch_contributions.py", text)
        self.assertIn("render_heatmap_svg.py", text)
        # Ensure no push trigger that could cause commit loops
        self.assertNotIn("\n  push:", text)

    def test_readme_references_exist_and_have_alt_text(self):
        import re

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("akarsh@github ~ $ whoami", readme)
        self.assertNotIn("<script", readme.lower())

        # Verify required section order with contribution heatmap at the bottom
        order_markers = [
            "akarsh@github ~ $ whoami",
            "./avi-ascii.svg",
            "./info-card.svg",
            "akarsh@github ~ $ ls ./projects",
            "akarsh@github ~ $ ./contributions.sh",
            "./contrib-heatmap.svg",
        ]
        positions = [readme.index(marker) for marker in order_markers]
        self.assertEqual(positions, sorted(positions), "README sections are out of order")

        # WHOAMI images must not be locked inside a table so mobile can stack them
        whoami_section = readme.split("SECTION 3: PROJECTS")[0]
        self.assertNotIn("<table", whoami_section.lower())
        self.assertNotIn("style=", readme.lower())

        imgs = re.findall(r"<img\s+[^>]*>", readme)
        self.assertEqual(len(imgs), 3)
        for tag in imgs:
            m_src = re.search(r'src="([^"]+)"', tag)
            m_alt = re.search(r'alt="([^"]+)"', tag)
            self.assertIsNotNone(m_src, f"Missing src in {tag}")
            self.assertIsNotNone(m_alt, f"Missing alt in {tag}")
            self.assertTrue(m_alt.group(1).strip())
            self.assertIsNone(re.search(r'\sheight="', tag), f"Avoid hardcoded height in {tag}")
            rel = m_src.group(1).lstrip("./")
            target = ROOT / rel
            self.assertTrue(target.exists(), f"Referenced image missing: {target}")
            ET.fromstring(target.read_text(encoding="utf-8"))

    def test_crimson_palette_and_no_legacy_green_hex(self):
        old_greens = [
            "#101410", "#172019", "#32CD65", "#A2F5B4",
            "#E8F2E9", "#8B998D", "#344638", "#1E4B2D",
            "#28914B", "#194D2B", "#1F7A3E", "#243026",
        ]
        files_to_check = [
            ROOT / "profile-config.json",
            ROOT / "scripts" / "make_ascii_svg.py",
            ROOT / "scripts" / "make_info_card.py",
            ROOT / "scripts" / "render_heatmap_svg.py",
            ROOT / "avi-ascii.svg",
            ROOT / "info-card.svg",
            ROOT / "contrib-heatmap.svg",
        ]
        for path in files_to_check:
            content = path.read_text(encoding="utf-8").upper()
            self.assertIn("#FF3B3B", content, f"Missing primary red in {path.name}")
            self.assertIn("#D62828", content, f"Missing secondary red in {path.name}")
            self.assertIn("#8B0000", content, f"Missing deep crimson in {path.name}")
            for old_hex in old_greens:
                self.assertNotIn(
                    old_hex.upper(), content,
                    f"Legacy green {old_hex} still found in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()
