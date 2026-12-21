#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM profile: derivation of the manifest's changing facts from the canon, GitHub and PyPI
"""Derive the changing facts of the profile manifest from their sources.

The ecosystem publishes repositories, tags releases and uploads packages every day,
so the facts that change are derived here instead of being typed by hand:

* the access and URL of every repository, from its GitHub visibility: public when
  GitHub shows it public, otherwise not yet published. A repository listed in
  ``private_by_decision`` is private by the owner's decision and stays private even
  when GitHub shows it public, because such repositories are public only for short CI
  windows; the sync warns when one of them is public, so a person can decide;
* the release of every catalogue row, from the newest version tag of the local
  canonical checkout that also exists on its origin;
* the PyPI versions, and new packages: a canonical ``pyproject.toml`` name that
  is published on PyPI with a project URL under ``github.com/anulum/``;
* the statistics derived from all of the above, and ``catalogue_as_of``;
* the release table of the READMEs (``releases`` in ``tools/feeds.json``): the
  latest public release of each project, newest first, at most two per group. The
  headline comes from the news feed when it has the same version, else from the
  version's section of the project's ``CHANGELOG.md``.

Hand-written fields (names, scope, kind, stage wording, licence, declaration dates)
are never changed. A canonical repository that the manifest does not list yet is
reported, not added: its scope must be written by a person.

Usage: ``python3 tools/profile_sync.py [--check]``. ``--check`` exits 1 when the
manifest or the cache would change.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import time
import tomllib
import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import Any

from profile_feeds import CACHE, MANIFEST, RETRY_PAUSE, ROOT, fetch, plain, project_name

CODE = ROOT.parents[2]
VERSION_TAG = re.compile(r"^v?\d+\.\d+(\.\d+)*([a-z0-9.+-]*)$", re.IGNORECASE)
TAG_ATTEMPTS = 5
ASK_ATTEMPTS = 3
GITHUB_TIMEOUT = 60.0
ORIGIN_TIMEOUT = 30.0  # an origin normally answers in one or two seconds
PER_GROUP = 2
HEADLINE = 170

Visibility = Callable[[], dict[str, str]]
TagsOnOrigin = Callable[[Path, str], bool]
PyPI = Callable[[str], bytes | None]


def ask(source: str, command: list[str], timeout: float, pause: float = RETRY_PAUSE) -> str:
    """Return the output of ``command``, which only reads from the remote ``source``.

    A command that fails or does not end within ``timeout`` seconds is run again after
    ``pause`` seconds, at most ``ASK_ATTEMPTS`` times in all. Then the sync stops with
    the reason the command gave, so an outage never passes for an answer.
    """
    reason = ""
    for attempt in range(ASK_ATTEMPTS):
        if attempt:
            time.sleep(pause)
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            reason = f"no answer within {timeout:g} seconds"
            continue
        if result.returncode == 0:
            return result.stdout
        reason = result.stderr.strip()
    raise RuntimeError(f"{source} could not be read: {reason}")


def github_visibility() -> dict[str, str]:
    """Return ``{repository name in lower case: PUBLIC | PRIVATE}`` for the account, through the gh CLI."""
    out = ask(
        "the GitHub repository list",
        ["gh", "repo", "list", "anulum", "--limit", "1000", "--json", "name,visibility"],
        GITHUB_TIMEOUT,
    )
    return {row["name"].lower(): row["visibility"] for row in json.loads(out)}


def tag_on_origin(checkout: Path, tag: str, timeout: float = ORIGIN_TIMEOUT, pause: float = RETRY_PAUSE) -> bool:
    """Return whether ``tag`` exists on the checkout's origin; a checkout without an origin has published none.

    An origin that stays silent stops the sync: reading its silence as a missing tag
    would put an older release on the profile.
    """
    if "origin" not in git(checkout, "remote").split():
        return False
    command = ["git", "-C", str(checkout), "ls-remote", "--tags", "origin", f"refs/tags/{tag}"]
    return bool(ask(f"{checkout.name}: {tag} on origin", command, timeout, pause).strip())


def pypi_json(name: str) -> bytes | None:
    """Return PyPI's JSON for ``name``, or ``None`` when it is not published."""
    try:
        return fetch(f"https://pypi.org/pypi/{name}/json", "application/json")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def git(checkout: Path, *args: str) -> str:
    """Run a read-only git command in ``checkout`` and return its output."""
    return subprocess.run(
        ["git", "-C", str(checkout), *args], capture_output=True, text=True, check=True, timeout=60
    ).stdout.strip()


def checkouts(data: dict[str, Any], code: Path | None = None) -> dict[str, Path]:
    """Map each manifest repository identifier to its canonical checkout, where one exists."""
    code = code or CODE
    found: dict[str, Path] = {}
    for portfolio in data["portfolios"]:
        base = code / portfolio["group_id"] / "repositories"
        for entry in portfolio["repositories"]:
            path = base / entry["id"]
            if (path / ".git").exists():
                found[entry["id"]] = path
    return found


def uncatalogued(data: dict[str, Any], code: Path | None = None) -> list[str]:
    """Return canonical checkouts of the six groups that the manifest does not list."""
    code = code or CODE
    listed = {entry["id"].casefold() for portfolio in data["portfolios"] for entry in portfolio["repositories"]}
    ignored = {name.casefold() for name in data.get("sync_ignored_repositories", [])}
    missing = []
    for portfolio in data["portfolios"]:
        base = code / portfolio["group_id"] / "repositories"
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            name = path.name.casefold()
            if (path / ".git").exists() and name not in listed and name not in ignored:
                missing.append(f"{portfolio['group_id']}/{path.name}")
    return missing


def slug(entry: dict[str, Any]) -> str:
    """Return the GitHub name of a manifest repository: its URL's last part, else its identifier."""
    url = entry.get("url") or ""
    return (url.rstrip("/").rsplit("/", 1)[-1] if url else entry["id"]).lower()


def access_of(entry: dict[str, Any], visibility: dict[str, str], private_by_decision: set[str]) -> str:
    """Return the access a repository has today: private by decision, public, or not yet published."""
    if entry["id"] in private_by_decision:
        return "private"
    return "public" if visibility.get(slug(entry)) == "PUBLIC" else "unpublished"


def public_private_by_decision(data: dict[str, Any], visibility: dict[str, str]) -> list[str]:
    """Return repositories private by decision that GitHub shows public (a CI window, or a publication to record)."""
    private = set(data.get("private_by_decision", []))
    entries = [entry for portfolio in data["portfolios"] for entry in portfolio["repositories"]]
    return [entry["id"] for entry in entries if entry["id"] in private and visibility.get(slug(entry)) == "PUBLIC"]


def latest_release(checkout: Path, on_origin: TagsOnOrigin) -> tuple[str, str, str] | None:
    """Return ``(version, tag, date)`` of the newest version tag that also exists on origin."""
    tags = [tag for tag in git(checkout, "tag", "--sort=-v:refname").split() if VERSION_TAG.match(tag)]
    for tag in tags[:TAG_ATTEMPTS]:
        if on_origin(checkout, tag):
            return tag.lstrip("vV"), tag, git(checkout, "log", "-1", "--format=%cs", tag)
    return None


def clean_text(text: str) -> str:
    """Turn a CHANGELOG fragment into one plain sentence of at most ``HEADLINE`` characters."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text).replace("`", "").replace("**", "")
    text = re.sub(r"\s+", " ", text).strip()
    match = re.match(r"(.+?[.!?])(\s|$)", text)
    sentence = match.group(1) if match else text
    if re.match(r"^[a-z]+\s", sentence):  # a plain word, never an identifier such as receive_target()
        sentence = sentence[0].upper() + sentence[1:]
    return sentence if len(sentence) <= HEADLINE else sentence[: HEADLINE - 3].rsplit(" ", 1)[0] + "…"


def changelog_section(checkout: Path, version: str) -> list[str]:
    """Return the lines of ``version``'s section in the checkout's CHANGELOG.md, without its heading."""
    path = checkout / "CHANGELOG.md"
    if not path.is_file():
        return []
    heading = re.compile(rf"^##\s+\[?v?{re.escape(version)}\]?(\s|$)")
    lines: list[str] = []
    inside = False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = bool(heading.match(line))
            continue
        if inside:
            lines.append(line)
    return lines


def changelog_headline(checkout: Path, version: str) -> str:
    """Return a one-sentence headline for ``version`` from the checkout's CHANGELOG.md, or ``""``.

    Preference: the summary paragraph under the version heading; else the first entry under Added, then
    Changed; else the title of a titled section (``### Kind — date — title``); else the first entry.
    """
    lines = changelog_section(checkout, version)
    summary: list[str] = []
    for line in lines:
        if line.startswith("#") or re.match(r"^\s*([-*]|\d+\.)\s", line):
            break
        if line.strip():
            summary.append(line.strip())
        elif summary:
            break
    if summary:
        return clean_text(" ".join(summary))
    sections: list[tuple[str, list[str]]] = []
    for line in lines:
        if line.startswith("### "):
            sections.append((line[4:].strip(), []))
        elif sections and re.match(r"^\s*[-*]\s+\S", line):
            sections[-1][1].append(re.sub(r"^\s*[-*]\s+", "", line))
        elif sections and sections[-1][1] and line.startswith("  ") and line.strip():
            sections[-1][1][-1] += " " + line.strip()
    for kind in ("added", "changed"):
        for title, entries in sections:
            if title.casefold().startswith(kind) and entries:
                return clean_text(entries[0])
    for title, _ in sections:
        parts = title.split(" — ")
        if len(parts) >= 3:
            return clean_text(parts[-1])
    for _, entries in sections:
        if entries:
            return clean_text(entries[0])
    return ""


def owned_by_anulum(body: bytes) -> bool:
    """Return whether a PyPI project is ours: a URL under github.com/anulum/ or anulum.li, or the owner as author.

    A package without project URLs (seen on congruentia-benchmark 0.1.1) is still recognised by its author
    or maintainer, so a same-named package of someone else is never taken for ours.
    """
    info = json.loads(body)["info"]
    urls = [info.get("home_page") or "", *((info.get("project_urls") or {}).values())]
    if any(re.search(r"github\.com/anulum/|anulum\.li", str(url), re.IGNORECASE) for url in urls):
        return True
    people = " ".join(str(info.get(key) or "") for key in ("author", "maintainer", "author_email", "maintainer_email"))
    return bool(re.search(r"(Šotek|Sotek)\b|@anulum\.li\b", people, re.IGNORECASE))


def sync_packages(data: dict[str, Any], paths: dict[str, Path], fetch: PyPI, now: str) -> list[str]:
    """Update PyPI versions and add newly published packages; return a change log."""
    changes = []
    names = list(data["pypi_projects"])
    for checkout in paths.values():
        pyproject = checkout / "pyproject.toml"
        if not pyproject.is_file():
            continue
        try:
            name = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}).get("name")
        except tomllib.TOMLDecodeError:
            continue
        if name:
            canonical = re.sub(r"[-_.]+", "-", name).lower()
            if canonical not in names:
                body = fetch(canonical)
                if body is not None and owned_by_anulum(body):
                    names.append(canonical)
                    changes.append(f"new PyPI package {canonical}")
    versions = {entry["name"]: entry for entry in data["package_versions"]}
    updated = []
    for name in names:
        entry = versions.get(name)
        body = fetch(name)
        if body is None:
            if entry is not None:
                updated.append(entry)
            continue
        version = json.loads(body)["info"]["version"]
        if entry is None or entry["version"] != version:
            changes.append(f"{name} {entry['version'] if entry else '-'} -> {version}")
            entry = {
                "name": name,
                "version": version,
                "source_url": f"https://pypi.org/pypi/{name}/json",
                "source_sha256": hashlib.sha256(body).hexdigest(),
                "retrieved_at_utc": now,
            }
        updated.append(entry)
    data["pypi_projects"] = [entry["name"] for entry in updated]
    data["package_versions"] = updated
    return changes


def recount(data: dict[str, Any]) -> None:
    """Recompute the statistics the validator checks."""
    repositories = [entry for portfolio in data["portfolios"] for entry in portfolio["repositories"]]
    public = sum(entry["access"] == "public" for entry in repositories)
    data["stats"].update(
        {
            "portfolio_repositories": len(repositories),
            "public_portfolio_repositories": public,
            "private_portfolio_repositories": sum(entry["access"] == "private" for entry in repositories),
            "unpublished_portfolio_repositories": sum(entry["access"] == "unpublished" for entry in repositories),
            "public_projects": public + len(data["standalone_repositories"]),
            "pypi_projects": len(data["pypi_projects"]),
            "catalogue_entries": len(data["catalogue"]),
        }
    )


def sync_manifest(
    data: dict[str, Any],
    paths: dict[str, Path],
    visibility: dict[str, str],
    on_origin: TagsOnOrigin,
    fetch: PyPI,
    today: str,
) -> list[str]:
    """Bring access, URLs, releases, packages and statistics in ``data`` up to date; return what changed."""
    changes: list[str] = []
    private_by_decision = set(data.get("private_by_decision", []))
    rows = {row["id"]: row for row in data["catalogue"]}
    for portfolio in data["portfolios"]:
        for entry in portfolio["repositories"]:
            access = access_of(entry, visibility, private_by_decision)
            url = None
            if access == "public":
                kept = entry.get("url") or ""
                url = (
                    kept
                    if kept.lower() == f"https://github.com/anulum/{slug(entry)}"
                    else f"https://github.com/anulum/{slug(entry)}"
                )
            if (entry["access"], entry["url"]) != (access, url):
                changes.append(f"{entry['id']}: {entry['access']} -> {access}")
                entry["access"], entry["url"] = access, url
            row = rows.get(entry["id"])
            if row is not None:
                row["access"], row["url"] = access, url
    for identifier, checkout in paths.items():
        row = rows.get(identifier)
        if row is None:
            continue
        found = latest_release(checkout, on_origin)
        if found and found[0] != (row.get("release") or "").lstrip("vV"):
            changes.append(f"{identifier}: release {row.get('release') or '-'} -> {found[0]}")
            row["release"] = found[0]
    changes += sync_packages(data, paths, fetch, f"{today}T00:00:00+00:00")
    recount(data)
    if changes:
        data["catalogue_as_of"] = today
    return changes


def release_rows(
    data: dict[str, Any], paths: dict[str, Path], news: list[dict[str, str]], on_origin: TagsOnOrigin, limit: int
) -> list[dict[str, str]]:
    """Return the README release table: the latest public release of each project, at most two per group."""
    headlines = {
        (project_name(item["project"]).casefold(), item["version"].lstrip("vV")): item["headline"] for item in news
    }
    candidates = []
    for row in data["catalogue"]:
        checkout = paths.get(row["id"])
        if row["access"] != "public" or checkout is None:
            continue
        found = latest_release(checkout, on_origin)
        if not found:
            continue
        version, tag, date = found
        name = project_name(row["name"])
        headline = headlines.get((name.casefold(), version)) or changelog_headline(checkout, version)
        candidates.append(
            {
                "date": date,
                "project": name,
                "version": f"v{version}",
                "link": f"{row['url']}/releases/tag/{tag}",
                "headline": plain(headline) if headline else "Release notes are in the repository's CHANGELOG.",
                "group": row["group"],
            }
        )
    candidates.sort(key=lambda item: item["project"])
    candidates.sort(key=lambda item: item["date"], reverse=True)  # newest first; one date in name order
    chosen: list[dict[str, str]] = []
    per_group: dict[str, int] = {}
    for item in candidates:
        if per_group.get(item["group"], 0) < PER_GROUP:
            per_group[item["group"]] = per_group.get(item["group"], 0) + 1
            chosen.append({key: value for key, value in item.items() if key != "group"})
        if len(chosen) == limit:
            break
    return chosen


def main(argv: list[str] | None = None) -> int:
    """Synchronise the manifest and the release table, or with ``--check`` report whether they would change."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the manifest or the cache would change")
    args = parser.parse_args(argv)
    original = MANIFEST.read_text(encoding="utf-8")
    data = json.loads(original)
    cache_text = CACHE.read_text(encoding="utf-8")
    cache = json.loads(cache_text)
    today = dt.datetime.now(dt.UTC).date().isoformat()
    paths = checkouts(data)
    visibility = github_visibility()
    seen: dict[tuple[Path, str], bool] = {}

    def on_origin(checkout: Path, tag: str) -> bool:
        if (checkout, tag) not in seen:
            seen[(checkout, tag)] = tag_on_origin(checkout, tag)
        return seen[(checkout, tag)]

    changes = sync_manifest(data, paths, visibility, on_origin, pypi_json, today)
    cache["releases"] = release_rows(data, paths, cache.get("news", []), on_origin, data["feeds"]["releases_shown"])
    manifest_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    new_cache_text = json.dumps(cache, ensure_ascii=False, indent=2) + "\n"
    for change in changes:
        print(change)
    for missing in uncatalogued(data):
        print(f"WARNING: canonical repository not in the manifest yet (write its catalogue row): {missing}")
    for identifier in public_private_by_decision(data, visibility):
        print(f"WARNING: {identifier} is private by decision but public on GitHub (CI window, or record a publication)")
    if args.check:
        stale = manifest_text != original or new_cache_text != cache_text
        print("profile sync: changes pending" if stale else "profile sync: current")
        return 1 if stale else 0
    MANIFEST.write_text(manifest_text, encoding="utf-8")
    CACHE.write_text(new_cache_text, encoding="utf-8")
    print(f"profile sync: {len(changes)} manifest changes, {len(cache['releases'])} release rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
