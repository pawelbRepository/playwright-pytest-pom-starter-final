"""Centralised, validated framework configuration.

Default values work out of the box for local development.
CI/CD pipelines override via environment variables (prefixed ``FW_``):

    # PowerShell (the primary shell on this project)
    $env:FW_BROWSER = 'firefox'; $env:FW_HEADLESS = 'true'
    pytest --env=shopmock_v2

    # bash / CI
    FW_BROWSER=firefox FW_HEADLESS=true pytest --env=shopmock_v2

Pydantic validates types at startup — a misconfigured
``FW_DEFAULT_TIMEOUT=abc`` crashes immediately, not 30 minutes
into a test run.

Environment-specific data (URLs, credentials, app version) lives
in ``config/environments.json`` and is loaded via ``--env`` flag.
"""

from __future__ import annotations

import os

from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from core.types import AppVersion, Browser
from utils.secret import Secret


class Settings(BaseSettings):
    """Framework-wide configuration."""

    model_config = SettingsConfigDict(
        env_prefix="FW_",
        # Config comes from the PROCESS environment — and ``tests/conftest.py``
        # loads the repo-root ``.env`` INTO that environment (``load_dotenv``)
        # before anything reads settings, so a file works too.
        #
        # Deliberately NO ``env_file=`` here.  Binding the file to the model
        # hands pydantic EVERY key in it regardless of ``env_prefix``, so a
        # non-FW_ key (``TEST_PASSWORD``) becomes an "extra input" and trips
        # ``extra='forbid'`` — which is why the only way to keep a model-bound
        # dotenv working is to weaken it to ``extra='ignore'``.  Routing the
        # file through ``os.environ`` instead keeps the prefix filter in play:
        # non-FW_ keys never reach this model, and strictness survives.
        #
        # Caveat: ``extra='forbid'`` does NOT catch a MISTYPED ``FW_*`` var from
        # the environment — pydantic-settings' env source silently drops unknown
        # FW_-prefixed keys, so ``FW_BROWSEER=chromium`` is ignored, not
        # rejected.  ``forbid`` only guards stray keys passed programmatically /
        # via init.  THAT gap is closed by ``assert_known_env_vars()`` below
        # (called at conftest import, AFTER load_dotenv), which sweeps
        # os.environ and fails fast on any FW_* key matching no Settings field —
        # so it now covers typos made in ``.env`` as well.
        extra="forbid",
    )

    # Default targets the current SUT (ShopMock v1, semantic-id markup).  Per-env
    # configs in ``config/environments.json`` override to V2 (data-testid markup,
    # multi-step checkout, categories/coupons/reviews/wishlist) via ``APP_VERSION``.
    app_version: AppVersion = next(iter(AppVersion))   # the first one listed

    # Which ``config/environments.json`` entry this run targets.  Filled by the
    # ``settings`` fixture from ``--env``, exactly like ``app_version`` is
    # filled from that entry — not a knob: an exported ``FW_ENV_NAME`` is
    # refused by ``assert_known_env_vars`` (``RUN_FILLED_FIELDS``).
    #
    # It names the directories a run OWNS: the persistent profile
    # (``profile_dir()``), the download folder (``downloads_dir()``) and the
    # per-run report folder (``tests/conftest.py::pytest_configure``).  Two
    # environments are two sessions, two sets of downloaded files and two
    # reports, so a v1 run and a v2 run can go at the same time instead of
    # colliding on a profile directory that admits one browser.
    #
    # Empty — a bare ``Settings()`` outside a pytest session — keeps the
    # unsuffixed names.
    env_name: str = ""

    # ── Browser / Playwright ─────────────────────────────────
    # Playwright bundles three engines: Chromium, Firefox, WebKit. Tests pin the
    # Chromium ENGINE by default.
    #
    # Engine and channel are separate axes, and the second one moved: since
    # ``browser_channel`` below defaults to ``chrome``, the Chromium engine
    # launches REAL Chrome rather than the bundled binary that
    # ``playwright install`` puts in the Playwright cache.  Set
    # ``FW_BROWSER_CHANNEL=chromium`` to get the bundled build back.  Firefox and
    # WebKit have no channel, so the knob is Chromium-only.
    browser: Browser = Browser.CHROMIUM
    headless: bool = False
    # Set to True for Docker / Kubernetes / CI runners — Chromium then runs
    # without the sandbox and with --disable-dev-shm-usage.  Leave False on
    # local machines (the sandbox is a security boundary).
    in_container: bool = False
    # Accept invalid/intercepted TLS certificates in the browser context
    # (``FW_IGNORE_HTTPS_ERRORS``). Default True — convenient for local mock /
    # self-signed QA certs; set False on a hardened environment to fail loudly
    # on certificate problems.
    ignore_https_errors: bool = True
    # Launch a REAL branded browser instead of Playwright's bundled engine:
    # ``chrome`` / ``msedge`` / ``chrome-beta`` … ``chromium`` (or ``bundled`` /
    # ``none`` / empty) selects Playwright's own engine.
    #
    # DEFAULT IS ``chrome``: tests should exercise the browser real users have,
    # and a branded channel is what reads the OPERATING SYSTEM certificate store
    # — which is how a corporate SUT authenticates silently against SSO on a
    # client certificate.  Bundled Chromium does not, so such a SUT falls through
    # to a login form Playwright then has to fill by hand.
    #
    # THE COST, stated plainly: this default REQUIRES Google Chrome on the
    # machine.  A container or a CI runner provisioned with only
    # ``playwright install chromium`` fails at launch with
    # "Chromium distribution 'chrome' is not found".  Set
    # ``FW_BROWSER_CHANNEL=chromium`` there — the bundled engine needs no system
    # install.  The failure is deliberately loud rather than a silent fallback:
    # a run that quietly swapped engines would invalidate exactly the
    # cert-store behaviour this default exists to exercise.
    #
    # Only meaningful for the Chromium engine — Firefox/WebKit have no channel.
    browser_channel: str = "chrome"

    # ── Authentication for SSO / client-certificate SUTs ─────
    # Three independent mechanisms, each an explicit ON/OFF gate plus a ready
    # default path, so switching one off never loses where it pointed.
    # Ordered by how a corporate SUT is usually authenticated:
    #
    #   1. PERSISTENT PROFILE  — the browser keeps its own profile directory, so
    #      an interactive login (SSO, cert prompt, MFA) survives between runs:
    #      sign in once, later runs start authenticated. Closest to how a
    #      Selenium rig behaves against a machine-local certificate.
    #   2. CLIENT CERTIFICATE  — hand Playwright the certificate directly, for
    #      CI / headless / containers where no OS store and no interactive
    #      login exist.
    #   3. STORAGE STATE       — inject a session captured earlier
    #      (``playwright codegen --save-storage``). The universal fallback, and
    #      the way to spread ONE login across parallel workers.
    #
    # All three default OFF: the bundled ShopMock signs in through a form and
    # needs none of them.
    use_browser_profile: bool = False
    # Where the persistent profile lives. Relative paths resolve against the
    # REPO ROOT, never the current working directory — pytest can be started
    # from anywhere, and a relative dir would otherwise create a second,
    # unauthenticated profile that looks like "the session expired".
    # Each environment, and under pytest-xdist each worker, gets its own
    # suffixed directory (``.browser-profile-shopmock_v1``,
    # ``.browser-profile-shopmock_v1-gw0`` …) because a profile dir admits ONE
    # browser instance; see ``profile_dir()``.
    user_data_dir: str = ".browser-profile"

    use_storage_state: bool = False
    # A Playwright storage_state JSON captured with
    # ``playwright codegen <url> --save-storage=auth.json``.  A relative path is
    # looked up in the repository root; see ``storage_state_file()``.
    storage_state: str = "auth.json"

    # Where a page object keeps a file the SUT handed it (an export).  Relative
    # paths resolve against the REPO ROOT for the same reason ``user_data_dir``
    # does — pytest may be started from anywhere.  Deliberately NOT the
    # machine's own Downloads folder: an exported file is a test artefact, so it
    # belongs in the repo next to ``reports/``, where it can be inspected,
    # diffed and deleted wholesale.  ``downloads_dir()`` adds the environment;
    # the next run of that environment replaces a file of the same name.
    download_dir: str = "downloads"

    # Whether the BROWSER may write a downloaded file to disk at all.  OFF, and
    # that is not a typo — it is the opposite of Playwright's own default.
    #
    # Measured on a managed corporate Windows machine (the sibling framework
    # this starter feeds): letting Chrome write the file killed the whole
    # browser process about half the time (every later call then reads
    # ``TargetClosedError``), and the runs that survived left GUID ``.tmp``
    # files in the user's private Downloads folder.  With downloads denied the
    # ``download`` event STILL fires and still carries the URL, so a page
    # object reads the content itself — over the browser context's own session
    # for an http(s) URL, from the page for a ``blob:`` one, locally for a
    # ``data:`` one — and files it under ``download_dir`` with a proper name
    # (``BasePage.keep_downloaded_text``).  Nothing in this suite needs the
    # browser's own copy, so denying it costs nothing.
    #
    # Turn it on only for a SUT whose file a GET replay cannot fetch (a POST
    # export, a one-time link, a revoked ``blob:``): ``_download_via`` then
    # reads the browser's own copy (``Download.path()``) instead, with the
    # fragility described above.
    accept_downloads: bool = False

    use_client_cert: bool = False
    # No defaults here on purpose — these are machine-specific paths, and a
    # wrong-but-present default would fail deep inside the TLS handshake.
    # ``client_certificates()`` fails fast when the gate is on and material is
    # missing.
    client_cert_origin: str = ""       # EXACT origin the certificate is valid for
    client_cert_pfx: str = ""          # a PFX / PKCS#12 bundle (Windows-typical)
    client_cert_path: str = ""         # OR a PEM certificate (pair with the key below)
    client_cert_key_path: str = ""     # PEM private key (pairs with client_cert_path)
    # Passphrase, if the bundle/key is encrypted.  Kept out of repr: a passing
    # assert that touches get_settings() is logged with the whole model expanded
    # (pytest_assertion_pass in tests/conftest.py).
    client_cert_passphrase: str = Field(default="", repr=False)

    # ── Timeout tiers (SECONDS) ──────────────────────────────
    # Playwright internally tracks milliseconds; BasePage (``_ms``) and conftest
    # multiply by 1000 at the boundary so these stay human-readable.  Page objects
    # must NEVER hardcode a raw ms literal — they either omit ``timeout=``
    # (inheriting ``default_timeout`` for ACTIONS on that page; assertions instead
    # use the process-global ``assertion_timeout`` bound once in conftest — see
    # ``BasePage.__init__``) or name a tier below.
    #
    # Ordinary actions (click / fill / waiting for a flash message).  5s suits the
    # fast local ShopMock mock app.  ``expect(...)`` assertions default to the
    # separate ``assertion_timeout`` tier below, not this one.
    default_timeout: float = 5.0
    # Speculative probe for an OPTIONAL element whose absence is normal and
    # expected (an interstitial confirm, an empty-state placeholder). Short:
    # these run inside try/except, paid in full when the element isn't there.
    probe_timeout: float = 2.0
    # Process-global default for ``expect(...)`` assertions, bound ONCE per
    # session in conftest (30 s, not
    # Playwright's built-in 5 s — assertions wait for APP STATE, which is
    # allowed to take a while).  A non-standard assertion overrides it locally
    # via ``expect(x).to_be_visible(timeout=...)``; a page object's ctor
    # ``timeout=`` no longer touches it (actions only).
    assertion_timeout: float = 30.0
    # Upper bound for everything that loads a document: ``goto``, a click through
    # ``BasePage._click_and_load``, ``wait_for_url``, ``wait_for_load_state``.  The
    # readiness wait that follows (an ``expect``) runs on ``assertion_timeout``.
    page_load_timeout: float = 30.0

    # Browser size.  In HEADLESS this is the fixed context viewport (and the
    # headless surface for screenshots).  In HEADED it sizes the Firefox
    # window, but Chromium opens MAXIMISED (``--start-maximized`` +
    # ``no_viewport``) so the page fills the real screen — see
    # ``infrastructure/browser_manager.py``.
    window_width: int = Field(default=1920, gt=0)
    window_height: int = Field(default=1080, gt=0)

    # What the page takes for the user's language and time zone, e.g. ``pl-PL`` and
    # ``Europe/Warsaw``.  Empty = the browser's own answer, which differs between
    # machines and even between headed and headless.
    locale: str = ""
    timezone: str = ""

    # Video resolution, INDEPENDENT of the window above.  0 = inherit the window
    # size, which is the historical behaviour and stays the default.
    #
    # Resolution is Playwright's only video knob — there is no bitrate, fps or
    # quality option, and the codec is fixed — so this is the one lever on file
    # size.  The saving is content-dependent and NOT proportional to the pixel
    # count: VP8 compresses a mostly-static page well at any resolution.  For the
    # measured range see RUNNING.md, "Video resolution" — deliberately not
    # repeated here, because a measurement kept in three files is a measurement
    # that will disagree with itself.
    #
    # It needs to be separate because the window size is NOT free to change in
    # headless: it is also the context viewport, so lowering it to shrink videos
    # would move responsive breakpoints and change what the tests actually
    # exercise.  Tuning the recording must not rewrite the test conditions.
    video_width: int = Field(default=0, ge=0)
    video_height: int = Field(default=0, ge=0)
    # Optional caller-supplied slow-motion delay (milliseconds) inserted
    # between every Playwright action — useful for live demos.  0 = off.
    slow_mo_ms: int = 0

    # When True (default) the suite wraps native ``Locator`` actions to log
    # every click / fill / select into the framework logger — a Selenium-style
    # action trail in the ``.log`` that makes a failed run self-explanatory
    # ("what did the test DO before it broke").  Disable with
    # ``FW_LOG_ACTIONS=false``.  Worth leaving ON even under ``-n``: each worker
    # writes its OWN log file, so the volume DIVIDES rather than multiplying,
    # and the expensive half (the read trail) auto-suppresses itself on workers.
    # Measured figures are in ``.env.example``.  The Trace Viewer
    # (``--tracing=on``) and ``DEBUG=pw:api`` remain the richer native
    # diagnostics.  See ``infrastructure/action_logging.py``.
    log_actions: bool = True

    # When True (``FW_LOG_LOCATES``) the action trail ALSO logs read/query
    # operations (is_visible / count / inner_text / get_attribute / …) at DEBUG
    # level — a "which element was located" trail on top of the action trail.
    # ON by default here.  It is verbose, so it is auto-suppressed on pytest-xdist
    # workers (per-worker volume/noise; each worker writes its own log file)
    # and can be turned off with
    # ``FW_LOG_LOCATES=false``.  See action_logging.py.
    log_locates: bool = True
    # When ``FW_LOG_LOCATES`` is on, VALUE-returning reads (inner_text /
    # text_content / input_value / get_attribute) show the actual value read.
    # ON by default here.  Secrets (password / card / token / …) are keyword-masked
    # ALWAYS, by selector OR variable name, in BOTH fills and read-backs (see
    # ``_SECRETS`` in action_logging.py).  Set ``FW_LOG_LOCATE_VALUES=false`` to
    # redact EVERY read value AND fill/type payload to its length (``-> <12 chars>``).
    log_locate_values: bool = True
    # Additionally mask PERSONAL data (email / name / address / city / zip / phone —
    # ``_PERSONAL`` in action_logging.py).  OFF by default (user decision 2026-07-23):
    # this framework targets TEST rigs whose "personal" data is fabricated seed
    # data, and masking it (``Fill [last name] … = '****'``) destroys the log's
    # diagnostic value.  Flip on for any environment carrying real customer data;
    # it covers the log only, see README ("Privacy note") for the rest.
    mask_personal_data: bool = False
    # Whether the read/query trail ALSO lands in the Allure report as steps
    # ("Visible? [x]" / "Count [rows]" / "Read text [cell]" — the readiness
    # checks and predicates) and the page objects' own ``get_*`` reader steps
    # ("Get cart total" — ``@reader_step``). The ``.log`` trail is unaffected:
    # with ``FW_ALLURE_READ_STEPS=false`` reads keep logging at DEBUG but the
    # report shows only real ACTIONS (Click/Fill/…) — a clean-signal report
    # without losing the forensic text trail.
    allure_read_steps: bool = True
    # Whether each ``expect(locator).<matcher>()`` ALSO becomes an Allure step
    # ("Expect [Owner.field] to be visible").  Playwright's matchers do NOT go
    # through the instrumented ``Locator`` methods, so without the assertion
    # proxy the report showed actions and reads but not one assertion — a suite
    # could verify fifty things and the step tree would mention none of them,
    # and a reader could not tell a test that VERIFIED something from one that
    # merely clicked around.  The ``.log`` trail is unaffected by this knob:
    # with it off, matchers keep logging and only the report goes quiet.  Turn
    # it off if a report ever reads as more assertions than actions,
    # remembering that a page object's readiness settle is an ``expect`` too.
    allure_assert_steps: bool = True

    # ── Authentication ───────────────────────────────────────
    # When False (FW_REQUIRE_AUTHENTICATION_DATA=false) the credential gate in
    # tests/conftest.py::env_config is skipped — for SUTs that need no login
    # (SSO / anonymous).  Default True preserves ShopMock behaviour: TEST_PASSWORD
    # is required (and TEST_ADMIN_PASSWORD when the environment declares an
    # ADMIN_EMAIL) or the suite skips with guidance.
    require_authentication_data: bool = True

    # ── Reporting ────────────────────────────────────────────
    screenshot_on_failure: bool = True
    # Fallback path only.  At pytest startup, conftest.py overrides
    # ``config.option.allure_report_dir`` with a timestamped directory under
    # ``reports/allure_<ts>/`` and stashes it for reuse.  This default
    # is consulted by ``attach_allure_environment`` when no ``allure_dir``
    # is passed (e.g. invoking the helper outside pytest), and it remains
    # the env-var entry point (``FW_ALLURE_RESULTS_DIR=...``).
    allure_results_dir: str = "reports/allure-results"

    # When True (the default) every artefact of one run lands in a single
    # ``reports/run_<timestamp>_<env>/`` folder (``report.html`` / ``test.log`` /
    # ``allure/`` / ``playwright/``).  ``FW_REPORT_PER_RUN_DIR=false`` restores the
    # flat layout — timestamped files directly under ``reports/`` — for CI globs
    # or scripts that address artefacts by name (``reports/report_<ts>.html``).
    # Grouping is the better default because the four artefacts of one run share a
    # timestamp only by convention: under ``-n`` the workers each write their own
    # log, and a flat ``reports/`` mixes several runs' files in one listing.
    report_per_run_dir: bool = True

    @model_validator(mode="before")
    @classmethod
    def _empty_boolean_gate_is_unset(cls, data: object) -> object:
        """A *set-but-empty* boolean knob (``FW_HEADLESS=""``) means NOT CONFIGURED.

        CI templates routinely export an empty string for an unset variable
        (``FW_HEADLESS: ${{ inputs.headless }}`` with no input given).  Pydantic
        would otherwise raise ``ValidationError: Input should be a valid
        boolean`` and abort collection — a confusing failure for something the
        author meant as "I did not set this".

        **The empty value is DROPPED, not coerced to False.**  Dropping the key
        lets the field's declared default apply, which is the only reading that
        is true for all 16 boolean knobs.  An earlier revision assigned ``False``
        here on the reasoning that "not configured" equals "off, which is the
        default anyway".  That holds for the 7 knobs defaulting to False and is
        exactly backwards for the 9 defaulting to True — ``ignore_https_errors``,
        ``log_actions``, ``log_locates``, ``log_locate_values``,
        ``allure_read_steps``, ``allure_assert_steps``,
        ``require_authentication_data``, ``screenshot_on_failure``,
        ``report_per_run_dir``.  For those, an empty
        template variable did not confirm the default, it silently INVERTED it:
        ``FW_SCREENSHOT_ON_FAILURE: ${{ inputs.shots }}`` with no input made the
        run that failed capture no screenshot, and said nothing about it.

        A MISTYPED variable is a different failure and still fails loudly —
        ``assert_known_env_vars()`` raises on ``FW_HEADLESSS`` because pydantic's
        env source silently drops unknown prefixed keys.  Empty is "unset";
        misspelt is a mistake; only the second one is worth aborting a run over.

        Deliberately derived from ``model_fields`` rather than a hand-written
        list of names: a list has to be extended by hand for every new boolean
        knob, and the one time it was not, the gap sat in the exact knob nobody
        thought to test.  This way a new ``bool`` field is covered the moment it
        is declared.
        """
        if not isinstance(data, dict):
            return data
        for name, field in cls.model_fields.items():
            if field.annotation is not bool:
                continue
            # The FIELD NAME only, never an upper-case spelling.  Measured: the
            # env source hands this validator lower-case field names
            # (``FW_HEADLESS=""`` arrives as ``headless``), so an upper-case
            # branch is unreachable from the environment and only ever sees an
            # init kwarg — where ``HEADLESS`` is not a field, and popping it
            # would swallow the very typo ``extra="forbid"`` exists to reject.
            value = data.get(name)
            if isinstance(value, str) and value.strip() == "":
                data.pop(name)
        return data

    def launch_channel(self) -> str | None:
        """The channel this run will actually LAUNCH with, else ``None``.

        ``None`` means Playwright's own bundled build — either because the
        channel names it (``""`` / ``chromium`` / ``bundled`` / ``none``), or
        because the engine has no channel concept at all.  Anything else is
        passed through lower-cased (``chrome``, ``msedge``, ``chrome-beta`` …).

        The engine check lives HERE rather than at the call sites because the
        method is read by three consumers — the launch itself, the Allure
        ``environment.properties`` and ``check_session.py`` — and only the first
        one used to apply it.  The report therefore documented ``Channel=chrome``
        for a Firefox run that never received a channel: a configuration record
        describing a launch that did not happen.
        """
        if self.browser != Browser.CHROMIUM:
            return None
        channel = self.browser_channel.strip().lower()
        return None if channel in ("", "chromium", "bundled", "none") else channel

    def profile_dir(self, repo_root: "Path", worker_id: str = "") -> "Path | None":
        """Absolute persistent-profile directory, or ``None`` when the gate is off.

        A relative ``user_data_dir`` resolves against *repo_root*, never the
        current working directory: pytest may be started from anywhere, and a
        CWD-relative profile would silently create a second, unauthenticated
        one.

        ``env_name`` and *worker_id* (``PYTEST_XDIST_WORKER``: ``gw0``, ``gw1``
        …) are appended as suffixes, in that order
        (``.browser-profile-shopmock_v2-gw0``), because a profile directory
        admits exactly ONE browser instance.  Without the worker suffix every
        xdist worker collides inside one run; without the environment suffix a
        v1 run and a v2 run collide with each other, and they could not share a
        profile anyway — each environment is its own session.  Note the cost: N
        profiles means N interactive logins the first time.  To sign in once and
        fan the session out instead, export a ``storage_state`` from a serial
        run and enable ``FW_USE_STORAGE_STATE`` for the parallel phase.

        Fails fast when the gate is on but the directory is blank — same rule,
        same exception, same message shape as ``client_certificates()``.
        """
        if not self.use_browser_profile:
            return None
        # Gate off is the ordinary case above.  Gate ON with a BLANK directory is
        # a misconfiguration, and it used to share that ``return None``: the run
        # then quietly used a throw-away context, every test met the login form,
        # and the mechanism looked broken rather than unconfigured.  An empty
        # value is the CI-template shape (``FW_USER_DATA_DIR: ${{ inputs.dir }}``
        # with no input given), so this is reachable, not theoretical.
        if not self.user_data_dir.strip():
            raise ValueError(
                "FW_USE_BROWSER_PROFILE is on but FW_USER_DATA_DIR is empty — "
                "set it to the directory the persistent profile should live in, "
                "e.g. .browser-profile (relative paths resolve against the repo "
                "root)"
            )
        profile = Path(self.user_data_dir.strip())
        suffix = "-".join(part for part in (self.env_name.strip(), worker_id) if part)
        if suffix:
            profile = profile.with_name(f"{profile.name}-{suffix}")
        return profile if profile.is_absolute() else repo_root / profile

    def downloads_dir(self, repo_root: "Path") -> "Path":
        """Absolute directory for files the SUT hands the suite.

        Same relative-path rule as :meth:`profile_dir`: resolved against
        *repo_root*, never the current working directory.  No gate and no
        fail-fast — unlike a profile or a certificate, nothing authenticates
        through it, and a blank value simply means the default ``downloads``:
        the gitignored folder, not a ``<repo>/<env>`` directory git would
        then report as untracked.

        ``env_name`` becomes a SUBDIRECTORY (``downloads/shopmock_v1``), not a
        name suffix as it is for a profile: nothing locks this directory, so
        the split is only about keeping one environment's files out of
        another's, and ``downloads/`` stays the one parent to inspect or delete.
        """
        target = Path(self.download_dir.strip() or "downloads")
        if self.env_name.strip():
            target = target / self.env_name.strip()
        return target if target.is_absolute() else repo_root / target

    def storage_state_file(self, repo_root: "Path") -> "Path":
        """Absolute path of the session JSON.

        Same relative-path rule as :meth:`profile_dir`: *repo_root*, never the
        current working directory.
        """
        return repo_root / (self.storage_state.strip() or "auth.json")

    def client_certificates(self) -> list[dict] | None:
        """Playwright ``client_certificates`` for the SSO origin, or ``None``.

        Returns the list shape ``new_context(client_certificates=...)`` expects
        — note Playwright's **camelCase** keys, not this model's snake_case.
        Accepts either a PFX bundle or a PEM cert+key pair; the PFX wins when
        both are set.  Fails fast when the gate is on but no material is
        configured, because the silent alternative is a run that quietly falls
        back to a login form and looks like "SSO is broken".

        The passphrase is wrapped in :class:`Secret`: masked in reprs, logs and
        Allure parameters, while the real value still travels over Playwright's
        JSON wire.
        """
        if not self.use_client_cert:
            return None
        if not self.client_cert_origin:
            raise ValueError(
                "FW_USE_CLIENT_CERT is on but FW_CLIENT_CERT_ORIGIN is empty — "
                "set it to the EXACT origin the certificate is valid for, "
                "e.g. https://sso.example.com"
            )
        entry: dict = {"origin": self.client_cert_origin}
        if self.client_cert_pfx:
            entry["pfxPath"] = self.client_cert_pfx
        elif self.client_cert_path and self.client_cert_key_path:
            entry["certPath"] = self.client_cert_path
            entry["keyPath"] = self.client_cert_key_path
        else:
            raise ValueError(
                "FW_USE_CLIENT_CERT is on but no certificate material was given — "
                "supply FW_CLIENT_CERT_PFX (a PFX/P12 bundle) or BOTH "
                "FW_CLIENT_CERT_PATH and FW_CLIENT_CERT_KEY_PATH (a PEM cert + key)."
            )
        if self.client_cert_passphrase:
            entry["passphrase"] = Secret(self.client_cert_passphrase)
        return [entry]

    @model_validator(mode="after")
    def _check_video_size(self) -> "Settings":
        """Video size is both dimensions or neither.

        Each falls back to its own window dimension, so setting one alone
        produced a mixed box (``FW_VIDEO_WIDTH=1280`` against a 1080-high window
        gave 1280x1080) and Playwright then letterboxed the picture inside it.
        Nobody means that; they mean "make the recording smaller".  Rejecting it
        at startup costs one line in the command and removes a silently ugly
        result.
        """
        if bool(self.video_width) != bool(self.video_height):
            raise ValueError(
                "FW_VIDEO_WIDTH and FW_VIDEO_HEIGHT must be set together "
                f"(got width={self.video_width}, height={self.video_height}). "
                "Set both to fix the recording size, or neither to inherit "
                "FW_WINDOW_WIDTH x FW_WINDOW_HEIGHT."
            )
        return self

    @model_validator(mode="after")
    def _check_timeouts(self) -> "Settings":
        """Fail-fast on timeout configurations that can't possibly work.

        Catches typos like FW_DEFAULT_TIMEOUT=60 with FW_PAGE_LOAD_TIMEOUT=10
        before they cause confusing failures mid-test.
        """
        tiers = (
            "probe_timeout", "default_timeout", "assertion_timeout",
            "page_load_timeout",
        )
        for name in tiers:
            # Written as one range so that ``nan`` fails it too.  The upper bound
            # catches milliseconds: FW_DEFAULT_TIMEOUT=5000 would wait 83 minutes.
            if not 0 < getattr(self, name) <= 600:
                raise ValueError(
                    f"{name} must be > 0 and at most 600 SECONDS (got {getattr(self, name)})"
                )

        # Tier ordering: a probe must be the shortest and nothing waits longer
        # than a page load.  A violation means the tiers no longer mean what
        # their names say.
        for shorter, longer in (
            ("probe_timeout", "default_timeout"),
            ("default_timeout", "assertion_timeout"),
            ("assertion_timeout", "page_load_timeout"),
        ):
            if getattr(self, shorter) > getattr(self, longer):
                raise ValueError(
                    f"{shorter} ({getattr(self, shorter)}) cannot exceed "
                    f"{longer} ({getattr(self, longer)})"
                )
        if self.slow_mo_ms < 0:
            raise ValueError(
                f"slow_mo_ms must be >= 0 (got {self.slow_mo_ms})"
            )
        return self


_instance: Settings | None = None


def get_settings() -> Settings:
    global _instance
    if _instance is None:
        _instance = Settings()
    return _instance


def current_settings() -> Settings | None:
    """The installed singleton, or ``None`` — never BUILDS one.

    ``get_settings()`` cannot answer "is one installed?", because asking
    installs one.  A caller that must save and restore the singleton around a
    scope (the framework-test isolation fixture) needs to distinguish "nothing
    installed yet" from "an instance is installed", and must not create one as
    a side effect of looking.
    """
    return _instance


def override_settings(s: Settings) -> None:
    global _instance
    _instance = s


def reset_settings() -> None:
    global _instance
    _instance = None


#: Fields the RUN fills, never the environment: the ``settings`` fixture (and
#: ``check_session.py``) overwrite them from a CLI option, so an exported
#: ``FW_*`` for one would be overwritten without a word.  Refused instead.
RUN_FILLED_FIELDS: dict[str, str] = {"env_name": "--env"}


def assert_known_env_vars() -> None:
    """Fail fast on ``FW_*`` env vars that match no ``Settings`` field.

    pydantic-settings' env source silently DROPS an unknown prefixed key
    (``FW_BROWSEER=chromium`` is ignored, not rejected — ``extra='forbid'``
    guards only the init/programmatic surface), so a typo would otherwise run
    the whole suite on defaults with CI green.  Called once at conftest import.
    The sweep itself was adopted from a sibling framework that hit the same
    silent-drop behaviour.  A field in :data:`RUN_FILLED_FIELDS` is refused the
    same way, with the option that does set it.
    """
    known = {
        f"FW_{name.upper()}" for name in Settings.model_fields if name not in RUN_FILLED_FIELDS
    }
    run_filled = {f"FW_{name.upper()}": flag for name, flag in RUN_FILLED_FIELDS.items()}
    offenders = sorted(
        key for key in os.environ
        if key.upper().startswith("FW_") and key.upper() not in known
    )
    if offenders:
        hints = [
            f"{key} is filled from {run_filled[key.upper()]} on every run — pass that instead"
            for key in offenders if key.upper() in run_filled
        ]
        raise RuntimeError(
            "Unknown FW_* environment variable(s): "
            + ", ".join(offenders)
            + ". Every FW_ var must match a Settings field "
            "(config/settings.py) — pydantic would silently ignore these and "
            "the run would proceed on defaults. Fix the spelling or unset them."
            + ("".join(f" {hint}." for hint in hints))
        )
