# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Immutable caching for the theme's content-hashed static artifacts.

Vite emits the theme's asset files (fonts, images) with content-hashed
filenames under ``assets/``; every reference is baked into the built
bundles, so a rebuild changes the URL and a year-long cache can never
serve a stale artifact.  WhiteNoise's 30-second window would instead
revalidate those binaries every session; this wrapper rewrites ONLY the
``Cache-Control`` response header for the hashed asset URLs -- ETags,
304 revalidation, ``Vary`` and the 30-second window on the hashless
entry bundles (``zjsearch.min.js/css``, the deliberately-stable
``chunk/zjs-results.min.js`` pre-warm URL, the fonts) pass through
untouched.

webapp.py stays untouched: like every theme feature this rides the theme
install chain.  ``install(app)`` wraps the WSGI stack AFTER WhiteNoise is
mounted (webapp.py calls :py:func:`searx.zjsearch.install` at its end).
"""

import flask

PREFIXES = ("/static/assets/",)
IMMUTABLE = "public, max-age=31536000, immutable"


class ImmutableStatic:
    """WSGI wrapper: Cache-Control -> immutable on the hashed artifacts."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        if not environ.get("PATH_INFO", "").startswith(PREFIXES):
            return self.wsgi_app(environ, start_response)

        def rewrite(status, headers, exc_info=None):
            headers = [
                (name, IMMUTABLE if name.lower() == "cache-control" else value)
                for name, value in headers
            ]
            return start_response(status, headers, exc_info)

        return self.wsgi_app(environ, rewrite)


def install(app: flask.Flask) -> None:
    """Wrap the WhiteNoise chain (mounted earlier in webapp.py)."""
    app.wsgi_app = ImmutableStatic(app.wsgi_app)