#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Installation of the tools the commit hooks run
#
# Fills .venv and node_modules from their locks and puts gitleaks, lychee and Vale
# into .venv/bin, each compared with its SHA-256 sum. Git, curl, Node, Python 3.12
# and ShellCheck come from the system; .devcontainer/Dockerfile names them all.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ "$(uname -sm)" != "Linux x86_64" ]]; then
  echo "the pinned binaries are built for Linux on x86-64; use .devcontainer on other systems" >&2
  exit 1
fi

python3 -m venv .venv
.venv/bin/python -m pip install --quiet --require-hashes -r .github/requirements/hooks.txt
npm ci --ignore-scripts --no-fund --no-audit

downloads="$(mktemp -d)"
trap 'rm -rf "$downloads"' EXIT

# fetch NAME URL SHA256 MEMBER: put the program NAME, stored as MEMBER in the archive, into .venv/bin.
fetch() {
  curl --fail --silent --show-error --location --proto '=https' --retry 2 --max-time 120 \
    --output "$downloads/$1.tar.gz" "$2"
  echo "$3  $downloads/$1.tar.gz" | sha256sum --check --strict --quiet
  tar -xzf "$downloads/$1.tar.gz" -C "$downloads" "$4"
  install -m 0755 "$downloads/$4" ".venv/bin/$1"
}

fetch gitleaks \
  https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz \
  551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb gitleaks
fetch lychee \
  https://github.com/lycheeverse/lychee/releases/download/lychee-v0.24.2/lychee-x86_64-unknown-linux-gnu.tar.gz \
  1f4e0ef7f6554a6ed33dd7ac144fb2e1bbed98598e7af973042fc5cd43951c9a lychee-x86_64-unknown-linux-gnu/lychee
fetch vale \
  https://github.com/errata-ai/vale/releases/download/v3.30.0/vale_3.30.0_Linux_64-bit.tar.gz \
  7405d6da97dc2484650a96fefad003f844ff968def2d7a816e6953f001ab4819 vale

echo "installed: .venv, node_modules, gitleaks, lychee and Vale"
