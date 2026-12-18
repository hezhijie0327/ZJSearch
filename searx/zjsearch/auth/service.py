# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The auth service: the account context, the session cookie and the
API-key check.

THE ACCOUNT is the store's isolation key (every table is keyed on
``(account_id, id)``; the zvec document ids are ``account:id``).  It
lives in a CONTEXTVAR that request-scoped code reads through
:py:func:`current_account` and that out-of-request executors (the run
driver thread, the projection's defer queue, the embedding/tag workers)
must CAPTURE at submit time and restore via :py:func:`run_as` -- the
discipline is documented in AGENTS.md's auth section.

Modes (``zjsearch.auth.mode``):

- ``anonymous`` (default): the whole site is one shared public account
  -- today's behaviour, byte for byte.
- ``oidc``: an OIDC provider (``zjsearch.auth.oidc``) owns sign-in; the
  session is a signed ``zjs_session`` cookie and API clients may carry
  an ``Authorization: Bearer zjsk_...`` key instead (FULL capability --
  a key acts as its owning account's login).

Everything new reads its knobs from the ``zjsearch:`` settings block,
never from an upstream key.
"""

from __future__ import annotations

import contextvars
import hashlib
import hmac
import secrets
import time
import typing as t

from searx.extended_types import sxng_request
from searx.zjsearch.ai.core import config as core_config

ANONYMOUS = "anonymous"
"""The shared public account -- the store rows' default and the whole
anonymous-mode identity."""

SESSION_COOKIE = "zjs_session"
SESSION_TTL_DAYS_DEFAULT = 7

_ACCOUNT: contextvars.ContextVar[str] = contextvars.ContextVar("zjs_account", default=ANONYMOUS)


def cfg() -> dict[str, t.Any]:
    """The ``zjsearch.auth`` settings block."""
    return core_config.zj_block("auth")


def mode() -> str:
    """The auth mode: ``anonymous`` (default) or ``oidc``.  An ``oidc``
    setting whose provider block is incomplete degrades to anonymous with
    a boot warning (the login page then 404s -- there is nothing to sign
    in with)."""
    value = str(cfg().get("mode") or "anonymous").strip().lower()
    if value == "oidc" and not oidc_ready():
        return "anonymous"
    return value


def oidc_cfg() -> dict[str, t.Any]:
    """The ``zjsearch.auth.oidc`` provider block."""
    block = cfg().get("oidc")
    return block if isinstance(block, dict) else {}


def oidc_pkce() -> bool:
    """Whether the flow sends PKCE S256 (default TRUE -- Cloudflare Zero
    Trust requires it; providers without PKCE support turn it off)."""
    return bool(oidc_cfg().get("pkce", True))


def oidc_ready() -> bool:
    """True when the OIDC block carries issuer / client_id / client_secret."""
    block = oidc_cfg()
    return all(str(block.get(key) or "").strip() for key in ("issuer", "client_id", "client_secret"))


def _secret() -> bytes:
    """The signing secret: derived from the server's ``secret_key`` (the
    same derivation family as the capability tokens)."""
    server_key = str(core_config.settings.get("server", {}).get("secret_key", ""))
    return hashlib.sha256(("zjsearch_auth_" + server_key).encode()).digest()


def current_account() -> str:
    """The account of the CURRENT execution context (request thread,
    driver thread, worker).  Always non-empty."""
    return _ACCOUNT.get() or ANONYMOUS


def capture() -> str:
    """Snapshot the current account at submit time -- to be handed to
    :py:func:`run_as` inside the background executor."""
    return current_account()


def set_account(account: str) -> None:
    """Set the account for THIS execution context (the background
    executors' first line)."""
    _ACCOUNT.set(account or ANONYMOUS)


def run_as(account: str, func: t.Callable[[], t.Any]) -> t.Any:
    """Run ``fn`` under ``account`` -- the background executors' wrapper."""
    token = _ACCOUNT.set(account or ANONYMOUS)
    try:
        return func()
    finally:
        _ACCOUNT.reset(token)


# ---------------------------------------------------------------- session


def issue_session(account: str, days: int = SESSION_TTL_DAYS_DEFAULT) -> str:
    """A signed session value ``account.exp.hmac`` for the ``zjs_session``
    cookie (stateless -- the check re-derives the signature)."""
    exp = str(int(time.time()) + days * 86_400)
    sig = hmac.new(_secret(), f"{account}.{exp}".encode(), hashlib.sha256).hexdigest()
    return f"{account}.{exp}.{sig}"


def check_session(value: str) -> str | None:
    """The account behind a session cookie value, or ``None`` when it is
    absent, expired or forged."""
    # the account may be an email (dots!) -- split from the RIGHT only
    parts = value.rsplit(".", 2)
    if len(parts) != 3:
        return None
    account, exp, sig = parts
    if not account:
        return None
    try:
        if int(exp) < time.time():
            return None
    except ValueError:
        return None
    expect = hmac.new(_secret(), f"{account}.{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        return None
    return account


def session_account() -> str | None:
    """The account of the REQUEST's session cookie (or ``None``)."""
    value = sxng_request.cookies.get(SESSION_COOKIE)
    return check_session(value) if value else None


# ---------------------------------------------------------------- api keys


def new_api_key() -> str:
    """A fresh bearer key (``zjsk_<43 url-safe chars>``) -- the caller
    stores only its sha256."""
    return "zjsk_" + secrets.token_urlsafe(32)


def key_hash(key: str) -> str:
    """The lookup hash of a bearer key."""
    return hashlib.sha256(key.encode()).hexdigest()


def api_key_account(key: str) -> str | None:
    """The owning account of a bearer key, or ``None`` (unknown, revoked)."""
    from searx.zjsearch.store.core import db  # pylint: disable=import-outside-toplevel

    try:
        digest = key_hash(key)
        now = time.time() * 1000
        # the SELECT rides the lock-free reader: a bearer request used to
        # take the process-wide WRITE lock just to look itself up and stamp
        # last_used (all key-authenticated traffic serialized behind it);
        # an expired key fails the lookup like a revoked one
        row = db.read_one(
            "SELECT account_id, last_used FROM api_keys WHERE key_hash = ? AND revoked = 0"
            " AND (expires_at IS NULL OR expires_at > ?)",
            (digest, now),
        )
        if row is None:
            return None
        # a key minted while the deployment ran anonymous belongs to the
        # SHARED account: after a switch to oidc it must not authenticate
        # anyone (it would bypass the login round trip)
        if str(row[0]) == ANONYMOUS:
            return None
        # last_used is bookkeeping: stamp it at most once a minute per key
        # (a hot key-authenticated client no longer takes the write lock
        # on every request)
        if now - float(row[1] or 0) > 60_000:
            with db.write_tx() as conn:
                conn.execute("UPDATE api_keys SET last_used = ? WHERE key_hash = ?", (now, digest))
        return str(row[0])
    except Exception:  # pylint: disable=broad-exception-caught
        return None


def admins() -> list[str]:
    """The admin account identities (``zjsearch.auth.admins`` -- the IdP
    subjects/emails, case-insensitive).  Two roles only: user and admin
    -- an admin sees every account's storage footprint in the "me"
    drawer and can wipe any account's data."""
    raw = cfg().get("admins")
    if not isinstance(raw, list):
        return []
    return [str(item).strip().lower() for item in raw if str(item).strip()]


def is_admin(account: str) -> bool:
    """Whether ``account`` carries the admin role (anonymous mode has no
    roles -- a public shared account is never an admin)."""
    if mode() != "oidc":
        return False
    return account.strip().lower() in admins()


def bearer_account() -> str | None:
    """The account of the REQUEST's ``Authorization: Bearer`` key (or
    ``None``)."""
    header = sxng_request.headers.get("Authorization") or ""
    if not header.startswith("Bearer zjsk_"):
        return None
    return api_key_account(header.removeprefix("Bearer ").strip())


# ---------------------------------------------------------------- resolution


def request_account() -> str | None:
    """The account behind the CURRENT request: the session cookie first,
    then the bearer key.  ``None`` unauthenticated (anonymous mode never
    asks)."""
    account = session_account()
    if account:
        return account
    return bearer_account()


def authenticated() -> bool:
    """Whether the request carries a usable credential.  In anonymous
    mode everything is authenticated by definition."""
    if mode() == "anonymous":
        return True
    return request_account() is not None


def bind_request_account() -> None:
    """Bind the request's account into the contextvar (the auth
    before_request's only real work; anonymous mode binds the shared
    account)."""
    if mode() == "anonymous":
        _ACCOUNT.set(ANONYMOUS)
        return
    _ACCOUNT.set(request_account() or ANONYMOUS)


def oauth_state_secret() -> bytes:
    """The signing secret for the OIDC ``state``/``nonce`` values."""
    return hmac.new(_secret(), b"oidc-state", hashlib.sha256).digest()
