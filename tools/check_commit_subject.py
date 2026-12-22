#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Form of a commit subject
"""Refuse a commit whose subject does not follow Conventional Commits.

Git calls the check through the ``commit-msg`` stage with the path of the message
file. Exit status 0 admits the message; 1 refuses it and prints the reason.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "style", "test")
SUBJECT = re.compile(r"(?P<type>[A-Za-z]+)(?:\([a-z0-9._/-]+\))?!?: \S.*")


def finding(message: str) -> str | None:
    """Return why the subject of ``message`` is refused, or ``None`` when it is accepted."""
    lines = [line for line in message.splitlines() if not line.startswith("#")]
    subject = next((line for line in lines if line.strip()), "")
    match = SUBJECT.fullmatch(subject)
    if match is None:
        return f"expected 'type(scope): summary'; found {subject!r}"
    if match["type"] not in TYPES:
        return f"unknown type {match['type']!r}; use one of {', '.join(TYPES)}"
    return None


def main(arguments: list[str]) -> int:
    """Check the message file named by the only argument and return the exit status."""
    if len(arguments) != 1:
        print("usage: check_commit_subject.py MESSAGE_FILE", file=sys.stderr)
        return 2
    reason = finding(Path(arguments[0]).read_text(encoding="utf-8"))
    if reason:
        print(f"commit subject refused: {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
