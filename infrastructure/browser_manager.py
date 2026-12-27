"""Playwright browser / context configuration helpers.

These functions build the ``launch`` and ``new_context`` keyword arguments
that pytest-playwright fixtures (``browser_type_launch_args``,
``browser_context_args``) override in ``tests/conftest.py``.  Keeping the
builders here means a non-pytest entry point (a one-off script, an
exploratory REPL session) can spin up the same browser configuration
without copy-pasting the dictionary literal.

Playwright separates engine launch (Browser-level args, slow_mo,
headless) from browsing-context creation (viewport, locale, ignore
HTTPS errors); each layer takes its own kwargs which is why this module
exposes two builders.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

from config.settings import Settings, get_settings
from core.types import Browser

logger = logging.getLogger(__name__)

# Path(__file__) = <repo>/infrastructure/browser_manager.py → parents[1] = <repo>
_REPO_ROOT = Path(__file__).resolve().parents[1]


# ── Chromium / Firefox / WebKit launch args ──────────────────


# Suppress Chromium UI dialogs that obscure test elements (app-agnostic
# browser hygiene — the flags target Chrome features, not any SUT flow):
#   * Autofill "save?" prompts — pop up after submitting any address- or
#     card-shaped form (ShopMock: checkout shipping + payment forms).
#   * Translate bar            — appears occasionally on non-English
#                                locale Chromium.
# Without these, the prompts cover the page bottom (or the submit button
# on shorter viewports) and intercept Playwright clicks.
#
# ``--disable-features`` is ONE switch carrying a comma list, not a repeatable
# flag, and the LAST occurrence wins.  Playwright emits its own list first and
# appends ours after (driver: ``chromeArguments = [...chromiumSwitches()]`` then
# ``chromeArguments.push(...args)``), so a bare four-entry constant here REPLACES
# its list instead of extending it.
#
# MEASURED, by reading the renderer's resolved ``--disable-features`` (the
# browser process shows both occurrences; the renderer shows what actually took
# effect):
#     without our argument -> 16 features  (Playwright's full list)
#     with a 4-entry ours  ->  5 features  (our 4 + PaintHolding)
# i.e. 14 of Playwright's 16 came back ON, among them
# ``AvoidUnnecessaryBeforeUnloadCheckSync`` (PW #14047, hanging navigations),
# ``DestroyProfileOnBrowserClose`` (which FW_USE_BROWSER_PROFILE depends on),
# ``HttpsUpgrades``, ``MediaRouter`` and ``ThirdPartyStoragePartitioning``.
# ``PaintHolding`` survives for renderer-specific reasons and ``Translate``
# only because we happen to list it too — those two are what makes a careless
# spot-check look like the lists merge.  They do not.
#
# ``_FW_DISABLED_FEATURES`` held FOUR entries when that was measured and holds
# three today; the numbers above are left as taken.  Re-running it now would
# read 4 rather than 5, and 14-of-16 would not move at all — the RATIO is the
# finding, not the arithmetic.
#
# So Playwright's list is re-declared and extended.  The cost is a copy that
# goes stale on a Playwright bump; ``tests/unit/test_chromium_disable_features_units.py``
# pays that interest by asserting this constant COVERS the installed driver's
# list (a superset, not an exact match — see below).
#
# Sourced from playwright 1.62 ``chromiumSwitches.ts::disabledFeatures`` — the
# floor this project declares, so on a conforming install the two lists agree.
# The guard nevertheless checks COVERAGE rather than equality, so that raising
# the Playwright limit does not fail on a harmless extra: a later one that stops
# disabling something leaves a harmless extra here (Chromium ignores feature
# names it does not know), while a name the INSTALLED driver disables and this
# tuple omits is silently re-enabled on every run — the failure worth catching.
# Playwright ≤1.5x ended its list with a conditional ``AutomationControlled``
# entry, deliberately not copied because it is off unless the caller opts into
# assistant mode; 1.62 no longer carries it at all.
# RE-CHECK ON EVERY PLAYWRIGHT BUMP; the guard fails when coverage is lost.
_PLAYWRIGHT_DISABLED_FEATURES: tuple[str, ...] = (
    "AvoidUnnecessaryBeforeUnloadCheckSync",
    "BoundaryEventDispatchTracksNodeRemoval",
    "DestroyProfileOnBrowserClose",
    "DialMediaRouteProvider",
    "GlobalMediaControls",
    "HttpsUpgrades",
    "LensOverlay",
    "MediaRouter",
    "PaintHolding",
    "ThirdPartyStoragePartitioning",
    "BlockOriginHeaderModificationOnRedirect",
    "Translate",  # also covers our own Translate-bar suppression
    "AutoDeElevate",
    "OptimizationHints",
    "msForceBrowserSignIn",
    "msEdgeUpdateLaunchServicesPreferredVersion",
)

# Ours, on top of Playwright's — the autofill / password-manager family.
_FW_DISABLED_FEATURES: tuple[str, ...] = (
    "AutofillServerCommunication",
    "PasswordLeakDetection",
    "AutofillEnableAccountWalletStorage",
)

_CHROMIUM_DIALOG_ARGS: tuple[str, ...] = (
    "--disable-features="
    + ",".join(_PLAYWRIGHT_DISABLED_FEATURES + _FW_DISABLED_FEATURES),
    "--disable-notifications",
    # Geolocation / camera / microphone / clipboard prompts — the permission
    # bubble anchors at the top-left, over the navbar, and swallows clicks aimed
    # at it.  ``--disable-notifications`` covers ONLY the notification kind;
    # this answers every other permission request with "block" instead of
    # opening a bubble and waiting for a human who is not there.
    # Firefox's counterpart is ``permissions.default.geo`` + ``dom.webnotifications.enabled``
    # below, which is where this gap was found: the category was closed on one
    # engine and open on the other.
    "--deny-permission-prompts",
    "--no-default-browser-check",
    "--no-first-run",
)

# The same intent again, for a PERSISTENT Chromium profile — where the launch
# flags above are not enough.  A throw-away profile has no settings to consult,
# so the flags decide; a persistent one reads ``Default/Preferences``, and those
# stored values win.  With the profile on you therefore get "Save password?" and
# "Save card?" bubbles anyway: they cover the bottom of the page and swallow
# clicks aimed at what is underneath.
#
# Written into the profile before launch (see ``silence_profile_prompts``).
# Every one is an ORDINARY preference — not part of Chrome's MAC-protected set
# (homepage, default search, extensions) — so seeding them does not trip the
# "your settings were reset" warning.
_PROFILE_QUIET_PREFS: dict[str, object] = {
    "credentials_enable_service": False,          # "Save password?"
    "profile": {"password_manager_enabled": False},
    "autofill": {
        "credit_card_enabled": False,             # "Save card?"
        "profile_enabled": False,                 # "Save address?"
    },
    "payments": {"can_make_payment_enabled": False},
    # "Ask where to save each file before downloading".  It does not touch a
    # download Playwright intercepts — measured on bundled Chromium: with the
    # prompt ON and ``FW_ACCEPT_DOWNLOADS`` on, the file still went to
    # ``downloads_path`` and no dialog opened.  It is seeded for the downloads
    # Playwright does NOT intercept: in the sibling framework this starter
    # feeds, a developer's own profile on branded Chrome turned an export click
    # into a NATIVE "Save As" dialog Playwright can neither see nor dismiss,
    # and the context read as closed a moment later.  ``directory_upgrade`` is
    # Chrome's own "download folder already migrated" marker, so Chrome leaves
    # a seeded ``default_directory`` alone.
    "download": {"prompt_for_download": False, "directory_upgrade": True},
}


def _deep_merge(base: dict, overlay: dict) -> dict:
    """Recursive dict merge — overlay wins on conflicts."""
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def silence_profile_prompts(
    profile_dir: "Path", download_dir: "Path | None" = None
) -> None:
    """Seed a persistent profile so Chrome stops offering to save things.

    *download_dir*, when given, also becomes the profile's own download
    folder.  A download Playwright intercepts goes to ``downloads_path``
    whatever this says (measured); this covers a download Chrome handles on
    its own, and a profile later opened by hand, which would otherwise save
    into the machine's Downloads folder — the GUID ``.tmp`` files the sibling
    framework found there.

    MERGES into any existing ``Default/Preferences`` rather than replacing it —
    that file carries the whole profile (including the authenticated session the
    profile exists for), so overwriting it would log you out on every run.

    Silently does nothing when the file is unreadable — or readable but not a
    JSON object: a suppressed prompt is a convenience, and failing a run over it
    would be worse than the bubble.
    """
    prefs_path = Path(profile_dir) / "Default" / "Preferences"
    existing: dict = {}
    if prefs_path.exists():
        try:
            existing = json.loads(prefs_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.debug("Could not read %s — leaving prompts as they are", prefs_path)
            return
        # PARSING is not the same as having the right SHAPE, and the except above
        # only guards the first.  ``json.loads`` accepts any JSON *value*, so a
        # ``Preferences`` holding ``null`` / ``[]`` / ``"x"`` sails past it and
        # detonates one line down inside ``_deep_merge`` — TypeError, measured as
        # "NoneType object does not support item assignment" and "list indices
        # must be integers".  That propagates out of the ``context`` fixture and
        # fails the run this function's contract promises never to fail.  Same
        # verdict as an unreadable file: leave the profile exactly as it is.
        if not isinstance(existing, dict):
            logger.debug(
                "%s is not a JSON object — leaving prompts as they are", prefs_path
            )
            return
    # DEEP COPY, not the constant itself: ``_deep_merge`` mutates its base, and
    # the download-directory overlay below would otherwise be written into the
    # module-level dict — every later call in the process would then carry the
    # first caller's directory.
    prefs = copy.deepcopy(_PROFILE_QUIET_PREFS)
    if download_dir is not None:
        # Created first, so the pref never names a folder that does not exist.
        try:
            Path(download_dir).mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.debug("Could not create %s — leaving the download dir alone",
                         download_dir)
        else:
            _deep_merge(prefs, {"download": {"default_directory": str(download_dir)}})
    try:
        prefs_path.parent.mkdir(parents=True, exist_ok=True)
        prefs_path.write_text(
            json.dumps(_deep_merge(existing, prefs)), encoding="utf-8"
        )
    except OSError:
        logger.debug("Could not write %s — leaving prompts as they are", prefs_path)


# Same rationale as the Chromium block above, mapped onto Firefox
# user-preferences.  Applied via ``firefox_user_prefs`` on launch.
# (``creditCards.enabled=False`` suppresses the card-autofill prompt on
# ShopMock's checkout payment form.)
#
# The two lists are meant to cover the same CATEGORIES.  Deliberately NOT
# enumerated here: an enumeration goes stale on the next entry added to either
# side, and the categories worth a reader's attention are the ONE-SIDED ones,
# named below.  They had drifted: first-run / default-browser were
# closed on Chromium only (``--no-first-run`` / ``--no-default-browser-check``),
# so the same suite met a different set of dialogs depending on ``FW_BROWSER`` —
# the kind of asymmetry that reads as "flaky on Firefox".
#
# One category is still one-sided, and deliberately named rather than papered
# over: PERMISSIONS.  ``--deny-permission-prompts`` auto-denies every request
# kind on Chromium (camera, microphone, clipboard, MIDI, geolocation), while
# Firefox's side closes only geolocation (``permissions.default.geo``) and notifications
# (``dom.webnotifications.enabled``, which already had its own Chromium twin in
# ``--disable-notifications``).  A SUT asking for the camera therefore opens a
# real doorhanger under ``FW_BROWSER=firefox`` and none under Chromium.  Closing
# it needs ``permissions.default.camera``/``.microphone`` = 2 plus
# ``media.navigator.permission.disabled``; ShopMock requests no such permission,
# so it is left open rather than guessed at.
#
# PASSWORDS is one-sided the other way.  Firefox closes the save-password
# doorhanger with ``signon.rememberSignons``; the Chromium launch list has no
# counterpart.  ``--disable-save-password-bubble`` used to sit in
# ``_CHROMIUM_DIALOG_ARGS`` and was removed because no installed browser
# recognises it: a byte scan of ``chrome.dll`` reads 0 occurrences on every
# ms-playwright Chromium here and on the ``chrome`` channel, against 1 for
# ``deny-permission-prompts`` in the same files.  A persistent Chromium profile
# is covered by ``silence_profile_prompts()`` above; a throw-away context is
# not, and nothing has needed it to be.
#
# Keep the rest that way: adding a suppression to one list has an obvious
# counterpart to add to the other, and if a category genuinely has no
# counterpart, say so on the line, as above.
#
# Several of these prefs restate something Playwright's bundled Firefox already
# sets for itself — not through any list this project can import, but through the
# ``playwright.cfg`` autoconfig its build ships (``firefox/playwright.cfg``,
# loaded by ``firefox/defaults/pref/00-playwright-prefs.js``).  WHICH ones
# overlap moves with every Playwright bump, and the near-misses are the point:
# that file sets the ``.supported`` form of the form-autofill prefs, not the
# ``.enabled`` form below.  Grep it rather than trust a list here.  They are
# declared anyway, and that is not an
# oversight: this dict is the framework's STATEMENT of which dialog categories
# must stay shut.  Relying on a bundled default means the suppression silently
# disappears the day Playwright reshuffles that list, on a machine nobody is
# watching — and a re-appearing password-save bubble reads as a flaky test, not
# as a dependency change.
#
# Unlike ``--disable-features``, these MERGE rather than replace — Playwright
# sends them as ``userPrefs`` on top of the prefs its patched Firefox build
# already carries, so restating one it also sets is harmless.
_FIREFOX_USER_PREFS: dict[str, object] = {
    "signon.rememberSignons": False,
    "signon.management.page.breach-alerts.enabled": False,
    "extensions.formautofill.addresses.enabled": False,
    "extensions.formautofill.creditCards.enabled": False,
    "dom.webnotifications.enabled": False,
    # 2 = refuse without asking.  ``geo.enabled: False`` removes the whole API, so
    # a test that grants the permission would find no ``navigator.geolocation``.
    "permissions.default.geo": 2,
    "browser.translations.automaticallyPopup": False,
    "browser.translations.enable": False,
    # Counterparts to Chromium's --no-default-browser-check / --no-first-run:
    # the "make Firefox your default browser?" bar and the post-upgrade "what's
    # new" tab both steal focus and shift the page under a running test.
    # ``mstone="ignore"`` is Firefox's own way of saying "this milestone needs no
    # welcome page" — the bundled build's ``playwright.cfg`` sets the identical
    # value for the identical reason.
    "browser.shell.checkDefaultBrowser": False,
    "browser.startup.homepage_override.mstone": "ignore",
}


def build_launch_args(settings: Settings | None = None) -> dict:
    """Return kwargs for ``browser_type.launch(**kwargs)``.

    pytest-playwright reads this dict through the
    ``browser_type_launch_args`` fixture (overridden in conftest).
    """
    cfg = settings or get_settings()
    args: list[str] = []

    if cfg.browser == Browser.CHROMIUM:
        if cfg.in_container:
            # Docker / Kubernetes: /dev/shm is too small. (The sandbox itself is
            # disabled via ``chromium_sandbox=False`` below — Playwright then adds
            # ``--no-sandbox`` for us; no need to pass it here.)
            #
            # The installed driver already passes this flag unconditionally, so
            # the line below REPEATS it rather than supplying it.  Kept anyway:
            # the flag is idempotent, and stating the container requirement here
            # means a future driver that stops passing it does not silently take
            # the container path down with it.
            args.append("--disable-dev-shm-usage")
        args.extend(_CHROMIUM_DIALOG_ARGS)
        if cfg.headless:
            # Headless has no OS window to maximise — pin the surface so the
            # rendered viewport and failure screenshots stay deterministic.
            args.append(f"--window-size={cfg.window_width},{cfg.window_height}")
        else:
            # Headed: maximise the real window and let the page viewport
            # follow it (build_context_args sets no_viewport).  A fixed
            # 1920×1080 viewport inside a differently-sized window renders
            # cropped/letterboxed — looks broken to a watching developer.
            args.append("--start-maximized")

    elif cfg.browser == Browser.FIREFOX:
        # DELIBERATE asymmetry with Chromium's headed --start-maximized:
        # Firefox has no maximize launch flag, so both modes pin the
        # window to the configured size; build_context_args still sets
        # no_viewport in headed, so the page fills whatever window there is.
        # Affects the headed dev experience only — headless is deterministic
        # for every engine.
        args.append(f"--width={cfg.window_width}")
        args.append(f"--height={cfg.window_height}")

    # WebKit: no special launch args needed; the drawing surface comes from
    # build_context_args either way — a pinned ``viewport`` in headless, and
    # ``no_viewport`` in headed (the default), where the page simply fills
    # whatever OS window WebKit opens.  Dialogs are handled by Playwright's
    # auto-dismiss default.

    launch_kwargs: dict = {
        "headless": cfg.headless,
        "args": args,
        # Where the browser writes an ACCEPTED download while it runs — inert
        # while ``FW_ACCEPT_DOWNLOADS`` stays off (the default).  Without it
        # Playwright picks a directory under the system temp folder; with it the
        # write stays repo-local and per environment (``FW_DOWNLOAD_DIR``,
        # gitignored).  Either way Playwright DELETES the file when its context
        # closes, and its name is the browser's GUID, not the app's: this is a
        # working directory, not the copy a human opens afterwards — that one
        # is saved by the page object (``BasePage.keep_downloaded_text``).
        # Engine-agnostic: a launch option, and ``launch_persistent_context``
        # takes it too.
        "downloads_path": str(cfg.downloads_dir(_REPO_ROOT)),
    }
    if cfg.browser == Browser.CHROMIUM:
        # Playwright DISABLES the Chromium sandbox by default (chromium_sandbox
        # unset → it passes ``--no-sandbox``, which Chrome warns about in a headed
        # window: "unsupported command-line flag: --no-sandbox"). Keep the sandbox
        # ON for a normal machine — it is Chrome's first defence-in-depth line and
        # removes the warning; only a container can't run it (in_container).
        launch_kwargs["chromium_sandbox"] = not cfg.in_container
        # Real branded browser (FW_BROWSER_CHANNEL=chrome / msedge …) instead of
        # the bundled engine, so the browser reads the OS certificate store and a
        # client-certificate SSO can log in the way a Selenium rig does.
        if channel := cfg.launch_channel():
            launch_kwargs["channel"] = channel
    if cfg.slow_mo_ms:
        launch_kwargs["slow_mo"] = cfg.slow_mo_ms
    if cfg.browser == Browser.FIREFOX:
        launch_kwargs["firefox_user_prefs"] = dict(_FIREFOX_USER_PREFS)

    logger.info(
        "Playwright launch: browser=%s headless=%s slow_mo=%s",
        cfg.browser, cfg.headless, cfg.slow_mo_ms or 0,
    )
    return launch_kwargs


def build_context_args(settings: Settings | None = None) -> dict:
    """Return kwargs for ``browser.new_context(**kwargs)``.

    pytest-playwright reads this dict through the ``browser_context_args``
    fixture (overridden in conftest).

    *Viewport policy.*  Headless pins a deterministic ``viewport``
    (``window_width`` × ``window_height``, default 1920×1080) so CI runs and
    failure screenshots are reproducible.  Headed instead sets
    ``no_viewport=True`` so the page fills the *maximised* window (Chromium
    ``--start-maximized`` in :func:`build_launch_args`) and renders like a
    real browser — a fixed viewport inside a headed window looks cropped.
    With ``--device`` the ``browser_context_args`` fixture puts the device's own
    screen in the place of both.

    (The default action timeout is set on the page in BasePage — keeping it
    here would couple context creation to a Playwright millisecond unit that
    the rest of the framework treats in seconds.)
    """
    cfg = settings or get_settings()
    args: dict = {
        # Settings-driven, and DENIED by default — the opposite of Playwright's
        # own default, for the reason spelled out on ``Settings.accept_downloads``.
        # A denied download still raises the ``download`` event with its URL,
        # which is all a page object needs to read the file over the session.
        "accept_downloads": cfg.accept_downloads,
        # Settings-driven (FW_IGNORE_HTTPS_ERRORS, default True): tolerate
        # self-signed / intercepting-proxy certs on QA environments — no longer
        # hardwired, a hardened environment can turn it off.
        "ignore_https_errors": cfg.ignore_https_errors,
        # Record video at the configured resolution.  Without this Playwright
        # downscales the video to ~800×450 (tiny / blurry) — and in headed mode
        # (no_viewport) it leaves the video size unset entirely.  Only takes
        # effect when --video != off (pytest-playwright injects
        # record_video_dir then); harmlessly ignored otherwise.
        # FW_VIDEO_WIDTH / FW_VIDEO_HEIGHT override; 0 inherits the window size.
        # Separate knobs on purpose: in headless the window size is also the
        # viewport, so shrinking videos through it would move responsive
        # breakpoints and change what the tests exercise.
        "record_video_size": {
            "width": cfg.video_width or cfg.window_width,
            "height": cfg.video_height or cfg.window_height,
        },
    }
    if cfg.headless:
        args["viewport"] = {"width": cfg.window_width, "height": cfg.window_height}
    else:
        # Headed: no fixed viewport — the page fills the maximised window.
        args["no_viewport"] = True
    if cfg.locale:
        args["locale"] = cfg.locale
    if cfg.timezone:
        args["timezone_id"] = cfg.timezone
    # ── Authentication for an SSO / client-certificate SUT (all off by default) ──
    # Injected here rather than in conftest so EVERY context built from these
    # args inherits them, and so the shapes stay unit-testable without pytest.
    # Under a persistent profile the ``context`` fixture strips ONLY
    # ``storage_state`` (``launch_persistent_context`` rejects it, and the
    # profile carries its own session) and logs that it did.
    # ``client_certificates`` is KEPT — that call accepts it, so a profile and a
    # certificate compose.  See ``tests/conftest.py::context``.
    if cfg.use_storage_state:
        # Gate ON with a BLANK path used to fall out of the combined condition
        # and build a context with no session at all, logging nothing: every test
        # then met the login form and the mechanism looked broken rather than
        # misconfigured.  That is the empty-CI-variable shape
        # (``FW_STORAGE_STATE: ${{ inputs.storage_state }}`` with no input), so it
        # is reachable, not theoretical.  Fail the way ``client_certificates()``
        # does for the same shape — gate on plus missing material is an error on
        # all three mechanisms now, not on one of them.
        if not cfg.storage_state.strip():
            raise ValueError(
                "FW_USE_STORAGE_STATE is on but FW_STORAGE_STATE is empty — "
                "set it to the session JSON captured with "
                "``playwright codegen <url> --save-storage=auth.json``, "
                "e.g. auth.json"
            )
        # Reuse a session captured with
        # ``playwright codegen <url> --save-storage=auth.json`` so the run skips
        # an interactive SSO login entirely.
        args["storage_state"] = str(cfg.storage_state_file(_REPO_ROOT))
    if client_certs := cfg.client_certificates():
        # Present the client certificate to the IdP directly, so it logs in
        # silently instead of falling through to a login form.  For CI /
        # headless / containers, where no OS certificate store is available.
        args["client_certificates"] = client_certs
    return args