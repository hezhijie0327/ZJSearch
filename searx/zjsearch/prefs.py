# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Per-account preferences in the server store.

The upstream ``Preferences`` machinery is used AS IS: every request still
builds its object from cookies and the save path still answers with
``Set-Cookie``.  This module moves the DOCUMENT behind that machinery into
the store, and the theme's own API writes it directly:

- read -- the account's stored document is parsed ON TOP of the cookies
  (this hook registers after the upstream ``pre_request``, so the store
  wins).  ``oidc`` mode only: the anonymous deployment shares ONE account,
  so its preferences stay plain cookies.
- write -- the preferences view's ``Set-Cookie`` names are harvested into
  the store and STRIPPED from the response (no preference cookie ever
  leaves the server).  The client-owned ``simple_style`` theme cookie and
  the session cookies are never harvested.
- API -- ``GET | PATCH | DELETE /api/v1/preferences``.

THE UI LANGUAGE IS NOT A DEPLOYMENT SETTING: the instance ships en and
zh-CN, so :func:`ui_locale` resolves the boot payload's locale from the
explicit ``ui_locale`` choice, else the browser's ``Accept-Language`` --
``ui.default_locale`` from the settings file is never consulted.
"""

from __future__ import annotations

import json
import logging
import time

import flask
from searx.extended_types import sxng_request

from searx.zjsearch import apikit
from searx.zjsearch.auth import service as auth_service

logger = logging.getLogger(__name__)

# keys the harvest NEVER persists: ``locale`` is superseded by ui_locale
# (the deployment default must not leak in), ``simple_style`` is the
# client-written theme cookie (the server paints the first frame from it)
EXCLUDED = {"locale", "simple_style"}

# the engine/plugin/token cookies the upstream BooleanChoices + SetSetting
# write beside the key-value settings (Preferences.save)
EXTRA = {"disabled_engines", "enabled_engines", "disabled_plugins", "enabled_plugins", "tokens"}

UI_LOCALES = ("en", "zh-CN")


def _store():
    """The store module when it is configured, else None (the deployment
    runs cookie-only preferences then -- today's anonymous behaviour)."""
    from searx.zjsearch.store import config  # pylint: disable=import-outside-toplevel

    if not config.configured():
        return None
    from searx.zjsearch.store.core import db  # pylint: disable=import-outside-toplevel

    return db


def _per_account() -> bool:
    """Preferences are per ACCOUNT only where accounts exist: the anonymous
    deployment shares one public account, so a shared document would leak
    one visitor's settings onto every other visitor."""
    return auth_service.mode() == "oidc"


def _account() -> str:
    return auth_service.current_account()


def load(account: str | None = None) -> dict[str, str]:
    db = _store()
    if db is None:
        return {}
    row = db.read_one("SELECT data FROM prefs WHERE account_id = ?", (account or _account(),))
    if row is None:
        return {}
    try:
        doc = json.loads(row["data"])
    except (TypeError, ValueError):
        return {}
    return {str(k): str(v) for k, v in doc.items()} if isinstance(doc, dict) else {}


def store(account: str | None, doc: dict[str, str]) -> None:
    db = _store()
    if db is None or not _per_account():
        return
    owner = account or _account()
    with db.write_tx() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO prefs (account_id, data, updated) VALUES (?, ?, ?)",
            (owner, json.dumps(doc, ensure_ascii=False, separators=(",", ":")), time.time()),
        )


def clear(account: str | None = None) -> None:
    db = _store()
    if db is None or not _per_account():
        return
    with db.write_tx() as conn:
        conn.execute("DELETE FROM prefs WHERE account_id = ?", (account or _account(),))


def _harvestable() -> set[str]:
    prefs = getattr(sxng_request, "preferences", None)
    names = set(prefs.key_value_settings.keys()) if prefs is not None else set()
    return (names - EXCLUDED) | EXTRA


def _cookie_name(header: str) -> str:
    return header.split("=", 1)[0].strip()


def _cookie_value(header: str) -> str:
    return header.split("=", 1)[1].split(";", 1)[0].strip() if "=" in header else ""


def _document_from(response: flask.Response, names: set[str]) -> dict[str, str]:
    """The cookie-shaped preference document a response carries (the
    upstream serializer's own output, so ``parse_dict`` reads it back)."""
    doc: dict[str, str] = {}
    for header in response.headers.getlist("Set-Cookie"):
        if _cookie_name(header) in names:
            doc[_cookie_name(header)] = _cookie_value(header)
    return doc


def _strip_pref_cookies(response: flask.Response, names: set[str]) -> None:
    headers = [h for h in response.headers.getlist("Set-Cookie") if _cookie_name(h) not in names]
    del response.headers["Set-Cookie"]
    for header in headers:
        response.headers.add("Set-Cookie", header)


def apply_to_request() -> None:
    """The read hook: the stored document lands ON TOP of the cookies."""
    if not _per_account() or _store() is None:
        return
    doc = load()
    sxng_request.zjs_prefs = doc  # type: ignore[attr-defined]
    if not doc:
        return
    try:
        sxng_request.preferences.parse_dict({k: v for k, v in doc.items() if k != "ui_locale"})
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch prefs: stored document rejected: %s", err)


def _harvest(response: flask.Response) -> flask.Response:
    """The write hook: the preferences view's cookies become the account's
    document and never reach the browser."""
    if not _per_account() or _store() is None or sxng_request.path != "/preferences":
        return response
    names = _harvestable()
    harvested = _document_from(response, names)
    if not harvested:
        return response
    doc = load()
    doc.update(harvested)
    store(None, doc)
    sxng_request.zjs_prefs = doc  # type: ignore[attr-defined]
    _strip_pref_cookies(response, names)
    return response


def ui_locale() -> str:
    """The boot payload's UI locale: the explicit choice, else the browser.
    The deployment settings never take part (the instance ships en/zh-CN)."""
    doc = getattr(sxng_request, "zjs_prefs", None)
    if doc is None:
        # only an ACCOUNT has a document to read; the anonymous deployment's
        # channel is the client cookie (a shared row would leak across users)
        doc = load() if _per_account() else {}
    chosen = str(doc.get("ui_locale") or sxng_request.cookies.get("ui_locale") or "")
    if chosen in UI_LOCALES:
        return chosen
    best = sxng_request.accept_languages.best_match(["zh-CN", "zh", "en"]) or "en"
    return "zh-CN" if best.lower().startswith("zh") and "hant" not in best.lower() else "en"


def _api_get() -> flask.Response:
    """``GET /api/v1/preferences`` -- the preferences FORM's payload (the
    catalogue: engines, plugins, locales, the current values) plus the
    account document and the resolved UI locale.  The drawer renders this
    object exactly like the page-data it used to scrape from the retired
    HTML shell."""
    if sxng_request.args.get("preferences"):
        # the old form's import lane is a WRITE: it must not ride a GET
        return apikit.json({"error": "use PATCH with the preferences blob"}, 422)
    import searx.webapp as upstream  # pylint: disable=import-outside-toplevel

    from searx.zjsearch.page_payload import payload_of  # pylint: disable=import-outside-toplevel

    payload = payload_of(upstream.preferences)
    # the cookie jar is BROWSER state, not a preferences document: the
    # upstream payload carries it for the HTML page's cookie list, and it
    # includes the session cookie -- never echo it to an API caller
    payload.pop("cookies", None)
    payload["ui_locale"] = ui_locale()
    payload["prefs"] = dict(load()) if _per_account() else {}
    return apikit.json(payload)


def _api_patch() -> flask.Response:
    """An incremental preference write (the header's language choice, the
    preferences form's own saves).  ``ui_locale`` is ours; every other key
    rides the upstream cookie grammar through ``parse_dict``."""
    payload = sxng_request.get_json(silent=True) or {}
    prefs = sxng_request.preferences
    chosen = str(payload.pop("ui_locale", "") or "")
    blob = str(payload.pop("preferences", "") or "")
    values = {str(k): str(v) for k, v in payload.items() if isinstance(v, (str, int, float, bool))}
    if blob:
        # the export/import round trip: the compressed preference blob the
        # old form accepted as ``preferences=`` (upstream's own decoder)
        try:
            prefs.parse_encoded_data(blob)
        except Exception:  # pylint: disable=broad-exception-caught
            return apikit.json({"error": "unreadable preferences blob"}, 422)
    if values:
        try:
            # the preferences FORM speaks the table-wide grammar (absent
            # booleans are false, engine_/plugin_/category_ keys carry the
            # changed sets); an API caller speaks the cookie grammar.  One
            # route, the payload's shape picks the parser.
            if any(key.startswith(("engine_", "plugin_", "category_")) for key in values):
                prefs.parse_form(values)
            else:
                prefs.parse_dict(values)
        except Exception:  # pylint: disable=broad-exception-caught
            return apikit.json({"error": "invalid preferences"}, 422)
    if chosen and chosen not in UI_LOCALES:
        return apikit.json({"error": "ui_locale must be en|zh-CN"}, 422)
    if not _per_account():
        # cookie deployments: answer the SAME Set-Cookie the upstream
        # form save writes (plus the language choice) -- the next request
        # parses them exactly like /preferences' own save
        resp = apikit.json({"ok": True, "ui_locale": chosen or ui_locale()})
        if values:
            probe = flask.Response()
            prefs.save(probe)
            for header in probe.headers.getlist("Set-Cookie"):
                resp.headers.add("Set-Cookie", header)
        if chosen:
            resp.set_cookie("ui_locale", chosen)
        return resp
    if _store() is None:
        # an account exists but the store does not: a 2xx here would claim
        # a save that never happened
        return apikit.json({"error": "preferences store is not configured"}, 503)
    doc = load()
    if chosen:
        doc["ui_locale"] = chosen
    if values:
        probe = flask.Response()
        prefs.save(probe)
        doc.update(_document_from(probe, _harvestable()))
    store(None, doc)
    sxng_request.zjs_prefs = doc  # type: ignore[attr-defined]
    return apikit.json({"ok": True, "prefs": doc, "ui_locale": ui_locale()})


def _api_delete() -> flask.Response:
    if _per_account() and _store() is None:
        return apikit.json({"error": "preferences store is not configured"}, 503)
    clear()
    sxng_request.zjs_prefs = {}  # type: ignore[attr-defined]
    resp = apikit.json({"ok": True, "ui_locale": ui_locale()})
    if not _per_account():
        # cookie deployments: DELETE must actually drop the preference
        # cookies, not just answer ok
        for name in _harvestable():
            resp.delete_cookie(name)
    return resp


def install(app: flask.Flask) -> None:
    app.add_url_rule(apikit.rule("/preferences"), "zjs_prefs_get", _api_get, methods=["GET"])
    app.add_url_rule(apikit.rule("/preferences"), "zjs_prefs_patch", _api_patch, methods=["PATCH"])
    app.add_url_rule(apikit.rule("/preferences"), "zjs_prefs_delete", _api_delete, methods=["DELETE"])
    app.jinja_env.globals["zjs_ui_locale"] = ui_locale
    app.before_request(apply_to_request)
    app.after_request(_harvest)
