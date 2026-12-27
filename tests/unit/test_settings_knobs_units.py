"""Browser-free unit tests pinning framework configuration.

Each class's ``@allure.feature`` names the knob or contract it pins.
"""
from __future__ import annotations

import re

import allure
import pytest

from config.settings import Settings
from core.types import AppVersion, Browser


@allure.epic("Framework")
@allure.feature("Settings knobs (FW_ASSERTION_TIMEOUT)")
class TestAssertionTimeoutTier:
    """The session-global assertion default is its own tier."""

    @pytest.mark.regression
    def test_default_is_thirty_seconds(self):
        # User decision 2026-07-24: assertions wait for APP STATE — 30 s, not
        # Playwright's built-in 5 s.
        assert Settings().assertion_timeout == 30.0

    @pytest.mark.regression
    def test_cannot_undershoot_the_action_default(self):
        with pytest.raises(ValueError, match="assertion_timeout"):
            Settings(default_timeout=5.0, assertion_timeout=2.0)

    @pytest.mark.regression
    def test_cannot_exceed_page_load(self):
        with pytest.raises(ValueError, match="assertion_timeout"):
            Settings(assertion_timeout=45.0, page_load_timeout=30.0)


@allure.epic("Framework")
@allure.feature("Settings knobs (timeouts are seconds)")
class TestTimeoutRange:
    @pytest.mark.regression
    @pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf"), 5000])
    def test_a_value_that_cannot_be_seconds_is_rejected(self, value):
        with pytest.raises(ValueError, match="at most 600 SECONDS"):
            Settings(page_load_timeout=value)


@allure.epic("Framework")
@allure.feature("Settings knobs (FW_ALLURE_READ_STEPS)")
class TestAllureReadStepsKnob:
    """``FW_ALLURE_READ_STEPS`` controls whether the read/query trail lands in
    the Allure report as steps — the ``.log`` trail is unaffected either way.
    Its consumer is ``infrastructure/action_logging.py``; this pins the default
    and the off-path so the "actions-only report" switch can't silently regress.
    """

    @allure.story("Default: reads ARE Allure steps (full report)")
    @pytest.mark.regression
    def test_default_on(self):
        assert Settings().allure_read_steps is True

    @allure.story("false → actions-only report (reads stay log-only)")
    @pytest.mark.regression
    @pytest.mark.parametrize("raw", ["false", "0", "no"])
    def test_flips_off(self, monkeypatch, raw):
        monkeypatch.setenv("FW_ALLURE_READ_STEPS", raw)
        assert Settings().allure_read_steps is False


@allure.epic("Framework")
@allure.feature("Settings knobs (FW_ALLURE_ASSERT_STEPS)")
class TestAllureAssertStepsKnob:
    """``FW_ALLURE_ASSERT_STEPS`` controls whether each
    ``expect(locator).<matcher>()`` also becomes an Allure step.  Its consumer is
    ``infrastructure/action_logging.py::AssertionsProxy``, installed over
    ``expect`` by ``tests/conftest.py``.  The ``.log`` trail is unaffected either
    way — with the knob off the matchers keep logging and only the report goes
    quiet — so this pins the default and the off-path, the same pair the sibling
    read-steps knob carries.
    """

    @allure.story("Default: assertions ARE Allure steps")
    @pytest.mark.regression
    def test_default_on(self):
        assert Settings().allure_assert_steps is True

    @allure.story("false → assertions stay out of the report but keep logging")
    @pytest.mark.regression
    @pytest.mark.parametrize("raw", ["false", "0", "no"])
    def test_flips_off(self, monkeypatch, raw):
        monkeypatch.setenv("FW_ALLURE_ASSERT_STEPS", raw)
        assert Settings().allure_assert_steps is False


@allure.epic("Framework")
@allure.feature("Settings knobs: a set-but-empty boolean is UNSET")
class TestEmptyBooleanIsUnset:
    """``FW_X=""`` must fall back to the field's DECLARED DEFAULT.

    Both directions are asserted here — an empty value falls back, an explicit
    ``false`` still means False — because the interesting half is the one that
    used to be wrong: an empty value was coerced to ``False``, which INVERTED
    the knobs that default to True rather than confirming them.
    """

    @allure.story("Whitespace counts as empty, and arrives through the ENVIRONMENT")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "var, field",
        [
            ("FW_SCREENSHOT_ON_FAILURE", "screenshot_on_failure"),
            ("FW_LOG_ACTIONS", "log_actions"),
            ("FW_REQUIRE_AUTHENTICATION_DATA", "require_authentication_data"),
        ],
    )
    def test_whitespace_from_the_environment_keeps_the_default(
        self, monkeypatch, var, field,
    ):
        # `test_auth_mechanisms_units.py::TestEmptyBooleanGates` already covers
        # every bool field, so this adds only what that one cannot: the value
        # arrives through the real ENV var rather than a kwarg, and it is
        # WHITESPACE rather than "" — a YAML template renders a blank input into
        # a space just as readily as into nothing.  The three fields chosen are
        # the ones whose silent inversion actually cost something: no failure
        # screenshot, no action trail, no credential gate.
        monkeypatch.setenv(var, "  ")
        assert getattr(Settings(), field) is True

    @allure.story("An empty value never becomes an explicit false")
    @pytest.mark.regression
    def test_empty_is_not_the_same_as_an_explicit_false(self, monkeypatch):
        monkeypatch.setenv("FW_SCREENSHOT_ON_FAILURE", "")
        empty = Settings().screenshot_on_failure
        monkeypatch.setenv("FW_SCREENSHOT_ON_FAILURE", "false")
        explicit = Settings().screenshot_on_failure
        assert (empty, explicit) == (True, False), (
            "an unset template variable and a deliberate 'false' must not mean "
            "the same thing — that conflation is the defect this pins"
        )

    @allure.story("Every bool knob empty AT ONCE still builds on the defaults")
    @pytest.mark.regression
    def test_the_whole_model_survives_an_all_empty_environment(self, monkeypatch):
        # The sibling suite parametrises one field at a time; this is the shape a
        # half-filled CI template actually produces — every FW_ boolean exported
        # empty together.  It also pins the model_fields DERIVATION rather than a
        # count that would rot: a bool knob added tomorrow joins this assertion
        # the moment it is declared.
        bools = {
            name: f.default
            for name, f in Settings.model_fields.items()
            if f.annotation is bool
        }
        assert bools, "no bool fields discovered — the sweep would be vacuous"
        for name in bools:
            monkeypatch.setenv(f"FW_{name.upper()}", "")
        built = Settings()
        assert {n: getattr(built, n) for n in bools} == bools


@allure.epic("Framework")
@allure.feature("Replaced plugin fixture: no CLI option left behind")
class TestReplacedLaunchArgsMirrorsEveryOption:
    """`tests/conftest.py` REPLACES pytest-playwright's `browser_type_launch_args`.

    Replacing it means every CLI option that fixture owns upstream stops reaching
    launch unless we mirror it into `Settings` ourselves.  Two of the three were
    mirrored (`--headed`, `--slowmo`); `--browser-channel` was not.  That was
    survivable while `FW_BROWSER_CHANNEL` defaulted to `""` — the dropped flag
    visibly gave bundled Chromium — but once the default became `chrome`, a
    dropped `--browser-channel=msedge` silently ran Google Chrome and reported
    green, which is exactly the "which browser actually ran?" ambiguity the
    branded default exists to remove.

    This guards the CLASS of defect rather than the instance: it reads the
    INSTALLED plugin's source and fails when it grows an option we do not mirror,
    so the next upstream addition cannot go unnoticed the same way.
    """

    @staticmethod
    def _scraped_options() -> set[str]:
        """Every option name spelled in the replaced fixture's SOURCE.

        Text, so it sees options behind branches that no single run takes — a
        platform check, a debugger check.  Its weakness is the mirror image: a
        respelling the regex does not match makes it go quiet, which is exactly
        what ``_executed_options`` exists to notice.
        """
        import inspect

        import pytest_playwright.pytest_playwright as pp

        src = inspect.getsource(pp.browser_type_launch_args)
        return set(re.findall(r'getoption\(\s*"([^"]+)"', src))

    @staticmethod
    def _executed_options() -> set[str]:
        """Every option the fixture ACTUALLY asks for, observed by running it.

        Located independently of :meth:`_scraped_options` — it never reads the
        source text — which is the whole reason it can referee that scrape.  The
        sibling ``--disable-features`` guard once cross-checked two parses that
        SHARED a locator; they agreed while both were wrong, and that guard was
        deleted for it.  These two share nothing.

        The double exposes ``getoption`` and nothing else, so a fixture that
        reached for ``pytestconfig.option.headed`` instead would raise here
        rather than quietly recording nothing.

        Driven twice, answering every option truthy and then falsy, because an
        option read inside a branch is reached under only one of the two.
        """
        from types import SimpleNamespace

        import pytest_playwright.pytest_playwright as pp

        fixture = pp.browser_type_launch_args
        body = getattr(fixture, "__wrapped__", fixture)
        asked: set[str] = set()

        def _config(value):
            def getoption(name, *_args, **_kwargs):
                asked.add(name)
                return value

            return SimpleNamespace(getoption=getoption)

        for value in (1, 0):
            try:
                body(_config(value))
            except Exception as exc:  # broad on purpose — any failure is a shape change
                pytest.fail(
                    "could not run pytest-playwright's browser_type_launch_args "
                    f"against a recording config double ({type(exc).__name__}: "
                    f"{exc}). The fixture changed shape. Re-derive the option "
                    "list by hand and teach the double whatever it now needs — "
                    "do NOT delete this, it is the only thing that can notice "
                    "the source scrape going blind."
                )
        return asked

    @allure.story("The source scrape still sees what the fixture actually reads")
    @pytest.mark.regression
    def test_the_scrape_has_not_gone_blind(self):
        # This replaces a floor (``len(upstream) >= 3``) that stood in for "the
        # parse worked" and was wrong in both directions: a fixture reading four
        # options with one call spelled in single quotes satisfies a floor of
        # three while hiding the fourth, and a fixture that legitimately reads
        # only two fails the floor while parsing perfectly.  No count can tell
        # "read half" from "upstream has half as many" — only a second,
        # independently located observation can, and it needs no number.
        #
        # ONE-WAY on purpose.  The scrape may legitimately see MORE than the
        # drive (an option read only under a branch neither pass takes); it must
        # never see LESS.
        unseen = sorted(self._executed_options() - self._scraped_options())
        assert not unseen, (
            "pytest-playwright's browser_type_launch_args reads "
            f"{unseen}, but the source scrape in _scraped_options cannot see "
            "them — the regex no longer matches how the plugin spells its "
            "getoption calls, so the guard below is covering less than it "
            "appears to. Fix the pattern, then re-check the mirroring."
        )

    @allure.story("Every option the replaced fixture consumes is mirrored by ours")
    @pytest.mark.regression
    def test_no_upstream_option_is_dropped(self):
        import inspect

        from tests import conftest

        ours = inspect.getsource(conftest.settings.__wrapped__)
        # The UNION: each observer covers the other's blind spot — text sees
        # untaken branches, execution sees spellings the regex misses.  Their
        # DISAGREEMENT is a failure of its own, pinned next door in
        # test_the_scrape_has_not_gone_blind; here they are simply pooled, so
        # this guard covers an option that only one of them can see.
        upstream = self._scraped_options() | self._executed_options()
        missing = sorted(o for o in upstream if f'"{o}"' not in ours)
        assert not missing, (
            "tests/conftest.py replaces pytest-playwright's browser_type_launch_args, "
            f"so these CLI options it consumes never reach launch: {missing}. "
            "Mirror each into the `settings` fixture's `overrides` (see --slowmo)."
        )

    @staticmethod
    def _drive_settings_fixture(cli: dict | None = None):
        """Run the real ``settings`` fixture body with a stubbed pytest Config.

        ``cli`` overrides the "no flag passed" baseline for the options the
        replaced fixture owns upstream, so every one of them can be pinned by
        what it DOES rather than by its presence in the source text.
        """
        from types import SimpleNamespace

        from config.settings import current_settings, override_settings, reset_settings
        from tests import conftest

        opts = {"--browser": [], "--headed": False, "--slowmo": 0,
                "--browser-channel": ""}
        opts.update(cli or {})
        request = SimpleNamespace(
            config=SimpleNamespace(getoption=lambda n, d=None: opts.get(n, d))
        )
        saved = current_settings()
        try:
            return conftest.settings.__wrapped__(request, {"APP_VERSION": next(iter(AppVersion)).value})
        finally:
            reset_settings()
            if saved is not None:
                override_settings(saved)

    @allure.story("--browser-channel actually reaches Settings AND the launch args")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "channel,expected_setting,expected_launch",
        [
            ("msedge", "msedge", "msedge"),
            ("chromium", "chromium", None),   # the bundled-engine escape hatch
            ("", "chrome", "chrome"),         # no flag -> the framework default
        ],
    )
    def test_browser_channel_reaches_launch(self, channel, expected_setting, expected_launch):
        # BEHAVIOURAL on purpose.  The first version of this guard asserted only
        # that the string "--browser-channel" appeared in the fixture's source,
        # which a mutation that reads the option and then discards it passes
        # green — i.e. it did not pin the very regression it was written for.
        from infrastructure.browser_manager import build_launch_args

        cfg = self._drive_settings_fixture({"--browser-channel": channel})
        assert cfg.browser_channel == expected_setting
        assert build_launch_args(cfg).get("channel") == expected_launch

    @allure.story("--browser and --env reach Settings: each environment has its own profile folder")
    @pytest.mark.regression
    def test_browser_and_env_reach_settings(self):
        cfg = self._drive_settings_fixture({"--browser": ["firefox"], "--env": "qa"})
        assert (cfg.browser, cfg.env_name) == ("firefox", "qa")

    @allure.story("--headed reaches the launch args, not just the source text")
    @pytest.mark.regression
    def test_headed_reaches_launch(self, monkeypatch):
        # FW_HEADLESS=true is REQUIRED, not tidiness.  The first version of this
        # test omitted it and was unfalsifiable: on a machine whose ambient
        # headless is already False, "--headed gives headless False" is true
        # whether or not the fixture does anything, and a mutation that reads the
        # option and discards it passed green.  Forcing the ambient to the
        # OPPOSITE is what makes the override the only thing that can produce the
        # expected value.
        from infrastructure.browser_manager import build_launch_args

        monkeypatch.setenv("FW_HEADLESS", "true")
        from config.settings import Settings

        assert Settings().headless is True, "precondition: ambient must be headless"

        cfg = self._drive_settings_fixture({"--headed": True})
        assert cfg.headless is False
        assert build_launch_args(cfg)["headless"] is False

    @allure.story("--headed is a ONE-WAY override: absent means 'do not touch'")
    @pytest.mark.regression
    def test_absent_headed_does_not_force_headless(self, monkeypatch):
        # Discovered by writing the test above with the obvious two-way
        # parametrisation, which failed: the fixture sets
        # ``overrides["headless"] = False`` only when the flag is truthy, so
        # ``--headed`` absent leaves whatever FW_HEADLESS resolved to.  That is
        # correct — a CLI flag nobody passed must not override an env var
        # somebody did — and it is worth a pin of its own, because "make it
        # symmetric" is a tempting and wrong simplification.
        from config.settings import Settings

        # FW_HEADLESS=false, the OPPOSITE of the sibling test's ambient, and for
        # the same reason: the two tests must disagree about the starting point or
        # one mutation can satisfy both.  Measured — with both set to "true", a
        # mutation making --headed a two-way switch survived, because
        # ``not False`` happened to equal the ambient.  Here it cannot: a two-way
        # switch would compute headless=True against an ambient of False.
        monkeypatch.setenv("FW_HEADLESS", "false")
        ambient = Settings().headless
        assert ambient is False, "precondition: ambient must be headed"
        cfg = self._drive_settings_fixture({"--headed": False})
        assert cfg.headless is ambient

    @allure.story("--slowmo reaches the launch args in MILLISECONDS")
    @pytest.mark.parametrize("slowmo,expected", [(250, 250), (0, None)])
    @pytest.mark.regression
    def test_slowmo_reaches_launch(self, slowmo, expected):
        # Also pins the units boundary: upstream --slowmo is milliseconds and the
        # launch kwarg is milliseconds, while this project's seconds/_ms naming
        # rule makes a stray /1000 look plausible to a reader. 0 must produce no
        # key at all rather than slow_mo=0, which upstream treats as "unset".
        from infrastructure.browser_manager import build_launch_args

        cfg = self._drive_settings_fixture({"--slowmo": slowmo})
        assert cfg.slow_mo_ms == slowmo
        assert build_launch_args(cfg).get("slow_mo") == expected


@allure.epic("Framework")
@allure.feature("Window and sandbox reach the browser")
class TestWindowAndSandbox:
    @pytest.mark.regression
    @pytest.mark.parametrize(("knobs", "arg"), [
        ({"headless": False}, "--start-maximized"),
        ({"headless": True}, "--window-size=800,600"),
        ({"in_container": True}, "--disable-dev-shm-usage"),
        ({"browser": Browser.FIREFOX}, "--width=800"),
        ({"browser": Browser.FIREFOX}, "--height=600"),
    ])
    def test_launch_argument(self, knobs, arg):
        from infrastructure.browser_manager import build_launch_args

        assert arg in build_launch_args(Settings(window_width=800, window_height=600, **knobs))["args"]

    @pytest.mark.regression
    def test_the_sandbox_is_off_only_in_a_container(self):
        from infrastructure.browser_manager import build_launch_args

        assert build_launch_args(Settings(in_container=True))["chromium_sandbox"] is False
        assert build_launch_args(Settings(in_container=False))["chromium_sandbox"] is True

    @pytest.mark.regression
    def test_firefox_gets_its_preferences(self):
        from infrastructure.browser_manager import build_launch_args

        prefs = build_launch_args(Settings(browser=Browser.FIREFOX))["firefox_user_prefs"]
        assert prefs["signon.rememberSignons"] is False

    @pytest.mark.regression
    def test_a_visible_window_sets_the_page_size(self):
        from infrastructure.browser_manager import build_context_args

        headed = build_context_args(Settings(headless=False))
        assert headed["no_viewport"] is True and "viewport" not in headed


@allure.epic("Framework")
@allure.feature("The report records WHICH browser build ran")
class TestAllureEnvironmentRecordsChannel:
    @allure.story("environment.properties carries the launch channel")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "channel,expected",
        [("chrome", "chrome"), ("msedge", "msedge"), ("chromium", "bundled")],
    )
    def test_channel_is_written(self, tmp_path, channel, expected):
        # Without this line "Browser=chromium" is the same string whether the run
        # used the bundled engine or real Chrome — and "which browser was this?"
        # is the first question a failed cert-store or autofill run raises.
        from utils.screenshot import attach_allure_environment

        attach_allure_environment(
            Settings(browser_channel=channel), None, str(tmp_path)
        )
        written = (tmp_path / "environment.properties").read_text(encoding="utf-8")
        assert f"Channel={expected}" in written, written

    @allure.story("The login in APP_URL stays out of the report")
    @pytest.mark.regression
    def test_the_login_in_the_address_is_hidden(self, tmp_path):
        from utils.screenshot import attach_allure_environment

        attach_allure_environment(Settings(), {"APP_URL": "https://qa:S3CRET@stage.example.com/app"}, str(tmp_path))
        written = (tmp_path / "environment.properties").read_text(encoding="utf-8")
        assert "URL=https://qa:****@stage.example.com/app\n" in written, "the password is in the file"

    @allure.story("A non-Chromium engine reports no channel, because none was applied")
    @pytest.mark.parametrize("engine", [Browser.FIREFOX, Browser.WEBKIT])
    @pytest.mark.regression
    def test_no_channel_is_claimed_for_engines_that_have_none(self, tmp_path, engine):
        # FW_BROWSER_CHANNEL defaults to "chrome", so a `FW_BROWSER=firefox` run
        # carries a channel string it can never use: `channel` is a Chromium-only
        # launch argument and `build_launch_args` never passed one for these
        # engines.  The report nonetheless printed `Channel=chrome`, documenting a
        # browser build that did not run — the one question this file exists to
        # answer, answered wrongly.
        from utils.screenshot import attach_allure_environment

        cfg = Settings(browser=engine, browser_channel="chrome")
        assert cfg.launch_channel() is None, (
            "launch_channel() must answer what will actually be LAUNCHED; "
            f"{engine.value} has no channel concept"
        )
        attach_allure_environment(cfg, None, str(tmp_path))
        written = (tmp_path / "environment.properties").read_text(encoding="utf-8")
        assert "Channel=chrome" not in written, written
        assert "Channel=bundled" in written, written
        # The LAUNCH side of the same property is already pinned by
        # test_auth_mechanisms_units.py::TestBrowserChannel::
        # test_channel_skipped_for_other_engines; only the REPORT side was
        # unguarded, which is why environment.properties could claim a
        # channel the launch never received.
