# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM profile: tests for the derivation of the manifest's changing facts
"""Tests for tools/profile_sync.py on a synthetic canon of real Git checkouts, with GitHub and PyPI injected."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import profile_sync as sync

ROOT = Path(__file__).resolve().parents[1]
GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(path: Path, *args: str) -> None:
    """Run git in ``path`` with hooks disabled, so no global hook takes part in the test."""
    subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(path), *args], check=True, env=GIT_ENV, capture_output=True
    )


def checkout(base: Path, name: str, tags: tuple[str, ...] = (), changelog: str = "", pyproject: str = "") -> Path:
    """Create a canonical checkout with one commit per tag."""
    path = base / name
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    if changelog:
        (path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    if pyproject:
        (path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    (path / "README.md").write_text(name, encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "initial")
    for tag in tags:
        (path / "README.md").write_text(f"{name} {tag}", encoding="utf-8")
        git(path, "commit", "-q", "-am", tag)
        git(path, "tag", tag)
    return path


def published(base: Path, name: str, tag: str) -> tuple[Path, Path]:
    """Create a checkout whose origin is a real bare repository that holds ``tag``."""
    path = checkout(base, name, tags=(tag, "v9.0.0"))
    origin = base / f"{name}-origin.git"
    git(base, "init", "-q", "--bare", str(origin))
    git(path, "remote", "add", "origin", str(origin))
    git(path, "push", "-q", "origin", "main", tag)
    return path, origin


def unsteady_origin(path: Path, base: Path, first: str) -> Path:
    """Let the origin run the shell command ``first`` on its first request and answer the later ones; return its log."""
    log, script = base / "requests.log", base / "upload-pack.sh"
    script.write_text(
        f'#!/bin/sh\necho request >> "{log}"\n'
        f'[ "$(wc -l < "{log}")" -gt 1 ] || {{ {first}; }}\n'
        'exec git-upload-pack "$@"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    git(path, "config", "remote.origin.uploadpack", str(script))
    return log


class TagOnOriginTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="anulum-origin-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)

    def test_only_a_pushed_tag_is_on_origin(self) -> None:
        path, _ = published(self.base, "alpha", "v0.1.0")
        self.assertTrue(sync.tag_on_origin(path, "v0.1.0"))
        self.assertFalse(sync.tag_on_origin(path, "v9.0.0"))

    def test_a_checkout_without_an_origin_has_published_nothing(self) -> None:
        self.assertFalse(sync.tag_on_origin(checkout(self.base, "beta", tags=("v0.1.0",)), "v0.1.0"))

    def test_an_origin_that_fails_or_stalls_once_is_asked_again(self) -> None:
        for name, first in (("fails", "exit 1"), ("stalls", "exec sleep 6")):
            with self.subTest(first=first):
                base = self.base / name
                base.mkdir()
                path, _ = published(base, "gamma", "v0.1.0")
                log = unsteady_origin(path, base, first)
                self.assertTrue(sync.tag_on_origin(path, "v0.1.0", timeout=5, pause=0))
                self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)

    def test_an_origin_that_stays_silent_stops_the_sync_instead_of_hiding_the_tag(self) -> None:
        path, origin = published(self.base, "delta", "v0.1.0")
        origin.rename(self.base / "moved.git")
        with self.assertRaisesRegex(RuntimeError, "delta: v0.1.0 on origin could not be read: .*delta-origin"):
            sync.tag_on_origin(path, "v0.1.0", pause=0)


class AskTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="anulum-ask-")
        self.addCleanup(temporary.cleanup)
        self.log = Path(temporary.name) / "requests.log"

    def command(self, answers_from: int) -> list[str]:
        """A command that logs each run and fails with a reason until run number ``answers_from``."""
        script = (
            f'echo run >> "{self.log}"; runs=$(wc -l < "{self.log}"); '
            f'if [ "$runs" -ge {answers_from} ]; then echo answer; else echo "outage $runs" >&2; exit 1; fi'
        )
        return ["sh", "-c", script]

    def runs(self) -> int:
        return len(self.log.read_text(encoding="utf-8").splitlines())

    def test_an_answer_ends_the_questions_and_a_pause_separates_them(self) -> None:
        started = time.monotonic()
        self.assertEqual(sync.ask("a source", self.command(answers_from=3), timeout=30, pause=0.2), "answer\n")
        self.assertGreaterEqual(time.monotonic() - started, 0.4)
        self.assertEqual(self.runs(), 3)

    def test_a_lasting_outage_is_reported_with_the_reason_of_the_last_run(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "^a source could not be read: outage 3$"):
            sync.ask("a source", self.command(answers_from=9), timeout=30, pause=0)
        self.assertEqual(self.runs(), sync.ASK_ATTEMPTS)

    def test_a_command_that_never_ends_is_reported_as_silent(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "a source could not be read: no answer within 0.3 seconds"):
            sync.ask("a source", ["sleep", "30"], timeout=0.3, pause=0)


def pypi(name: str, version: str, author: str = "Miroslav Šotek", urls: dict[str, str] | None = None) -> bytes:
    """Return a minimal PyPI JSON document."""
    info = {"name": name, "version": version, "author": author, "home_page": None, "project_urls": urls}
    return json.dumps({"info": info}).encode()


def manifest() -> dict[str, Any]:
    """Return a small manifest with one group of four repositories."""
    repositories: list[dict[str, Any]] = [
        {"id": "ALPHA", "name": "Alpha", "url": None, "access": "unpublished"},
        {"id": "BETA", "name": "Beta", "url": None, "access": "private"},
        {"id": "GAMMA", "name": "Gamma", "url": "https://github.com/anulum/gamma", "access": "public"},
        {"id": "HushLine", "name": "HushLine", "url": "https://github.com/anulum/HushLine", "access": "public"},
    ]
    catalogue = [
        {"id": r["id"], "name": r["name"], "group": "g", "access": r["access"], "url": r["url"], "release": None}
        for r in repositories
    ]
    return {
        "portfolios": [{"id": "g", "group_id": "GROUP", "repositories": repositories}],
        "catalogue": catalogue,
        "standalone_repositories": [],
        "private_by_decision": ["BETA"],
        "sync_ignored_repositories": ["FIXTURE"],
        "pypi_projects": ["alpha"],
        "package_versions": [
            {"name": "alpha", "version": "0.1.0", "source_url": "u", "source_sha256": "s", "retrieved_at_utc": "t"}
        ],
        "stats": {},
        "catalogue_as_of": "2026-01-01",
        "feeds": {"releases_shown": 12},
    }


class SyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.code = Path(self.tmp.name)
        base = self.code / "GROUP" / "repositories"
        self.alpha = checkout(
            base,
            "ALPHA",
            ("v0.1.0", "v0.2.0"),
            changelog="# Changelog\n\n## [0.2.0] - 2026-12-08\n\n### Added\n\n- A new reader.\n",
            pyproject='[project]\nname = "alpha"\n',
        )
        checkout(base, "BETA", ("v1.0.0",))
        checkout(base, "GAMMA", pyproject='[project]\nname = "gamma_tools"\n')
        checkout(base, "HushLine")
        checkout(base, "FIXTURE")
        checkout(base, "NEWCOMER")
        self.data = manifest()
        self.paths = sync.checkouts(self.data, self.code)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_access_follows_github_but_private_by_decision_stays_private(self) -> None:
        visibility = {"alpha": "PUBLIC", "beta": "PUBLIC", "gamma": "PRIVATE", "hushline": "PUBLIC"}
        changes = sync.sync_manifest(self.data, self.paths, visibility, lambda p, t: True, lambda n: None, "2026-12-08")
        access = {e["id"]: (e["access"], e["url"]) for e in self.data["portfolios"][0]["repositories"]}
        self.assertEqual(access["ALPHA"], ("public", "https://github.com/anulum/alpha"))
        self.assertEqual(access["BETA"], ("private", None))
        self.assertEqual(access["GAMMA"], ("unpublished", None))
        self.assertEqual(access["HushLine"], ("public", "https://github.com/anulum/HushLine"))
        self.assertIn("ALPHA: unpublished -> public", changes)
        self.assertEqual(sync.public_private_by_decision(self.data, visibility), ["BETA"])
        rows = {row["id"]: row for row in self.data["catalogue"]}
        self.assertEqual(rows["ALPHA"]["url"], "https://github.com/anulum/alpha")
        self.assertEqual(self.data["stats"]["public_portfolio_repositories"], 2)
        self.assertEqual(self.data["stats"]["unpublished_portfolio_repositories"], 1)
        self.assertEqual(self.data["catalogue_as_of"], "2026-12-08")

    def test_release_is_the_newest_tag_that_exists_on_origin(self) -> None:
        newest = sync.latest_release(self.alpha, lambda p, t: True)
        assert newest is not None
        self.assertEqual(newest[:2], ("0.2.0", "v0.2.0"))
        only_first = sync.latest_release(self.alpha, lambda p, t: t == "v0.1.0")
        assert only_first is not None
        self.assertEqual(only_first[:2], ("0.1.0", "v0.1.0"))
        self.assertRegex(only_first[2], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIsNone(sync.latest_release(self.alpha, lambda p, t: False))

    def test_packages_update_add_ours_and_ignore_a_namesake(self) -> None:
        documents = {
            "alpha": pypi("alpha", "0.2.0"),
            "gamma-tools": pypi("gamma-tools", "1.0.0", author="Someone Else", urls={"Home": "https://example.org"}),
        }
        changes = sync.sync_packages(self.data, self.paths, documents.get, "2026-12-08T00:00:00+00:00")
        self.assertEqual(self.data["pypi_projects"], ["alpha"])
        self.assertEqual(self.data["package_versions"][0]["version"], "0.2.0")
        self.assertEqual(changes, ["alpha 0.1.0 -> 0.2.0"])
        documents["gamma-tools"] = pypi(
            "gamma-tools", "1.0.0", author="", urls={"Source": "https://github.com/anulum/gamma"}
        )
        changes = sync.sync_packages(self.data, self.paths, documents.get, "2026-12-08T00:00:00+00:00")
        self.assertEqual(self.data["pypi_projects"], ["alpha", "gamma-tools"])
        self.assertIn("new PyPI package gamma-tools", changes)
        before = json.dumps(self.data["package_versions"])
        self.assertEqual(sync.sync_packages(self.data, self.paths, documents.get, "later"), [])
        self.assertEqual(json.dumps(self.data["package_versions"]), before)

    def test_uncatalogued_reports_new_checkouts_and_skips_ignored_ones(self) -> None:
        self.assertEqual(sync.uncatalogued(self.data, self.code), ["GROUP/NEWCOMER"])

    def test_release_rows_take_public_projects_newest_first_two_per_group(self) -> None:
        self.data["portfolios"][0]["repositories"][0]["access"] = "public"
        for row in self.data["catalogue"]:
            row["access"] = "public"
            row["url"] = f"https://github.com/anulum/{row['id'].lower()}"
        news = [{"project": "Alpha", "version": "v0.2.0", "headline": "From the news feed."}]
        rows = sync.release_rows(self.data, self.paths, news, lambda p, t: True, 12)
        self.assertEqual([(r["project"], r["version"]) for r in rows], [("Alpha", "v0.2.0"), ("Beta", "v1.0.0")])
        self.assertEqual(rows[0]["headline"], "From the news feed.")
        self.assertEqual(rows[0]["link"], "https://github.com/anulum/alpha/releases/tag/v0.2.0")
        self.assertEqual(rows[1]["headline"], "Release notes are in the repository's CHANGELOG.")
        rows = sync.release_rows(self.data, self.paths, [], lambda p, t: True, 12)
        self.assertEqual(rows[0]["headline"], "A new reader.")
        self.data["catalogue"][0]["access"] = "private"
        self.assertEqual(
            [r["project"] for r in sync.release_rows(self.data, self.paths, [], lambda p, t: True, 1)], ["Beta"]
        )

    def test_main_check_reports_pending_changes_without_writing(self) -> None:
        scratch = self.code / "profile"
        scratch.mkdir()
        manifest_path, cache_path = scratch / "profile-data.json", scratch / "feeds.json"
        manifest_path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cache_path.write_text(json.dumps({"releases": [], "news": []}, indent=2) + "\n", encoding="utf-8")
        with (
            mock.patch.object(sync, "MANIFEST", manifest_path),
            mock.patch.object(sync, "CACHE", cache_path),
            mock.patch.object(sync, "CODE", self.code),
            mock.patch.object(sync, "github_visibility", lambda: {"alpha": "PUBLIC"}),
            mock.patch.object(sync, "tag_on_origin", lambda p, t: True),
            mock.patch.object(sync, "pypi_json", lambda n: None),
        ):
            before = manifest_path.read_text(encoding="utf-8")
            self.assertEqual(sync.main(["--check"]), 1)
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), before)
            self.assertEqual(sync.main([]), 0)
            self.assertEqual(sync.main(["--check"]), 0)


class ChangelogTests(unittest.TestCase):
    def headline(self, text: str, version: str = "1.0.0") -> str:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "CHANGELOG.md").write_text(text, encoding="utf-8")
            return sync.changelog_headline(path, version)

    def test_summary_paragraph_comes_first(self) -> None:
        text = (
            "## [1.0.0] - 2026-12-05\n**Tool 1.0** binds the key. More text.\n"
            "### Added\n- Something.\n## [0.9.0]\n- Old.\n"
        )
        self.assertEqual(self.headline(text), "Tool 1.0 binds the key.")

    def test_added_then_changed_then_titled_section(self) -> None:
        added = "## 1.0.0\n### Fixed\n- a fix.\n### Added\n- `reader()` reads the\n  receipt.\n"
        self.assertEqual(self.headline(added), "reader() reads the receipt.")
        titled = "## v1.0.0\n### Documentation — 2026-12-05 — the brand kit in docs\n- details.\n"
        self.assertEqual(self.headline(titled), "The brand kit in docs")
        first = "## 1.0.0\n### Tests\n- covers the refusal paths.\n"
        self.assertEqual(self.headline(first), "Covers the refusal paths.")

    def test_missing_section_or_file_gives_nothing_and_long_text_is_cut(self) -> None:
        self.assertEqual(self.headline("## 2.0.0\n- other.\n"), "")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sync.changelog_headline(Path(tmp), "1.0.0"), "")
        long = "## 1.0.0\n" + "word " * 100 + "\n"
        result = self.headline(long)
        self.assertLessEqual(len(result), sync.HEADLINE)
        self.assertTrue(result.endswith("…"))


if __name__ == "__main__":
    unittest.main()
