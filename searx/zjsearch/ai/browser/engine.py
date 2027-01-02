# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The built-in render engine: Camoucat (anti-detect Firefox,
formerly Camoufox) in a PERSISTENT context, ONE PER ACCOUNT.

Camoucat is the engine choice, not a styling preference: its patches
live at the C++ level (coherent fingerprint generation, no CDP at all
-- Firefox speaks Juggler), which is the strongest open position
against the bot walls the reader is FOR (the JS-heavy, login-walled
pages a plain HTTP fetch cannot see).  Launch is lazy (the first read
pays it, the process keeps the browser warm) and the context is
persistent (``config.profile_dir(account)``) because the cookie store is
the point: the login stages will persist sessions across runs exactly
like the user's own browser does -- and that store IS an identity, so
each account browses in its own profile and two users' site logins can
never see each other.  uBlock Origin rides along as a default
addon (``config.adblock``) -- ads never load, so their DOM noise never
reaches the extraction -- and WebRTC is blocked at launch, closing the
one leak no request gate could see.

Concurrency model: the reader's callers run on worker threads while
the browser lives on searx's shared network loop -- every step
dispatches through ``run_coroutine_threadsafe`` (the mcp tool's bridge
pattern) and the browser-side state is touched from loop tasks only.
A semaphore caps concurrent pages (``config.max_pages``); each read
opens, settles and closes its own page.  An account's context with no
live pages and no touch for a while is closed (memory -- one Firefox
per account that ever browsed would not stay warm forever); the
profile survives the close, the next action relaunches the same store.
The engine renders and extracts, nothing more: what the page MEANS (a
sign-in wall, a captcha greeting the reader) is the model's judgment on
the returned content -- the reader has no opinions about content
quality.
"""

from __future__ import annotations
import asyncio
import atexit
import concurrent.futures
import logging
import os
import subprocess
import time
import typing as t

from searx.network.client import get_loop
from searx.zjsearch.ai.browser import config as browser_config
from searx.zjsearch.ai.browser import gate

if t.TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Page

logger = logging.getLogger(__name__)

READ_TIMEOUT = 90.0
"""One read's whole wall clock on the sync bridge -- goto budget plus
the document-stability budget plus settle plus the ``page.content()``
serialization of a large DOM."""

WINDOW = (1920, 1080)
"""The fixed desktop-shaped window, spoofed Camoucat-side (its ``window``
option -- NOT a playwright ``viewport``, which deadlocks Juggler when
the window is spoofed to a different size).  The reader extracts DOM
text, but a realistic geometry keeps responsive layouts on their
desktop branch (and the observe stage will mirror exactly this frame)
-- 1920x1080 is the single most common desktop screen, and the
session's viewport literals ride this constant."""

VIEWPORT_BOUNDS = (240, 16384)
"""The enforced viewport range, BOTH axes -- the platform itself clamps
nothing (headless camoucat honors 0x0 through 100000x100000 verbatim,
probe-verified), so the usable window is OURS: below ~240px a page
renders garbage, above ~16384 the screenshots and the compositor turn
absurd.  Out-of-range sizes CLAMP into it (the feed speaks the applied
shape), and the tool prompt names the range."""

_NAV_QUIET_S = 1.5
_NET_QUIET_S = 1.0
_DOM_QUIET_S = 1.0
"""The document-stability windows: a main-frame navigation (the
bot-challenge clearance reload), the network, and the DOM must EACH go
quiet for this long before the document counts as stable."""

_STABILIZE_POLL_S = 0.3

_MUTATION_INIT = (
    "window.__zjsMut = 0;"
    "new MutationObserver(() => { window.__zjsMut = Date.now(); })"
    ".observe(document.documentElement, {childList: true, subtree: true, attributes: true, characterData: true});"
)
"""Injected before ``goto``: records the last DOM mutation as a wall
timestamp.  An init script re-runs on EVERY navigation of the page, so
the observer survives the challenge-clearance reload it exists for."""

_CODE_OWNED_KEYS = frozenset(
    {
        "persistent_context",
        "user_data_dir",
        "headless",
        "os",
        "block_webrtc",
        "humanize",
        "proxy",
        "geoip",
        "exclude_addons",
    }
)
"""The launch keys ``zjsearch.browser.params`` may NOT override: the
identity pins, the keys with their own semantic config knob (``proxy``/
``geoip`` -- the paired network block; ``exclude_addons`` -- the adblock
switch; ``headless`` -- the mode tiers), and the engine's runtime
shape.  A params key for one warns once and is dropped."""

_PARAMS_OVERRIDE_WARNED = False

_state: dict[str, t.Any] = {}
"""Loop-side engine state: ``{"contexts": {account: BrowserContext}}``,
``{"last_used": {account: monotonic}}`` after launches and ``{"pw":
Playwright}`` -- the ONE driver every launch shares.  Every
access happens inside a task on the shared loop -- there is nothing for
the worker threads to lock.  The context is PER ACCOUNT (the cookie
store is an identity -- see the module docstring); the account is
resolved on the WORKER side and passed in explicitly, because a loop
task's contextvar is the loop thread's, never the caller's."""


_CONTEXT_IDLE_TTL_S = 1800.0
"""An account's context with no live pages and no touch for this long
is closed (memory: one Firefox per account that ever browsed cannot all
stay warm).  The PROFILE survives -- the close flushes the cookie store
to disk, the next action relaunches the same account's store.  Live
pages block the sweep (an active browsing session never idles out)."""


def _raise_fdlimit() -> None:
    """Raise OUR process's soft file-descriptor limit toward 8192
    (bounded by the hard limit): one camoucat instance plus the engine
    fan-out's sockets sit far past the 256-1024 defaults some hosts
    ship, and the browser child INHERITS this process's soft limit --
    two accounts browsing together died with ``too many open files``.
    Best effort: a platform without
    ``resource`` (Windows) or a stingy hard limit keeps the old
    numbers."""
    try:
        import resource  # pylint: disable=import-outside-toplevel

        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        target = 8192 if hard == resource.RLIM_INFINITY else max(soft, min(8192, hard))
        if soft < target:
            resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))
            logger.info(
                "zjsearch browser: soft fd limit raised %d -> %d (hard %d)",
                soft,
                target,
                hard,
            )
    except Exception:  # pylint: disable=broad-except
        pass


async def _playwright() -> t.Any:
    """The ONE playwright driver per process: ``async_playwright().start()``
    spawns a Node driver subprocess (pipes + ~100 MB RSS) that lives until
    ``stop()`` -- a per-launch start LEAKED one driver per relaunch and
    every idle sweep + relaunch cycle grew the memory and the fd table.
    Cached in
    ``_state["pw"]`` and reused for every account's launch."""
    pw = _state.get("pw")
    if pw is None:
        from playwright.async_api import async_playwright  # pylint: disable=import-outside-toplevel

        pw = await async_playwright().start()
        _state["pw"] = pw
    return pw


async def _drop_playwright() -> None:
    """Stop the cached driver (a launch failed -- the driver may be the
    poisoned party, or plain dead).  The next launch starts a fresh one."""
    pw = _state.pop("pw", None)
    if pw is None:
        return
    try:
        await asyncio.wait_for(pw.stop(), timeout=10)
    except Exception:  # pylint: disable=broad-except
        logger.warning("zjsearch browser: the playwright driver stop failed", exc_info=True)


def _merge_params(launch_kwargs: dict[str, t.Any]) -> None:
    """``zjsearch.browser.params`` merged LAST over the code-built launch
    fields (the openai-transport ``params`` pattern): the deployment's
    own camoucat ``launch_options`` kwargs -- ``locale``, ``addons``,
    ``webgl_config``, ``firefox_user_prefs``, ``screen``, ... -- win over
    everything except the code-owned identity/security keys."""
    global _PARAMS_OVERRIDE_WARNED  # pylint: disable=global-statement
    params = browser_config.params()
    dropped = sorted(_CODE_OWNED_KEYS & params.keys())
    if dropped and not _PARAMS_OVERRIDE_WARNED:
        _PARAMS_OVERRIDE_WARNED = True
        logger.warning(
            "zjsearch.browser.params tries to override code-owned launch"
            " key(s) %s -- dropped (these pins keep the claimed identity"
            " coherent); reconcile the settings block",
            dropped,
        )
    params_config = params.get("config")
    launch_kwargs.update({k: v for k, v in params.items() if k not in _CODE_OWNED_KEYS and k != "config"})
    # a params ``config`` dict (CAMOU_CONFIG properties) MERGES over the
    # code-built one instead of replacing it -- the shallow update above
    # would silently drop the trust bundle's ``certificatePaths``; the
    # deployment's own keys win on collisions
    if isinstance(params_config, dict):
        merged = dict(launch_kwargs.get("config") or {})
        merged.update(params_config)
        launch_kwargs["config"] = merged


def _kill_stale_holders(profile: str) -> None:
    """One launch-failure self-heal: a previous instance's browser may
    still live and hold the persistent profile's lock (a hard worker
    exit skips the atexit close -- granian's workers do).  Kill the
    camoucat processes whose command line carries THIS profile path --
    scoped to the exact directory, nothing else -- and give the OS a
    moment.  Best effort on every platform (no pkill = the error hint
    stands).  Runs OFF the shared loop (the caller awaits it in a
    thread): the pkill + settle would otherwise freeze every other
    network caller for ~2s."""
    try:
        subprocess.run(["pkill", "-f", f"(camoucat|camoufox).*{profile}"], check=False, timeout=5)  # noqa: S603, S607
        time.sleep(1.0)
    except Exception:  # pylint: disable=broad-except
        pass


async def _kill_stale_holders_async(profile: str) -> None:
    await asyncio.to_thread(_kill_stale_holders, profile)


async def _adopt_popup(page: t.Any, account: str) -> None:
    """Pull a context-level popup into the session's tab set (the click
    path's own pull-in, applied to popups that arrive outside a click):
    viewport wiring, the download capture and an ACTIVATED switch (a
    script that opened a window wants to be seen -- its outline rides
    the next action).  The account rides the closure (this handler runs
    in a loop task with no caller context): the popup joins ITS OWN
    account's session namespace.  Best-effort: an adopt failure just
    logs."""
    try:
        # pylint: disable=import-outside-toplevel
        from searx.zjsearch.ai.browser import session

        await session.adopt_page(page, account)
    except Exception:  # pylint: disable=broad-except
        logger.warning("zjsearch browser: popup adopt failed", exc_info=True)


async def _launch(account: str) -> "BrowserContext":
    from camoucat.addons import DefaultAddons  # pylint: disable=import-outside-toplevel
    from camoucat.async_api import AsyncNewBrowser  # pylint: disable=import-outside-toplevel

    _raise_fdlimit()
    pw = await _playwright()
    profile = browser_config.profile_dir(account)
    try:
        os.makedirs(profile, exist_ok=True)
    except OSError as exc:
        raise browser_config.RenderError(
            f"the built-in browser's profile directory is unusable: {profile} ({exc})"
        ) from exc
    # the identity OS is the HOST's own (camoucat's default since camoucore
    # 0.10): a standard build renders as this machine does, and asking
    # for another OS -- the former `os: "windows"` pin -- raises
    # UnsupportedOSSpoof unless the caller accepts a fingerprint a page
    # can measure as foreign.  The image is Linux, so its identity is,
    # and the Dockerfile's font trim (trim_fonts linux) drops the other
    # OSes' exclusive font groups (~850 MB) on exactly that -- move the
    # two together
    launch_kwargs: dict[str, t.Any] = {
        "persistent_context": True,
        "user_data_dir": profile,
        "headless": {
            "headed": False,
            "virtual": "virtual",
            "virtual-gpu": "virtual-gpu",
        }.get(browser_config.mode(), True),
        "window": WINDOW,
        "block_webrtc": True,
        # humanized cursor trajectories for every playwright click/scroll --
        # inert for the reader's pure reads, load-bearing the moment the
        # login stage starts touching pages
        "humanize": True,
        # cert failures (expired/self-signed, TLS-intercepting corporate
        # proxies) are dead reads on the long-tail pages the reader exists
        # for -- accepted by default; zjsearch.browser.params restores
        # strict validation (params merge last over these launch kwargs).
        # STRICT VALIDATION IS THE DEPLOYMENT'S CALL, NOT OURS: every
        # programmatic external-trust lane measured dead on camoufox-era builds
        # 159.0-beta.43 (2026-11-24, see the AGENTS.md debugging note) --
        # there is no verified trust source to enforce against, so the
        # default stays accept-all until one lands.
        "ignore_https_errors": True,
    }
    if browser_config.proxy() is not None:
        launch_kwargs["proxy"] = browser_config.proxy()
        if browser_config.geoip():
            # the fingerprint must agree with the proxy exit's locale,
            # timezone and geolocation -- camoucat warns about exactly
            # this leak when a proxy rides without geoip
            launch_kwargs["geoip"] = True
    if not browser_config.adblock():
        launch_kwargs["exclude_addons"] = [DefaultAddons.UBO]
    _merge_params(launch_kwargs)
    try:
        # THE LAUNCH CEILING: a launch whose geoip lookup dies (ip-api's
        # free tier is 45 req/min PER EXIT IP -- a shared proxy exit
        # exhausts it and the lookup's retry ladder just HANGS, observed
        # live: the exact launch that errors in seconds with a bare
        # kwarg set never returns once the addon set rides along) must
        # fail into the renderer's honest error instead of wedging the
        # read queue forever.  A warmed launch costs ~10s; the install
        # prefetch keeps a cold one in the same range -- 3 minutes is
        # headroom, not a guess.
        context = await asyncio.wait_for(AsyncNewBrowser(pw, **launch_kwargs), timeout=180.0)
    except Exception as exc:  # pylint: disable=broad-except
        # the driver may be the poisoned party (a dead transport fails
        # every launch the same way): stop it -- the retry below starts a
        # FRESH one
        await _drop_playwright()
        pw = await _playwright()
        retried = False
        if "failed to launch" in str(exc).lower():
            # the classic cause after an unclean restart: the previous
            # instance's browser process still lives and holds the
            # persistent profile's lock -- clean it and retry ONCE
            await _kill_stale_holders_async(profile)
            try:
                context = await AsyncNewBrowser(pw, **launch_kwargs)
                retried = True
                logger.warning(
                    "zjsearch browser: a stale process held the profile lock and was"
                    " killed -- the launch retry succeeded (profile %s)",
                    profile,
                )
            except Exception as exc2:  # pylint: disable=broad-except
                exc = exc2
        if not retried:
            raise browser_config.RenderError(
                f"the built-in browser could not launch ({_brief(exc)}) --"
                " install it with `python -m searx.zjsearch.ai.browser.install`;"
                " a previous instance's browser process may also still hold the"
                " profile lock -- stop it (pkill -f Camoucat) or point"
                " zjsearch.browser.profile elsewhere"
            ) from exc
    await context.route("**/*", gate.gate)
    # the ORPHANED TEMP sweep: one pass per launch over the process
    # tempdir --
    # - ``zjs-dl-*``: a captured download never read back (only the read
    #   deletes it) -- kept: anything younger than 6h, a run's read-back
    #   may legitimately lag its capture;
    # - ``playwright-artifacts-*``: the node driver's per-launch artifact
    #   dir (download staging / traces / crash dumps -- EMPTY on every
    #   pure-read launch).  Playwright removes it on graceful close, but
    #   a killed granian worker (deploy, crash, OOM) never runs that
    #   path, so every hard restart leaks one dir per hosted context.
    #   They hold nothing our reads need, so anything older than 24h
    #   goes (a LIVE context's dir could share the old mtime -- it is
    #   only touched on artifact writes -- and a deleted staging dir
    #   just fails that download until the relaunch; the 30-min idle
    #   sweep keeps real contexts from ever aging that far).
    try:
        import tempfile  # pylint: disable=import-outside-toplevel
        import shutil  # pylint: disable=import-outside-toplevel

        tmp = tempfile.gettempdir()
        cutoff = time.time() - 6 * 3600
        artifacts_cutoff = time.time() - 24 * 3600
        for entry in os.listdir(tmp):
            path = os.path.join(tmp, entry)
            try:
                if entry.startswith("zjs-dl-") and os.path.getmtime(path) < cutoff:
                    os.unlink(path)
                elif entry.startswith("playwright-artifacts-") and os.path.isdir(path):
                    if os.path.getmtime(path) < artifacts_cutoff:
                        shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass
    except OSError:
        pass
    # the CONTEXT-LEVEL popup net: a page opened by anything OTHER than a
    # click on a target=_blank link (a window.open during a load, a
    # redirect script) used to spawn an untracked page -- invisible to
    # the tab strip, rendering (and downloading) with no settlement.  It
    # joins the session's tab set with the same wiring the click path
    # applies, activated (a script that opened a window wants to BE seen).
    # The owner account rides the closure (loop tasks carry no caller
    # contextvar).
    context.on(
        "page",
        lambda page: asyncio.get_running_loop().create_task(_adopt_popup(page, account)),
    )
    _register_shutdown()
    logger.info(
        "zjsearch browser: launched (camoucat, %s, adblock %s, profile %s)",
        browser_config.mode(),
        browser_config.adblock(),
        profile,
    )
    return context


_SHUTDOWN_REGISTERED = False


def _register_shutdown() -> None:
    """The atexit hook (registered once, at the first successful launch):
    close EVERY account's persistent context so no camoucat process
    outlives the server -- an orphaned browser locks the profile and
    every later launch fails until someone kills it by hand."""
    global _SHUTDOWN_REGISTERED  # pylint: disable=global-statement
    if _SHUTDOWN_REGISTERED:
        return
    _SHUTDOWN_REGISTERED = True

    def _shutdown() -> None:
        contexts = dict(_state.get("contexts") or {})
        for _account, context in contexts.items():
            try:
                asyncio.run_coroutine_threadsafe(context.close(), get_loop()).result(timeout=5)
            except Exception:  # pylint: disable=broad-except
                logger.warning("zjsearch browser: the shutdown close failed -- the process may linger")
        if contexts:
            logger.info("zjsearch browser: closed %d context(s) at shutdown", len(contexts))
        # the ONE driver dies last: its node subprocess outlives nothing
        pw = _state.get("pw")
        if pw is not None:
            try:
                asyncio.run_coroutine_threadsafe(pw.stop(), get_loop()).result(timeout=10)
            except Exception:  # pylint: disable=broad-except
                logger.warning("zjsearch browser: the driver stop failed -- the node process may linger")

    atexit.register(_shutdown)


async def _close_account(account: str, context: "BrowserContext") -> bool:
    """Close one account's context, guarding against a concurrent
    relaunch: the dict slot must still hold THIS context and no page may
    have opened since the sweep scanned (both re-checked at close time --
    the self-heal path covers anything that slips past).  ``False`` when
    the close was refused (the context is no longer idle-clean)."""
    contexts = _state.setdefault("contexts", {})
    if contexts.get(account) is not context:
        return False
    if context.pages:
        return False
    contexts.pop(account, None)
    _state.setdefault("last_used", {}).pop(account, None)
    try:
        await context.close()
        logger.info("zjsearch browser: closed the idle context %s", browser_config.profile_dir(account))
    except Exception:  # pylint: disable=broad-except
        logger.warning("zjsearch browser: closing an idle context failed -- forgotten anyway", exc_info=True)
    return True


async def _evict_for_launch(account: str) -> None:
    """The context CAP (``zjsearch.browser.max_contexts``, default 2): one
    live Firefox per account that ever browsed cannot all stay warm --
    before a launch past the cap the least-recently-used context WITHOUT
    live pages is closed (the profile survives on disk).  Contexts
    carrying live pages are NEVER evicted: the cap bounds sequential
    readers' memory, it does not kill an active browse session.  The
    30-minute idle sweep stays the fallback for the no-launch case."""
    cap = browser_config.max_contexts()
    contexts = _state.get("contexts") or {}
    last_used = _state.get("last_used") or {}
    while sum(1 for other in contexts if other != account) >= cap:
        candidates = [(acct, ctx) for acct, ctx in contexts.items() if acct != account and not ctx.pages]
        if not candidates:
            logger.info(
                "zjsearch browser: all %d live context(s) carry pages -- launching over the cap",
                len(contexts),
            )
            return
        victim_account, victim_context = min(candidates, key=lambda item: last_used.get(item[0], 0.0))
        logger.info("zjsearch browser: evicting the idle context %s (the context cap)", victim_account)
        if not await _close_account(victim_account, victim_context):
            return  # the victim grew pages between the scan and the close -- stop here


async def _sweep_idle() -> None:
    """Close every account's idle context (no live pages, past the TTL).
    Runs as a fire-and-forget task off ``_context`` -- a close takes
    seconds and must never delay the caller's action."""
    contexts = _state.get("contexts") or {}
    last_used = _state.get("last_used") or {}
    now = time.monotonic()
    for account, context in list(contexts.items()):
        if context.pages:
            continue
        if now - last_used.get(account, now) <= _CONTEXT_IDLE_TTL_S:
            continue
        await _close_account(account, context)


async def _context(account: str) -> "BrowserContext":
    contexts = _state.setdefault("contexts", {})
    _state.setdefault("last_used", {})[account] = time.monotonic()
    context = contexts.get(account)
    if context is None:
        await _evict_for_launch(account)
        context = await _launch(account)
        contexts[account] = context
    # the idle sweep rides every touch: only a candidate past its TTL
    # spawns the closer task (a dict scan costs nothing)
    _last_used = _state["last_used"]
    if any(
        acct != account
        and not ctx.pages
        and time.monotonic() - _last_used.get(acct, time.monotonic()) > _CONTEXT_IDLE_TTL_S
        for acct, ctx in contexts.items()
    ):
        asyncio.get_running_loop().create_task(_sweep_idle())
    return context


def drop_context(account: str | None = None) -> None:
    """Forget the cached context (the browser died mid-run): the next
    read or session action relaunches instead of failing forever with
    the same "closed" error.  ``account`` defaults to the CALLER's
    (a worker thread's bound identity); safe from any thread (dict pop)."""
    if account is None:
        from searx.zjsearch.auth import service as auth_service  # pylint: disable=import-outside-toplevel,cyclic-import

        account = auth_service.current_account()
    contexts = _state.get("contexts")
    if contexts:
        contexts.pop(account, None)


def _brief(exc: BaseException) -> str:
    return " ".join(str(exc).split())[:200] or type(exc).__name__


async def _stabilize(page: "Page") -> None:
    """Wait for the DOCUMENT to go quiet -- "load complete" as an
    extraction-readiness predicate, not a moment the ``load`` event
    names.  The event fires on bot-challenge shells and mid-hydration
    apps alike; what the reader needs is a document that has stopped
    moving: no main-frame navigation (the challenge clearance reloads
    the page), no in-flight requests, no DOM mutations -- each for its
    small quiet window, ALL bounded by the stability budget.  At the
    deadline the capture happens anyway: today's fixed-timing behavior
    is the floor of this wait, never its ceiling."""
    state = {"last_nav": time.monotonic(), "pending": 0, "last_net": time.monotonic()}

    def on_nav(frame) -> None:
        if frame is page.main_frame:
            state["last_nav"] = time.monotonic()

    def on_request(_req) -> None:
        state["pending"] += 1
        state["last_net"] = time.monotonic()

    def on_settled(_r) -> None:
        state["pending"] = max(0, state["pending"] - 1)
        state["last_net"] = time.monotonic()

    page.on("framenavigated", on_nav)
    page.on("request", on_request)
    page.on("requestfinished", on_settled)
    page.on("requestfailed", on_settled)
    deadline = time.monotonic() + browser_config.stabilize_budget_s()
    while time.monotonic() < deadline:
        await page.wait_for_timeout(_STABILIZE_POLL_S)
        now = time.monotonic()
        try:
            mut_ms = await page.evaluate("window.__zjsMut || 0")
        except Exception:  # pylint: disable=broad-except
            continue  # a navigation tore the execution context down -- not quiet
        dom_quiet = mut_ms == 0 or (time.time() * 1000 - mut_ms) >= _DOM_QUIET_S * 1000
        if (
            now - state["last_nav"] >= _NAV_QUIET_S
            and state["pending"] == 0
            and now - state["last_net"] >= _NET_QUIET_S
            and dom_quiet
        ):
            return


def normal_viewport(width: t.Any = None, height: t.Any = None) -> tuple[int, int] | None:
    """The caller's requested viewport as a clamped ``(width, height)``
    tuple -- ``None`` when nothing was requested; non-integers read as
    not-requested.  The ONE bounds definition (``VIEWPORT_BOUNDS``)
    behind the session's ``viewport`` action."""
    try:
        if width is None and height is None:
            return None
        w, h = int(width), int(height)
    except (TypeError, ValueError):
        return None
    lo, hi = VIEWPORT_BOUNDS
    return (max(lo, min(w, hi)), max(lo, min(h, hi)))


async def _read_on(context: "BrowserContext", url: str) -> str:
    semaphore = _state.get("pages")
    if semaphore is None:
        semaphore = asyncio.Semaphore(browser_config.max_pages())
        _state["pages"] = semaphore
    async with semaphore:
        page = await context.new_page()
        await page.set_viewport_size({"width": WINDOW[0], "height": WINDOW[1]})
        try:
            # the stability observer must precede goto: it has to cover
            # the first document AND every reload the page performs
            await page.add_init_script(_MUTATION_INIT)
            try:
                await page.goto(url, wait_until="load", timeout=browser_config.goto_timeout_ms())
            except Exception as exc:  # pylint: disable=broad-except
                raise browser_config.RenderError(
                    f"the built-in browser could not open this page ({_brief(exc)})"
                ) from exc
            await _stabilize(page)
            await page.wait_for_timeout(browser_config.settle_ms())
            # the browser's own stop button: cut the stragglers (hung
            # trackers, slow media) once the document had its hydration
            # beat -- the parsed DOM stays, the fetch queue dies
            try:
                await page.evaluate("window.stop()")
            except Exception:  # pylint: disable=broad-exception-caught
                pass
            html = await page.content()
        finally:
            await page.close()
    if not html.strip():
        raise browser_config.RenderError("the built-in browser rendered an empty page")
    return html


async def _read(url: str, account: str) -> str:
    try:
        return await _read_on(await _context(account), url)
    except browser_config.RenderError:
        raise
    except Exception as exc:  # pylint: disable=broad-except
        if "closed" in str(exc).lower():
            # the browser died mid-run (crash, OOM kill): a poisoned
            # context would fail every later read with the same cryptic
            # line -- drop it so the next read relaunches
            drop_context(account)
        raise browser_config.RenderError(f"the built-in browser failed: {type(exc).__name__}: {_brief(exc)}") from exc


def read_html(url: str) -> str:
    """The rendered HTML of one public URL through the built-in browser
    -- the exact seam the merged tool's read lane extracts from.  The
    caller runs on a worker thread; the render rides the CALLER's
    account context (the per-account cookie store)."""
    from searx.zjsearch.auth import service as auth_service  # pylint: disable=import-outside-toplevel,cyclic-import

    account = auth_service.current_account()
    future = asyncio.run_coroutine_threadsafe(_read(url, account), get_loop())
    try:
        return future.result(timeout=READ_TIMEOUT)
    except concurrent.futures.TimeoutError as exc:
        # the wall clock died waiting: cancel the coroutine so a hung
        # page cannot leak on the shared loop
        future.cancel()
        raise browser_config.RenderError("the built-in browser timed out reading this page") from exc
    except browser_config.RenderError:
        raise
    except Exception as exc:  # pylint: disable=broad-except
        raise browser_config.RenderError(f"the built-in browser failed: {type(exc).__name__}: {_brief(exc)}") from exc
