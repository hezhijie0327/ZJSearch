# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``browse`` action dispatch: JSON arguments in, model-facing
feed text out -- plus the side channels the executor interleaves into
the wire: the mirror frames (the rail's live card), the settlement's
page state / outline / screenshot (the timeline row's rendered result)
and the screenshot's image injection (the model sees it next turn)."""

import time
import typing as t
from urllib.parse import urlsplit

from searx.zjsearch.ai.browser import config as browser_config
from searx.zjsearch.ai.browser import session
from searx.zjsearch.ai.browser.session import (
    drain_downloads,
)  # pylint: disable=unused-import; re-export
from searx.zjsearch.ai.browser.session import SessionError
from searx.zjsearch.ai.core import barcodes
from searx.zjsearch.ai.tools.browse.spec import normalize_browse_step

_WAIT_POLL_S = 2.0
"""The wait_user frame cadence -- frames ARE the heartbeats that keep
the stream alive through the human's operation window."""


class ActionResult(t.NamedTuple):
    """One non-wait action's outcome: the model's feed text, the mirror
    frames to stream, the screenshot's data URL (screenshot only -- the
    caller injects it as the next turn's image), the page the action
    left the session on, the fresh outline when the action produced
    one (open / snapshot / a click-through navigation) -- and the
    multi batch's READS: every read step's {url, title, text}, so the
    settlement registers each one (crawled + corpus + writer feed) --
    the batch's single settlement would otherwise drop every
    intermediate page."""

    feed: str
    frames: t.Sequence[dict[str, t.Any]] = ()
    image: str | None = None
    page: dict[str, str] | None = None
    snapshot: str | None = None
    elements: int = 0
    tabs: t.Sequence[dict[str, t.Any]] | None = None
    reads: t.Sequence[dict[str, str]] = ()
    steps: t.Sequence[dict[str, t.Any]] = ()
    # the multi-index read's LAST section ({url, title, text}): the feed
    # joins every tab's body with --- separators, so the finish branch's
    # old feed-split archived tab 1's body under the last tab's identity
    last_read: dict[str, str] | None = None
    failed: t.Sequence[dict[str, str]] = ()
    # the multi-index read's FAILED tabs ({index, url?, error}): the feed
    # speaks them to the model, the batch's step summary shows them to the
    # reader -- a tab that failed beside read ones used to vanish from the
    # step entirely (one green check, one pane, no trace of the other tab)


def _obs(state: dict[str, str]) -> str:
    return f"now: {state.get('title') or '(untitled)'} ({state.get('url')})"


def _outline_lines(snapshot: str) -> int:
    return sum(1 for line in str(snapshot or "").splitlines() if line.strip())


def _page(state: dict[str, t.Any]) -> dict[str, str]:
    return {"url": str(state.get("url") or ""), "title": str(state.get("title") or "")}


def _navigated_tail(snapshot: str) -> str:
    return (
        "\n\n-- the action navigated: every old ref is dead, the fresh"
        f" outline is below --\n\n{snapshot}"
    )


def _download_lines(session_id: str) -> str:
    """The session's download tail, spoken into the feed -- SAVINGS name
    the read-back lane, REJECTIONS are loud (the viewer must see the
    browser refused a file, not silently dropped it): the security gate
    only ever saves what the converter can read."""
    entries = session.drain_downloads(session_id)
    if not entries:
        return ""
    lines = []
    for entry in entries:
        name = str(entry.get("name") or "download")
        state = str(entry.get("state") or "")
        if state == "saved":
            kb = max(1, round(int(entry.get("bytes") or 0) / 1024))
            lines.append(
                f'downloaded {name} ({kb} KB) -- read it with read and download="{name}"'
            )
        elif state == "rejected":
            lines.append(f"REJECTED download {name}: {entry.get('reason')}")
        else:
            lines.append(f"download failed: {name} ({entry.get('reason')})")
    return "\n".join(lines) + "\n"


def _outline_result(
    feed: str, state: dict[str, t.Any], session_id: str
) -> ActionResult:
    """An outline-bearing action (open / snapshot): the outline is both
    the model's feed and the settlement's ``snapshot``/``elements``."""
    frame = session.frame(session_id)
    return ActionResult(
        feed=feed + _download_lines(session_id),
        frames=[{**frame, "agent": session_id}],
        page=_page(state),
        snapshot=str(state["snapshot"]),
        elements=_outline_lines(state["snapshot"]),
    )


def _state_result(verb: str, state: dict[str, t.Any], session_id: str) -> ActionResult:
    """A ref-driving action's result (click / type / press): the state
    line, and -- when the action NAVIGATED -- the fresh outline rides
    along (refs die on navigation; the automatic re-snapshot saves the
    model one round).  Refs never die to a plain re-render, so no
    outline means the model's refs still stand."""
    feed = f"{verb} {_obs(state)}"
    snapshot = state.get("snapshot")
    if snapshot:
        feed += _navigated_tail(str(snapshot))
    feed += _download_lines(session_id)
    return ActionResult(
        feed=feed,
        frames=[{**session.frame(session_id), "agent": session_id}],
        page=_page(state),
        snapshot=str(snapshot) if snapshot else None,
        elements=_outline_lines(str(snapshot)) if snapshot else 0,
    )


def _guard_open_url(url: str) -> str:
    """The session's open lane runs the SAME public-url gate the reader
    does: the request-level gate (``context.route``) never sees the
    navigation target itself -- a ``file://`` goto bypasses it entirely.
    Untrusted model input, rendered inside this host's browser."""
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.core.guard import public_url_rejection

    candidate = str(url or "").strip()
    # the SCHEME check runs first: file://localhost/... would otherwise
    # ride the allow_hosts exemption past the public-url gate, and the
    # request-level gate never sees a file navigation at all
    if not candidate.lower().startswith(("http://", "https://")):
        raise SessionError("blocked: open public http(s) pages only")
    host = (urlsplit(candidate).hostname or "").lower().rstrip(".")
    if host not in browser_config.allow_hosts():
        reason = public_url_rejection(candidate)
        if reason is not None:
            raise SessionError(f"blocked: {reason} -- open public http(s) pages only")
    return candidate


def _act_open(args: dict[str, t.Any], session_id: str) -> ActionResult:
    url = _guard_open_url(str(args.get("url") or ""))
    state = session.open_url(session_id, url, args.get("timeout"))
    return _outline_result(
        f"opened {state['url']} -- {state['title']}\n\n{state['snapshot']}",
        state,
        session_id,
    )


def _act_snapshot(_args: dict[str, t.Any], session_id: str) -> ActionResult:
    state = session.snapshot(session_id)
    return _outline_result(
        f"{state['url']} -- {state['title']}\n\n{state['snapshot']}", state, session_id
    )


def _act_click(args: dict[str, t.Any], session_id: str) -> ActionResult:
    if args.get("x") is not None or args.get("y") is not None:
        # the aimed click: viewport coordinates for widget interiors a ref
        # cannot name (challenge tiles inside an iframe the snapshot reffed
        # as one box, canvas hit-regions)
        state = session.click_xy(session_id, args.get("x"), args.get("y"))
        return _state_result(
            f"clicked at {args.get('x')},{args.get('y')}.", state, session_id
        )
    state = session.click(session_id, str(args.get("ref") or ""))
    if state.get("popup"):
        # the click spawned a page (target=_blank): it is IN the tab set
        # and active now, its own outline riding below
        return _outline_result(
            f"the click opened a NEW TAB -- it is active now:"
            f" {state['url']} -- {state['title']}\n\n{state['snapshot']}",
            state,
            session_id,
        )
    return _state_result("clicked.", state, session_id)


def _act_hover(args: dict[str, t.Any], session_id: str) -> ActionResult:
    ref = str(args.get("ref") or "")
    has_xy = args.get("x") is not None or args.get("y") is not None
    if not ref and not has_xy:
        raise SessionError("hover takes a ref (element) or x/y (viewport coordinates)")
    if ref and has_xy:
        raise SessionError("hover takes a ref OR x/y, not both")
    state = session.hover(session_id, ref, args.get("x"), args.get("y"))
    return _state_result("hovered.", state, session_id)


def _act_select(args: dict[str, t.Any], session_id: str) -> ActionResult:
    state = session.select_options(
        session_id, str(args.get("ref") or ""), list(args.get("values") or [])
    )
    chosen = ", ".join(str(c) for c in state.get("chosen") or [])
    return _state_result(f"selected: {chosen}.", state, session_id)


def _act_drag(args: dict[str, t.Any], session_id: str) -> ActionResult:
    state = session.drag(
        session_id,
        args.get("x1"),
        args.get("y1"),
        args.get("x2"),
        args.get("y2"),
        args.get("steps") or 15,
    )
    return _state_result(
        f"dragged {args.get('x1')},{args.get('y1')} -> {args.get('x2')},{args.get('y2')}.",
        state,
        session_id,
    )


def _act_type(args: dict[str, t.Any], session_id: str) -> ActionResult:
    state = session.type_text(
        session_id,
        str(args.get("ref") or ""),
        str(args.get("text") or ""),
        args.get("submit") is True,
    )
    return _state_result("typed.", state, session_id)


def _act_press(args: dict[str, t.Any], session_id: str) -> ActionResult:
    return _state_result(
        f"pressed {args.get('key')}.",
        session.press_key(session_id, str(args.get("key") or "")),
        session_id,
    )


def _act_scroll(args: dict[str, t.Any], session_id: str) -> ActionResult:
    text = str(args.get("text") or "").strip()
    if text:
        # the TARGETED scroll: bring the first page region matching the
        # text into view (the element's box rides the action mark)
        state = session.scroll_to_text(session_id, text)
        return _state_result(f"scrolled to {text[:60]!r}.", state, session_id)
    state = session.scroll(session_id, str(args.get("direction") or "down"))
    return ActionResult(
        feed=f"scrolled {args.get('direction')}. {_obs(state)}\n{_download_lines(session_id)}",
        frames=[{**session.frame(session_id), "agent": session_id}],
        page=_page(state),
    )


def _act_screenshot(args: dict[str, t.Any], session_id: str) -> ActionResult:
    ref = str(args.get("ref") or "")
    region = [args.get(k) for k in ("x", "y", "w", "h")]
    if ref and any(v is not None for v in region):
        raise SessionError(
            "screenshot takes a ref (element close-up) OR a region (x y w h), not both"
        )
    if any(v is not None for v in region) and not all(v is not None for v in region):
        raise SessionError(
            "the screenshot region needs x, y, w and h together (viewport coordinates)"
        )
    if ref:
        # the aimed shot: ONE element close-up instead of the viewport
        # (the crop is what the model sees next turn)
        shot = session.inspect_b64(session_id, ref, quality=75)
        box = shot.get("box")
        if box:
            session.set_mark(
                session_id,
                {
                    "px": int(box[0] + box[2] / 2),
                    "py": int(box[1] + box[3] / 2),
                    "pk": "shot",
                    "name": session.ref_name(session_id, ref),
                    "box": box,
                },
            )
        else:
            session.set_mark(
                session_id, {"pk": "shot", "name": session.ref_name(session_id, ref)}
            )
    elif all(v is not None for v in region):
        # the region crop: a viewport rectangle by coordinates (the same
        # viewport space the coordinate clicks aim in)
        try:
            x, y, w, h = (max(0, int(v)) for v in region)
        except (TypeError, ValueError) as exc:
            raise SessionError(
                f"the screenshot region needs integer x y w h: {exc}"
            ) from exc
        shot = session.region_b64(session_id, x, y, w, h, quality=75)
        box = shot["box"]
        session.set_mark(
            session_id,
            {
                "px": int(box[0] + box[2] / 2),
                "py": int(box[1] + box[3] / 2),
                "pk": "shot",
                "box": box,
            },
        )
    else:
        shot = session.screenshot_b64(session_id, quality=75)
        session.set_mark(
            session_id,
            {
                "px": int(shot["w"] / 2),
                "py": int(shot["h"] / 2),
                "pk": "shot",
            },
        )
    return ActionResult(
        feed="",
        frames=[
            {
                "img": shot["img"],
                "w": shot["w"],
                "h": shot["h"],
                "url": shot["url"],
                "title": shot["title"],
                "agent": session_id,
            }
        ],
        image=f"data:image/jpeg;base64,{shot['img']}",
        page={"url": str(shot["url"]), "title": str(shot["title"])},
    )


def _act_decode(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """Decode 1D/2D barcodes visible on the session page: a ref captures
    that ONE element, x/y/w/h crops the region, otherwise the whole
    viewport.  Vision cannot read code pixels -- this turns the code's
    payload into feed TEXT the model can act on (a url to open, an id to
    quote); no image injection, no shot budget.  QR-CODE LOGINS pair it
    with screenshot: decode for the payload, screenshot for the human's
    row."""
    ref = str(args.get("ref") or "")
    region = [args.get(k) for k in ("x", "y", "w", "h")]
    if ref and any(v is not None for v in region):
        raise SessionError("decode takes a ref (element close-up) OR a region (x y w h), not both")
    if any(v is not None for v in region) and not all(v is not None for v in region):
        raise SessionError("the decode region needs x, y, w and h together (viewport coordinates)")
    if not barcodes.available():
        return ActionResult(
            feed="error: barcode decoding is not installed on this deployment (pip install zxing-cpp)"
        )
    if ref:
        shot = session.inspect_b64(session_id, ref, quality=90)
    elif all(v is not None for v in region):
        try:
            x, y, w, h = (max(0, int(v)) for v in region)
        except (TypeError, ValueError) as exc:
            raise SessionError(f"the decode region needs integer x y w h: {exc}") from exc
        shot = session.region_b64(session_id, x, y, w, h, quality=90)
    else:
        shot = session.screenshot_b64(session_id, quality=90)
    found = barcodes.read_data_url("data:image/jpeg;base64," + shot["img"])
    if not found:
        return ActionResult(
            feed="error: no barcode found in the capture -- aim closer"
            " (decode with the code element's ref) or crop tighter (x y w h)"
        )
    if len(found) == 1:
        feed = f"decoded {found[0][0]}: {found[0][1]}"
    else:
        feed = "decoded:\n" + "\n".join(f"- {fmt}: {text}" for fmt, text in found)
    return ActionResult(
        feed=feed,
        page={"url": str(shot["url"]), "title": str(shot["title"])},
    )


def _act_history(args: dict[str, t.Any], session_id: str) -> ActionResult:
    op = str(args.get("op") or "")
    state = session.history(session_id, op)
    return _state_result(f"{op}.", state, session_id)


def _act_viewport(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """The viewport switch (free width/height the model chooses; no
    dimensions = the 1920x1080 fallback reset): the fresh outline rides
    back (the re-flow can mint and kill elements wholesale), the feed
    names the shape and the one honest caveat -- the identity stayed
    desktop."""
    if ("width" in args) != ("height" in args):
        return ActionResult(
            feed="error: viewport needs width AND height together"
            " (CSS px -- e.g. 440 and 956 for a phone-shaped window), or"
            " neither to reset to the 1920x1080 fallback window"
        )
    state = session.viewport(session_id, args.get("width"), args.get("height"))
    shape = f"{state['width']}x{state['height']}"
    return _outline_result(
        f"viewport is now {shape} -- tabs opened from now inherit it"
        " (the claimed OS / user agent stays desktop); the page re-flowed:"
        f" {state['url']} -- {state['title']}\n\n{state['snapshot']}",
        state,
        session_id,
    )


_FETCH_RECIPE = (
    "read takes NO url -- it extracts the page the browser session ALREADY has"
    " open.  To read a PAGE url, run open(url) then read, or ONE call:"
    ' browse(action="multi", steps=[{"action":"open","url":"<url>"},{"action":"read"}]).'
    " For a DOCUMENT or text/data url (pdf / office / txt / md / csv / json / xml) or a captured download, use fetch"
    ' instead: fetch(url="<doc url>") or fetch(download="<filename>") -- never read.'
)
"""The one-verb teaching: a page url (or a download name) on read
points the model at the fetch action instead of guessing."""


def _act_fetch(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """DOCUMENT content OUTSIDE the session: a pdf / office / data url
    fetched and converted directly (the browser never opens it), or a
    captured download converted by name.  The lane shares the read
    settlement (chars + the reading pane) but is not a session action."""
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.tools.browse.read import PageReadError, read_document

    name = str(args.get("download") or "").strip()
    if name:
        # a CAPTURED download instead of a url (the security gate only
        # ever saved readable kinds)
        doc = session.read_download(session_id, name)
        return ActionResult(
            feed=f"{name}\n\n{doc['text']}",
            frames=[{**session.frame(session_id), "agent": session_id}],
        )
    url = str(args.get("url") or "").strip()
    if not url:
        raise SessionError(
            "fetch takes a DOCUMENT or text/data url (pdf / office / txt / md / csv / json / xml)"
            " or download=<the captured file's name> -- for a web PAGE url, open(url) then read"
        )
    try:
        title, text = read_document(url)
    except PageReadError as exc:
        raise SessionError(str(exc)) from exc
    return ActionResult(
        feed=f"{title}\n\n{text}",
        frames=[{**session.frame(session_id), "agent": session_id}],
        page={"url": url, "title": title},
    )


def _act_read(args: dict[str, t.Any], session_id: str) -> ActionResult:
    # the SESSION lane's extraction: the active page or background tabs
    # by index -- a DOCUMENT url or a captured download is the fetch
    # action (split 2026-11: one verb, one semantics)
    if str(args.get("url") or "").strip():
        raise SessionError(_FETCH_RECIPE)
    if str(args.get("download") or "").strip():
        raise SessionError(
            "read converts session pages only -- a CAPTURED download is"
            " fetch download=<filename>"
        )
    # the read lane's cap is the shared extraction budget (lazy import:
    # the read module pulls nothing heavy now, but the pattern stands)
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.tools.browse.read import max_chars as reader_max_chars

    indexes = args.get("indexes")
    if isinstance(indexes, list) and indexes:
        # MULTI-INDEX read: several background tabs in one call -- each
        # page's section rides the feed and the batch's reads, so every
        # one registers crawled + corpus
        cap = reader_max_chars()
        docs = session.extract_many(session_id, cap, indexes[:6])
        sections: list[dict[str, str]] = []
        failed: list[dict[str, str]] = []
        lines: list[str] = []
        for doc in docs:
            if "error" in doc:
                lines.append(f"[tab {doc.get('index')}] error: {doc['error']}")
                failed.append(
                    {
                        "index": str(doc.get("index") or ""),
                        "url": str(doc.get("url") or ""),
                        "error": str(doc["error"]),
                    }
                )
                continue
            header = f"[tab {doc.get('index')}] {doc.get('title')} ({doc.get('url')})"
            lines.append(f"{header}\n\n{doc.get('text')}")
            sections.append(
                {
                    "url": str(doc.get("url") or ""),
                    "title": str(doc.get("title") or ""),
                    "text": str(doc.get("text") or ""),
                }
            )
        if not sections:
            # EVERY requested tab failed: an honest error action (the row
            # and the batch step read as failed) -- not an ok read whose
            # pane holds the error lines
            raise SessionError(
                "none of the tabs could be read -- "
                + "; ".join(f"tab {entry['index']}: {entry['error']}" for entry in failed)
            )
        return ActionResult(
            feed="\n\n---\n\n".join(lines),
            frames=[{**session.frame(session_id), "agent": session_id}],
            page={"url": sections[-1]["url"], "title": sections[-1]["title"]},
            reads=tuple(sections[:-1]),
            last_read=sections[-1],
            failed=tuple(failed),
        )
    state = session.extract(session_id, reader_max_chars(), args.get("index"))
    return ActionResult(
        feed=f"{state['title']}\n\n{state['text']}",
        frames=[{**session.frame(session_id), "agent": session_id}],
        page=_page(state),
    )


def _act_upload(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """Attach a captured download to the page (a form's file input by
    ref, or the filechooser a click just opened) -- the ONLY file source
    is this session's own download ledger, so the readable-documents
    gate holds in reverse."""
    name = str(args.get("download") or "").strip()
    if not name:
        raise SessionError(
            "upload takes download=<the captured file's name> (from the feed's download lines)"
        )
    state = session.upload_file(session_id, name, str(args.get("ref") or ""))
    return _state_result(
        f"attached {name} -- submit the form when ready.", state, session_id
    )


def _act_close(_args: dict[str, t.Any], session_id: str) -> ActionResult:
    session.close_page(session_id)
    return ActionResult(feed="the browser session is closed", frames=[])


def _tab_line(tabs: list[dict[str, t.Any]]) -> str:
    return "\n".join(
        f"  [{tab['index']}]{'' if tab.get('active') else ''} {tab['title'] or '(untitled)'} ({tab['url']})"
        for tab in tabs
    )


def _act_tab(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """The session's tab strip: new (open+activate, the outline rides) /
    switch (activate, the page's own outline rides -- refs are per-page) /
    close (a closed active activates its neighbour) / list."""
    op = str(args.get("op") or "list")
    if op == "new":
        url = _guard_open_url(str(args.get("url") or ""))
        background = args.get("activate") is False
        state = session.tab_new(
            session_id, url, activate=not background, timeout_s=args.get("timeout")
        )
        if background:
            strip = state.get("tabs") or []
            # the NEW tab is the strip's last entry -- search from the
            # end so an older tab on the same url never shadows it (the
            # model reads BY this index)
            idx = next(
                (t["index"] for t in reversed(strip) if t.get("url") == state["url"]),
                "?",
            )
            return ActionResult(
                feed=(
                    f"opened in BACKGROUND as tab [{idx}]: {state['url']} -- {state['title']}"
                    f" (not active; read it with read index={idx} or read indexes=[{idx}])"
                ),
                frames=[{**session.frame(session_id), "agent": session_id}],
                # the landing page rides like any open: the multi summary
                # reads url/title off it (a background tab's step row used
                # to render the verb alone), the standalone tab row's
                # location line renders it
                page=_page(state),
                tabs=state.get("tabs"),
            )
        result = _outline_result(
            f"new tab opened and active: {state['url']} -- {state['title']}\n\n{state['snapshot']}",
            state,
            session_id,
        )
        return result._replace(tabs=state.get("tabs"))
    if op == "switch":
        state = session.tab_switch(session_id, args.get("index"))
        result = _outline_result(
            f"switched to tab [{state['index']}]: {state['url']} -- {state['title']}"
            " (refs are per-page -- this page's outline follows)\n\n"
            f"{state['snapshot']}",
            state,
            session_id,
        )
        return result._replace(tabs=state.get("tabs"))
    if op == "close":
        state = session.tab_close(session_id, args.get("index"))
        remaining = state.get("tabs") or []
        feed = f"closed tab [{state.get('closed')}]."
        if remaining:
            feed += f" the strip now:\n{_tab_line(remaining)}"
        else:
            feed += " no tabs remain -- the next action opens a fresh page."
        return ActionResult(
            feed=feed,
            frames=[{**session.frame(session_id), "agent": session_id}],
            page=None,
            tabs=state.get("tabs"),
        )
    state = session.tab_list(session_id)
    tabs = state.get("tabs") or []
    feed = "tabs:" if tabs else "no open tabs -- open one with tab op=new."
    if tabs:
        feed += f"\n{_tab_line(tabs)}"
    return ActionResult(
        feed=feed,
        frames=[{**session.frame(session_id), "agent": session_id}],
        tabs=tabs,
    )


_MAX_MULTI_STEPS = 5
"""One batch's step budget -- a multi is a latency tool (skip model
rounds between mechanical steps), not a whole-flow script."""


def _act_multi(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """BATCHED actions in ONE call (browser-use's multi_act): each step
    is a full action object, executed in order; the first failure stops
    the batch (its error rides the feed).  Each step contributes its
    first feed line -- EXCEPT a read step, whose whole text rides the
    feed (the text is the step's product; a first line would silently
    drop every intermediate page) and joins the batch's ``reads`` so the
    settlement registers each one.  The LAST successful step's visual
    result (frames / page / snapshot / image) is the batch's -- an
    intermediate navigation's outline is superseded by the final state,
    and a step after a navigation fails fast with the re-snapshot recipe
    (the batch's own stop)."""
    raw = args.get("steps")
    if not isinstance(raw, list) or not raw:
        return ActionResult(
            feed="error: multi needs steps -- a non-empty list of action objects"
        )
    steps = raw[:_MAX_MULTI_STEPS]
    if any(
        isinstance(step, dict) and str(step.get("action") or "") == "wait_user"
        for step in steps
    ):
        # the honest up-front rejection: the batch engine has NO actor for
        # wait_user (its frames stream through the top-level lane only --
        # buffered inside a pool-run multi they would freeze the mirror
        # then burst).  The old routing sent such batches here to die as
        # "unknown action 'wait_user'" mid-batch.
        return ActionResult(
            feed="error: wait_user cannot run inside a multi -- run it as its own action"
            " (the interactive window's frames stream live only on the top-level lane)"
        )
    feeds: list[str] = []
    reads: list[dict[str, str]] = []
    step_rows: list[dict[str, t.Any]] = []
    last: ActionResult | None = None
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            feeds.append(f"{i}. error: a step must be an action object")
            break
        raw_action = str(step.get("action") or "").strip()
        step = normalize_browse_step(step)
        if not step.get("action"):
            feeds.append(
                f"{i}. error: unknown action {raw_action!r}"
                if raw_action
                else f'{i}. error: a step needs an "action" key -- each step is a full'
                ' action object, e.g. {"action": "tab", "op": "new", "url": "..."}'
            )
            break
        result = _dispatch(step, session_id)
        first = str(result.feed).split("\n", 1)[0]
        summary: dict[str, t.Any] = {
            "action": str(step.get("action") or ""),
            "status": "error" if first.startswith("error:") else "ok",
            "label": first[:140],
        }
        if result.page and result.page.get("url"):
            summary["url"] = str(result.page["url"])[:200]
            summary["title"] = str(result.page.get("title") or "")[:120]
        # the MULTI-INDEX read's per-tab documents (reads carries every
        # section but the last, last_read the last): reassembled into one
        # list so the timeline can keep the tabs apart
        sections = (
            [*result.reads, *([result.last_read] if result.last_read else [])]
            if summary["action"] == "read" and not first.startswith("error:")
            else []
        )
        if sections:
            # the step row stays ONE row (the client's step summaries are
            # position-aligned with the batch's steps) but carries the
            # tabs SEPARATELY: one link + reading pane per tab instead of
            # the joined feed filed under the last tab's identity.  The
            # batch's reads register each tab under its own url for the
            # same reason.  The joined text stays the model's feed only.
            summary["chars"] = len(str(result.feed))
            summary["sections"] = [
                {
                    "url": str(section.get("url") or "")[:200],
                    "title": str(section.get("title") or "")[:120],
                    "chars": len(str(section.get("text") or "")),
                    "text": str(section.get("text") or ""),
                }
                for section in sections
            ]
            for section in sections:
                reads.append(
                    {
                        "url": str(section.get("url") or ""),
                        "title": str(section.get("title") or ""),
                        "text": str(section.get("text") or ""),
                    }
                )
            if result.failed:
                # the tabs that FAILED beside the read ones ride the step
                # too ({index, url, error}): the model already reads them
                # in the feed, the timeline row must show them as well
                summary["errors"] = [dict(entry) for entry in result.failed]
        elif summary["action"] in ("read", "fetch"):
            # the WIRE-ONLY document text (title + body, the standalone
            # read settlement's archive shape) -- the timeline's step row
            # opens the same reading pane a standalone read does; the
            # model's feed carries the text inline regardless.  A fetch
            # step rides the SAME shape: its document pane opens exactly
            # like a read step's.
            summary["chars"] = len(str(result.feed))
            if not first.startswith("error:"):
                summary["text"] = str(result.feed)
        step_rows.append(summary)
        if str(step.get("action") or "") in ("read", "fetch") and not first.startswith("error:"):
            feeds.append(f"{i}. {step.get('action')}: {str(result.feed)}")
            if not sections:
                page = result.page or {}
                reads.append(
                    {
                        "url": str(page.get("url") or ""),
                        "title": str(page.get("title") or ""),
                        "text": str(result.feed),
                    }
                )
        else:
            feeds.append(f"{i}. {step.get('action')}: {first}")
        if first.startswith("error:"):
            break
        last = result
    if len(raw) > _MAX_MULTI_STEPS:
        feeds.append(f"(the batch was cut at {_MAX_MULTI_STEPS} steps)")
    feed = "\n".join(feeds)
    if last is None:
        return ActionResult(feed=feed)
    return ActionResult(
        feed=feed,
        frames=last.frames,
        image=last.image,
        page=last.page,
        snapshot=last.snapshot,
        elements=last.elements,
        reads=tuple(reads),
        steps=tuple(step_rows),
    )


_ACTORS = {
    "open": _act_open,
    "snapshot": _act_snapshot,
    "click": _act_click,
    "type": _act_type,
    "press": _act_press,
    "scroll": _act_scroll,
    "screenshot": _act_screenshot,
    "decode": _act_decode,
    "hover": _act_hover,
    "select": _act_select,
    "drag": _act_drag,
    "viewport": _act_viewport,
    "read": _act_read,
    "history": _act_history,
    "tab": _act_tab,
    "multi": _act_multi,
    "fetch": _act_fetch,
    "upload": _act_upload,
    "close": _act_close,
}


def run_action(args: dict[str, t.Any], session_id: str = session.LEAD) -> ActionResult:
    """One non-blocking action on the SESSION (``lead`` by default; a
    subagent passes its own id).  ``screenshot`` returns its jpeg as the
    ``image`` data URL instead of a feed (the caller injects it as the
    next turn's image and answers with the standard attachment line);
    every other action answers with feed text.  EVERY action captures a
    mirror frame after it settles -- the rail's card stays live through
    the whole model-driven stretch, and the frame doubles as the
    timeline row's visual (volatile, never persisted).  The frames carry
    the ``agent`` tag (the client's tab strip keys on it)."""
    return _dispatch(args, session_id)


def _dispatch(args: dict[str, t.Any], session_id: str) -> ActionResult:
    """One action object -> one ActionResult (the batch's step engine is
    the same dispatch): unknown actions and SessionErrors degrade to
    feed text -- an action never raises into the executor."""
    actor = _ACTORS.get(str(args.get("action") or ""))
    if actor is None:
        return ActionResult(feed=f"error: unknown action {args.get('action')!r}")
    try:
        return actor(args, session_id)
    except SessionError as exc:
        return ActionResult(feed=f"error: {exc}")


def final_frame(session_id: str = session.LEAD) -> dict[str, t.Any] | None:
    """One last mirror frame after the human's window: the page as the
    model is about to read it -- and the frame WITHOUT ``wait_left``
    tells the client the window is over (the sticky prompt retires)."""
    try:
        return session.frame(session_id)
    except SessionError:
        return None


def wait_user_frames(
    seconds: int, session_id: str = session.LEAD
) -> t.Iterator[dict[str, t.Any]]:
    """The human's operation window, one mirror frame per poll -- the
    frames double as the stream's heartbeats (a blocking wait must keep
    the wire fed or the transport guard kills the run).  LEAD-ONLY: a
    subagent session never blocks on the user (its frames carry the
    agent tag; the takeover is the lead's surface).  Three consecutive
    frame failures end the window early: a dead engine must not leave
    the wire silent for the whole window with a frozen mirror -- the
    post-window snapshot surfaces the failure to the model."""
    if session_id != session.LEAD:
        raise SessionError(
            "wait_user is the lead session's window -- subagents decide alone"
        )
    session.reset_wait(session_id)
    deadline = time.monotonic() + max(10, min(int(seconds), 600))
    session.set_wait_deadline(session_id, deadline)
    failures = 0
    try:
        while True:
            remaining = int(deadline - time.monotonic())
            if remaining <= 0:
                return
            if session.wait_done(session_id):
                return
            try:
                # the wait window is the wire's heaviest lane (a frame every
                # poll for up to ten minutes) -- its frames ride at the
                # leaner wait quality (the client scales them anyway)
                frame = session.frame(session_id, quality=40)
                failures = 0
            except SessionError:
                failures += 1
                if failures >= 3:
                    return
                time.sleep(_WAIT_POLL_S)
                continue
            frame["wait_left"] = remaining
            frame["agent"] = session_id
            yield frame
            time.sleep(_WAIT_POLL_S)
    finally:
        session.set_wait_deadline(session_id, None)


def wait_user_snapshot(
    max_chars: int | None, session_id: str = session.LEAD
) -> dict[str, t.Any]:
    """The feed after the human's window: where the page stands now -- the
    fresh outline AND the page's readable text (the model judges from
    CONTENT whether the goal is met, not from element names alone).  The
    page state rides beside the feed: the executor numbers the post-login
    page as a citable source and the client archives the text."""
    state = session.snapshot(session_id)
    header = (
        "the user's operation window ended -- decide from the page below"
        f" whether the goal is met or another window is needed.\n\n{state['url']}"
        f" -- {state['title']}\n\n{state['snapshot']}"
    )
    try:
        page = session.extract(session_id, max_chars)
        body = f"\n\n--- the page's readable text ---\n\n{page['text']}"
        return {
            "feed": header + body,
            "url": page["url"],
            "title": page["title"],
            "text": page["text"],
        }
    except SessionError:
        return {
            "feed": header,
            "url": str(state["url"]),
            "title": str(state["title"]),
            "text": "",
        }
