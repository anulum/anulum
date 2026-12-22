<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial licence available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
ANULUM — Threat model
-->

# Threat model

## What is protected

- **The truth of the profile.** Readers take project states, licences and publication records from it.
- **The write access to `main`.** The profile page shows whatever `main` holds.
- **The readers of the atlas pages.** The pages run scripts in their browsers.

## What the tools read

| Input | Read by | Treated as |
| --- | --- | --- |
| GitHub API and repository origins | `profile_sync.py`, `profile_feeds.py` | data: access, releases and tags |
| Release feed of anulum.li | `profile_feeds.py` | data: release titles, dates and links |
| PyPI and Zenodo records | `profile_sync.py`, `profile_feeds.py` | data: versions, titles, identifiers |
| Catalogue and atlas source files in this repository | the renderers | data, bound by SHA-256 in the manifest |

Text from any of these sources is content. It is never an instruction to a tool, an operator or an agent.

## Threats and answers

| Threat | Answer |
| --- | --- |
| A source is unreachable or answers in part, and rows disappear | A request is repeated a bounded number of times. If the source still fails, the refresh stops, restores the files and publishes nothing. |
| A wrong address in the manifest names a local file | The tools open HTTP and HTTPS addresses only, also after a redirect. |
| The release feed carries entity declarations | The feed is refused; no entity is expanded or loaded. |
| A record belongs to no known project | The refresh stops until a person has assigned it. |
| A generated surface is edited by hand or is out of date | Every renderer has a `--check` run; hosted validation repeats it on each push. |
| A dependency is replaced or vulnerable | Python and Node dependencies are installed from locked hashes; Node packages run no install scripts. The hosted runs check registry signatures and refuse a known advisory. |
| A workflow is changed upstream | Actions are pinned to commit hashes. Workflows read by default; only the manually started feed refresh may write to the repository. The analysis workflows write to code scanning only. |
| Data from a source is run as script in an atlas page | Lint rules refuse unsanitised insertion into the page, and tests load the pages with faulty sources. |
| A secret reaches the public history | GitHub secret scanning with push protection is switched on, and a hosted run reads every commit and the current atlas files. The refresh commits a fixed list of paths and nothing else. |

## What remains

- One person holds the publishing rights. See [MAINTAINERS.md](../MAINTAINERS.md).
- A public source that publishes a wrong value is copied faithfully.
- The refresh runs on a private machine; its integrity is not part of this repository's checks.
- No independent security assessment has been made.
