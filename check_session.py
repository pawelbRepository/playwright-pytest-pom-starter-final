"""Am I already signed in? — a probe for the SSO / profile / storage_state knobs.

The e2e suite cannot answer this question: every test signs in explicitly, so it
passes whether or not a session was carried in.  This script does the opposite —
it opens the catalog and *only reports* who the browser thinks you are, using the
framework's own configuration and page objects (so what it proves is what the
tests would get, not a hand-rolled approximation).

Run it exactly like a test, with the same FW_* variables:

    python check_session.py                      # anonymous baseline
    $env:FW_USE_BROWSER_PROFILE = 'true'
    python check_session.py                      # ...persistent profile
    $env:FW_USE_STORAGE_STATE = 'true'
    python check_session.py                      # ...injected session

Add --headed to watch it, --url to point at a different SUT.

Exit codes, for a script that wraps this probe:

    0   signed in
    1   anonymous — no session was carried in
    2   the SUT answered 4xx/5xx; the verdict describes an error page, not you

Two edges worth knowing before you branch on these.  An UNREACHABLE SUT (nothing
listening, wrong port) is not code 2 — ``page.goto`` raises and Python exits 1,
the same as the anonymous verdict.  And argparse also exits 2 on a usage error,
so a mistyped flag looks like an HTTP error by code alone; the printed line
tells them apart.

Configuration is read exactly as the tests read it — the repo-root ``.env`` plus
the ``FW_*`` typo sweep — so a mistyped ``FW_`` variable aborts this script with
a ``RuntimeError`` naming it, even on ``--help``, rather than letting the probe
run on defaults and report a misleading verdict.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from config.settings import assert_known_env_vars, get_settings
from core.page_factory import PageFactory
from core.types import Browser
from infrastructure.browser_manager import (
    build_context_args,
    build_launch_args,
    silence_profile_prompts,
)
from pages.catalog_page import CatalogPage
from pages.components.customer_navbar import CustomerNavbar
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
load_dotenv(_REPO_ROOT / ".env")
assert_known_env_vars()


def main() -> int:
    # Raw formatter: the module docstring carries an exit-code table, and the
    # default formatter reflows it into one paragraph — the table is the half a
    # scripting caller actually needs from --help.
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--url", default="http://localhost:5002")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    parser.add_argument(
        "--pause", action="store_true",
        help="keep the browser open so you can sign in by hand (profile mode)",
    )
    args = parser.parse_args()

    cfg = get_settings()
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
                silence_profile_prompts(profile_dir)
            context = browser_type.launch_persistent_context(str(profile_dir), **merged)
            browser = None
        else:
            browser = browser_type.launch(**launch_args)
            context = browser.new_context(**context_args)

        page = context.pages[0] if context.pages else context.new_page()
        response = page.goto(f"{args.url.rstrip('/')}{CatalogPage.PATH}")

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
            print(f"  HTTP {http_error} for {page.url} — that is an error page, not "
                  f"the catalog; the verdict below describes IT, not your session.")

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
                out = cfg.storage_state or "auth.json"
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
    # Two honest caveats, because this is a published contract (RUNNING.md):
    # an UNREACHABLE SUT is a different case — ``page.goto`` raises out of
    # ``main()``, so Python exits 1, the same code as the anonymous verdict.  And
    # argparse also exits 2 on a usage error, so a mistyped flag is
    # indistinguishable from an HTTP error by exit code alone; the printed line
    # above is what separates them.
    if http_error is not None:
        return 2
    return 0 if signed_in else 1


if __name__ == "__main__":
    sys.exit(main())
