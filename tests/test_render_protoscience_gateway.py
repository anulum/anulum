# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM profile: tests for the animated PROTOSCIENCE wordmark
"""Tests for the animated PROTOSCIENCE wordmark: extraction from the landing page and the looping render."""

import importlib
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
gateway_module = importlib.import_module("protoscience_gateway")

WORD_END = [False, False, True, False, False, False, False, False, True, False, True, False, False, False]


def landing_page(*, phrase: str = "THE FUTURE IS NOW", glyphs: int = 12, with_scale: bool = True) -> str:
    """A minimal page with the structure of the protoscience.eu landing page."""
    ent = {
        1: (992.09, 390.41, 4),
        3: (366.31, 390.39, 2),
        8: (-665.6, 390.41, 0),
        9: (-713.93, 390.18, 1),
        11: (-803.62, 390.36, 3),
    }
    paths = []
    for i in range(glyphs):
        cls = "glyph" + (" to" if i in (3, 4) else "") + (" ent" if i in ent else "")
        data = f' data-dx="{ent[i][0]}" data-dy="{ent[i][1]}" data-k="{ent[i][2]}"' if i in ent else f' data-cx="{i}.5"'
        paths.append(
            f'<path class="{cls}" style="--i:{i}" pathLength="1" fill-rule="evenodd"{data} d="M{i} 0L{i} 9Z"/>'
        )
    x = [round(163.42 * i, 2) for i in range(14)]
    right = [round(v + 150.0, 2) for v in x]
    letters = "".join(f'<g transform="translate({v},0)"><use class="pl" href="#b-{i}"/></g>' for i, v in enumerate(x))
    ph = [
        {"x": x, "r": right, "end": WORD_END, "text": phrase, "toFrom": -1},
        {"x": [0.0], "r": [1.0], "end": [False], "text": "TO", "toFrom": 0},
    ]
    scale = ", ES = 0.7499" if with_scale else ""
    return (
        "<html><body>"
        '<svg id="mark" viewBox="-20.0 -138.0 2087.0 851.2">'
        '<defs><linearGradient id="to"/><path id="b-0" d="M0 0"/></defs>'
        '\n<ellipse class="halo" id="halo" cx="1" cy="1" rx="1" ry="1"/>\n' + "\n".join(paths) + "\n"
        '<g id="pspace" transform="translate(12.18,25.98) scale(0.7499)"><ellipse class="halo" id="halo2"/>'
        f'<g class="phrase" id="ph0" aria-hidden="true">{letters}</g>'
        '<g class="phrase" id="ph1" aria-hidden="true">'
        '<g transform="translate(0.0,0)"><use class="pl" href="#b-T"/></g></g>'
        '<rect id="cur" x="-8" y="3.0" width="26" height="201.8" rx="5"/></g>\n'
        '<a id="enter"><rect class="area" x="1"/>'
        '<rect class="ul" x="697.4" y="589.3" width="652.2" height="9" rx="4.5"/></a>'
        "</svg>"
        f"<script>\n(() => {{ const PH = {json.dumps(ph)}, CUR_X = 12.2; const RED = '#ff3b36'{scale}; "
        "const phrases = []; })();</script></body></html>"
    )


class ExtractTests(unittest.TestCase):
    def test_reads_glyphs_offsets_and_phrase(self) -> None:
        html = landing_page()
        data = gateway_module.extract(html)
        self.assertEqual(len(data["glyphs"]), 12)
        ents = [g["ent"] for g in data["glyphs"] if g["ent"]]
        self.assertEqual(sorted(e["k"] for e in ents), [0, 1, 2, 3, 4])
        self.assertEqual(data["glyphs"][1]["ent"], {"dx": 992.09, "dy": 390.41, "k": 4})
        self.assertEqual([g["to"] for g in data["glyphs"]].count(True), 2)
        self.assertEqual(data["enter_scale"], 0.7499)
        self.assertEqual(data["phrase"]["text"], "THE FUTURE IS NOW")
        self.assertEqual(len(data["phrase"]["letters"]), 14)
        self.assertEqual(data["phrase"]["letters"][1], {"x": 163.42, "href": "#b-1"})
        self.assertEqual(data["phrase"]["word_end"], WORD_END)
        self.assertEqual(data["cursor"], {"x": "-8", "y": "3.0", "width": "26", "height": "201.8", "rx": "5"})
        self.assertEqual(data["underline"]["width"], "652.2")
        self.assertEqual(data["pspace_transform"], "translate(12.18,25.98) scale(0.7499)")
        self.assertRegex(data["source"]["sha256"], r"^[0-9a-f]{64}$")
        self.assertIn('<path id="b-0"', data["defs"])

    def test_refuses_pages_without_the_expected_structure(self) -> None:
        cases = {
            "no wordmark": "<html></html>",
            "no phrase script": landing_page().split("<script>")[0],
            "missing glyph": landing_page(glyphs=11),
            "other phrase": landing_page(phrase="THE TIME IS NOW"),
            "no ENTER scale": landing_page(with_scale=False),
        }
        for label, html in cases.items():
            with self.subTest(label), self.assertRaises(gateway_module.GatewayError):
                gateway_module.extract(html)


class TimelineTests(unittest.TestCase):
    def test_acts_follow_each_other_and_type_at_the_landing_page_tempo(self) -> None:
        tl = gateway_module.timeline(WORD_END)
        order = [
            tl.idle,
            tl.move_end,
            tl.collapse,
            tl.blink,
            tl.type_at[0],
            tl.type_end,
            tl.hold_end,
            tl.untype_end,
            tl.restore,
            tl.back,
            tl.back_end,
            tl.cycle,
        ]
        self.assertEqual(order, sorted(order))
        steps = [round(b - a, 3) for a, b in zip(tl.type_at, tl.type_at[1:], strict=False)]
        self.assertEqual(steps, [0.15 if end else 0.064 for end in WORD_END[:-1]])
        self.assertAlmostEqual(tl.move_end, tl.idle + tl.flash + 4 * tl.stagger + tl.move)

    def test_refuses_a_loop_too_short_for_the_choreography(self) -> None:
        with self.assertRaises(gateway_module.GatewayError):
            gateway_module.timeline(WORD_END, cycle=8.0)


class RenderTests(unittest.TestCase):
    gateway: dict[str, Any]
    rendered: dict[Path, str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.gateway = json.loads(gateway_module.GATEWAY.read_text(encoding="utf-8"))
        cls.rendered = gateway_module.render_all(cls.gateway)

    def test_every_theme_is_outlined_well_formed_and_named(self) -> None:
        self.assertEqual(set(self.rendered), set(gateway_module.OUTPUTS.values()))
        for path, text in self.rendered.items():
            self.assertNotIn("<text", text, path.name)
            root = ET.fromstring(text)
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertEqual(root.findtext("{http://www.w3.org/2000/svg}title"), "PROTOSCIENCE")
            self.assertIn('aria-label="THE FUTURE IS NOW"', text)
            theme = "dark" if path == gateway_module.OUTPUTS["dark"] else "light"
            self.assertTrue(text.startswith(gateway_module.LICENCE_HEADER.format(theme=theme)), path.name)
            self.assertLess(len(text.encode("utf-8")), 100_000, path.name)

    def test_enter_letters_fly_to_the_landing_page_offsets(self) -> None:
        text = self.rendered[gateway_module.OUTPUTS["dark"]]
        scale = self.gateway["enter_scale"]
        for idx, glyph in enumerate(self.gateway["glyphs"]):
            ent = glyph["ent"]
            if ent is None:
                self.assertIn(f"@keyframes rs{idx}{{", text)
                self.assertNotIn(f"@keyframes mv{idx}{{", text)
                continue
            self.assertIn(f"translate({ent['dx']:.2f}px,{ent['dy']:.2f}px) scale({scale})", text)
            self.assertIn(f"@keyframes fl{idx}{{", text)

    def test_every_phrase_letter_is_typed_and_the_cursor_follows(self) -> None:
        text = self.rendered[gateway_module.OUTPUTS["light"]]
        letters = self.gateway["phrase"]["letters"]
        self.assertEqual(len(re.findall(r"@keyframes pl\d+\{", text)), len(letters))
        self.assertEqual(len(re.findall(r'<use class="pl p\d+"', text)), len(letters))
        last = self.gateway["phrase"]["right"][-1] + 16
        self.assertIn(f"translateX({last:.1f}px)", text)
        self.assertIn("@keyframes cur{", text)
        self.assertIn("@keyframes ul{", text)

    def test_reduced_motion_shows_the_still_wordmark(self) -> None:
        for text in self.rendered.values():
            block = text.split("@media (prefers-reduced-motion:reduce)", 1)[1]
            self.assertIn("animation:none!important", block)
            self.assertIn(".pl,#cur,.ul{opacity:0}", block)

    def test_themes_differ_only_in_palette(self) -> None:
        dark = self.rendered[gateway_module.OUTPUTS["dark"]]
        light = self.rendered[gateway_module.OUTPUTS["light"]]
        (ink_d, cyan_d), (ink_l, cyan_l) = gateway_module.THEMES["dark"], gateway_module.THEMES["light"]
        normalised = dark.replace(ink_d, ink_l).replace(cyan_d, cyan_l).replace("dark theme", "light theme")
        self.assertEqual(normalised, light)

    def test_render_is_deterministic_and_the_committed_files_are_current(self) -> None:
        self.assertEqual(gateway_module.render_all(self.gateway), self.rendered)
        self.assertEqual(gateway_module.stale_outputs(), [])


class CommandTests(unittest.TestCase):
    def test_extract_render_and_check_round_trip_in_a_scratch_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp)
            page = scratch / "index.html"
            page.write_text(landing_page(), encoding="utf-8")
            outputs = {"dark": scratch / "dark.svg", "light": scratch / "light.svg"}
            with (
                mock.patch.object(gateway_module, "GATEWAY", scratch / "gateway.json"),
                mock.patch.object(gateway_module, "OUTPUTS", outputs),
                mock.patch.object(gateway_module, "ROOT", scratch),
            ):
                self.assertEqual(gateway_module.main(["--extract", str(page)]), 0)
                self.assertTrue(all(path.is_file() for path in outputs.values()))
                self.assertEqual(gateway_module.main(["--check"]), 0)
                outputs["dark"].write_text("stale", encoding="utf-8")
                self.assertEqual(gateway_module.main(["--check"]), 1)
                self.assertEqual(gateway_module.stale_outputs(), [outputs["dark"]])


if __name__ == "__main__":
    unittest.main()
