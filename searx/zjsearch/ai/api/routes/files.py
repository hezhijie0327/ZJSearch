# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""``POST /api/v1/files/upload`` -- the attachment upload lane.

The composer uploads a DOCUMENT here and the SERVER extracts its text
(the one markitdown converter), instead of the browser base64-ing the
bytes into the run payload and making the run start pay for the
conversion.  Images stay client-side (they are compressed in the browser
and travel as data URLs to the vision model), so this route serves the
pdf / office / text / markdown kinds only.

The response is the extracted material itself -- no stored id: the text
rides the run's own ``attachments`` payload (already capped) and the
server-side projection archives it as a knowledge document exactly like
before.  A stateless lane buys the normalised URL without an upload
lifecycle to garbage-collect.

Gate: the AI feature flag (404) + the page-data HMAC token (403), like
every other AI route; the token arrives as a FORM field because the body
is multipart.
"""

from __future__ import annotations

import flask

from searx.extended_types import sxng_request
from searx.zjsearch.ai.core import convert as convert_service
from searx.zjsearch.ai.core import security
from searx.zjsearch.ai.runtime.profile import enabled
from searx.zjsearch.ai.tools import attachments as uploads

# the per-file ceiling mirrors the inline lane's own budget
_MAX_BYTES = 20 * 1024 * 1024
_MAX_CHARS = 60_000


def _upload_view() -> flask.Response:
    if not enabled():
        flask.abort(404)
    if not security.check_token(str(sxng_request.form.get("tk") or "")):
        flask.abort(403)
    out: list[dict[str, object]] = []
    for item in sxng_request.files.getlist("files")[: uploads.MAX_UPLOADS]:
        name = (item.filename or "attachment")[:200]
        mime = (item.mimetype or "").lower()
        extension = uploads._doc_extension(mime, name)  # pylint: disable=protected-access
        if extension is None:
            # a kind the converter cannot read is SPOKEN, not silently dropped
            out.append({"name": name, "error": "unsupported file type"})
            continue
        raw = item.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            out.append({"name": name, "error": "file too large"})
            continue
        try:
            text = raw.decode("utf-8", "replace") if extension == "text" else convert_service.to_markdown(raw, extension)
        except Exception:  # pylint: disable=broad-exception-caught
            text = ""
        if not text.strip():
            out.append({"name": name, "error": "nothing readable in the file"})
            continue
        out.append(
            {
                "name": name,
                "mime": "text/markdown" if extension != "text" else (mime or "text/plain"),
                "kind": "file",
                "bytes": len(raw),
                "chars": min(len(text), _MAX_CHARS),
                "text": text[:_MAX_CHARS],
            }
        )
    response = flask.jsonify({"files": out})
    response.headers["Cache-Control"] = "no-cache"
    return response


def install(app: flask.Flask) -> None:
    app.add_url_rule("/api/v1/files/upload", "zjsearch_files_upload", _upload_view, methods=["POST"])