<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial licence available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
ANULUM — Architecture
-->

# Architecture

This repository is the public profile of ANULUM. GitHub shows its `README.md` on the account page. It also holds the publication list, the CV, the equipment list and the static research atlas. It is not a package: `pyproject.toml` only configures the Python checks, and `package.json` only the checks of the atlas.

## Parts

| Part | Files | Written by |
| --- | --- | --- |
| Manifest | `profile-data.json` | People, except the facts that `tools/profile_sync.py` derives |
| Source cache | `tools/feeds.json` | `tools/profile_feeds.py` and `tools/profile_sync.py` |
| Profile pages in five languages | `README.md`, `README.de.md`, `README.sk.md`, `README.zh-CN.md`, `README.ja.md` | People, except the marked blocks |
| Publication list | `PUBLICATIONS.md` | `tools/render_publications.py` |
| Pictures | `assets/` | Mostly the renderers; photographs and logos are files of their own |
| Atlas | `docs/atlas/` | Imported by `tools/sync_atlas.py`; entry pages and asset addresses by `tools/render_atlas.mjs` |
| CV and equipment | `cv/`, `LAB_EQUIPMENT.md` | People |

## How a fact reaches the page

```text
GitHub, PyPI, repository tags ──> profile_sync.py ──> profile-data.json ──┐
                                                  └─> tools/feeds.json ───┤
anulum.li feed, Zenodo ─────────> profile_feeds.py ─> tools/feeds.json ───┤
                                                                          v
                  READMEs, PUBLICATIONS.md, badges, header and map <── renderers
```

1. **Read.** The two tools read public sources over HTTP or HTTPS only. A source that fails after a bounded number of attempts stops the run.
2. **Keep.** What they read lies in the manifest and in the cache. Both are committed, so every page can be rendered again without a network.
3. **Render.** Each renderer reads only committed files and writes only its own output. With `--check` it fails when the committed output is not current.
4. **Validate.** `tools/validate_profile_online.py` tests the public addresses. Only when all of them pass does the verification date move. `tools/validate_profile.py` compares the pages, the pictures and the translations with the manifest.

`tools/refresh_profile.sh` runs these steps in this order. A timer starts it once a day on a private machine. A failed step restores the generated files, so nothing half-finished is committed. The hosted feed workflow, started by hand, shows what a refresh would change.

## Rules between the parts

- **One direction.** Pages never feed the manifest. The counts, versions and dates in the marked blocks come from the manifest or the cache.
- **People and tools do not share a line.** Written text lies outside the marked blocks. A tool changes only what is between its markers.
- **A new project is a person's decision.** The tools report a repository that the manifest does not list. They do not add it, because its scope has to be written.
- **A release needs a tag that is public.** The release tables show versions whose tag also exists in the public repository, not work in progress.
- **The year in a header follows the content.** A generated file that is new or whose content changes takes the current year, in UTC, as the end year of its ownership lines. An unchanged file keeps its year, so a new year alone rewrites nothing. `tools/header_year.py` holds this rule for all generators.
- **The atlas is imported whole.** Only files listed in its manifest cross the boundary, each compared by SHA-256. A local change, a removed file or an unexpected one needs a person's decision.
- **The atlas has no server part.** Its pages are static files with their scripts and data beside them.

## Checks

The commit hooks check form, types, spelling, links, licences and secrets. The hosted workflows repeat them on every push, run the Python tests and open the atlas in a real browser. [CONTRIBUTING.md](CONTRIBUTING.md) lists the commands, and the [threat model](docs/THREAT_MODEL.md) the inputs and what is done about each threat.

## Outside this repository

- The company site [anulum.li](https://anulum.li/) and its news feed. The profile reads the feed and changes nothing there.
- The root of the Pages host, with the rules for crawlers and the reservation of text and data mining: [anulum.github.io](https://github.com/anulum/anulum.github.io).
- Each listed project, with its own architecture, licence and releases. [GOVERNANCE.md](GOVERNANCE.md) says who decides what.
