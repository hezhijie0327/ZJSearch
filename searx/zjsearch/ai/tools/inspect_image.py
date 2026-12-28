# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``inspect_image`` tool: the researcher's EYES on search results.

Result lines carry an ``img=`` token (an image the snippet's page
published).  Text search cannot read a chart -- this tool lets the model
fetch that one image and LOOK at it: the fetch rides the same bridge as
the overview's attachments and the picture is injected into the
conversation as a user turn (dialect-neutral: user turns accept image
parts on every provider).  Registered for every research run -- the
model calls it only when a chart/diagram actually matters."""

import typing as t
from searx.zjsearch.ai.core.text import raw_args
from searx.zjsearch.ai.tools import attachments as uploads_fetch

INSPECT_IMAGE_TOOL = "inspect_image"

INSTRUCTIONS = """\
Eyes on an evidence image (chart axes/values, diagram, spec table) that text
snippets cannot show.
- url: copy img= from a feed line VERBATIM (never invent a URL/proxy path); pass n =
that line's [n] so readers can trace it.
- One image per call; several charts from different sources can batch in ONE
parallel turn (only ones you will cite).
- Read axis units and approximate values like an analyst, mark estimates read off a
bar, and record the figures in record_findings citing [n] -- the writer sees
recorded facts, not a separate image analysis.
- NEVER on cover art, banners or logos; never re-inspect an already-read image.
QR/barcode payloads use decode_code instead."""


def inspect_image_spec() -> dict[str, t.Any]:
    """The ``inspect_image`` tool spec."""
    return {
        "name": INSPECT_IMAGE_TOOL,
        "description": (
            (
                "Look at ONE image from the search results: copy the img= URL from a "
                "source line in the feed and the image becomes visible to you in the "
                "next turn (pass n to bind it to its [n] source)."
            )
        ),
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The img= URL from a feed source line, copied verbatim.",
                },
                "n": {
                    "type": "number",
                    "description": "Optional: the [n] of the source the image belongs to.",
                },
            },
            "required": ["url"],
        },
    }


def parse_inspect_image_call(call: dict[str, t.Any]) -> tuple[str, int]:
    """The tool call's ``(image URL, source n)`` -- sanitized (length +
    scheme gate; the SSRF check happens at fetch time); ``n`` is 0 when
    absent (the injection label falls back to the URL)."""
    args = raw_args(call)
    # the feed's img= token may be the deployment's /image proxy link --
    # resolve it to the raw public image the image network fetches
    url = uploads_fetch.feed_image_url(str(args.get("url") or ""))
    if not url:
        return "", 0
    try:
        n = int(args.get("n") or 0)
    except (TypeError, ValueError):
        n = 0
    return url, max(0, n)
