<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial licence available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
ANULUM — Contributing
-->

# Contributing

The most useful contribution is a correction: a wrong fact, a dead link, a mistranslation or an outdated project state. Open an issue with the correction form and name the source that shows the right value.

## What is generated

Much of the text is written by tools from a manifest. A change made by hand in a generated block is overwritten by the next refresh.

| Surface | Source | Tool |
| --- | --- | --- |
| Project tables and counts in the five READMEs | `profile-data.json` | `tools/profile_catalogue.py` |
| Release and publication blocks | `tools/feeds.json` | `tools/profile_feeds.py` |
| `PUBLICATIONS.md` | `tools/feeds.json`, `profile-data.json` | `tools/render_publications.py` |
| Badges | `tools/badges.json`, `profile-data.json` | `tools/render_badges.py` |
| Header and ecosystem map | `profile-data.json` | `tools/render_profile_assets.py` |
| Atlas entry pages and manifest | the sources in `docs/atlas/` | `tools/render_atlas.mjs` |

Each of these tools has a `--check` option that fails when the committed output is not current. [ARCHITECTURE.md](ARCHITECTURE.md) shows how the parts work together.

## Rules for a change

- State only what a public source shows. Active work, released software and qualified results stay separate.
- The five languages say the same. A change to hand-written text covers all of them.
- Code comes with complete types, documentation and tests that run the real behaviour. The atlas scripts are held at 100 % statement, branch and line coverage per file.
- Do not add a suppression or lower a threshold to pass a check.
- Every file carries its licence and origin, in its header or in `REUSE.toml`. A file you add or change carries the current year as the end year of its ownership lines; the generators do this themselves.

## Checks

The Python tools need CPython 3.12 and three locked packages:

    python3 -m pip install --require-hashes -r tools/requirements-render.txt
    tools/run_tests.sh
    python3 tools/validate_profile.py

The atlas needs the Node version named in `package.json`:

    npm ci --ignore-scripts --no-fund
    node_modules/.bin/tsc -p tsconfig.json
    node tools/render_atlas.mjs --check

The commit hooks check form, spelling, links, types, licences and secrets. The development container in `.devcontainer/` holds all they need; on Linux with Python 3.12, Node and ShellCheck they also run directly:

    tools/install_check_tools.sh
    .venv/bin/pre-commit install
    .venv/bin/pre-commit run --all-files

A commit subject follows Conventional Commits, for example `docs(profile): correct a release date`.

The complete list, with the browser tests and the coverage limits, is in [the validation workflows](.github/workflows/).

By contributing you agree that your contribution is licensed under the terms of this repository's [LICENSE](LICENSE).
