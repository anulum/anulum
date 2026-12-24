# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — End year of the ownership lines in generated files
"""Give generated files the end year in which their content last changed.

A file that is new or whose content changes carries the current UTC year in its
ownership lines. A file whose content stays the same keeps the year it has, so a
new year alone rewrites nothing. An end year before 2026, one that has not begun,
or two different end years in one file are never kept.

The callers pass the year in; only ``current_year`` reads the clock.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

FIRST_END_YEAR = 2026
# The word after the sign is translated in the READMEs: Concepts, Konzepte, Koncepty, 概念.
OWNERSHIP_YEAR = re.compile(
    r"(© \S+ (?:1996|2020)–|SPDX-FileCopyrightText: (?:1996|2020)-)([0-9]{4})(?= Miroslav Šotek)"
)


def current_year(now: dt.datetime | None = None) -> int:
    """Return the calendar year in UTC, of ``now`` when it is given."""
    instant = now or dt.datetime.now(dt.UTC)
    if instant.tzinfo is None:
        raise ValueError("the time needs a time zone")
    return instant.astimezone(dt.UTC).year


def ownership_lines(year: int) -> str:
    """Return the two ownership lines of a header, each with its line end."""
    return (
        f"© Concepts 1996–{year} Miroslav Šotek. All rights reserved.\n"
        f"© Code 2020–{year} Miroslav Šotek. All rights reserved.\n"
    )


def with_year(text: str, year: int) -> str:
    """Return ``text`` with ``year`` as the end year of every ownership line."""
    return OWNERSHIP_YEAR.sub(rf"\g<1>{year}", text)


def settle(rendered: str, existing: str | None, year: int) -> str:
    """Return the text to store for a fresh render.

    Parameters
    ----------
    rendered : str
        New content; the end year in it does not matter.
    existing : str | None
        Content of the file today, or ``None`` when there is none.
    year : int
        Current year in UTC.

    Returns
    -------
    str
        ``existing`` when the two differ in nothing but a permitted end year, otherwise
        ``rendered`` with the current year.
    """
    if existing is not None and with_year(existing, year) == with_year(rendered, year):
        years = {int(match[2]) for match in OWNERSHIP_YEAR.finditer(existing)}
        if not years or (len(years) == 1 and FIRST_END_YEAR <= min(years) <= year):
            return existing
    return with_year(rendered, year)


def settle_files(rendered: dict[Path, str], year: int) -> dict[Path, str]:
    """Return the text to store for every rendered file, compared with the file on disk."""
    return {
        path: settle(text, path.read_text(encoding="utf-8") if path.is_file() else None, year)
        for path, text in rendered.items()
    }
