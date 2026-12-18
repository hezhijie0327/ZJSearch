# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The auth package: account context (``service``), the OIDC provider
(``providers.oidc``), the API-key store (``keys``) and the HTTP surface
(``route``).  Chained from the entrypoint ``searx/zjsearch/webapp.py``;
the account contextvar is THE multi-user isolation key -- every store
row and zvec document resolves its owner through it (see
``store/core/db.py::current_account``).
"""

import flask

from searx.zjsearch.auth import route


def install(app: flask.Flask) -> None:
    route.install(app)
