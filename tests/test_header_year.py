# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — End year of generated files over the change of a year

import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import header_year
import profile_feeds
import protoscience_gateway
import render_badges
import render_profile_assets

ROOT = Path(__file__).resolve().parents[1]
LAST_SECOND = dt.datetime(2026, 12, 31, 23, 59, 59, tzinfo=dt.UTC)
FIRST_SECOND = dt.datetime(2027, 1, 1, tzinfo=dt.UTC)


def owned(year: int, body: str, code_year: int | None = None) -> str:
    """Return a small file with both ownership lines."""
    concepts, code = header_year.ownership_lines(year).splitlines(keepends=True)
    if code_year is not None:
        code = header_year.ownership_lines(code_year).splitlines(keepends=True)[1]
    return concepts + code + body


class CurrentYearTests(unittest.TestCase):
    def test_the_year_changes_at_midnight_utc(self) -> None:
        self.assertEqual(header_year.current_year(LAST_SECOND), 2026)
        self.assertEqual(header_year.current_year(FIRST_SECOND), 2027)

    def test_a_local_new_year_before_midnight_utc_is_still_the_old_year(self) -> None:
        swiss = dt.timezone(dt.timedelta(hours=1))
        self.assertEqual(header_year.current_year(dt.datetime(2027, 1, 1, 0, 30, tzinfo=swiss)), 2026)

    def test_a_time_without_a_zone_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "time zone"):
            header_year.current_year(FIRST_SECOND.replace(tzinfo=None))

    def test_the_clock_is_read_when_no_time_is_given(self) -> None:
        before = dt.datetime.now(dt.UTC).year
        self.assertIn(header_year.current_year(), {before, dt.datetime.now(dt.UTC).year})


class SettleTests(unittest.TestCase):
    def test_unchanged_content_keeps_its_year(self) -> None:
        for year in (2026, 2027):
            self.assertEqual(header_year.settle(owned(2026, "a"), owned(2026, "a"), year), owned(2026, "a"))
        self.assertEqual(header_year.settle(owned(2026, "a"), owned(2027, "a"), 2028), owned(2027, "a"))

    def test_new_and_changed_content_take_the_current_year(self) -> None:
        self.assertEqual(header_year.settle(owned(2026, "a"), None, 2027), owned(2027, "a"))
        self.assertEqual(header_year.settle(owned(2026, "b"), owned(2026, "a"), 2027), owned(2027, "b"))
        self.assertEqual(header_year.settle(owned(2026, "b"), owned(2026, "a"), 2026), owned(2026, "b"))

    def test_an_end_year_that_is_not_permitted_is_replaced(self) -> None:
        for wrong in (owned(2025, "a"), owned(2028, "a"), owned(2026, "a", code_year=2027)):
            self.assertEqual(header_year.settle(owned(2026, "a"), wrong, 2027), owned(2027, "a"))

    def test_sidecar_lines_change_and_other_owners_and_dates_stay(self) -> None:
        text = (
            "SPDX-FileCopyrightText: 1996-2026 Miroslav Šotek <protoscience@anulum.li> (concepts)\n"
            "SPDX-FileCopyrightText: 2020-2026 Miroslav Šotek <protoscience@anulum.li> (code)\n"
            "SPDX-FileCopyrightText: 2020-2026 Another Author\nread on 2026-12-24\n"
        )
        changed = header_year.with_year(text, 2027)
        self.assertEqual(changed.count("2027 Miroslav Šotek"), 2)
        self.assertIn("2020-2026 Another Author\nread on 2026-12-24\n", changed)

    def test_text_without_ownership_lines_is_stored_as_rendered(self) -> None:
        self.assertEqual(header_year.settle("new", "old", 2027), "new")
        self.assertEqual(header_year.settle("same", "same", 2027), "same")


class GeneratedFileTests(unittest.TestCase):
    """The committed files and the real generators, read at the start of a later year."""

    def test_a_new_year_alone_makes_no_committed_file_stale(self) -> None:
        later = header_year.current_year() + 1
        self.assertEqual(render_badges.main(["--check"], later), 0)
        self.assertEqual(render_profile_assets.main(["--check"], later), 0)
        self.assertEqual(protoscience_gateway.stale_outputs(later), [])

    def test_only_a_badge_whose_content_changes_takes_the_later_year(self) -> None:
        later = header_year.current_year() + 1
        data = json.loads(render_badges.MANIFEST.read_text(encoding="utf-8"))
        spec = json.loads(render_badges.SPEC.read_text(encoding="utf-8"))
        data["stats"]["pypi_projects"] += 1
        settled = header_year.settle_files(render_badges.render_all(data, spec), later)
        changed = {path.name for path, text in settled.items() if path.read_text(encoding="utf-8") != text}
        self.assertIn("pypi-count.en.svg", changed)
        self.assertNotIn("python.svg", changed)
        for path, text in settled.items():
            self.assertEqual(f"1996–{later} Miroslav" in text, path.name in changed, path.name)

    def test_a_refreshed_readme_takes_the_later_year_in_every_language(self) -> None:
        later = header_year.current_year() + 1
        for name in json.loads(render_badges.MANIFEST.read_text(encoding="utf-8"))["translations"]:
            existing = (ROOT / name).read_text(encoding="utf-8")
            changed = profile_feeds.replace_verified(existing, "2099-01-01", name)
            refreshed = header_year.settle(changed, existing, later)
            header = refreshed.split("-->")[0]
            self.assertIn(f" 1996–{later} Miroslav Šotek", header, name)
            self.assertIn(f" 2020–{later} Miroslav Šotek", header, name)
            self.assertEqual(header_year.settle(refreshed, refreshed, later + 1), refreshed, name)

    def test_files_on_disk_are_compared_and_missing_ones_are_new(self) -> None:
        with tempfile.TemporaryDirectory(prefix="header-year-") as directory:
            kept, missing = Path(directory) / "kept.svg", Path(directory) / "missing.svg"
            kept.write_text(owned(2026, "a"), encoding="utf-8")
            settled = header_year.settle_files({kept: owned(2026, "a"), missing: owned(2026, "a")}, 2027)
        self.assertEqual(settled, {kept: owned(2026, "a"), missing: owned(2027, "a")})


if __name__ == "__main__":
    unittest.main()
