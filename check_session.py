"""Am I already signed in? — a probe for the SSO / profile / storage_state knobs.

The e2e suite cannot answer this question: a test without a session signs in
through the form, so it passes whether or not one was carried in.  This script does the opposite —
it opens the catalog and *only reports* who the browser thinks you are, using the
framework's own configuration and page objects (so what it proves is what the
tests would get, not a hand-rolled approximation).

Run it exactly like a test, with the same FW_* variables:

    python check_session.py                      # anonymous baseline
    $env:FW_USE_BROWSER_PROFILE = 'true'
    python check_session.py                      # ...persistent profile
    $env:FW_USE_STORAGE_STATE = 'true'
    python check_session.py                      # ...injected session

The address AND the app version come from ``config/environments.json``, the
same file the suite reads, via ``--env`` (default ``shopmock_v1``) — so the
probe checks the SUT the tests would hit, with the page objects of that
version.  Add --headed to watch it, --url to override just the address.

    python check_session.py --env=shopmock_v2    # the v2 app, v2 page objects

Exit codes, for a script that wraps this probe:

    0   signed in
    1   anonymous — no session was carried in
    2   the SUT answered 4xx/5xx; the verdict describes an error page, not you
    3   the catalog did not load at all (nothing listening, wrong port, a
        timeout, a TLS / certificate failure — the printed line says which)
    4   the probe failed, usually because the browser does not start with these
        settings (a wrong certificate passphrase, a missing session file, an
        unknown channel) — the printed line says why

One edge worth knowing before you branch on these: argparse also exits 2 on a
usage error, so a mistyped flag looks like an HTTP error by code alone; the
printed line tells them apart.

Configuration is read exactly as the tests read it — the repo-root ``.env`` plus
the ``FW_*`` typo sweep — so a mistyped ``FW_`` variable ends this script with
code 4 and its name, even on ``--help``, rather than letting the probe
run on defaults and report a misleading verdict.
"""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import suppress
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import Error as PlaywrightError, sync_playwright

from config.settings import assert_known_env_vars, get_settings, override_settings
from core.page_factory import PageFactory
from core.types import AppVersion, Browser
from infrastructure.browser_manager import (
    build_context_args,
    build_launch_args,
    silence_profile_prompts,
)
from pages.catalog_page import CatalogPage
from pages.components.customer_navbar import CustomerNavbar
from utils.secret import hide_secrets
import pages.versions  # imported for the side effect: registers the v1/v2 page overrides

_REPO_ROOT = Path(__file__).resolve().parent

# Enter configuration exactly the way tests/conftest.py does, and in the same
# order: .env ──load_dotenv──▶ os.environ ──env_prefix filter──▶ Settings, then
# the FW_* typo sweep before the singleton is built.
#
# Reading only real exported variables made this probe run on DEFAULTS.  A
# session configured in the repo-root ``.env`` — the documented channel, the one
# ``.env.example`` teaches by name for FW_USE_BROWSER_PROFILE / FW_USER_DATA_DIR
# / FW_USE_STORAGE_STATE — printed "browser profile: off (throw-away context)",
# reported ANONYMOUS and exited 1, while ``pytest``, reading that same file,
# launched the persistent profile and was signed in.  A probe whose whole claim
# is "what it proves is what the tests would get" cannot read a narrower
# configuration than the tests.
load_dotenv(_REPO_ROOT / ".env", encoding="utf-8-sig")  # tolerates a BOM


def main() -> int:
    assert_known_env_vars()
    get_settings()  # a wrong FW_* value ends the script here, whatever environments.json holds
    # A redirected stdout on Windows is in the console code page (cp1250,
    # cp1252), which has no box-drawing characters: the verdict banner would
    # raise UnicodeEncodeError and turn every exit code into 1 for a wrapper.
    # (A replaced stdout — a StringIO in a test — has no reconfigure.)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # Raw formatter: the module docstring carries an exit-code table, and the
    # default formatter reflows it into one paragraph — the table is the half a
    # scripting caller actually needs from --help.
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--env", default="shopmock_v1",
        help="environment key in config/environments.json (default: shopmock_v1)",
    )
    parser.add_argument(
        "--url", default=None,
        help="override the address (default: APP_URL of --env)",
    )
    parser.add_argument("--headed", action="store_true", help="show the browser")
    parser.add_argument(
        "--pause", action="store_true",
        help="keep the browser open so you can sign in by hand (profile mode)",
    )
    args = parser.parse_args()

    # The SUT address and version live in config/environments.json — the file
    # the suite reads through ``--env`` — so the probe and the tests agree about
    # WHICH app was checked and with WHICH page objects.  A hard-coded default
    # URL used to point at v2 while the version stayed 1.0, so the probe read
    # the v2 navbar with v1 selectors.  Read directly rather than importing
    # ``tests/conftest.py::load_environment``: that module patches ``expect``
    # and imports the whole suite on import, side effects a standalone probe
    # has no business triggering.
    cfg_path = _REPO_ROOT / "config" / "environments.json"
    entry: dict | None = None
    if cfg_path.exists():
        # Every way this file can be wrong ends in parser.error (exit 2), like
        # the suite's own UsageError — a traceback would exit 1, the code that
        # means "anonymous".
        try:
            environments = json.loads(cfg_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            parser.error(f"{cfg_path} is not valid JSON: {exc}")
        entry = environments.get(args.env) if isinstance(environments, dict) else None
        if not isinstance(entry, dict):
            parser.error(f"environment {args.env!r} is not in {cfg_path}")
    elif args.url is None:
        parser.error(
            f"{cfg_path} not found — copy config/environments.example.json to it, "
            f"or pass --url explicitly."
        )
    url = (args.url or (entry or {}).get("APP_URL") or "").strip()
    if not url:
        parser.error(f"environment {args.env!r} has no APP_URL in {cfg_path}")

    # INSTALLED as the singleton, not a local copy: ``PageFactory.create`` and
    # ``BasePage.__init__`` read ``get_settings()`` for the version and the
    # timeout tiers.  ``env_name`` is what the ``settings`` fixture puts there
    # from ``--env``, and the profile directory is named after it — without it
    # the probe would read ``.browser-profile`` while a test run uses
    # ``.browser-profile-shopmock_v1``, and report ANONYMOUS for a session that
    # exists.
    update: dict = {"env_name": args.env}
    if entry is not None:
        # Required, as the suite requires it (``Environment.from_dict``): a
        # missing version must not quietly become FW_APP_VERSION's 1.0 and read
        # a v2 app with v1 selectors.
        try:
            update["app_version"] = AppVersion(str(entry.get("APP_VERSION") or "").strip())
        except ValueError:
            parser.error(
                f"environment {args.env!r} has APP_VERSION={entry.get('APP_VERSION')!r} "
                f"in {cfg_path}; expected one of {[v.value for v in AppVersion]}"
            )
    cfg = get_settings().model_copy(update=update)
    override_settings(cfg)
    profile_dir = cfg.profile_dir(_REPO_ROOT)

    # The banner must report what will ACTUALLY carry the session, not what was
    # merely switched on.  A persistent profile makes launch_persistent_context
    # reject storage_state, so the run below drops it (see the ``context``
    # fixture, which logs a warning for the same case) — printing it as active
    # would credit a SIGNED IN verdict to auth.json when the profile supplied
    # it, and let an expired auth.json pass this probe unnoticed.
    if cfg.use_storage_state and profile_dir:
        storage_state = f"{cfg.storage_state} (ignored — the profile carries its own session)"
    elif cfg.use_storage_state:
        storage_state = cfg.storage_state
    else:
        storage_state = "off"

    # ``or`` on the engine name, not a hardcoded 'chromium': launch_channel()
    # is None both for a bundled Chromium and for an engine that has no
    # channels, and printing 'bundled chromium' under FW_BROWSER=firefox was
    # simply false.
    print(f"  environment        : {args.env} (version {cfg.app_version.value}) at {hide_secrets(url)}")
    print(f"  channel            : "
          f"{cfg.launch_channel() or f'bundled {cfg.browser.value}'}")
    print(f"  browser profile    : {profile_dir or 'off (throw-away context)'}")
    print(f"  storage_state      : {storage_state}")
    print(f"  client certificate : {'on' if cfg.use_client_cert else 'off'}")
    print()

    if args.headed:
        # BEFORE the builders, not after.  BOTH of them branch on
        # ``cfg.headless``.  The half that holds for EVERY engine is the context
        # side: headless pins a ``viewport``, headed sets ``no_viewport=True``.
        # On Chromium the launch args differ too (``--window-size=W,H`` vs
        # ``--start-maximized``); Firefox passes ``--width``/``--height`` in both
        # modes and WebKit takes no launch args at all.  Patching only
        # ``launch_args["headless"]`` afterwards opened a REAL window with the
        # page still cropped inside a fixed 1920x1080 viewport — the opposite of
        # what ``--headed`` is for.  ``model_copy`` keeps the flip local rather
        # than re-pointing the global singleton; later calls here DO read that
        # singleton (``PageFactory.create``, ``BasePage.__init__``), but only for
        # the version and the timeout tiers, which this copy does not touch.
        cfg = cfg.model_copy(update={"headless": False})

    launch_args = build_launch_args(cfg)
    context_args = build_context_args(cfg)

    with sync_playwright() as pw:
        browser_type = getattr(pw, cfg.browser.value)
        if profile_dir:
            # launch_persistent_context takes launch AND context args together, but
            # rejects storage_state — the profile IS the state.  Same rule the
            # `context` fixture follows in tests/conftest.py.
            merged = {**launch_args, **context_args}
            merged.pop("storage_state", None)
            # Chromium only — it seeds Chrome's own ``Default/Preferences``, so
            # running it for Firefox/WebKit writes a Chrome-shaped file into a
            # profile that will never read it.  Same gate as
            # tests/conftest.py::context.
            if cfg.browser == Browser.CHROMIUM:
                silence_profile_prompts(profile_dir, cfg.downloads_dir(_REPO_ROOT))
            context = browser_type.launch_persistent_context(str(profile_dir), **merged)
            browser = None
        else:
            browser = browser_type.launch(**launch_args)
            context = browser.new_context(**context_args)

        page = context.pages[0] if context.pages else context.new_page()
        try:
            response = page.goto(   # as ``BasePage.open`` does it
                f"{url.rstrip('/')}{CatalogPage.PATH}",
                wait_until="domcontentloaded", timeout=cfg.page_load_timeout * 1000,
            )
        except PlaywrightError as exc:
            print(f"  UNREACHABLE — {(hide_secrets(str(exc)).splitlines() or [type(exc).__name__])[0]}")
            print("  The catalog page did not load (no answer, a timeout or a TLS / "
                  "certificate failure — the line above says which): is the app "
                  "running, and is --env / --url right?")
            context.close()
            if browser:
                browser.close()
            return 3

        # A wrong --url port or a renamed catalog route still RENDERS something —
        # an error page, which carries no navbar — and the probe below then reports
        # the confident "ANONYMOUS — no session was carried in" while actually
        # describing that error page.  A session probe that cannot tell "your
        # session did not carry" from "I never reached the SUT" is worse than no
        # probe.  ``response`` is None only for a navigation that issued no request
        # (same-document); treat that as reachable, as before.
        http_error = (
            response.status if response is not None and response.status >= 400 else None
        )
        if http_error is not None:
            print(f"  HTTP {http_error} for {hide_secrets(page.url)} — that is an error page, not "
                  f"the catalog; the verdict below describes IT, not your session.")

        # A single-page application asks the server who you are after the page has loaded.
        with suppress(PlaywrightError):     # one that never stops asking gives a timeout here
            page.wait_for_load_state("networkidle", timeout=5_000)
        navbar = PageFactory.create(CustomerNavbar, page)
        signed_in = navbar.is_signed_in()
        print("  ── verdict ─────────────────────────────")
        if signed_in:
            print(f"  SIGNED IN as: {navbar.get_signed_in_username().strip()}")
        else:
            print("  ANONYMOUS — no session was carried in")
        print("  ────────────────────────────────────────")

        if args.pause:
            input("\n  Sign in in the browser window, then press Enter to save + exit… ")
            if not profile_dir:
                out = cfg.storage_state_file(_REPO_ROOT)
                out.parent.mkdir(parents=True, exist_ok=True)
                context.storage_state(path=out)
                print(f"  session exported to {out}")

        context.close()
        if browser:
            browser.close()

    # 2, not 1: the SUT ANSWERED, with 4xx/5xx — an error page, not the catalog —
    # so the verdict already printed above describes that page rather than your
    # session, and a
    # scripting caller must be able to tell the two apart.
    #
    # One honest caveat, because this is a published contract (RUNNING.md):
    # argparse also exits 2 on a usage error, so a mistyped flag is
    # indistinguishable from an HTTP error by exit code alone; the printed line
    # above is what separates them.  An UNREACHABLE SUT returned 3 further up.
    if http_error is not None:
        return 2
    return 0 if signed_in else 1


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:  # a traceback would exit 1, which means "anonymous"
        print(f"  FAILED — {type(exc).__name__}: {hide_secrets(str(exc))}")
        code = 4
    sys.exit(code)
