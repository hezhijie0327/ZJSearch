# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""A borrowed upstream page's PAYLOAD as JSON.

Two drawer surfaces (preferences, statistics) are assembled by upstream
views whose context feeds the theme's page-data macros.  Their payload is
therefore already produced at exactly one place: the ``#page-data``
script of the rendered shell.  This helper renders that shell and lifts
the payload out of it, so the JSON API and the (retired) HTML route share
ONE assembly path -- upstream context changes land in both without a
mirror to maintain.

That is deliberate: re-deriving the context here would duplicate ~80
lines of upstream view code and drift on every upstream release.
"""

from __future__ import annotations

import json
import re
import typing as t

import flask

_PAGE_DATA = re.compile(r'<script id="page-data" type="application/json">(.*?)</script>', re.S)


def payload_of(view: t.Callable[[], t.Any]) -> dict[str, t.Any]:
    """Run a borrowed upstream view and return its ``#page-data`` object."""
    rendered = view()
    if isinstance(rendered, flask.Response):
        if rendered.status_code != 200:
            flask.abort(rendered.status_code)
        body = rendered.get_data(as_text=True)
    else:
        body = str(rendered)
    match = _PAGE_DATA.search(body)
    if match is None:
        flask.abort(500, "page-data missing")
    try:
        payload = json.loads(match.group(1))
    except ValueError:  # pragma: no cover -- a broken macro, not a runtime state
        flask.abort(500, "page-data unreadable")
    if not isinstance(payload, dict):  # pragma: no cover
        flask.abort(500, "page-data malformed")
    return payload