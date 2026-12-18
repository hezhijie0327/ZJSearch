# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""``POST /api/v1/files/upload`` -- the ONE attachment lane.

Every composer attachment (images AND documents) uploads here at PICK
time and comes back as an opaque descriptor; the run's payload carries the
IDs, and the server builds the model payload from the stored bytes:

- an image is answered to the run as a ``data:<mime>;base64,…`` part (what
  the vision model consumes) -- built HERE, so the browser never ships the
  same bytes twice;
- a document is converted ONCE (the one markitdown converter) and its
  markdown is stored, so the run pays no conversion cost.

Unclaimed uploads are swept by the store (24h, see
``store/services/uploads.py``).  Gate: the AI feature flag (404) + the
page-data HMAC token (403) -- the token arrives as a FORM field because
the body is multipart.
"""

from __future__ import annotations

import typing as t

import flask

from searx.zjsearch import apikit
from searx.extended_types import sxng_request
from searx.zjsearch.ai.core import convert as convert_service
from searx.zjsearch.ai.core import security
from searx.zjsearch.ai.runtime.profile import enabled
from searx.zjsearch.ai.tools import attachments as uploads
from searx.zjsearch.store.services import uploads as upload_store

# the image ceiling matches the inline lane's own budget (2 MB decoded)
_MAX_IMAGE_BYTES = 2 * 1024 * 1024
_MAX_DOC_BYTES = 20 * 1024 * 1024
_MAX_CHARS = 60_000


def _image_mime(item: t.Any) -> str:
    mime = (item.mimetype or "").lower()
    return mime if mime in uploads._UPLOAD_MIMES else ""  # pylint: disable=protected-access


def _upload_view() -> flask.Response:
    if not enabled():
        flask.abort(404, description="uploads are not enabled")
    if not security.check_token(str(sxng_request.form.get("tk") or "")):
        flask.abort(403, description="invalid or expired token")
    out: list[dict[str, object]] = []
    for item in sxng_request.files.getlist("files")[: uploads.MAX_UPLOADS]:
        name = (item.filename or "attachment")[:200]
        image_mime = _image_mime(item)
        if image_mime:
            raw = item.read(_MAX_IMAGE_BYTES + 1)
            if len(raw) > _MAX_IMAGE_BYTES:
                out.append({"name": name, "error": "image too large"})
                continue
            out.append(upload_store.save("image", image_mime, name, raw))
            continue
        mime = (item.mimetype or "").lower()
        extension = uploads._doc_extension(mime, name)  # pylint: disable=protected-access
        if extension is None:
            # a kind neither branch reads is SPOKEN, never silently dropped
            out.append({"name": name, "error": "unsupported file type"})
            continue
        raw = item.read(_MAX_DOC_BYTES + 1)
        if len(raw) > _MAX_DOC_BYTES:
            out.append({"name": name, "error": "file too large"})
            continue
        try:
            text = (
                raw.decode("utf-8", "replace") if extension == "text" else convert_service.to_markdown(raw, extension)
            )
        except Exception:  # pylint: disable=broad-exception-caught
            text = ""
        if not text.strip():
            out.append({"name": name, "error": "nothing readable in the file"})
            continue
        stored = upload_store.save("file", "text/markdown", name, text[:_MAX_CHARS].encode("utf-8"))
        stored["chars"] = min(len(text), _MAX_CHARS)
        out.append(stored)
    response = apikit.json({"files": out})
    # the upload lane CREATES resources: 201 with the per-file descriptors
    # (a refused file rides its own `error` inside the list)
    response.status_code = 201
    response.headers["Cache-Control"] = "no-cache"
    return response


def install(app: flask.Flask) -> None:
    app.add_url_rule(apikit.rule("/files/upload"), "zjsearch_files_upload", _upload_view, methods=["POST"])
