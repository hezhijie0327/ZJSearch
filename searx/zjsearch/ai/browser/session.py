# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The interactive sessions: keyed pages a tool drive can operate.

The ``browse`` tool's actions land here as synchronous bridges onto
the shared loop (the mcp/read pattern): each session is ONE page inside
the persistent context, snapshot refs resolved via injected
``data-zjs-ref`` attributes, and raw input primitives for the Lightbox
takeover (viewport-space clicks/wheel/keys forwarded from the user's
browser).  Each session's lock serializes discrete actions across the
reader's worker threads; ``wait_user`` polls WITHOUT holding it so the
user's Lightbox input interleaves between polls.

Session identity (v2.1 R3B): ``lead`` is THE model-driven lane the
takeover serves (its wait_user blocks on the human); parallel SUBAGENTS
drive their own sessions under ``sub-*`` ids -- same persistent context
(one cookie store, one SSRF request gate), separate pages, closed when
their loop ends.  Every function takes the id first (default ``lead``:
the pre-R3B call shapes keep working).

Ref lifecycle: navigation invalidates injected refs -- the spec tells
the model to re-snapshot after one.
"""

from __future__ import annotations
import asyncio
import base64
import concurrent.futures
import logging
import re
import threading
import time
import typing as t
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from searx.network.client import get_loop
from searx.zjsearch.ai.browser import config as browser_config
from searx.zjsearch.ai.browser.engine import (
    _context,
    drop_context,
    normal_viewport,
    WINDOW,
)
from searx.zjsearch.auth import service as auth_service

if t.TYPE_CHECKING:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)

SNAPSHOT_MAX_ELEMENTS = 120
"""The outline's element budget -- the model's primary read must stay a
cheap one."""

SNAPSHOT_IMG_SLOTS = 20
"""The img ANNEX on top of the element budget: sizeable visible images
get refs AFTER the interactive pass (additive -- a link farm must not
crowd the aimed screenshot's targets out, and a page without them costs
nothing)."""

SNAPSHOT_CHILD_FRAME_CAP = (30, 40)
"""Per-child-frame outline budget (interactive, total): embedded widgets
-- captcha challenge frames, payment forms -- MUST get refs even when
the main frame ate the whole global budget (the 2captcha demos run
~200 link-farm anchors), so child frames scan with their OWN cap, max
three frames per snapshot."""

_ACTION_TIMEOUT_MS = 15_000

LEAD = "lead"
"""The lead researcher's session: THE takeover surface (its wait_user
windows block on the human; subagent sessions never wait)."""

_MAX_SESSIONS = 6
"""Live sessions per instance (lead + the delegation batch's worth): a
runaway delegation cannot open unbounded browser tabs."""


_SNAPSHOT_JS = """
() => {
  const sel = 'a[href], button, input, select, textarea, [onclick], '
    + '[role="button"], [role="link"], [role="textbox"], [role="checkbox"], '
    + '[role="combobox"], [role="radio"], [role="searchbox"], [role="tab"]';
  const out = [];
  window.__zjsRef = window.__zjsRef || 0;
  // shadow-root piercing: document.querySelectorAll cannot see web-component
  // internals (player chrome, design-system widgets) -- walk every reachable
  // open shadowRoot depth-first (closed roots stay closed by design)
  const deep = (root, out) => {
    for (const el of root.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) continue;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    const ref = 'e' + (++window.__zjsRef);
    el.setAttribute('data-zjs-ref', ref);
    const label = el.labels && el.labels[0] ? el.labels[0].textContent : '';
    const val = 'value' in el && el.value !== '' && el.value != null ? String(el.value).slice(0, 80) : '';
    const name = (el.getAttribute('aria-label') || el.getAttribute('placeholder')
      || val || label || (el.textContent || '').trim().slice(0, 80)
      || el.getAttribute('title') || el.getAttribute('name') || '').replace(/\\s+/g, ' ').trim().slice(0, 80);
    const role = el.getAttribute('role') || el.tagName.toLowerCase();
    out.push(ref + '\\t' + role + '\\t' + name);
    if (out.length >= %d) return;
    if (el.shadowRoot) deep(el.shadowRoot, out);
    }
  };
  deep(document, out);
  const imgs = (root, out) => {
    for (const el of root.querySelectorAll('img')) {
    if (out.length >= %d) return;
    const r = el.getBoundingClientRect();
    if (r.width < 30 || r.height < 15) continue;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    const ref = 'e' + (++window.__zjsRef);
    el.setAttribute('data-zjs-ref', ref);
    const file = (el.currentSrc || el.src || '').split(/[?#]/)[0].split('/').pop() || '';
    const name = (el.getAttribute('alt') || file).replace(/\\s+/g, ' ').trim().slice(0, 80);
    out.push(ref + '\\timg\\t' + name);
    if (el.shadowRoot) imgs(el.shadowRoot, out);
    }
  };
  imgs(document, out);
  return out.join('\\n');
}
"""

_SNAPSHOT_JS_TEMPLATE = _SNAPSHOT_JS
"""The raw scan (two ``%d`` caps: interactive lines, total lines incl.
the img annex) -- formatted per frame, so child frames can scan under
their own budget."""

_SNAPSHOT_JS = _SNAPSHOT_JS_TEMPLATE % (
    SNAPSHOT_MAX_ELEMENTS,
    SNAPSHOT_MAX_ELEMENTS + SNAPSHOT_IMG_SLOTS,
)
"""The main frame's scan: the budgets every stored thread knows."""

_ANNOTATE_JS = """
() => {
  document.getElementById('__zjs_ann')?.remove();
  // THE FAMILY ANNOTATION PALETTE (DESIGN.md S3, the registered extension):
  // fixed light-variant values -- the layer paints into a JPEG (canvas
  // exemption class).  Green = goes somewhere, red = triggers, gold =
  // accepts input (the brand gradient's deep end -- the most-tagged type
  // wears the brand), gray = everything else.
  const COLORS = { A: '#15803d', BUTTON: '#dc2626', INPUT: '#e09f0a',
                   TEXTAREA: '#e09f0a', SELECT: '#6b675c' };
  const DARK = '#241d0e';
  const root = document.createElement('div');
  root.id = '__zjs_ann';
  root.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647;';
  let n = 0;
  // the same shadow-root piercing the scan uses (a ref inside an open
  // shadow root must get its mirror badge too) -- the parameter is the
  // QUERY scope, the annotation layer is the outer `root` (a parameter
  // named `root` shadows it: the boxes then land on `document.append`,
  // which throws "cannot have more than one Element child" on every
  // page with a scanned element)
  const deep = (scope) => {
  for (const el of scope.querySelectorAll('[data-zjs-ref]')) {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) continue;
    if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
    const color = COLORS[el.tagName] || '#6b675c';
    const box = document.createElement('div');
    box.style.cssText = 'position:fixed;left:' + r.left + 'px;top:' + r.top + 'px;'
      + 'width:' + r.width + 'px;height:' + r.height + 'px;'
      + 'border:2px dashed ' + color + ';border-radius:2px;';
    const tag = document.createElement('div');
    tag.textContent = el.getAttribute('data-zjs-ref');
    const above = r.top > 18;
    tag.style.cssText = 'position:fixed;'
      + 'left:' + (r.left + r.width / 2) + 'px;top:' + (above ? r.top - 18 : r.top + 2) + 'px;'
      + 'transform:translateX(-50%);background:' + color + ';'
      + 'color:' + (color === '#e09f0a' ? DARK : '#fff') + ';'
      + 'font:bold 11px Menlo,Consolas,monospace;line-height:14px;'
      + 'padding:1px 4px;border-radius:3px;white-space:nowrap;'
      + 'text-shadow:0 1px 1px rgba(0,0,0,.15);';
    root.append(box, tag);
    n++;
  if (el.shadowRoot) deep(el.shadowRoot);
  }
  };
  deep(document);
  if (n) document.documentElement.appendChild(root);
  return n;
}
"""
"""The MIRROR ANNOTATION pass (the browser-use visual): every scanned
element's dashed type-colored outline + its ref badge painted IN THE
PAGE, for ONE capture only -- the injected layer is removed right after
the bytes land, so the model's own screenshots and the next scan never
see it.  Reads the LIVE geometry at capture time (the scan-time boxes
would go stale across scrolls); fixed positioning is per-frame, so the
child frames annotate under their own coordinate space."""

_ANNOTATE_REMOVE_JS = "() => { document.getElementById('__zjs_ann')?.remove(); }"


class SessionError(Exception):
    """A session action failed -- the message travels to the model."""


class _Session:  # pylint: disable=too-few-public-methods
    """One keyed session: its page, its lock, its wait_user flag, the
    MODEL POINTER -- the viewport-space landing point of the last
    ref-targeted action (click / type), so the client can draw a cursor
    that shows where the model is working -- and the ref NAME DIRECTORY
    (the last snapshot's ref -> accessible-name map, the action mark's
    vocabulary: the mirror label names the element it touched, not the
    machine ref)."""

    def __init__(self) -> None:
        # the OWNING account (bound at creation from the caller's
        # identity): the session's pages ride that account's browser
        # context -- the cookie store behind every page is per-account
        self.account: str = ""
        self.lock = threading.Lock()
        self.page: "Page | None" = None
        # the session's TAB SET (``pages[active] is page`` -- the active
        # one): the model can open/switch/close pages inside one session
        self.pages: list["Page"] = []
        self.active: int = 0
        # the DOWNLOAD LEDGER: terminal entries only (saved / rejected /
        # failed), appended by the capture tasks; the service drains the
        # new tail after every mutating action and speaks it into the feed
        self.downloads: list[dict[str, t.Any]] = []
        self.download_cursor: int = 0
        # the LEDGER'S OWN lock: the capture tasks append from the event
        # loop (never holding the session lock), the drains read+advance
        # the cursor from worker threads -- a two-statement drain without
        # this lock could jump the cursor past an entry that landed in
        # between (a REJECTED download line vanishing from the feed)
        self.download_lock = threading.Lock()
        # the PENDING FILECHOOSER: playwright intercepts the native dialog
        # (page.on('filechooser')) -- an upload action consumes the last
        # one; the slot carries (chooser, monotonic deadline) and a stale
        # chooser simply errors on set_files
        self.filechooser: tuple[t.Any, float] | None = None
        self.wait_done = threading.Event()
        # the active wait_user window's monotonic deadline (None outside a
        # window): the reload state query reports wait_left from it
        self.wait_until: float | None = None
        # the last captured mirror frame (the reload state query's cached
        # fallback for background sessions -- no extra capture needed)
        self.last_frame: dict[str, t.Any] | None = None
        self.mark: dict[str, t.Any] | None = None
        self.names: dict[str, str] = {}
        # the session's current VIEWPORT ({"width", "height"} or None =
        # the desktop WINDOW fallback): set by the ``viewport`` action,
        # inherited by every page opened afterwards (new tabs land in
        # the same shape the model is browsing in)
        self.viewport: dict[str, int] | None = None


_SESSIONS: dict[str, _Session] = {}
_SESSIONS_LOCK = threading.Lock()
"""The session table -- keyed by ``<account>|<session id>``: the id is
the caller's OWN namespace ("lead", "sub-..."), the ACCOUNT is the
isolation boundary (two users' "lead" lanes are different sessions, and
each rides its own account's browser context -- a shared key would let
user B drive user A's logged-in pages)."""


def _key(session_id: str) -> str:
    """The session table's key: the CALLER's account namespaces the id.
    Resolved on the worker thread (the loop tasks carry no caller
    context)."""
    return f"{auth_service.current_account()}|{session_id or LEAD}"


def _raw(key: str) -> str:
    """The session id without its account prefix (the wire contract: the
    client speaks bare ids, ``agent`` labels stay bare)."""
    return key.split("|", 1)[1] if "|" in key else key


def get(session_id: str) -> _Session:
    """The keyed session, created on first touch (capped -- the cap's
    overflow answers the LEAD session, which is always admitted)."""
    raw = session_id or LEAD
    sid = _key(session_id)
    with _SESSIONS_LOCK:
        sess = _SESSIONS.get(sid)
        if sess is None:
            if len(_SESSIONS) >= _MAX_SESSIONS and raw != LEAD:
                raise SessionError(f"the session table is full (max {_MAX_SESSIONS})")
            sess = _Session()
            sess.account = auth_service.current_account()
            _SESSIONS[sid] = sess
        return sess


def close(session_id: str) -> None:
    """Close and forget one session (a finished subagent's tab)."""
    sid = _key(session_id)
    with _SESSIONS_LOCK:
        sess = _SESSIONS.pop(sid, None)
    if sess is None:
        return
    with sess.lock:
        pages = list(sess.pages) + ([] if sess.page is None else [sess.page])
        seen: set[int] = set()
        pages = [pg for pg in pages if id(pg) not in seen and not seen.add(id(pg))]
        sess.page = None
        sess.pages = []
        sess.active = 0
        sess.last_frame = None
        sess.wait_done.set()

        async def run() -> None:
            for page in pages:
                if not page.is_closed():
                    await page.close()

        _run(run())


def _brief(exc: BaseException) -> str:
    return " ".join(str(exc).split())[:200] or type(exc).__name__


def _run(coro: t.Any, timeout: float = 45.0) -> t.Any:
    future = asyncio.run_coroutine_threadsafe(coro, get_loop())
    try:
        return future.result(timeout=timeout)
    except concurrent.futures.TimeoutError as exc:
        future.cancel()
        raise SessionError("the browser session timed out") from exc
    except SessionError:
        raise
    except Exception as exc:  # pylint: disable=broad-except
        msg = str(exc).lower()
        # playwright's crash/closed vocabulary only -- a plain dead
        # upstream ("net::ERR_CONNECTION_CLOSED") must NOT drop the warm
        # context and cost a relaunch
        if "has been closed" in msg or (
            "closed" in msg
            and ("browser" in msg or "context" in msg or "target" in msg)
        ):
            # the browser died mid-run: drop the poisoned context so the
            # next action relaunches (the engine's read path heals the
            # same way) -- without this every later action fails forever
            drop_context()
        elif "ns_error_failure" in msg:
            # firefox's generic goto failure, observed PERSISTENT for one
            # origin on an otherwise-alive context (a wedged renderer the
            # next goto keeps hitting -- every retry fails until the
            # process restarts): reset the context so the retry lands on
            # a fresh one -- one failed call against a site that would
            # otherwise stay broken for the rest of the run
            drop_context()
        raise SessionError(
            f"browser session failed: {type(exc).__name__}: {_brief(exc)}"
        ) from exc


async def _ensure_page(sess: _Session) -> "Page":
    if sess.page is not None and not sess.page.is_closed():
        return sess.page
    # the active page died (crash / closed tab): a surviving tab takes
    # over before a new page is minted -- the tab set outlives one page
    sess.pages = [pg for pg in sess.pages if not pg.is_closed()]
    if sess.pages:
        sess.active = 0
        sess.page = sess.pages[0]
        return sess.page
    context = await _context(sess.account)
    page = await context.new_page()
    await page.set_viewport_size(
        sess.viewport or {"width": WINDOW[0], "height": WINDOW[1]}
    )
    page.on("download", lambda dl: _schedule_download(sess, dl))
    page.on(
        "filechooser",
        lambda chooser: setattr(
            sess, "filechooser", (chooser, time.monotonic() + 120.0)
        ),
    )
    sess.page = page
    sess.pages = [page]
    sess.active = 0
    return page


def _live_page(sess: _Session) -> "Page":
    """The session's live active page WITHOUT minting one: a state query
    must not launch a blank page on an idle session."""
    live = [pg for pg in sess.pages if not pg.is_closed()]
    if not live:
        raise SessionError("no live browser page")
    sess.pages = live
    if sess.page is None or sess.page.is_closed() or sess.page not in live:
        sess.active = max(0, min(sess.active, len(live) - 1))
        sess.page = live[sess.active]
    return sess.page


def finish_wait(session_id: str = LEAD) -> None:
    """The Lightbox's finish signal: end the pending wait_user window at
    the next poll.  No-op when the session was never created."""
    sid = _key(session_id)
    with _SESSIONS_LOCK:
        sess = _SESSIONS.get(sid)
    if sess is not None:
        sess.wait_done.set()


def reset_wait(session_id: str = LEAD) -> None:
    """Clear the finish signal (wait_user start)."""
    get(session_id).wait_done.clear()


def wait_done(session_id: str = LEAD) -> bool:
    return get(session_id).wait_done.is_set()


def set_wait_deadline(session_id: str, until: float | None) -> None:
    """Record (or clear) the live wait_user window's deadline -- the
    state query's wait_left, so a reloaded page restores the countdown
    and the auto-opened takeover at the right moment."""
    get(session_id).wait_until = until


def wait_left(session_id: str = LEAD) -> int | None:
    """The pending wait_user window's remaining seconds, or None when no
    window is active (never creates a session entry)."""
    sid = _key(session_id)
    with _SESSIONS_LOCK:
        sess = _SESSIONS.get(sid)
    if sess is None or sess.wait_until is None or sess.wait_done.is_set():
        return None
    remaining = int(sess.wait_until - time.monotonic())
    return remaining if remaining > 0 else None


def _resolve_selector(ref: str) -> tuple[str, int]:
    """The attribute selector + frame index for one snapshot ref: plain
    ``e12`` addresses the main frame, ``f1e5`` addresses frame 1 (the
    outline prefixes child-frame refs with their frame index -- the DOM
    attribute inside the frame stays the bare ``e5``)."""
    m = re.fullmatch(r"(?:f(\d+))?(e\d+)", str(ref or "").strip())
    if not m:
        raise SessionError(
            "a snapshot ref (e.g. e12 or f1e5) is required -- take a fresh snapshot"
        )
    return f'[data-zjs-ref="{m.group(2)}"]', int(m.group(1) or 0)


def _load_budget_ms(timeout_s: t.Any) -> int | None:
    """The model's per-call load patience as milliseconds -- ``None``
    when not requested (the deployment's goto budget applies); seconds
    clamped to 5-40 (the 45s action bridge is the hard ceiling)."""
    try:
        seconds = int(timeout_s)
    except (TypeError, ValueError):
        return None
    return max(5_000, min(seconds * 1_000, 40_000))


def open_url(session_id: str, url: str, timeout_s: t.Any = None) -> dict[str, str]:
    """Navigate the session page; returns ``{url, title, snapshot}`` -- the
    outline rides along so one call costs the model one round.
    ``timeout_s`` is the model's own patience for THIS page's load
    (seconds, clamped 5-40 -- the 45s action bridge is the ceiling);
    absent, the deployment's goto budget applies."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, str]:
            page = await _ensure_page(sess)
            try:
                goto_ms = _load_budget_ms(timeout_s) or browser_config.goto_timeout_ms()
                await page.goto(url, wait_until="load", timeout=goto_ms)
            except Exception as exc:  # pylint: disable=broad-except
                raise SessionError(f"could not open the page ({_brief(exc)})") from exc
            try:
                await page.wait_for_load_state("networkidle", timeout=3_500)
            except Exception:  # pylint: disable=broad-except
                pass
            await page.wait_for_timeout(browser_config.settle_ms())
            # the settle treatment every OTHER navigation lane applies: a
            # hung tracker on a fresh open kept the page "loading"
            # forever (frames/snapshots caught mid-load states)
            await _settle_page(page)
            outline = await _snapshot_page(sess, page)
            return {
                "url": str(page.url),
                "title": await page.title(),
                "snapshot": outline,
            }

        return _run(run())


def snapshot(session_id: str = LEAD) -> dict[str, str]:
    """A fresh ref outline of the CURRENT page."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, str]:
            page = await _ensure_page(sess)
            outline = await _snapshot_page(sess, page)
            return {
                "url": str(page.url),
                "title": await page.title(),
                "snapshot": outline,
            }

        return _run(run())


def viewport(
    session_id: str, width: t.Any = None, height: t.Any = None
) -> dict[str, t.Any]:
    """Resize the ACTIVE page's viewport -- the layout window responsive
    sites key on, NOT the launch identity (the camoucat fingerprint and
    its desktop user agent stay).  The SIZE CHOICE is the model's, free
    of any fixed presets (a phone-shaped 440x956, a tablet 768x1024, a
    narrow desktop 1280x800 -- it knows the common viewport vocabulary);
    calling with NO dimensions resets to the one fixed shape left, the
    1920x1080 ``WINDOW`` fallback.  Returns the state AFTER the re-flow
    -- a fresh outline rides along (the re-layout can mint and kill
    elements wholesale: the mobile nav replaces the desktop one), and
    the session's ``viewport`` is updated so pages opened from now on
    inherit the shape."""
    if width is None and height is None:
        size = {"width": WINDOW[0], "height": WINDOW[1]}
    else:
        clamped = normal_viewport(width, height)
        if clamped is None:
            raise SessionError(
                "viewport needs integer width AND height (CSS px)"
                " -- omit both to reset to the 1920x1080 fallback window"
            )
        size = {"width": clamped[0], "height": clamped[1]}
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            await page.set_viewport_size(size)
            # the re-flow: CSS breakpoints re-evaluate synchronously, but
            # hydration-driven mobile branches need a beat to settle
            await page.wait_for_timeout(500)
            sess.viewport = dict(size)
            return {
                "url": str(page.url),
                "title": await page.title(),
                "snapshot": await _snapshot_page(sess, page),
                "width": size["width"],
                "height": size["height"],
            }

        return _run(run())


async def _post_action_state(
    sess: "_Session", page: "Page", before_url: str, settle_wait_ms: int
) -> dict[str, t.Any]:
    """The state after one mutating action: url + title, PLUS a fresh
    outline when the action navigated (navigation invalidates every
    injected ref -- riding the new outline with the action's result is
    one model round saved, the re-snapshot doctrine made automatic)."""
    try:
        await page.wait_for_load_state("load", timeout=5_000)
    except Exception:  # pylint: disable=broad-except
        pass
    await page.wait_for_timeout(settle_wait_ms)
    out: dict[str, t.Any] = {"url": str(page.url), "title": await page.title()}
    if out["url"] != before_url:
        await _settle_page(page)
        out["snapshot"] = await _snapshot_page(sess, page)
    return out


async def _settle_page(page: "Page") -> None:
    """The open_url settle treatment for a navigated page: best-effort
    network idle, then the configured hydration wait -- and finally the
    browser's OWN stop button (``window.stop()``): stragglers (a hung
    tracker, a slow CDN image) would otherwise keep the page "loading"
    forever -- the fetches die here while the parsed DOM and the running
    scripts stay.  Every wait is bounded, so the stop lands on a page
    that already had its hydration beat."""
    try:
        await page.wait_for_load_state("networkidle", timeout=3_500)
    except Exception:  # pylint: disable=broad-exception-caught
        pass
    await page.wait_for_timeout(browser_config.settle_ms())
    try:
        await page.evaluate("window.stop()")
    except Exception:  # pylint: disable=broad-exception-caught
        pass


async def _resolve_holder(page: "Page", ref: str) -> tuple["Page | object", str]:
    """The click/fill/locator holder (the Page itself, or the child Frame
    an ``fN``-prefixed ref lives in) + the attribute selector, verified
    present: a ref that died to a re-render or a frame that went away
    fails HERE with the recovery recipe instead of burning the action
    timeout on a locator wait."""
    sel, frame_idx = _resolve_selector(ref)
    holder: "Page | object" = page
    if frame_idx:
        # frames[] is tree-ordered -- the SAME order the snapshot scan
        # enumerates, and the outline's fN is ONE-BASED over the child
        # list (f1 = the first child frame), so the index maps -1
        frames = _live_frames(page)
        if frame_idx > len(frames):
            raise SessionError(
                f"frame f{frame_idx} is gone (the page re-rendered under you)"
                " -- take a fresh snapshot and address the element by its new ref"
            )
        holder = frames[frame_idx - 1]
    if not await holder.locator(sel).count():
        raise SessionError(
            f"ref {ref} is no longer on the page (it re-rendered under you)"
            " -- take a fresh snapshot and address the element by its new ref"
        )
    return holder, sel


def _live_frames(page: "Page") -> list[t.Any]:
    """The page's REAL child frames in tree order (the main frame and
    about:blank / data: placeholders skipped) -- the snapshot scan and
    the ref resolver must agree on the indexing."""
    return [
        f
        for f in page.frames
        if f is not page.main_frame and not f.url.startswith(("about:blank", "data:"))
    ]


_SNAP_FRAME_HEADER = "\n-- frame f{} {} --\n"


_NAME_LINE_RE = re.compile(r"^((?:f\d+)?e\d+)\t[^\t]*\t(.*)$")


def _index_names(outline: str) -> dict[str, str]:
    """The snapshot outline's ref -> accessible-name directory -- the
    action mark's vocabulary (the mirror label names the element it
    touched, not the machine ref).  Rebuilt WHOLESALE
    per scan: refs die to re-renders, the model's next action addresses
    the current outline, and an unbounded dict must not outlive them."""
    out: dict[str, str] = {}
    for line in outline.splitlines():
        match = _NAME_LINE_RE.match(line)
        if match:
            out[match.group(1)] = match.group(2)
    return out


async def _snapshot_page(sess: "_Session", page: "Page") -> str:
    """The multi-frame outline: the MAIN frame first (its refs stay the
    un-prefixed ``e12`` every stored thread speaks), then each real child
    frame re-scanned with its refs prefixed ``f1e5`` under a one-line
    header.  Child frames scan with their OWN cap
    (:data:`SNAPSHOT_CHILD_FRAME_CAP`) -- an element-dense main page must
    not starve the embedded widget the aimed interaction needs.  The
    scan also refreshes the session's ref-name directory."""
    outlines: list[str] = [await page.evaluate(_SNAPSHOT_JS)]
    frames = _live_frames(page)
    child_lines = 0
    for idx, frame in enumerate(frames[:3], start=1):
        try:
            sub = await frame.evaluate(_SNAPSHOT_JS_TEMPLATE % SNAPSHOT_CHILD_FRAME_CAP)
        except Exception:  # pylint: disable=broad-exception-caught
            continue  # a frame that forbids evaluation (crashed, detached) reads as absent
        if not sub:
            continue
        host = urlsplit(frame.url).hostname or frame.url[:40]
        prefixed = "\n".join(
            f"f{idx}{line}" if line and not line.startswith("--") else line
            for line in sub.splitlines()
        )
        outlines.append(_SNAP_FRAME_HEADER.format(idx, host) + prefixed)
        child_lines += len(sub.splitlines())
        if child_lines >= SNAPSHOT_CHILD_FRAME_CAP[1] * 2:
            break
    outline = "\n".join(outlines)
    sess.names = _index_names(outline)
    return outline


async def _mark_ref_action(
    sess: "_Session",
    holder: "Page | object",
    sel: str,
    kind: str,
    ref: str,
    name: str | None = None,
) -> None:
    """Best-effort ACTION MARK of one ref-targeted action: the element's
    bounding box + landing point ride the next mirror frame, and the
    takeover viewer sees WHICH element the action touched -- labeled by
    the element's OWN name from the snapshot directory (the machine ref
    only when the directory does not know it; an explicit ``name`` --
    the typed text, the chosen options -- outranks the lookup).  An unresolvable
    box (detached mid-race, zero-size) degrades to the point-only mark;
    the mark is a visibility aid, never action-critical.  The VERB is
    the client's (``pk`` + the i18n'd action key) -- the server ships
    the vocabulary, never the sentence."""
    try:
        loc = holder.locator(sel).first
        await loc.scroll_into_view_if_needed(timeout=1_500)
        box = await loc.bounding_box(timeout=1_500)
    except Exception:  # pylint: disable=broad-exception-caught
        box = None
    mark: dict[str, t.Any] = {
        "pk": kind,
        "name": name if name is not None else sess.names.get(ref) or ref,
    }
    if box:
        mark.update(
            {
                "px": int(box["x"] + box["width"] / 2),
                "py": int(box["y"] + box["height"] / 2),
                "box": [
                    int(box["x"]),
                    int(box["y"]),
                    int(box["width"]),
                    int(box["height"]),
                ],
            }
        )
    sess.mark = mark


_OCCLUSION_JS = """
([x, y, sel]) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  const landed = document.elementFromPoint(x, y);
  if (!landed) return 'nothing (the point is off-document)';
  if (landed === el || el.contains(landed) || landed.contains(el)) return null;
  const t = (landed.textContent || '').trim().slice(0, 60);
  return landed.tagName + (landed.id ? '#' + landed.id : '') + (t ? ' "' + t + '"' : '');
}
"""


async def _assert_not_occluded(
    holder: "Page | object", sel: str, box: "list[int] | None"
) -> None:
    """The click's landing check (the browser-use lesson): something the
    scan saw as the topmost interactive element can still be COVERED at
    click time -- a consent overlay, a cookie banner, a sticky bar.
    elementFromPoint at the box center answers in one evaluate; a foreign
    element fails the action FAST with the occluder's own description
    (the 15s actionability timeout would say only 'intercepts pointer
    events'), and pointer-events:none scrims skip the probe by nature."""
    if not box:
        return
    probe = [
        int(box[0] + box[2] / 2),
        int(box[1] + box[3] / 2),
        sel,
    ]
    try:
        occluder = await holder.evaluate(_OCCLUSION_JS, probe)
    except Exception:  # pylint: disable=broad-exception-caught
        return  # a frame that forbids evaluation reads as unprobeable -- click anyway
    if occluder:
        raise SessionError(
            f"blocked: {occluder} covers this element -- dismiss it first, then re-click"
        )


def click(session_id: str, ref: str) -> dict[str, t.Any]:
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            known = {id(pg) for pg in page.context.pages}
            holder, sel = await _resolve_holder(page, ref)
            await _mark_ref_action(sess, holder, sel, "click", ref)
            await _assert_not_occluded(holder, sel, (sess.mark or {}).get("box"))
            await holder.click(sel, timeout=_ACTION_TIMEOUT_MS)
            state = await _post_action_state(sess, page, before, 600)
            # the POPUP check (target=_blank): a page the click spawned is
            # pulled INTO the tab set and activated -- the model asked to go
            # there, and an untracked popup would be an orphan the strip
            # never shows
            newcomer = next(
                (
                    pg
                    for pg in page.context.pages
                    if id(pg) not in known and not pg.is_closed()
                ),
                None,
            )
            if newcomer is not None:
                await newcomer.set_viewport_size(
                    sess.viewport or {"width": WINDOW[0], "height": WINDOW[1]}
                )
                _register_tab(sess, newcomer)
                await _settle_page(newcomer)
                outline = await _snapshot_page(sess, newcomer)
                state = {
                    "url": str(newcomer.url),
                    "title": await newcomer.title(),
                    "snapshot": outline,
                    "popup": True,
                }
            return state

        return _run(run())


def type_text(session_id: str, ref: str, text: str, submit: bool) -> dict[str, t.Any]:
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            holder, sel = await _resolve_holder(page, ref)
            await _mark_ref_action(sess, holder, sel, "type", ref, name=str(text)[:60])
            await holder.fill(sel, str(text), timeout=_ACTION_TIMEOUT_MS)
            if submit:
                await page.keyboard.press("Enter")
            return await _post_action_state(sess, page, before, 400)

        return _run(run())


def press_key(session_id: str, key: str) -> dict[str, t.Any]:
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            await page.keyboard.press(str(key))
            return await _post_action_state(sess, page, before, 300)

        return _run(run())


def scroll(session_id: str, direction: str) -> dict[str, str]:
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, str]:
            page = await _ensure_page(sess)
            # the horizontal directions (left/right) reach carousels and
            # wide strips the vertical wheel never touches
            dx, dy = {
                "down": (0, 600),
                "up": (0, -600),
                "right": (600, 0),
                "left": (-600, 0),
            }.get(str(direction), (0, 600))
            await page.mouse.wheel(dx, dy)
            await page.wait_for_timeout(400)
            return {"url": str(page.url), "title": await page.title()}

        return _run(run())


def _clamp_xy(x: t.Any, y: t.Any) -> tuple[int, int]:
    try:
        cx, cy = int(x), int(y)
    except (TypeError, ValueError):
        raise SessionError("viewport coordinates x/y must be integers") from None
    return max(0, cx), max(0, cy)


def click_xy(session_id: str, x: t.Any, y: t.Any) -> dict[str, t.Any]:
    """A viewport-coordinate click -- the primitive for widget interiors
    a ref cannot name (challenge tiles inside an iframe the snapshot
    reffed as one box, canvas hit-regions).  The mouse lands where the
    model aimed; humanize carries the trajectory."""
    cx, cy = _clamp_xy(x, y)
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            sess.mark = {"px": cx, "py": cy, "pk": "click"}
            await page.mouse.click(cx, cy, timeout=_ACTION_TIMEOUT_MS)
            return await _post_action_state(sess, page, before, 600)

        return _run(run())


def hover(
    session_id: str, ref: str, x: t.Any = None, y: t.Any = None
) -> dict[str, t.Any]:
    """Hover one ref-targeted element -- hover-opened menus and tooltips
    are real UI the snapshot cannot see until the pointer rests there.
    The COORDINATE form (x/y viewport-space, like click's) reaches menus
    inside canvases and widget interiors a ref cannot name."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            if x is None and y is None:
                holder, sel = await _resolve_holder(page, ref)
                await _mark_ref_action(sess, holder, sel, "hover", ref)
                await holder.locator(sel).first.hover(timeout=_ACTION_TIMEOUT_MS)
            else:
                cx, cy = _clamp_xy(x, y)
                await page.mouse.move(cx, cy)
            return await _post_action_state(sess, page, before, 400)

        return _run(run())


def select_options(session_id: str, ref: str, values: list[str]) -> dict[str, t.Any]:
    """Select options on a native ``<select>`` (synthetic clicks never
    open the native picker): ``values`` are option value/label strings."""
    clean = [str(v or "").strip()[:200] for v in (values or [])][:6]
    clean = [v for v in clean if v]
    if not clean:
        raise SessionError("select needs at least one option value or label")
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            holder, sel = await _resolve_holder(page, ref)
            chosen = await holder.locator(sel).first.select_option(
                clean, timeout=_ACTION_TIMEOUT_MS
            )
            await _mark_ref_action(
                sess,
                holder,
                sel,
                "select",
                ref,
                name=", ".join(str(c) for c in chosen)[:80],
            )
            return {
                **(await _post_action_state(sess, page, before, 300)),
                "chosen": [str(c) for c in chosen],
            }

        return _run(run())


def drag(
    session_id: str, x1: t.Any, y1: t.Any, x2: t.Any, y2: t.Any, steps: int = 15
) -> dict[str, t.Any]:
    """A mouse drag between two viewport points (down → interpolated
    moves → up): the slider-captcha primitive.  ``mouse.move``'s own
    interpolation plus the engine's humanized trajectories carry the
    human shape; the pointer tracks the landing point on the mirror."""
    ax, ay = _clamp_xy(x1, y1)
    bx, by = _clamp_xy(x2, y2)
    n = max(5, min(int(steps) if steps else 15, 40))
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            sess.mark = {"px": ax, "py": ay, "x2": bx, "y2": by, "pk": "drag"}
            await page.mouse.move(ax, ay)
            await page.mouse.down()
            await page.mouse.move(bx, by, steps=n)
            await page.wait_for_timeout(120)
            await page.mouse.up()
            return await _post_action_state(sess, page, before, 600)

        return _run(run())


def screenshot_b64(session_id: str, quality: int = 70) -> dict[str, t.Any]:
    """A viewport screenshot as ``{img, w, h, url, title}`` -- the visual
    branch's payload (injected to the model) and the mirror frame shape."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            raw = await page.screenshot(type="jpeg", quality=int(quality))
            vp = page.viewport_size or {"width": WINDOW[0], "height": WINDOW[1]}
            return {
                "img": base64.b64encode(raw).decode("ascii"),
                "w": int(vp["width"]),
                "h": int(vp["height"]),
                "url": str(page.url),
                "title": await page.title(),
            }

        return _run(run())


def inspect_b64(session_id: str, ref: str, quality: int = 75) -> dict[str, t.Any]:
    """ONE element as a close-up ``{img, w, h, url, title}`` -- the ref
    scoped screenshot the model aims at a widget a viewport shot only
    smears (captcha image, canvas, chart, an iframe's challenge grid).
    ``locator.screenshot`` scrolls the element into view itself; a stale
    ref fails fast through ``_resolve_holder`` with the re-snapshot
    recipe.  Read-only: no navigation check, no re-snapshot."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            holder, sel = await _resolve_holder(page, ref)
            raw = await holder.locator(sel).first.screenshot(
                type="jpeg", quality=int(quality), timeout=_ACTION_TIMEOUT_MS
            )
            box = await holder.locator(sel).first.bounding_box(timeout=1_500)
            return {
                "img": base64.b64encode(raw).decode("ascii"),
                "w": int(box["width"]) if box else 0,
                "h": int(box["height"]) if box else 0,
                "box": (
                    [
                        int(box["x"]),
                        int(box["y"]),
                        int(box["width"]),
                        int(box["height"]),
                    ]
                    if box
                    else None
                ),
                "url": str(page.url),
                "title": await page.title(),
            }

        return _run(run())


def region_b64(
    session_id: str, x: int, y: int, w: int, h: int, quality: int = 75
) -> dict[str, t.Any]:
    """A viewport RECTANGLE as a close-up ``{img, w, h, box, url, title}``
    -- the region crop the model aims by coordinates (the same viewport
    space its clicks use), for a page area no element wraps: a corner, a
    caption strip, a spread of widgets shot as one.  The region is
    intersected with the current viewport (the model aims on the viewport
    image it was shown); a region that collapses below 16px either way is
    a mis-aim and fails fast with the scroll recipe.  Read-only."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            vp = page.viewport_size or {"width": WINDOW[0], "height": WINDOW[1]}
            vx = max(0, min(int(x), int(vp["width"]) - 1))
            vy = max(0, min(int(y), int(vp["height"]) - 1))
            vw = max(0, min(int(w), int(vp["width"]) - vx))
            vh = max(0, min(int(h), int(vp["height"]) - vy))
            if vw < 16 or vh < 16:
                raise SessionError(
                    f"the region ({x},{y} {w}x{h}) is outside the viewport"
                    f" ({vp['width']}x{vp['height']}) -- scroll first, then"
                    " re-aim at the visible area"
                )
            off = await page.evaluate("() => [window.scrollX, window.scrollY]")
            raw = await page.screenshot(
                type="jpeg",
                quality=int(quality),
                clip={
                    "x": vx + float(off[0]),
                    "y": vy + float(off[1]),
                    "width": vw,
                    "height": vh,
                },
                timeout=_ACTION_TIMEOUT_MS,
            )
            return {
                "img": base64.b64encode(raw).decode("ascii"),
                "w": vw,
                "h": vh,
                "box": [vx, vy, vw, vh],
                "url": str(page.url),
                "title": await page.title(),
            }

        return _run(run())


def ref_name(session_id: str, ref: str) -> str:
    """The snapshot directory's name for one ref (the ref itself when
    unknown) -- the capture marks' label vocabulary (the aimed
    screenshot's close-up names its element the same way)."""
    return get(session_id).names.get(str(ref)) or str(ref)


def set_mark(session_id: str, mark: dict[str, t.Any]) -> None:
    """The ACTION layer's mark (the capture primitives stay pure -- they
    serve mirror frames too, and a frame capture must never overwrite the
    action's mark)."""
    get(session_id).mark = mark


def frame(
    session_id: str = LEAD,
    tab_index: int | None = None,
    quality: int = 55,
    ensure: bool = True,
    lock_timeout: float | None = None,
) -> dict[str, t.Any]:
    """The mirror frame: the viewport capture at mirror quality wearing
    the ref annotation overlay (browser-use's visual -- every scanned
    element's dashed outline + ref badge, injected for THIS capture and
    removed after: the model's own screenshots stay clean and the page
    is untouched between frames), PLUS the action mark when one has been
    tracked -- px/py viewport space, pk the action kind, name the
    touched element's own name (the client draws the cursor, its click
    ripple and the i18n'd intent label).  ``tab_index`` peeks ONE
    background tab (the rail's manual preview -- the viewer may look at
    a page the model parked): read-only, the pointer mark rides only the
    active page's own frame.  Every frame carries the session's tab
    strip so the client can offer the peek lane at all."""
    sess = get(session_id)
    if lock_timeout is None:
        sess.lock.acquire()
    elif not sess.lock.acquire(timeout=max(0.05, float(lock_timeout))):
        raise SessionError("the browser session is busy")
    try:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess) if ensure else _live_page(sess)
            if tab_index is not None:
                sess.pages = [pg for pg in sess.pages if not pg.is_closed()]
                idx = int(tab_index)
                if 0 <= idx < len(sess.pages):
                    page = sess.pages[idx]
            frames: list[t.Any] = []
            try:
                marked = int(await page.evaluate(_ANNOTATE_JS))
                for frame in _live_frames(page)[:3]:
                    try:
                        if await frame.evaluate(_ANNOTATE_JS):
                            frames.append(frame)
                    except Exception:  # pylint: disable=broad-exception-caught
                        continue  # a frame that forbids evaluation reads as bare
                if marked:
                    # one paint cycle: the overlay's fixed-position divs
                    # must reach the compositor before the bytes land
                    await page.wait_for_timeout(60)
                raw = await page.screenshot(type="jpeg", quality=int(quality))
            finally:
                try:
                    await page.evaluate(_ANNOTATE_REMOVE_JS)
                except Exception:  # pylint: disable=broad-exception-caught
                    pass
                for frame in frames:
                    try:
                        await frame.evaluate(_ANNOTATE_REMOVE_JS)
                    except Exception:  # pylint: disable=broad-exception-caught
                        pass
            vp = page.viewport_size or {"width": WINDOW[0], "height": WINDOW[1]}
            out = {
                "img": base64.b64encode(raw).decode("ascii"),
                "w": int(vp["width"]),
                "h": int(vp["height"]),
                "url": str(page.url),
                "title": await page.title(),
            }
            views = _tab_view(sess.pages, sess.active)
            await _tab_titles(sess.pages, views)
            out["tabs"] = views
            return out

        out = _run(run())
    finally:
        sess.lock.release()
    mark = sess.mark if tab_index is None else None
    if mark:
        out.update(mark)
    try:
        sess.last_frame = dict(out)
    except Exception:  # pylint: disable=broad-exception-caught
        pass
    return out


def cached_sessions(session_id: str = LEAD) -> dict[str, dict[str, t.Any]]:
    """The OTHER live sessions' last cached mirror frames (the read-only
    subagent mirrors): restored on reload without an extra capture.  A
    busy session answers its cache directly (the lock check is
    non-blocking); sessions with no live page are skipped.  Only the
    CALLER's account's sessions answer (the table keys carry the account
    prefix; the wire contract keeps the bare ids)."""
    skip = _key(session_id)
    with _SESSIONS_LOCK:
        items = list(_SESSIONS.items())
    out: dict[str, dict[str, t.Any]] = {}
    for sid, sess in items:
        if sid == skip or not _raw(sid).startswith("sub-"):
            continue
        frame = sess.last_frame
        if frame is None:
            continue
        if sess.lock.acquire(blocking=False):
            try:
                alive = any(not pg.is_closed() for pg in sess.pages)
            finally:
                sess.lock.release()
            if not alive:
                continue
        out[_raw(sid)] = {**frame, "agent": _raw(sid)}
    return out


def live(session_id: str = LEAD) -> bool:
    """True when the session exists with at least one live page -- the
    takeover's input guard (an input must never mint a session/page on a
    stale or unknown id)."""
    sid = _key(session_id)
    with _SESSIONS_LOCK:
        sess = _SESSIONS.get(sid)
    if sess is None:
        return False
    return any(not pg.is_closed() for pg in list(sess.pages))


def state(session_id: str = LEAD, quality: int = 55) -> dict[str, t.Any] | None:
    """One live session's current mirror frame, or None when no page is
    open -- the reload state pull (the browser session outlives the run
    stream while its frames are volatile; the client rehydrates the
    mirror/takeover from here).  Never launches a page; a busy session
    (a model action holds its lock) answers "busy" instead of queueing
    a capture ahead of the next action."""
    sid = _key(session_id)
    with _SESSIONS_LOCK:
        if sid not in _SESSIONS:
            return None
    try:
        # the RAW id rides on: frame() re-scopes through get()
        return frame(session_id, quality=quality, ensure=False, lock_timeout=1.5)
    except SessionError as exc:
        if "no live browser page" in str(exc):
            return None
        raise


def extract(
    session_id: str, max_chars: int | None, index: t.Any = None
) -> dict[str, str]:
    """The CURRENT page condensed to reading material (title + markdown)
    -- the reader's extraction pipeline over the live DOM.  An ``index``
    reads ONE background tab straight from the strip (no activation, no
    outline re-snapshot -- the mirror stays where it is); out-of-range
    or malformed indexes fall back to the active page."""
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.browser.extract import (  # pylint: disable=import-outside-toplevel
        PageReadError,
        extract_page,
    )

    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, str]:
            page = await _ensure_page(sess)
            if index is not None:
                try:
                    idx = int(index)
                except (TypeError, ValueError):
                    raise SessionError(
                        "read index must be an integer tab index (see tab list)"
                    ) from None
                live = [pg for pg in sess.pages if not pg.is_closed()]
                if 0 <= idx < len(live):
                    page = live[idx]
                else:
                    raise SessionError(
                        f"tab {idx} does not exist -- call tab with op=list for the strip"
                    )
            return {
                "url": str(page.url),
                "title": await page.title(),
                "html": await page.content(),
            }

        page_state = _run(run())
    try:
        title, text = extract_page(page_state["html"], page_state["url"], max_chars)
    except PageReadError as exc:
        raise SessionError(str(exc)) from exc
    return {"url": page_state["url"], "title": title, "text": text}


def _tab_view(pages: "list[Page]", active: int) -> list[dict[str, t.Any]]:
    """The tab strip's wire shape: index + url + title + the active mark
    (closed pages skipped -- a crashed tab reads as absent)."""
    out = []
    for idx, page in enumerate(pages):
        if page.is_closed():
            continue
        out.append(
            {
                "index": idx,
                "url": str(page.url),
                "title": "",
                "active": idx == active,
            }
        )
    return out


async def _tab_titles(pages: "list[Page]", views: list[dict[str, t.Any]]) -> None:
    """Fill the views' titles best-effort (a page's title() is ASYNC and
    can throw on a torn-down document; the url line stands alone)."""
    for view in views:
        try:
            view["title"] = (await pages[view["index"]].title())[:120]
        except Exception:  # pylint: disable=broad-exception-caught
            pass


def _register_tab(sess: _Session, page: "Page") -> None:
    """One new page joins the tab set and takes the active slot (the
    download capture rides along).  IDEMPOTENT: the context-level
    popup net (adopt_page) may have registered the page before the
    click path's own diff reaches it -- a re-register just ACTIVATES."""
    page.on("download", lambda dl: _schedule_download(sess, dl))
    page.on(
        "filechooser",
        lambda chooser: setattr(
            sess, "filechooser", (chooser, time.monotonic() + 120.0)
        ),
    )
    sess.pages = [pg for pg in sess.pages if not pg.is_closed()]
    if any(pg is page for pg in sess.pages):
        sess.active = sess.pages.index(page)
        sess.page = page
        return
    sess.pages.append(page)
    sess.active = len(sess.pages) - 1
    sess.page = page


async def adopt_page(page: "Page", account: str) -> None:
    """The context-level popup net (engine._adopt_popup): a page spawned
    OUTSIDE a click (window.open during a load, a redirect script) joins
    its opener's session tab set -- activated, viewport wired, download
    capture riding; a real popup whose opener session is gone falls back
    to the lead's.  ``account`` rides the engine's closure (this runs in
    a loop task with no caller context) and names the popup's OWN
    account: the fallback lead lane is that account's, never another
    user's.

    An OPENER-LESS page never adopts: the context-level ``page`` event
    fires for the session lanes' own ``context.new_page()`` too, and
    adopting those duplicated the tab in the strip (the lane appends it
    again), took the active slot from ``activate=false`` background
    opens, and dropped subagent pages into the lead's session.

    Deliberately WITHOUT the session lock: this runs ON the shared loop,
    and a worker thread holding the lock while it bridges its own next
    coroutine onto that loop would deadlock against us -- the tab-set
    append is one list op, and a worst-case race with a concurrent
    action costs an ordering flip, never a crash (register is
    idempotent)."""
    if page.is_closed():
        return
    try:
        opener = await page.opener()
    except Exception:  # pylint: disable=broad-except
        return
    if opener is None:
        return
    sess: _Session | None = None
    for candidate in _SESSIONS.values():
        if any(pg is opener for pg in candidate.pages):
            sess = candidate
            break
    if sess is None:
        # the account-qualified key, BUILT here (this runs in a loop task:
        # _key() would stamp the loop thread's contextvar, never the
        # popup owner's account)
        sess = _SESSIONS.get(f"{account}|{LEAD}")
    if sess is None:
        return
    try:
        await page.set_viewport_size(
            sess.viewport or {"width": WINDOW[0], "height": WINDOW[1]}
        )
    except Exception:  # pylint: disable=broad-except
        pass
    _register_tab(sess, page)


def tab_new(
    session_id: str, url: str, activate: bool = True, timeout_s: t.Any = None
) -> dict[str, t.Any]:
    """Open one NEW tab (the URL is the service's gate- checked public
    http(s) one): goto, settle, fresh outline -- the model lands reading
    the new page, the old tab sleeps beside it.  ``activate=False``
    opens it IN THE BACKGROUND: the tab joins the strip without taking
    the active slot, no outline rides back (read it by index later) --
    the batch-open lane for crawling several sources.  ``timeout_s``:
    the model's per-call load patience (seconds, clamped 5-40)."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            context = await _context(sess.account)
            page = await context.new_page()
            await page.set_viewport_size(
                sess.viewport or {"width": WINDOW[0], "height": WINDOW[1]}
            )
            try:
                goto_ms = _load_budget_ms(timeout_s) or browser_config.goto_timeout_ms()
                await page.goto(url, wait_until="load", timeout=goto_ms)
            except Exception as exc:  # pylint: disable=broad-except
                await page.close()
                raise SessionError(f"could not open the page ({_brief(exc)})") from exc
            if activate:
                await _settle_page(page)
                _register_tab(sess, page)
                outline = await _snapshot_page(sess, page)
            else:
                page.on("download", lambda dl: _schedule_download(sess, dl))
                page.on(
                    "filechooser",
                    lambda chooser: setattr(
                        sess, "filechooser", (chooser, time.monotonic() + 120.0)
                    ),
                )
                # background tabs render like any other page (Browser-use:
                # no resource policy) -- and the stop button lands here
                # too: a background tab must not load forever.  The page
                # filter is IDEMPOTENCE by construction (the same
                # guarantee _register_tab carries): the append must stay
                # a single-entry op however the adoption net races it.
                sess.pages = [
                    pg for pg in sess.pages if not pg.is_closed() and pg is not page
                ]
                sess.pages.append(page)
                await page.wait_for_timeout(browser_config.settle_ms())
                try:
                    await page.evaluate("window.stop()")
                except Exception:  # pylint: disable=broad-exception-caught
                    pass
                outline = ""
            views = _tab_view(sess.pages, sess.active)
            await _tab_titles(sess.pages, views)
            result: dict[str, t.Any] = {
                "url": str(page.url),
                "title": await page.title(),
                "tabs": views,
            }
            if activate:
                result["snapshot"] = outline
            return result

        return _run(run())


def tab_switch(session_id: str, index: t.Any) -> dict[str, t.Any]:
    """Activate one existing tab: the page's own outline rides back (refs
    are PER-PAGE -- the model must re-read the vocabulary before it
    acts), the previous tab sleeps untouched."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            try:
                idx = int(index)
            except (TypeError, ValueError):
                raise SessionError(
                    "tab switch needs an integer index (see tab list)"
                ) from None
            sess.pages = [pg for pg in sess.pages if not pg.is_closed()]
            if idx < 0 or idx >= len(sess.pages):
                raise SessionError(
                    f"tab {idx} does not exist -- call tab with op=list for the strip"
                )
            sess.active = idx
            sess.page = sess.pages[idx]
            outline = await _snapshot_page(sess, sess.page)
            views = _tab_view(sess.pages, sess.active)
            await _tab_titles(sess.pages, views)
            return {
                "index": idx,
                "url": str(sess.page.url),
                "title": await sess.page.title(),
                "snapshot": outline,
                "tabs": views,
            }

        return _run(run())


def tab_close(session_id: str, index: t.Any) -> dict[str, t.Any]:
    """Close one tab: a closed ACTIVE tab activates its neighbour (the
    last one closes the session's pages entirely -- the next action
    opens fresh).  Closing a background tab leaves the active page
    alone."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            try:
                idx = int(index)
            except (TypeError, ValueError):
                raise SessionError(
                    "tab close needs an integer index (see tab list)"
                ) from None
            sess.pages = [pg for pg in sess.pages if not pg.is_closed()]
            if idx < 0 or idx >= len(sess.pages):
                raise SessionError(
                    f"tab {idx} does not exist -- call tab with op=list for the strip"
                )
            dying = sess.pages.pop(idx)
            if not dying.is_closed():
                await dying.close()
            if sess.page is dying or not sess.pages:
                sess.page = (
                    sess.pages[min(idx, len(sess.pages) - 1)] if sess.pages else None
                )
                sess.active = min(idx, len(sess.pages) - 1) if sess.pages else 0
            views = _tab_view(sess.pages, sess.active)
            await _tab_titles(sess.pages, views)
            return {"closed": idx, "tabs": views}

        return _run(run())


def tab_list(session_id: str) -> dict[str, t.Any]:
    """The tab strip: index / url / title / active mark per live tab."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            sess.pages = [pg for pg in sess.pages if not pg.is_closed()]
            if sess.page is not None and sess.page not in sess.pages:
                sess.pages.append(sess.page)
            views = _tab_view(sess.pages, sess.active)
            await _tab_titles(sess.pages, views)
            return {"tabs": views}

        return _run(run())


def scroll_to_text(session_id: str, text: str) -> dict[str, t.Any]:
    """Scroll the FIRST page region matching ``text`` into view -- the
    targeted alternative to the blind wheel (a section heading, a form
    legend, a result far down).  The element's box rides the action mark
    (the mirror shows WHAT was scrolled to), the outline is untouched
    (refs survive a scroll)."""
    clean = str(text or "").strip()[:200]
    if not clean:
        raise SessionError("scroll needs text to scroll to")
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            loc = page.get_by_text(clean, exact=False).first
            try:
                await loc.scroll_into_view_if_needed(timeout=_ACTION_TIMEOUT_MS)
                box = await loc.bounding_box(timeout=1_500)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                raise SessionError(
                    f"no visible text matching {clean[:60]!r} on this page ({_brief(exc)}) --"
                    " scroll blind or snapshot first"
                ) from exc
            if box:
                sess.mark = {
                    "px": int(box["x"] + box["width"] / 2),
                    "py": int(box["y"] + box["height"] / 2),
                    "pk": "scroll",
                    "name": clean[:60],
                    "box": [
                        int(box["x"]),
                        int(box["y"]),
                        int(box["width"]),
                        int(box["height"]),
                    ],
                }
            await page.wait_for_timeout(300)
            return {"url": str(page.url), "title": await page.title()}

        return _run(run())


def _schedule_download(sess: _Session, download: t.Any) -> None:
    """The page's download event lands on the shared loop -- spawn the
    capture task there (the session lock is taken INSIDE the task, at
    the terminal append, never across the save's network wait)."""
    asyncio.get_running_loop().create_task(_capture_download(sess, download))


async def _capture_download(sess: _Session, download: t.Any) -> None:
    """One download to a TERMINAL ledger entry -- the only states the
    service's drain ever speaks.  THE SECURITY GATE: only extensions the
    stack's converter actually reads are ever saved (pdf / office /
    text) -- an executable or archive hitting the download event is
    DELETED UNREAD and recorded as rejected, so nothing unparseable is
    ever on disk because a page offered it.  Size rides the converter's
    own ceiling."""
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.core import convert

    name = (
        str(download.suggested_filename or "download.bin").strip()[:120]
        or "download.bin"
    )
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if not convert.supported(extension):
        with sess.download_lock:
            sess.downloads.append(
                {
                    "name": name,
                    "state": "rejected",
                    "reason": "only readable documents (pdf / office / text) are ever saved -- this kind is refused",
                }
            )
        try:
            await download.delete()
        except Exception:  # pylint: disable=broad-exception-caught
            pass
        return
    dest = Path("/tmp") / f"zjs-dl-{uuid.uuid4().hex}-{Path(name).name}"
    try:
        await asyncio.wait_for(download.save_as(str(dest)), timeout=90.0)
        size = dest.stat().st_size
        if size > 20 * 1024 * 1024:
            dest.unlink(missing_ok=True)
            with sess.download_lock:
                sess.downloads.append(
                    {
                        "name": name,
                        "state": "rejected",
                        "reason": "larger than the 20 MB read ceiling",
                    }
                )
            return
        with sess.download_lock:
            sess.downloads.append(
                {"name": name, "state": "saved", "path": str(dest), "bytes": size}
            )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        dest.unlink(missing_ok=True)
        with sess.download_lock:
            sess.downloads.append(
                {"name": name, "state": "failed", "reason": str(exc)[:120]}
            )


def drain_downloads(session_id: str = LEAD) -> list[dict[str, t.Any]]:
    """The ledger tail the service has not spoken yet (terminal entries
    in arrival order) -- called after every mutating action so the feed
    names what the page made the browser download, refusals included."""
    sess = get(session_id)
    with sess.download_lock:
        new = sess.downloads[sess.download_cursor :]
        sess.download_cursor = len(sess.downloads)
        return new


def extract_many(
    session_id: str, max_chars: int | None, indexes: list[t.Any]
) -> list[dict[str, str]]:
    """Several strip tabs condensed to reading material in ONE action --
    the pages' DOM is collected under a single lock pass, the extraction
    runs per page afterwards.  Each entry carries its tab index so the
    caller can attribute failures; out-of-range indexes answer as
    ``{"error": ...}`` entries instead of failing the batch."""
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.browser.extract import (
        extract_page,
    )  # pylint: disable=import-outside-toplevel

    sess = get(session_id)
    with sess.lock:

        async def run() -> list[dict[str, str]]:
            await _ensure_page(sess)
            live = [pg for pg in sess.pages if not pg.is_closed()]
            states: list[dict[str, str]] = []
            for raw in indexes:
                try:
                    idx = int(raw)
                except (TypeError, ValueError):
                    states.append(
                        {
                            "index": str(raw),
                            "error": "index must be an integer tab index",
                        }
                    )
                    continue
                if 0 <= idx < len(live):
                    page = live[idx]
                    try:
                        states.append(
                            {
                                "index": str(idx),
                                "url": str(page.url),
                                "title": await page.title(),
                                "html": await page.content(),
                            }
                        )
                    except Exception as exc:  # pylint: disable=broad-exception-caught
                        states.append({"index": str(idx), "error": _brief(exc)})
                else:
                    states.append(
                        {
                            "index": str(idx),
                            "error": f"tab {idx} does not exist -- see tab list",
                        }
                    )
            return states

        states = _run(run())
    out: list[dict[str, str]] = []
    for state in states:
        if "error" in state:
            out.append({"index": state["index"], "error": state["error"]})
            continue
        try:
            title, text = extract_page(state["html"], state["url"], max_chars)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            out.append(
                {"index": state["index"], "url": state["url"], "error": str(exc)[:160]}
            )
            continue
        out.append(
            {"index": state["index"], "url": state["url"], "title": title, "text": text}
        )
    return out


def upload_file(session_id: str, name: str, ref: str) -> dict[str, t.Any]:
    """Attach a CAPTURED download to the page: a form's file input by ref
    (``input[type=file]`` carries a snapshot ref like any element), or
    the pending filechooser a click on the page's upload button just
    opened.  The SOURCE is always the session's own download ledger --
    the same readable-documents gate the capture applied holds in
    reverse (nothing unparseable ever round-trips through this stack),
    and a path that escaped the ledger never reaches the page.

    Returns the post-upload page state (the recipe: submit the form
    next)."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            # the file comes from the LEDGER ONLY (saved entries): the
            # name is matched exactly against the capture names -- a
            # model-invented path or /tmp glob never resolves
            path: str | None = None
            with sess.download_lock:
                for entry in sess.downloads:
                    if (
                        entry.get("state") == "saved"
                        and str(entry.get("name") or "") == name
                    ):
                        path = str(entry.get("path") or "")
                        break
            if not path or not os.path.exists(path):
                raise SessionError(
                    f"no captured download named {name!r} -- only files this session captured"
                    " (the feed's download lines) can be uploaded"
                )
            pending = sess.filechooser
            chooser = pending[0] if pending and pending[1] > time.monotonic() else None
            try:
                if ref:
                    holder, sel = await _resolve_holder(page, ref)
                    await _mark_ref_action(
                        sess, holder, sel, "upload", ref, name=name[:40]
                    )
                    await holder.set_input_files(sel, path, timeout=_ACTION_TIMEOUT_MS)
                elif chooser is not None:
                    await chooser.set_files(path)
                    sess.filechooser = None
                else:
                    raise SessionError(
                        "upload takes the file input's ref (snapshot: input[type=file] elements"
                        " carry refs) -- or click the page's upload button FIRST so the"
                        " filechooser opens, then upload without a ref"
                    )
            except SessionError:
                raise
            except Exception as exc:  # pylint: disable=broad-except
                raise SessionError(f"the upload failed ({_brief(exc)})") from exc
            return await _post_action_state(sess, page, str(page.url), 400)

        return _run(run())


def read_download(session_id: str, name: str) -> dict[str, str]:
    """One CAPTURED download as readable text -- the converter runs
    OUTSIDE the session lock (a slow pdf must not block the actions)."""
    clean = str(name or "").strip()
    sess = get(session_id)
    with sess.lock:
        entry = next(
            (
                d
                for d in sess.downloads
                if d.get("name") == clean and d.get("state") == "saved"
            ),
            None,
        )
        path = str(entry.get("path") or "") if entry else ""
    if entry is None:
        known = ", ".join(d.get("name", "?") for d in sess.downloads[-6:]) or "none"
        raise SessionError(f"no captured download named {clean!r} -- captured: {known}")
    # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.core import convert

    try:
        text = convert.to_markdown(
            Path(path).read_bytes(), Path(path).suffix.lstrip(".")
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise SessionError(
            f"the download {clean!r} could not be converted: {exc}"
        ) from exc
    # READ-ONCE THEN DESTROY: the text now lives in the transcript -- the
    # bytes leave the disk the moment they are read (a re-read answers
    # honestly instead of pretending the file is still around)
    try:
        Path(path).unlink()
    except OSError:
        pass
    entry["state"] = "consumed"
    entry.pop("path", None)
    return {"name": clean, "text": text}


def history(session_id: str, op: str) -> dict[str, t.Any]:
    """The model's OWN history lane (the takeover's back/forward/reload,
    mirrored onto the tool surface): back / forward walk the active
    page's session history (the post-state's outline rides when the url
    changed), reload re-fetches in place (the outline ALWAYS rides -- the
    refresh exists to see the page anew)."""
    clean = str(op or "").strip().lower()
    if clean not in ("back", "forward", "reload"):
        raise SessionError("history needs op=back / forward / reload")
    sess = get(session_id)
    with sess.lock:

        async def run() -> dict[str, t.Any]:
            page = await _ensure_page(sess)
            before = str(page.url)
            if clean == "back":
                await page.go_back(timeout=_ACTION_TIMEOUT_MS)
            elif clean == "forward":
                await page.go_forward(timeout=_ACTION_TIMEOUT_MS)
            else:
                await page.reload(timeout=_ACTION_TIMEOUT_MS)
                return await _post_action_state(sess, page, "", 600)
            return await _post_action_state(sess, page, before, 500)

        return _run(run())


def close_page(session_id: str = LEAD) -> None:
    """Close the session page and FORGET the session (the persistent
    context and its cookies stay; a new action on the same id opens a
    fresh page).  The lead's lane persists across runs by usage; sub
    sessions call this when their loop ends."""
    close(session_id)


def close_tabs(session_id: str = LEAD) -> dict[str, t.Any]:
    """Close EVERY tab in the strip (memory recovery at a run's settle) --
    the pages go, the SESSION and its cookie store stay (follow-up runs
    keep their logins), and read texts are already archived under their
    urls.  Called post-settle on done / error runs; an AWAITING run keeps
    its tabs (the wait_user mirror is the human's operation surface)."""
    sess = get(session_id)
    with sess.lock:
        pages = sess.pages
        count = len(pages)
        sess.page = None
        sess.pages = []
        sess.active = 0
        sess.last_frame = None
        sess.mark = None
        sess.names = {}

        async def run() -> None:
            for page in pages:
                if not page.is_closed():
                    try:
                        await page.close()
                    except Exception:  # pylint: disable=broad-exception-caught
                        pass

        try:
            _run(run(), timeout=30)
        except SessionError:
            pass  # a wedged close must not fail the settle path
        return {"closed": count}


def session_input(
    # pylint: disable=invalid-name
    session_id: str,
    kind: str,
    x: int = 0,
    y: int = 0,
    delta_y: int = 0,
    delta_x: int = 0,
    text: str = "",
    key: str = "",
    x2: int = 0,
    y2: int = 0,
) -> None:
    """The Lightbox takeover's forwarded input, in viewport space."""
    sess = get(session_id)
    with sess.lock:

        async def run() -> None:
            page = await _ensure_page(sess)
            if kind == "click":
                await page.mouse.click(int(x), int(y))
            elif kind == "drag":
                # the human's slide: down at (x,y), interpolated moves to
                # (x2,y2), up -- the same primitive the model's drag rides
                await page.mouse.move(int(x), int(y))
                await page.mouse.down()
                await page.mouse.move(int(x2), int(y2), steps=15)
                await page.wait_for_timeout(120)
                await page.mouse.up()
            elif kind == "wheel":
                # both axes: a horizontal gesture (shift+wheel, sideways
                # trackpad swipe, a carousel) used to arrive as a pure
                # vertical -600 and scroll the page the wrong way
                await page.mouse.wheel(int(delta_x), int(delta_y))
            elif kind == "type":
                await page.keyboard.type(str(text))
            elif kind == "key":
                await page.keyboard.press(str(key))
            elif kind in ("back", "forward", "reload"):
                # the takeover's chrome actions: the user navigates the
                # shared page -- the SSRF gate already guards anything the
                # fresh page loads, same as the model's own navigations
                if kind == "back":
                    await page.go_back(timeout=_ACTION_TIMEOUT_MS)
                elif kind == "forward":
                    await page.go_forward(timeout=_ACTION_TIMEOUT_MS)
                else:
                    await page.reload(timeout=_ACTION_TIMEOUT_MS)
                # a wholesale page change: the settle treatment so the
                # frame the input route returns shows the SETTLED page
                await _settle_page(page)
            else:
                raise SessionError(f"unknown input kind: {kind!r}")

        _run(run())
