# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Tests of the live blocks and the cache of Zenodo

import http.client
import json
import sys
import threading
import time
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

from defusedxml.common import EntitiesForbidden

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import profile_feeds as feeds
import render_publications as publications

ROOT = Path(__file__).resolve().parents[1]
FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>t</title>
<item><title>Alpha v1.2.0 \xe2\x80\x94 Older change.</title><link>https://example.org/a/1.2.0</link>
<pubDate>Mon, 01 Sep 2026 00:00:00 +0000</pubDate></item>
<item><title>Beta 0.9 \xe2\x80\x94 Newer change with \xe2\x80\x9cquotes\xe2\x80\x9d.</title><link>https://example.org/b/0.9</link>
<pubDate>Sat, 05 Sep 2026 00:00:00 +0000</pubDate></item>
<item><title>Not a release item</title><link>https://example.org/x</link>
<pubDate>Sun, 06 Sep 2026 00:00:00 +0000</pubDate></item>
</channel></rss>"""


class Source(ThreadingHTTPServer):
    """A local HTTP source that answers each request with the next behaviour of its script."""

    daemon_threads = True

    def __init__(self, *script: str) -> None:
        super().__init__(("127.0.0.1", 0), SourceHandler)
        self.script = list(script)
        self.seen: list[tuple[str | None, str | None]] = []
        self.finished = threading.Event()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/records"


class SourceHandler(BaseHTTPRequestHandler):
    server: Source

    def do_GET(self) -> None:
        step = self.server.script[min(len(self.server.seen), len(self.server.script) - 1)]
        self.server.seen.append((self.headers["Accept"], self.headers["User-Agent"]))
        if step == "slow":  # no answer for as long as the test runs
            self.server.finished.wait(60)
            return
        if step.startswith("to "):
            self.send_response(302)
            self.send_header("Location", step.removeprefix("to "))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b"answer"
        self.send_response(200 if step in ("ok", "truncated") else int(step))
        self.send_header("Content-Length", str(len(body) + (10 if step == "truncated" else 0)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Keep the test output free of request lines."""


class FetchTests(unittest.TestCase):
    def source(self, *script: str) -> Source:
        server = Source(*script)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.finished.set)
        return server

    def test_an_answer_is_asked_for_once_with_the_profile_agent(self) -> None:
        source = self.source("ok")
        self.assertEqual(feeds.fetch(source.url, "application/json", timeout=5, pause=0), b"answer")
        self.assertEqual(source.seen, [("application/json", feeds.USER_AGENT)])

    def test_a_slow_an_overloaded_and_a_truncated_answer_are_asked_for_again(self) -> None:
        for failure in ("slow", "503", "429", "truncated"):
            with self.subTest(failure=failure):
                source = self.source(failure, "ok")
                self.assertEqual(feeds.fetch(source.url, "application/json", timeout=1.5, pause=0), b"answer")
                self.assertEqual(len(source.seen), 2)

    def test_a_source_that_stays_down_stops_the_refresh_with_its_own_failure(self) -> None:
        for failure, expected in (
            ("slow", TimeoutError),
            ("503", urllib.error.HTTPError),
            ("truncated", http.client.IncompleteRead),
        ):
            with self.subTest(failure=failure):
                source = self.source(failure)
                with self.assertRaises(expected) as caught:
                    feeds.fetch(source.url, "application/json", timeout=1.5, pause=0)
                if isinstance(caught.exception, urllib.error.HTTPError):
                    caught.exception.close()
                self.assertEqual(len(source.seen), feeds.FETCH_ATTEMPTS)

    def test_a_refusal_is_final(self) -> None:
        source = self.source("404", "ok")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            feeds.fetch(source.url, "application/json", timeout=5, pause=0)
        caught.exception.close()
        self.assertEqual(caught.exception.code, 404)
        self.assertEqual(len(source.seen), 1)

    def test_a_redirect_to_another_web_address_is_followed(self) -> None:
        target = self.source("ok")
        source = self.source(f"to {target.url}")
        self.assertEqual(feeds.fetch(source.url, "application/json", timeout=5, pause=0), b"answer")
        self.assertEqual((len(source.seen), len(target.seen)), (1, 1))

    def test_a_local_file_is_never_read_as_a_source(self) -> None:
        local = Path(__file__).resolve().as_uri()
        with self.assertRaisesRegex(ValueError, "only HTTP and HTTPS"):
            feeds.fetch(local, "application/json", timeout=5, pause=0)
        for address in (local, "ftp://127.0.0.1/records"):
            with self.subTest(redirect=address):
                source = self.source(f"to {address}")
                with self.assertRaises(urllib.error.URLError) as caught:
                    feeds.fetch(source.url, "application/json", timeout=5, pause=0)
                if isinstance(caught.exception, urllib.error.HTTPError):
                    caught.exception.close()

    def test_the_pause_separates_two_requests(self) -> None:
        source = self.source("503", "ok")
        started = time.monotonic()
        feeds.fetch(source.url, "application/json", timeout=5, pause=0.2)
        self.assertGreaterEqual(time.monotonic() - started, 0.2)


class FeedParsingTests(unittest.TestCase):
    def test_a_feed_that_declares_entities_is_refused(self) -> None:
        item = b"<rss><channel><item><title>&e;</title></item></channel></rss>"
        for name, declaration in (
            ("expansion", b'<!DOCTYPE rss [<!ENTITY a "aaaa"><!ENTITY e "&a;&a;&a;&a;">]>'),
            ("local file", f'<!DOCTYPE rss [<!ENTITY e SYSTEM "{Path(__file__).resolve().as_uri()}">]>'.encode()),
        ):
            with self.subTest(declaration=name), self.assertRaises(EntitiesForbidden):
                feeds.parse_feed(declaration + item, 5)

    def test_parse_feed_orders_newest_first_and_skips_non_release_titles(self) -> None:
        items = feeds.parse_feed(FEED, 5)
        self.assertEqual([item["project"] for item in items], ["Beta", "Alpha"])
        self.assertEqual(items[0]["version"], "0.9")
        self.assertEqual(items[0]["date"], "2026-09-05")
        self.assertEqual(items[1]["headline"], "Older change.")
        self.assertEqual(items[1]["link"], "https://example.org/a/1.2.0")

    def test_parse_feed_accepts_the_colon_separator_of_curated_items(self) -> None:
        feed = (
            b'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>t</title>'
            b"<item><title>SC-NeuroCore v4.1.0: published software archive</title><link>https://example.org/s</link>"
            b"<pubDate>Sun, 08 Nov 2026 00:00:00 +0000</pubDate></item>"
            b"<item><title>Fusion Equilibrium Challenge: preliminary final standings</title><link>https://example.org/f</link>"
            b"<pubDate>Thu, 12 Nov 2026 00:00:00 +0000</pubDate></item>"
            b"<item><title>Funding register: every application with its outcome</title><link>https://example.org/r</link>"
            b"<pubDate>Thu, 12 Nov 2026 00:00:00 +0000</pubDate></item>"
            b"</channel></rss>"
        )
        items = feeds.parse_feed(feed, 5)
        self.assertEqual(
            [(item["project"], item["version"], item["headline"]) for item in items],
            [("SC-NeuroCore", "v4.1.0", "published software archive")],
        )

    def test_headline_that_introduces_a_list_ends_as_a_sentence(self) -> None:
        self.assertEqual(
            feeds.headline_cell("Tokens rotate, and the flag behaves like them:"),
            "Tokens rotate, and the flag behaves like them.",
        )
        self.assertEqual(feeds.headline_cell("Plain change."), "Plain change.")
        self.assertEqual(feeds.headline_cell("A \u2014 B: C"), "A - B: C")

    def test_parse_feed_honours_the_limit(self) -> None:
        self.assertEqual(len(feeds.parse_feed(FEED, 1)), 1)

    def test_repository_of_reads_the_github_link_of_a_deposit(self) -> None:
        def meta(identifier: str, relation: str = "isSupplementTo") -> dict[str, Any]:
            return {"related_identifiers": [{"identifier": identifier, "relation": relation, "scheme": "url"}]}

        expected = "https://github.com/anulum/synapse-channel"
        for link in (
            "https://github.com/anulum/synapse-channel",
            "https://github.com/anulum/SYNAPSE-CHANNEL/tree/v0.99.72",
            "https://github.com/anulum/synapse-channel.git",
            "https://github.com/anulum/synapse-channel/releases/tag/v0.99.72",
        ):
            self.assertEqual(feeds.repository_of(meta(link)), expected, link)
        self.assertEqual(feeds.repository_of(meta("https://github.com/someone/else")), "")
        self.assertEqual(feeds.repository_of(meta(expected, relation="references")), "")
        self.assertEqual(feeds.repository_of({}), "")

    def test_refresh_keeps_the_canonical_release_table_and_stores_the_news(self) -> None:
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "feeds.json"
            kept = [{"date": "2026-12-08", "project": "Kept", "version": "v1.0.0", "link": "", "headline": ""}]
            cache.write_text(json.dumps({"releases": kept}), encoding="utf-8")
            data = {"feeds": {"news_feed": "https://example.org/feed.xml"}, "profile": {"orcid": "o/0000"}}
            with (
                mock.patch.object(feeds, "CACHE", cache),
                mock.patch.object(feeds, "fetch", lambda url, accept: FEED),
                mock.patch.object(feeds, "fetch_zenodo", lambda orcid: []),
            ):
                written = feeds.refresh(data)
            self.assertEqual(written["releases"], kept)
            self.assertEqual([item["project"] for item in written["news"]], ["Beta", "Alpha"])
            self.assertEqual(json.loads(cache.read_text(encoding="utf-8")), written)

    def test_project_names_are_unified_however_the_feed_spells_them(self) -> None:
        for raw in ("SCPN-Fusion-Core", "SCPN Fusion Core", "scpn_fusion_core"):
            self.assertEqual(feeds.project_name(raw), "SCPN Fusion Core", raw)
        self.assertEqual(feeds.project_name("Quantum Control"), "SCPN Quantum Control")
        self.assertEqual(feeds.project_name("SYNAPSE CHANNEL"), feeds.project_name("Synapse Channel"))
        self.assertEqual(feeds.project_name("RigorFoundry"), "Rigor Foundry")
        self.assertEqual(feeds.project_name(" Unlisted Project "), "Unlisted Project")

    def test_latest_per_project_keeps_the_newest_release_of_each_project(self) -> None:
        def item(project: str, version: str, date: str) -> dict[str, str]:
            return {"project": project, "version": version, "date": date, "link": "", "headline": ""}

        items = [
            item("Synapse Channel", "v0.99.67", "2026-11-20"),
            item("SYNAPSE CHANNEL", "v0.99.68", "2026-11-26"),
            item("SCPN-Control", "v0.24.0", "2026-11-24"),
            item("SCPN Control", "v0.23.0", "2026-11-01"),
            item("RigorFoundry", "v1.0.0", "2026-07-21"),
        ]
        latest = feeds.latest_per_project(items, 9)
        self.assertEqual(
            [(entry["project"], entry["version"]) for entry in latest],
            [("SYNAPSE CHANNEL", "v0.99.68"), ("SCPN Control", "v0.24.0"), ("Rigor Foundry", "v1.0.0")],
        )
        self.assertEqual(len(feeds.latest_per_project(items, 2)), 2)

    def test_fetched_prose_is_made_table_safe(self) -> None:
        self.assertEqual(feeds.plain(" A \u2014 B | C "), "A - B / C")
        cache = {
            "fetched_at": "2026-09-13",
            "releases": [
                {"date": "2026-09-13", "project": "P", "version": "1", "link": "https://x", "headline": "x \u2014 y"}
            ],
            "zenodo": [{"type": "publication/preprint", "date": "2026-09-13", "title": "t \u2014 u", "doi": "10.1/z"}],
        }
        for name in feeds.BLOCKS:
            self.assertNotIn("\u2014", feeds.render_block(name, "README.md", cache, {}))

    def test_resource_labels(self) -> None:
        self.assertEqual(feeds.resource_label({"type": "publication/preprint"}), "Preprint")
        self.assertEqual(feeds.resource_label({"type": "publication/"}), "Publication")
        self.assertEqual(feeds.resource_label({"type": "software/"}), "Software archive")
        self.assertEqual(feeds.resource_label({"type": "other/thing"}), "other/thing")


class BlockReplacementTests(unittest.TestCase):
    def test_replace_block_replaces_the_whole_block_once(self) -> None:
        text = "a\n<!-- profile-feeds:releases:start -->\nold\n<!-- profile-feeds:releases:end -->\nb"
        out = feeds.replace_block(text, "releases", "new", "x")
        self.assertEqual(
            out, "a\n<!-- profile-feeds:releases:start -->\n\nnew\n\n<!-- profile-feeds:releases:end -->\nb"
        )
        self.assertEqual(feeds.replace_block(out, "releases", "new", "x"), out)

    def test_replace_block_rejects_missing_or_duplicated_markers(self) -> None:
        with self.assertRaises(ValueError):
            feeds.replace_block("no markers", "releases", "new", "x")
        doubled = (
            "<!-- profile-feeds:releases:start -->\n<!-- profile-feeds:releases:end -->\n"
            "<!-- profile-feeds:releases:start -->\n<!-- profile-feeds:releases:end -->"
        )
        with self.assertRaises(ValueError):
            feeds.replace_block(doubled, "releases", "new", "x")

    def test_replace_verified_changes_only_marked_dates(self) -> None:
        text = "<!-- verified-at -->2026-09-03<!-- /verified-at --> and 2026-09-03 elsewhere"
        out = feeds.replace_verified(text, "2026-09-13", "x")
        self.assertEqual(out, "<!-- verified-at -->2026-09-13<!-- /verified-at --> and 2026-09-03 elsewhere")
        with self.assertRaises(ValueError):
            feeds.replace_verified("no marker", "2026-09-13", "x")


class CheckedInStateTests(unittest.TestCase):
    data: ClassVar[dict[str, Any]]
    cache: ClassVar[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads((ROOT / "profile-data.json").read_text(encoding="utf-8"))
        cls.cache = json.loads(feeds.CACHE.read_text(encoding="utf-8"))

    def test_cache_shape(self) -> None:
        self.assertRegex(self.cache["fetched_at"], r"^\d{4}-\d{2}-\d{2}$")
        releases = self.cache["releases"]
        self.assertLessEqual(len(releases), self.data["feeds"]["releases_shown"])
        projects = [entry["project"] for entry in releases]
        self.assertEqual(len(projects), len(set(projects)))
        self.assertEqual(projects, [feeds.project_name(project) for project in projects])
        self.assertGreater(len(self.cache["zenodo"]), 20)
        dates = [record["date"] for record in self.cache["zenodo"]]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_readme_blocks_are_current_and_idempotent(self) -> None:
        rendered = feeds.render_readmes(self.data, self.cache)
        for path, text in rendered.items():
            self.assertEqual(path.read_text(encoding="utf-8"), text, path.name)
        self.assertEqual(feeds.render_readmes(self.data, self.cache), rendered)

    def test_every_readme_carries_each_block_once(self) -> None:
        for readme in self.data["translations"]:
            text = (ROOT / readme).read_text(encoding="utf-8")
            for name in feeds.BLOCKS:
                self.assertEqual(text.count(feeds.marker(name, "start")), 1, readme)
                self.assertEqual(text.count(feeds.marker(name, "end")), 1, readme)
                self.assertIn(f"### {feeds.HEADINGS[readme][name]}", text, readme)
            self.assertIn(f"<!-- verified-at -->{self.data['verified_at']}<!-- /verified-at -->", text, readme)

    def test_dates_in_the_live_blocks_keep_to_one_line(self) -> None:
        expected = {"releases": len(self.cache["releases"]), "publication": 1}
        for readme in self.data["translations"]:
            text = (ROOT / readme).read_text(encoding="utf-8")
            for name, count in expected.items():
                block = text.split(feeds.marker(name, "start"))[1].split(feeds.marker(name, "end"))[0]
                rows = [line for line in block.splitlines() if line.startswith("| 2")]
                self.assertEqual(len(rows), count, (readme, name))
                for row in rows:
                    date = row.split(" | ")[0].removeprefix("| ")
                    self.assertRegex(date, "^\\d{4}\u2011\\d{2}\u2011\\d{2}$", (readme, name))

    def test_publications_page_is_current_and_lists_every_record(self) -> None:
        text = publications.render(self.data, self.cache)
        self.assertEqual((ROOT / "PUBLICATIONS.md").read_text(encoding="utf-8"), text)
        for record in self.cache["zenodo"]:
            self.assertIn(f"https://doi.org/{record['doi']}", text, record["doi"])
        self.assertIn(f"{len(self.cache['zenodo'])} records", text)

    def test_publications_render_rejects_records_without_a_project(self) -> None:
        mutated = json.loads(json.dumps(self.data))
        concept = self.cache["zenodo"][0]["conceptdoi"]
        for record in self.cache["zenodo"]:
            if record.get("conceptdoi") == concept:
                mutated["record_projects"].pop(str(record["id"]), None)
        mutated["concept_projects"].pop(concept, None)
        cache = dict(
            self.cache,
            zenodo=[dict(r, repository="") if r.get("conceptdoi") == concept else r for r in self.cache["zenodo"]],
        )
        with self.assertRaises(ValueError):
            publications.render(mutated, cache)

    def test_new_version_takes_the_project_of_its_concept(self) -> None:
        listed = next(r for r in self.cache["zenodo"] if str(r["id"]) in self.data["record_projects"])
        project = self.data["record_projects"][str(listed["id"])]
        new = dict(listed, id=999999999, doi="10.5281/zenodo.999999999", version="9.9.9")
        cache = dict(self.cache, zenodo=[*self.cache["zenodo"], new])
        resolved = publications.resolve_projects(self.data["record_projects"], [listed, new])
        self.assertEqual(resolved["999999999"], project)
        self.assertIn(f"| {project} | 9.9.9 |", publications.render(self.data, cache))

    def test_new_version_resolves_after_its_listed_predecessor_left_the_inventory(self) -> None:
        """Zenodo lists only the newest version of a concept; the declared concept still names the project."""
        listed = next(r for r in self.cache["zenodo"] if str(r["id"]) in self.data["record_projects"])
        project = self.data["record_projects"][str(listed["id"])]
        new = dict(listed, id=999999997, doi="10.5281/zenodo.999999997", version="9.9.10")
        records = [new]  # only the new version: the listed one has left the inventory
        concepts = self.data["concept_projects"]
        self.assertEqual(concepts[listed["conceptdoi"]], project)
        self.assertEqual(
            publications.resolve_projects(self.data["record_projects"], records, concepts)["999999997"], project
        )
        with self.assertRaises(ValueError):
            publications.resolve_projects(
                {k: v for k, v in self.data["record_projects"].items() if k != str(listed["id"])}, records
            )

    def test_a_first_doi_of_a_catalogued_repository_takes_its_manifest_project(self) -> None:
        repositories = publications.manifest_repositories(self.data)
        template = self.cache["zenodo"][0]
        first = dict(template, id=999999996, conceptdoi="10.5281/zenodo.999999995", repository="")
        listed = dict(first, repository="https://github.com/anulum/synapse-channel")
        private = dict(first, id=999999994, repository="https://github.com/anulum/remanentia")
        resolved = publications.resolve_projects({}, [listed], {}, repositories)
        self.assertEqual(resolved["999999996"], "Synapse Channel")
        self.assertEqual(publications.resolve_projects({}, [private], {}, repositories)["999999994"], "Remanentia")
        for record in (first, dict(first, repository="https://github.com/anulum/not-in-the-manifest")):
            with self.assertRaisesRegex(ValueError, "records without a project"):
                publications.resolve_projects({}, [record], {}, repositories)

    def test_manifest_repositories_name_every_catalogued_repository(self) -> None:
        repositories = publications.manifest_repositories(self.data)
        for portfolio in self.data["portfolios"]:
            for entry in portfolio["repositories"]:
                self.assertEqual(repositories[f"https://github.com/anulum/{entry['id'].lower()}"], entry["name"])
                if entry.get("url"):
                    self.assertEqual(repositories[entry["url"].lower()], entry["name"])

    def test_every_record_of_the_inventory_resolves_to_a_project(self) -> None:
        """Each record resolves by its record map, its declared concept or the manifest entry of its repository."""
        resolved = publications.resolve_projects(
            self.data["record_projects"],
            self.cache["zenodo"],
            self.data["concept_projects"],
            publications.manifest_repositories(self.data),
        )
        for record in self.cache["zenodo"]:
            self.assertIn(str(record["id"]), resolved, record["id"])

    def test_concept_map_disagreeing_with_a_listed_record_is_refused(self) -> None:
        listed = next(r for r in self.cache["zenodo"] if str(r["id"]) in self.data["record_projects"])
        concepts = dict(self.data["concept_projects"], **{listed["conceptdoi"]: "Another project"})
        with self.assertRaisesRegex(ValueError, "more than one project"):
            publications.resolve_projects(self.data["record_projects"], self.cache["zenodo"], concepts)

    def test_concept_with_conflicting_projects_is_refused(self) -> None:
        first, second = self.cache["zenodo"][0], self.cache["zenodo"][1]
        mapped = {str(first["id"]): "A", str(second["id"]): "B"}
        records = [
            dict(first, conceptdoi="10.5281/zenodo.1"),
            dict(second, conceptdoi="10.5281/zenodo.1"),
            dict(first, id=999999998, conceptdoi="10.5281/zenodo.1"),
        ]
        with self.assertRaises(ValueError):
            publications.resolve_projects(mapped, records)


if __name__ == "__main__":
    unittest.main()
