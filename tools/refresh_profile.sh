#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Canonical profile refresh
# Local, canonical refresh of the profile's live surfaces.
#
# 1. fetch the news feed and the Zenodo inventory into tools/feeds.json,
# 2. derive the changing manifest facts from the local canon, GitHub and PyPI
#    (tools/profile_sync.py: access, URLs, releases, packages, counts, release table),
#    then render every generated surface: README blocks, catalogue and counts, badges,
#    the header and map SVGs, and PUBLICATIONS.md,
# 3. run the online validation; when every target passes, stamp today's date as
#    verified_at (manifest + README markers),
# 4. run the offline validator and the profile test modules,
# 5. commit in the local repository when something changed, under the SYNAPSE
#    identity CEO/profile-refresh with a claim on the regenerated paths; a
#    refused claim or commit restores those paths,
# 6. publish (owner, 2026-12-01: "automatizujme"): push to origin/main only when
#    every unpublished commit is a commit of this refresh, as a fast-forward.
#    Any other unpublished local work blocks the push; it is published by hand.
#    Where this clone has a push check, every gate of the repository first passes on
#    exactly the commit that is pushed; a failed gate ends the run with status 4.
#
# Run by the anulum-profile-refresh systemd user timer (tools/systemd/) or by hand:
#   tools/refresh_profile.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
export PYTHONUNBUFFERED=1
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/anulum-profile-refresh"
mkdir -p "$LOG_DIR"
STAMP="$(date -u +%Y-%m-%dT%H%M%SZ)"
LOG="$LOG_DIR/refresh_${STAMP}.log"
exec > >(tee -a "$LOG") 2>&1

echo "== anulum profile refresh $STAMP in $ROOT"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "refusing to run: working tree is not clean"
  git status --short
  exit 2
fi

REFRESH_PATHS=(tools/feeds.json PUBLICATIONS.md profile-data.json README.md README.de.md README.sk.md README.zh-CN.md README.ja.md assets)

# A step that fails before the commit (a fetch, a render, a validator or a test) must not leave regenerated
# files behind: the clean-tree guard above would then refuse every later run. On 5 Dec 2026 a refused
# render left tools/feeds.json modified and the 6 Dec run stopped on it.
restore_after_failure() {
  echo "step failed; restoring the regenerated files so the next run starts clean"
  git restore --worktree -- "${REFRESH_PATHS[@]}"
}
trap restore_after_failure ERR

# With more than sixty public repositories the anonymous GitHub API limit (60 requests an hour) is used up
# before the check ends, so the token of the local gh login is passed when it exists (never printed).
if [[ -z "${GITHUB_TOKEN:-}" ]] && command -v gh >/dev/null 2>&1; then
  GITHUB_TOKEN="$(gh auth token 2>/dev/null || true)"
  [[ -n "$GITHUB_TOKEN" ]] && export GITHUB_TOKEN
fi

python3 tools/profile_feeds.py --refresh
python3 tools/profile_sync.py
python3 tools/profile_feeds.py
python3 tools/profile_catalogue.py
python3 tools/render_badges.py
python3 tools/render_profile_assets.py
python3 tools/render_publications.py

TODAY="$(date -u +%F)"
if python3 tools/validate_profile_online.py; then
  python3 tools/profile_feeds.py --verified "$TODAY"
  python3 tools/render_publications.py
  echo "online validation passed: verified_at -> $TODAY"
else
  echo "online validation did not pass: verified_at unchanged"
fi

python3 tools/validate_profile.py
python3 tools/render_profile_assets.py --check
for test_pattern in 'test_profile_*.py' 'test_render_*.py' 'test_validate_profile*.py'; do
  python3 -m unittest discover -s tests -p "$test_pattern"
done

trap - ERR

if git diff --quiet; then
  echo "nothing changed"
  exit 0
fi

# The pre-commit hook admits only staged paths covered by a SYNAPSE claim of
# $SYN_IDENTITY. The systemd user manager can inherit a stale terminal identity,
# so the refresh always commits under its own identity and claims its paths
# first (released by the commit). If the claim or the commit is refused, the
# regenerated files are restored so that tomorrow's run starts from a clean
# tree; they are rebuilt from the same sources on the next run.
export SYN_PROJECT=CEO
export SYN_IDENTITY=CEO/profile-refresh
SYNAPSE_BIN="${SYNAPSE_BIN:-$HOME/.local/bin/synapse}"
restore_refresh() {
  echo "$1; restoring the regenerated files so the next run starts clean"
  git restore --staged --worktree -- "${REFRESH_PATHS[@]}"
  exit 3
}
claim_args=()
for path in "${REFRESH_PATHS[@]}"; do claim_args+=(--paths "$path"); done
"$SYNAPSE_BIN" git-claim --task-id "profile-refresh-$TODAY" "${claim_args[@]}" \
  --name "$SYN_IDENTITY" --auto-release-on commit \
  --intent "daily profile refresh (anulum-profile-refresh.timer)" \
  || restore_refresh "claim refused"

git add "${REFRESH_PATHS[@]}"
git commit -q -F - <<'MSG' || restore_refresh "commit refused"
docs(profile): refresh release feed, Zenodo inventory and verification date

Automated local refresh of the live README blocks and PUBLICATIONS.md from
anulum.li/news/feed.xml and the Zenodo records of the owner's ORCID; the
verification date moves only when every online target passed.

Authored by Anulum Fortis & Arcane Sapience (protoscience@anulum.li)
Seat: profile_refresh
Automation: anulum-profile-refresh.timer
MSG
echo "committed $(git rev-parse --short HEAD) locally"
# Commit-triggered release did not always drop the claim (observed 14 Nov 2026),
# so release it explicitly; a claim that is already gone is not an error.
"$SYNAPSE_BIN" release "profile-refresh-$TODAY" --name "$SYN_IDENTITY" || true

# Publication: the local commit exists first (canonical history), then the mirror
# receives it. Only refresh commits may be published automatically; anything else
# unpublished (work awaiting the owner's word) stops the push.
if ! git fetch -q origin main; then
  echo "not pushed: fetch from origin failed"
  exit 0
fi
if ! git merge-base --is-ancestor origin/main HEAD; then
  echo "not pushed: origin/main is not an ancestor of the local main (diverged)"
  exit 0
fi
unpublished="$(git rev-list origin/main..HEAD)"
for commit in $unpublished; do
  if ! git log -1 --format=%B "$commit" | grep -qx "Automation: anulum-profile-refresh.timer"; then
    echo "not pushed: unpublished commit $(git rev-parse --short "$commit") is not a refresh commit; publish by hand"
    exit 0
  fi
done

# The push check of this clone wants proof that every gate passed on this very commit.
# The local setting anulum.pushCheck names its program; a clone without a check has none.
push_check="$(git config --get anulum.pushCheck || true)"
if [[ -n "$push_check" ]] && ! python3 "$push_check" gates --repo "$ROOT"; then
  echo "not pushed: a gate failed on $(git rev-parse --short HEAD); repair it and publish by hand"
  exit 4
fi
git push origin HEAD:main
echo "published $(git rev-parse --short HEAD) to origin/main"
