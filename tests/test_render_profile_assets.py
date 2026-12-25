# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Tests of the rendered images

import json
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import render_profile_assets as renderer
import validate_profile as validator

ROOT = Path(__file__).resolve().parents[1]


class RenderProfileAssetsTests(unittest.TestCase):
    data: ClassVar[dict[str, Any]]
    rendered: ClassVar[dict[Path, str]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads((ROOT / "profile-data.json").read_text(encoding="utf-8"))
        cls.rendered = renderer.render_all(cls.data)

    def test_renders_every_declared_asset(self) -> None:
        declared = {ROOT / relative for relative in self.data["rendered_assets"]}
        self.assertEqual(set(self.rendered), declared)

    def test_counts_line_matches_independent_recomputation(self) -> None:
        expected = validator.expected_counts_line(self.data)
        for path, text in self.rendered.items():
            self.assertIn(expected, text, path.name)

    def test_text_is_outlined_and_names_are_present(self) -> None:
        for path, text in self.rendered.items():
            self.assertNotIn("<text", text, path.name)
            self.assertIn('aria-label="', text, path.name)
        header = self.rendered[ROOT / "assets" / "profile-header-dark.svg"]
        self.assertIn(f'aria-label="{self.data["profile"]["name"].upper()}"', header)
        graph = self.rendered[ROOT / "assets" / "ecosystem-map-light.svg"]
        for portfolio in self.data["portfolios"]:
            label = portfolio["short_name"].replace("&", "&amp;")
            self.assertIn(f'aria-label="{label}"', graph)

    def test_every_asset_is_well_formed_xml(self) -> None:
        for path, text in self.rendered.items():
            root = ET.fromstring(text)
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg", path.name)
            glyphs = root.findall(".//{http://www.w3.org/2000/svg}use")
            name_glyphs = len(self.data["profile"]["name"].replace(" ", ""))
            self.assertGreaterEqual(len(glyphs), name_glyphs, path.name)

    def test_render_is_deterministic(self) -> None:
        again = renderer.render_all(self.data)
        self.assertEqual(again, self.rendered)

    def test_themes_share_geometry_and_differ_only_in_palette(self) -> None:
        dark = self.rendered[ROOT / "assets" / "ecosystem-map-dark.svg"]
        light = self.rendered[ROOT / "assets" / "ecosystem-map-light.svg"]
        self.assertNotEqual(dark, light)

        def strip(text: str) -> str:
            return "".join(ch for ch in text if ch not in "#0123456789abcdef")

        self.assertEqual(
            strip(dark.replace("dark theme", "")),
            strip(light.replace("light theme", "")),
        )

    def test_manifest_count_change_is_visible_in_the_picture(self) -> None:
        mutated = json.loads(json.dumps(self.data))
        mutated["portfolios"][0]["repositories"].pop()
        changed = renderer.render_all(mutated)
        for path, text in changed.items():
            self.assertNotIn(validator.expected_counts_line(self.data), text, path.name)
            self.assertIn(validator.expected_counts_line(mutated), text, path.name)

    def test_unknown_portfolio_id_is_rejected(self) -> None:
        mutated = json.loads(json.dumps(self.data))
        mutated["portfolios"][0]["id"] = "unmapped"
        with self.assertRaises(ValueError):
            renderer.render_all(mutated)

    def test_display_lines_use_the_display_font(self) -> None:
        """The name, the map heading and the group titles are Audiowide outlines; other lines are body outlines."""
        header = self.rendered[ROOT / "assets" / "profile-header-dark.svg"]
        graph = self.rendered[ROOT / "assets" / "ecosystem-map-light.svg"]
        name = self.data["profile"]["name"].upper()
        for text, label in ((header, name), (graph, "PORTFOLIO ECOSYSTEM")):
            start = text.index(f'aria-label="{label}"')
            run = text[start : text.index("</g>", start)]
            self.assertIn('xlink:href="#d-', run, label)
            self.assertNotIn('xlink:href="#g', run, label)
        tagline_start = header.index(f'aria-label="{self.data["profile"]["tagline"]}"')
        self.assertNotIn('xlink:href="#d-', header[tagline_start : header.index("</g>", tagline_start)])
        self.assertEqual(renderer.DISPLAY_FONT_FILES[0].name, "audiowide-regular.ttf")

    def test_display_run_refuses_a_glyph_the_display_font_lacks(self) -> None:
        """A display run never falls back to a body font, so a missing glyph stops the render."""
        typeset = renderer.Typesetter(renderer.FONT_FILES, renderer.DISPLAY_FONT_FILES)
        self.assertGreater(typeset.measure("Ě", 10, 400), 0)
        with self.assertRaisesRegex(ValueError, "display fonts"):
            typeset.run("名", 0, 0, size=10, weight=400, fill="#000", display=True)

    def test_checked_in_assets_are_current(self) -> None:
        result = subprocess.run(
            [sys.executable, "tools/render_profile_assets.py", "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_header_lights_each_tagline_word_with_an_underline_of_its_width(self) -> None:
        typeset = renderer.Typesetter(renderer.FONT_FILES, renderer.DISPLAY_FONT_FILES)
        words = self.data["profile"]["tagline"].split(" · ")
        for theme in ("dark", "light"):
            header = self.rendered[ROOT / "assets" / f"profile-header-{theme}.svg"]
            for i, word in enumerate(words):
                self.assertIn(
                    f'<g class="w w{i}"><g fill="{renderer.THEMES[theme]["text"]}" aria-label="{word}">', header
                )
                width = typeset.measure(word, 22, 450, 5)
                self.assertIn(f'class="u u{i}"', header)
                self.assertIn(f'width="{width:.1f}" height="2.5"', header)
                self.assertIn(f"@keyframes w{i}{{", header)
                self.assertIn(f"@keyframes u{i}{{", header)

    def test_header_word_overlay_sits_exactly_over_the_tagline(self) -> None:
        """Each lit word starts where the same word starts inside the still tagline."""
        header = self.rendered[ROOT / "assets" / "profile-header-dark.svg"]
        tagline = self.data["profile"]["tagline"]
        base = re.search(rf'aria-label="{re.escape(tagline)}">(.*?)</g>', header, re.S)
        assert base is not None
        starts = [float(x) for x in re.findall(r"translate\(([\d.]+) 189\.0\)", base.group(1))]
        prefix_len = 0
        for i, word in enumerate(tagline.split(" · ")):
            overlay = re.search(rf'<g class="w w{i}">.*?translate\(([\d.]+) 189\.0\)', header, re.S)
            assert overlay is not None
            glyph_index = len(tagline[:prefix_len].replace(" ", ""))
            self.assertAlmostEqual(float(overlay.group(1)), starts[glyph_index], places=1)
            prefix_len += len(word) + 3

    def test_emblem_nodes_turn_about_the_centre_and_lock_on_whole_turns(self) -> None:
        header = self.rendered[ROOT / "assets" / "profile-header-light.svg"]
        for (cx, cy), (cls, drift, lock) in renderer.EMBLEM_NODES.items():
            self.assertEqual(lock % 360, 0, cls)
            self.assertNotEqual(drift % 360, 0, cls)
            self.assertIn(
                f'<g transform="translate(120 105)"><g class="{cls}"><circle cx="{cx - 120}" cy="{cy - 105}"', header
            )
            self.assertIn(f"@keyframes {cls}{{", header)
        self.assertIn('pathLength="1" class="sig"', header)
        self.assertIn('<circle class="pulse"', header)
        self.assertIn('<rect class="bar"', header)

    def test_header_stands_still_for_reduced_motion(self) -> None:
        for theme in ("dark", "light"):
            header = self.rendered[ROOT / "assets" / f"profile-header-{theme}.svg"]
            block = header.split("@media (prefers-reduced-motion:reduce)", 1)[1]
            self.assertIn("animation:none!important", block)
            self.assertIn(".w{opacity:0}", block)

    def test_stack_diagram_names_every_project_and_interface(self) -> None:
        rendered = renderer.render_stack_all()
        self.assertEqual(set(rendered), set(renderer.STACK_OUTPUTS.values()))
        for path, text in rendered.items():
            self.assertNotIn("<text", text, path.name)
            self.assertEqual(ET.fromstring(text).tag, "{http://www.w3.org/2000/svg}svg", path.name)
            for name, subtitle, *_ in renderer.STACK_NODES.values():
                self.assertIn(f'aria-label="{name}"', text, path.name)
                self.assertIn(f'aria-label="{subtitle}"', text, path.name)
            self.assertEqual(text.count('class="flow"'), len(renderer.STACK_EDGES), path.name)
            for source, target, label, *_ in renderer.STACK_EDGES:
                self.assertIn(f'aria-label="{label}"', text, path.name)
                pair = f"{renderer.STACK_NODES[source][0]} to {renderer.STACK_NODES[target][0]}: {label}"
                self.assertIn(pair, text, path.name)
            self.assertIn("not a tested end-to-end loop", text, path.name)
            block = text.split("@media (prefers-reduced-motion:reduce)", 1)[1]
            self.assertIn(".flow{animation:none}", block, path.name)

    def test_stack_arrows_leave_and_reach_the_boxes_they_name(self) -> None:
        def on_edge(point: tuple[float, float], node: str) -> bool:
            x, y = point
            _, _, _, left, top, width, height = renderer.STACK_NODES[node]
            on_side = x in (left, left + width) and top <= y <= top + height
            on_cap = y in (top, top + height) and left <= x <= left + width
            return on_side or on_cap

        for source, target, label, path, *_ in renderer.STACK_EDGES:
            steps = re.findall(r"([MHV])(\d+)(?: (\d+))?", path)
            x, y = float(steps[0][1]), float(steps[0][2])
            start = (x, y)
            for command, value, _ in steps[1:]:
                x, y = (float(value), y) if command == "H" else (x, float(value))
            self.assertTrue(on_edge(start, source), label)
            self.assertTrue(on_edge((x, y), target), label)

    def test_stack_themes_differ_only_in_palette(self) -> None:
        rendered = renderer.render_stack_all()
        dark = rendered[renderer.STACK_OUTPUTS["dark"]]
        light = rendered[renderer.STACK_OUTPUTS["light"]]
        self.assertNotEqual(dark, light)

        def strip(text: str) -> str:
            return re.sub(r"#[0-9a-fA-F]{6}", "#", text.replace("dark theme", "").replace("light theme", ""))

        self.assertEqual(strip(dark), strip(light))


if __name__ == "__main__":
    unittest.main()
