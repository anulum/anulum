#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM profile source and rendered inventory verification
"""Validate the profile inventory and its rendered source surfaces."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import profile_catalogue  # noqa: E402
import profile_feeds  # noqa: E402
import render_publications  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "profile-data.json"
LEGACY_ASSETS = ("assets/profile-header.svg", "assets/ecosystem-map.svg")


def expected_counts_line(data: dict[str, Any]) -> str:
    """Recompute the ``counts:`` line every rendered SVG must carry in its ``<desc>``.

    Computed independently of ``render_profile_assets.py`` so the gate checks the
    pictures against the manifest, not against the renderer's own arithmetic.
    """
    per: list[tuple[str, int, int, int]] = []
    for portfolio in data["portfolios"]:
        repos = portfolio["repositories"]
        per.append(
            (
                portfolio["id"],
                sum(1 for repo in repos if repo["access"] == "public"),
                sum(1 for repo in repos if repo["access"] == "private"),
                sum(1 for repo in repos if repo["access"] == "unpublished"),
            )
        )
    groups = " ".join(f"{key}={public}/{private}/{unpublished}" for key, public, private, unpublished in per)
    return (
        f"counts: portfolios={len(per)} repositories={sum(p + q + u for _, p, q, u in per)} "
        f"public={sum(p for _, p, _, _ in per)} private={sum(q for _, _, q, _ in per)} "
        f"unpublished={sum(u for _, _, _, u in per)} standalone={len(data['standalone_repositories'])}; {groups}"
    )


def check_rendered_assets(data: dict[str, Any], readmes: dict[str, str]) -> list[str]:
    """Verify the generated SVGs exist, carry the manifest counts, and are what every README embeds."""
    errors: list[str] = []
    expected = expected_counts_line(data)
    assets = data["rendered_assets"]
    for relative in assets:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing rendered asset: {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        if expected not in text:
            errors.append(f"{relative}: <desc> counts differ from the manifest (re-run tools/render_profile_assets.py)")
        if "<text" in text:
            errors.append(f"{relative}: contains <text> elements; glyphs must be outlined")
    for relative in LEGACY_ASSETS:
        if (ROOT / relative).exists():
            errors.append(f"legacy hand-drawn asset still present: {relative}")
    for relative, text in readmes.items():
        for asset in assets:
            if f'srcset="{asset}"' not in text:
                errors.append(f"{relative}: <picture> block does not reference {asset}")
        for legacy in LEGACY_ASSETS:
            if legacy in text:
                errors.append(f"{relative}: still references legacy asset {legacy}")
    return errors


def check_live_surfaces(data: dict[str, Any], readmes: dict[str, str]) -> list[str]:
    """Verify the feed cache, the README live blocks, PUBLICATIONS.md and CITATION.cff."""
    errors: list[str] = []
    cache_path = ROOT / data["feeds"]["cache"]
    if not cache_path.is_file():
        return [f"missing feed cache: {data['feeds']['cache']}"]
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cache.get("fetched_at", "")):
        errors.append("feed cache: fetched_at is not an ISO date")
    verified = f"<!-- verified-at -->{data['verified_at']}<!-- /verified-at -->"
    for relative, text in readmes.items():
        for name in profile_feeds.BLOCKS:
            for edge in ("start", "end"):
                if text.count(profile_feeds.marker(name, edge)) != 1:
                    errors.append(f"{relative}: expected exactly one {name} {edge} marker")
        if verified not in text:
            errors.append(f"{relative}: verified-at marker does not carry {data['verified_at']}")
    try:
        for path, rendered in profile_feeds.render_readmes(data, cache).items():
            if path.read_text(encoding="utf-8") != rendered:
                errors.append(f"{path.name}: live blocks differ from the cache (run tools/profile_feeds.py)")
        if (ROOT / "PUBLICATIONS.md").read_text(encoding="utf-8") != render_publications.render(data, cache):
            errors.append("PUBLICATIONS.md differs from the cache (run tools/render_publications.py)")
    except ValueError as exc:
        errors.append(str(exc))
    citation = ROOT / data["citation_file"]
    if not citation.is_file():
        errors.append(f"missing citation file: {data['citation_file']}")
    else:
        text = citation.read_text(encoding="utf-8")
        for needle in ("cff-version:", data["profile"]["orcid"], "repository-code: https://github.com/anulum/anulum"):
            if needle not in text:
                errors.append(f"{data['citation_file']}: missing {needle}")
    return errors


def check_static_surfaces(data: dict[str, Any], readmes: dict[str, str]) -> list[str]:
    """Verify local badges, the rendered stack diagram and the footer logo in every README."""
    errors: list[str] = []
    footer = ROOT / data["footer_logo"]
    if not footer.is_file():
        errors.append(f"missing footer logo: {data['footer_logo']}")
    elif footer.stat().st_size > data["footer_logo_max_bytes"]:
        errors.append(f"{data['footer_logo']}: {footer.stat().st_size} bytes exceeds {data['footer_logo_max_bytes']}")
    for relative, text in readmes.items():
        if "img.shields.io/badge/" in text:
            errors.append(f"{relative}: static shields.io badge left; render it with tools/render_badges.py")
        for badge in re.findall(r'src="(assets/badges/[^"]+)"', text):
            if not (ROOT / badge).is_file():
                errors.append(f"{relative}: missing badge file {badge}")
        if "```mermaid" in text:
            errors.append(
                f"{relative}: Mermaid diagram left; GitHub truncates its labels, use the rendered stack diagram"
            )
        for theme in ("dark", "light"):
            if text.count(f'srcset="assets/stack-diagram-{theme}.svg"') != 1:
                errors.append(f"{relative}: expected exactly one {theme} stack diagram")
        stack_alt = re.search(r'<img src="assets/stack-diagram-dark\.svg"[^>]*alt="([^"]*)"', text)
        if stack_alt is None or "Rigor Foundry" not in stack_alt.group(1):
            errors.append(f"{relative}: the stack diagram's alt text must name Rigor Foundry")
        if text.count(f'src="{data["footer_logo"]}"') != 1:
            errors.append(f"{relative}: footer logo must be referenced exactly once")
    return errors


def check_reactor_families(data: dict[str, Any], english: str) -> list[str]:
    """Every reactor repository sits in exactly one family, shared or reserved list; portal links are present."""
    errors: list[str] = []
    reactor = next(p for p in data["portfolios"] if p["id"] == "reactor")
    names = [repo["name"] for repo in reactor["repositories"]]
    placed = [name for family in data["reactor_families"] for name in family["repositories"]]
    placed += list(data["reactor_shared"]) + list(data["reactor_reserved"]) + list(data["reactor_expansion"])
    for name in names:
        if placed.count(name) != 1:
            errors.append(f"reactor repository placed {placed.count(name)} times in the family map: {name}")
    for name in placed:
        if name not in names:
            errors.append(f"family map names a repository outside the reactor portfolio: {name}")
    for url in [family["url"] for family in data["reactor_families"]] + [data["reactor_hub"], data["reactor_compare"]]:
        if url not in english:
            errors.append(f"README.md: missing reactor portal link {url}")
    return errors


def main() -> int:
    """Run every offline profile check and return the process exit code."""
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: list[str] = []

    translations = data["translations"]
    readmes: dict[str, str] = {}
    for relative in translations:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing translation: {relative}")
            continue
        readmes[relative] = path.read_text(encoding="utf-8")

    portfolios = data["portfolios"]
    repositories = [repository for portfolio in portfolios for repository in portfolio["repositories"]]
    public = [repo for repo in repositories if repo["access"] == "public"]
    private = [repo for repo in repositories if repo["access"] == "private"]
    stats = data["stats"]

    checks = {
        "portfolio_repositories": len(repositories),
        "public_portfolio_repositories": len(public),
        "private_portfolio_repositories": len(private),
        "unpublished_portfolio_repositories": sum(repo["access"] == "unpublished" for repo in repositories),
        "catalogue_entries": len(data["catalogue"]),
        "standalone_public_repositories": len(data["standalone_repositories"]),
        "portfolios": len(portfolios),
        "public_projects": len(public) + len(data["standalone_repositories"]),
        "pypi_projects": len(data["pypi_projects"]),
    }
    for key, observed in checks.items():
        if stats[key] != observed:
            errors.append(f"{key}: manifest says {stats[key]}, observed {observed}")

    names = [repo["name"] for repo in repositories]
    if len(names) != len(set(names)):
        errors.append("portfolio repository names are not unique")

    public_urls = [repo["url"] for repo in public]
    standalone_urls = [repo["url"] for repo in data["standalone_repositories"]]
    if any(url is None for url in public_urls + standalone_urls):
        errors.append("a public repository is missing its URL")
    if any(repo["url"] is not None for repo in private):
        errors.append("a private repository exposes a URL")

    required_urls = [*public_urls, *standalone_urls]
    required_private_names = [repo["name"] for repo in private]
    for relative, text in readmes.items():
        for translation in translations:
            if translation not in text:
                errors.append(f"{relative}: missing language link {translation}")
        for url in required_urls:
            if url not in text:
                errors.append(f"{relative}: missing public repository URL {url}")
        for name in required_private_names:
            if name not in text:
                errors.append(f"{relative}: missing private portfolio name {name}")
        if data["profile"]["pypi"] not in text:
            errors.append(f"{relative}: missing PyPI profile")
        if "—" in text:
            errors.append(f"{relative}: contains a forbidden em dash")
        for forbidden in data["forbidden_public_names"]:
            if forbidden in text:
                errors.append(f"{relative}: exposes forbidden name {forbidden}")

    english = readmes.get("README.md", "")
    for project in data["pypi_projects"]:
        url = f"https://pypi.org/project/{project}/"
        if url not in english:
            errors.append(f"README.md: missing PyPI project URL {url}")
    for url in data["evidence_links"]:
        if url not in english:
            errors.append(f"README.md: missing evidence URL {url}")
        if "/blob/main/" in url:
            errors.append(f"evidence URL is mutable: {url}")

    if data["verified_at"] not in english:
        errors.append("README.md: missing manifest verification date")

    for doi in data["dois"]:
        if f"https://doi.org/{doi}" not in english:
            errors.append(f"README.md: missing DOI {doi}")

    for relative in data["cv"].values():
        if not (ROOT / relative).is_file():
            errors.append(f"missing CV or publication surface: {relative}")

    resume_path = ROOT / data["cv"]["json_resume"]
    if resume_path.is_file():
        json.loads(resume_path.read_text(encoding="utf-8"))
    pdf_path = ROOT / data["cv"]["pdf"]
    if pdf_path.is_file() and not pdf_path.read_bytes().startswith(b"%PDF-"):
        errors.append(f"invalid PDF header: {data['cv']['pdf']}")

    if not (ROOT / "assets" / "anulum-logo.jpg").is_file():
        errors.append("missing profile asset: assets/anulum-logo.jpg")
    errors.extend(profile_catalogue.check(data, ROOT))
    errors.extend(check_rendered_assets(data, readmes))
    errors.extend(check_live_surfaces(data, readmes))
    errors.extend(check_static_surfaces(data, readmes))
    errors.extend(check_reactor_families(data, readmes.get("README.md", "")))

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print(
        "Profile validation passed: "
        f"{len(portfolios)} portfolios, {len(repositories)} portfolio repositories, "
        f"{len(public) + len(data['standalone_repositories'])} public projects, "
        f"{len(data['pypi_projects'])} PyPI projects, {len(readmes)} languages."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
