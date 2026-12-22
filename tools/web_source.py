# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Public web sources of the profile
"""Open a public source over HTTP or HTTPS and over nothing else.

``urllib.request.urlopen`` also opens ``file:``, ``ftp:`` and ``data:`` addresses.
The profile reads addresses from its manifest, and a wrong one there must not put a
local file on a public page.
"""

from __future__ import annotations

import http.client
import urllib.parse
import urllib.request

SCHEMES = ("http", "https")


def open_source(request: urllib.request.Request, timeout: float) -> http.client.HTTPResponse:
    """Return the open answer to ``request``; the caller closes it.

    Parameters
    ----------
    request : urllib.request.Request
        The request, with its headers.
    timeout : float
        Seconds without an answer after which the attempt ends.

    Returns
    -------
    http.client.HTTPResponse
        The answer, after any redirects that stay on HTTP or HTTPS.

    Raises
    ------
    ValueError
        When the address of the request is not an HTTP or HTTPS address.
    urllib.error.URLError
        When the source cannot be reached, answers with an error status or
        redirects to another kind of address.
    """
    if urllib.parse.urlsplit(request.full_url).scheme not in SCHEMES:
        raise ValueError(f"{request.full_url}: only HTTP and HTTPS sources are read")
    director = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.ProxyHandler(),
        urllib.request.HTTPHandler(),
        urllib.request.HTTPSHandler(),
        urllib.request.HTTPRedirectHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.HTTPErrorProcessor(),
        urllib.request.UnknownHandler(),
    ):
        director.add_handler(handler)
    answer: http.client.HTTPResponse = director.open(request, timeout=timeout)
    return answer
