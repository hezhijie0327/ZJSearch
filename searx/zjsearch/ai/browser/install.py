# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Build-time installer for the built-in browser's Camoucat build
(formerly Camoufox -- the project rebranded; the package, the CLI and the
bundled executable all answer to camoucat now, the cache dir keeps the
old camoufox name for install compatibility).

The ``camoucat`` PACKAGE is an ordinary requirements.txt dependency;
this module downloads the BROWSER it drives (the anti-detect Firefox
build, ~1.3 GB compressed / ~2.4 GB extracted).  One entry, two audiences:

- dev workstation::

      ./local/py3/bin/python -m searx.zjsearch.ai.browser.install

- Docker image build -- run the same module in the BUILDER stage with
  ``XDG_CACHE_HOME`` pinned (Camoucat installs into
  ``$XDG_CACHE_HOME/camoufox``); the theme's own recipe is
  ``client/zjsearch/Dockerfile`` (installer + font-group trimmer in
  one build stage, the runtime library set in the dist stage).

``$XDG_CACHE_HOME`` decides WHERE the bundle lands; whatever is set at
install time must be set at run time too.  The CHANNEL pin is written
in-process, together with camoucat's own 0.5-compat marker: the CLI
``camoucat fetch`` entry rmtree's a flag-less install dir ("Cleaning
old data...", the config.json holding the pin included) before it
resolves anything -- without the marker the pin silently reverts to
the package-paired build.  The release LISTING is read here too: the
Official repo's raw GitHub listing, ONE API call (the CLI's ``sync``
asks every configured source, the community forks included, and
downloads each release's manifest.json -- and a plain ``fetch``
re-synced on top, so one install paid two full rounds).  The selected
build is then fetched BY TAG (``camoucat fetch <version-build>``): one
more API call, no sync.  When the listing is unreachable (GitHub's
anonymous quota is 60 requests per hour per source IP), the install
falls back to the package-paired build -- zero listing, the one build
the package release was tested with.  After the browser lands, the
GeoIP databases are prefetched into the same cache as a FALLBACK leg
(``fetch`` itself provisions them, the BrowserForge model data and the
default addons; a firewalled deployment would otherwise fail its first
proxied launch).  The prefetch is fail-open (a deployment without it
works once online; the GeoIP db additionally ages on camoucat's own
re-check schedule, so the prefetch buys freshness, not permanent
independence).
"""

import os
import subprocess
import sys

CHANNEL = "official/prerelease"
"""The install tracks the camoucat channel family: the release feed moves
fast and stale builds carry fixed bugs.  The SELECTED build is computed
below (the numeric maximum across the Official repo's WHOLE listing --
camoucat's own channel model groups by the GitHub prerelease FLAG, and
the newest release often lands in the other group: beta.41 ships
is_prerelease=False while beta.40 was flagged true, so either channel
alone lags)."""

import re  # pylint: disable=wrong-import-position


def _latest_official() -> str | None:
    """The Official repo's TRUE newest release as a pin spec
    (``version-build``, e.g. "158.0.1-beta.41") -- computed HERE because
    camoucat's own channel-latest selects ``latest_per_build(...)[0]``,
    a LEXICOGRAPHIC first ("158.0-beta.40" > "158.0.1-beta.41" since
    '-' > '.'), which installs the wrong build whenever a new version
    line opens.  Read off the repo's RAW release listing (the Official
    source alone, no manifest.json round trips); ``None`` when the
    listing is unreachable or holds nothing usable (the caller falls
    back to the package-paired fetch)."""
    try:
        # pylint: disable=import-outside-toplevel
        from camoucat.pkgman import RepoConfig
        from camoucore.launcher.pkgman import github_api
    except ImportError:
        return None
    official = RepoConfig.find_by_name("official")
    if official is None:
        return None
    try:
        releases = github_api(f"repos/{official.repo}/releases")
    except Exception as exc:  # pylint: disable=broad-except
        print(f"warning: the Official release listing failed ({exc})", file=sys.stderr)
        return None

    pattern = official.build_pattern()
    versions = []
    for release in releases:
        for asset in release.get("assets", []):
            match = pattern.fullmatch(asset.get("name") or "")
            if match:
                versions.append(
                    {
                        "version": match["version"],
                        "build": match["build"],
                        "asset_updated_at": asset.get("updated_at"),
                    }
                )
    if not versions:
        return None

    def key(v: dict) -> tuple:
        try:
            base = tuple(int(part) for part in str(v.get("version") or "0").split("."))
        except ValueError:
            base = (0,)
        try:
            build_tail = int(str(v.get("build") or "0").rsplit(".", 1)[-1])
        except ValueError:
            build_tail = 0
        return (base, build_tail, str(v.get("asset_updated_at") or ""))

    best = max(versions, key=key)
    return f"{best['version']}-{best['build']}"


def _fetch_once(version: str | None = None) -> int:
    """One CLI fetch of ``version`` (a ``version-build`` the CLI resolves
    through its release tag) or, with none, of the package-paired build;
    a prerelease selection triggers an interactive confirm -- a
    non-interactive install answers it through stdin (non-prerelease
    builds never read it)."""
    spec = [version] if version else []
    return subprocess.run(
        [sys.executable, "-m", "camoucat", "fetch", *spec, *sys.argv[1:]],
        input='y\n',
        text=True,
        check=False,
    ).returncode


def main() -> int:
    from searx.zjsearch.ai.browser.config import engine_missing  # pylint: disable=import-outside-toplevel

    missing = engine_missing()
    if missing is not None:
        print(f"error: the {missing} package is not installed in this environment", file=sys.stderr)
        print("       (pip install camoucat)", file=sys.stderr)
        return 1
    target = os.environ.get("XDG_CACHE_HOME")
    if target:
        print(f"zjsearch browser: downloading the Camoucat build into {target}/camoufox")
        print("(keep XDG_CACHE_HOME set at run time to the same path)")
    else:
        print("zjsearch browser: downloading the Camoucat build into the")
        print("user cache (set XDG_CACHE_HOME to relocate)")
    from camoucat.multiversion import (  # pylint: disable=import-outside-toplevel
        COMPAT_FLAG,
        load_config,
        save_config,
    )
    from camoucat.pkgman import INSTALL_DIR  # pylint: disable=import-outside-toplevel

    # the CHANNEL pin lives IN-PROCESS, written BEFORE the CLI fetch: the
    # fetch entry rmtree's a flag-less INSTALL_DIR ("Cleaning old
    # data...", the config.json holding the pin included) and silently
    # reverts to the package-paired build.  The 0.5-compat marker (this
    # dir's data is already 0.5-shaped: a config file) defuses that wipe.
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    cfg["channel"] = CHANNEL
    cfg.pop("pinned", None)
    cfg.pop("pinned_sha", None)
    # an EXPLICIT active_version overrides channel-latest at launch (it
    # reads as the user's own choice) -- drop it so every install resolves
    # the channel's CURRENT latest: the next cycle's newest prerelease
    # (beta.42, beta.43, ...) is picked up by re-running this installer,
    # never stuck on the cycle the cache was written in (the
    # beta.40-stuck-while-41-was-latest lesson).
    cfg.pop("active_version", None)
    save_config(cfg)
    COMPAT_FLAG.touch()

    latest = _latest_official()
    if latest is None:
        print(
            "zjsearch browser: no release listing resolved -- installing the package-paired build",
            file=sys.stderr,
        )
        # the paired build resolves through camoucat's own package pin,
        # which the explicit channel above switches off -- withdraw it
        cfg.pop("channel", None)
        save_config(cfg)
        result = _fetch_once()
    else:
        print(f"zjsearch browser: selected the numeric latest {latest}")
        result = _fetch_once(latest)
    if result != 0:
        return result
    try:
        from camoucat.pkgman import installed_verstr  # pylint: disable=import-outside-toplevel

        print(f"zjsearch browser: installed {installed_verstr()}")
    except Exception as exc:  # pylint: disable=broad-except
        print(
            f"error: no browser bundle is active after the fetch ({exc}) --" " rerun the install",
            file=sys.stderr,
        )
        return 1
    _prefetch_launch_payloads()
    return 0


def _prefetch_launch_payloads() -> None:
    """The launch-time downloads beyond the browser itself: the GeoIP
    databases (read whenever a proxy ride turns ``geoip`` on -- the
    default ``download_mmdb()`` source IS the launch path's source) and
    uBlock Origin (the default adblock addon; camoucat skips a cached
    copy on the manifest check).  camoucat's own fetch command ends by
    provisioning them all (``download_mmdb`` + addons + the BrowserForge
    model data after the browser lands), so this is the FALLBACK leg:
    ``download_mmdb`` has no freshness check (it always re-downloads),
    the geoip call gates on ``needs_update()`` -- fresh-from-fetch costs
    nothing here, a missing/stale database still prefetches.  Fail-open:
    a deployment whose prefetch failed works once online."""
    try:
        from camoucore.geolocation import download_mmdb, needs_update  # pylint: disable=import-outside-toplevel

        if needs_update():
            download_mmdb()
            print("zjsearch browser: geoip databases in place")
        else:
            print("zjsearch browser: geoip databases already fresh (fetched with the browser)")
    except Exception as exc:  # pylint: disable=broad-except
        print(
            f"warning: the geoip prefetch failed ({exc}); first launch with a proxy fetches them",
            file=sys.stderr,
        )
    # uBlock Origin needs NO prefetch since the bundled-addons releases:
    # 0.5.9's builds ship it inside the build dir (addons.get_addon_path
    # reads it from there at launch) -- the old maybe_download_addons
    # call removed with that API.


if __name__ == "__main__":
    sys.exit(main())
