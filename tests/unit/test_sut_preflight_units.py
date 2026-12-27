"""The SUT pre-flight: one readable line instead of a cascade of red.

Without it, a run against a stopped app fails one test at a time on
``net::ERR_CONNECTION_REFUSED`` — dozens of failures that read like a framework
fault rather than "the app is not started".  This check used to live in a
PowerShell launcher, which meant CI, the IDE and every non-Windows user went
without it; moving it into ``env_config`` gave it to every entry point.

Two behaviours are load-bearing and easy to get wrong:

* **Any HTTP status means UP** — including 401/403/404.  A corporate SUT may
  legitimately refuse an unauthenticated ``GET /``, and that still proves a
  server is listening.  Treating a 401 as "down" would block exactly the SSO
  targets this framework exists to support.
* **Exiting non-zero.**  ``pytest.exit`` defaults to returncode 0; a pre-flight
  that stopped the run and then reported success would be the same trap as the
  silent credential skip.
* **TLS posture matches the browser context.**  ``urlopen`` verifies the chain by
  default while the browser (``FW_IGNORE_HTTPS_ERRORS``, default True) does not.
  If the probe were stricter than the browser, a staging SUT behind a self-signed
  certificate — the case that knob exists for — would answer the browser fine and
  still abort the session with "SUT is not answering".
"""
from __future__ import annotations

import ssl
import urllib.error
import warnings
from pathlib import Path
from types import SimpleNamespace

import allure
import pytest

from config.settings import Settings, override_settings, reset_settings
from core.types import AppVersion
from tests import conftest
from tests.conftest import (
    assert_sut_is_up,
    environment_is_required,
    preflight_runs_on_controller,
    should_warn_about_unloadable_environment,
)

# The repo root, derived from THIS file rather than from the cwd — see _config().
_REPO_ROOT = Path(__file__).resolve().parents[2]
_PLAIN_HTTP = ssl.SSLError(1, "wrong version number")
_PLAIN_HTTP.reason = "WRONG_VERSION_NUMBER"



@allure.epic("Framework")
@allure.feature("A guard file is a MODULE, not any test_-prefixed name")
class TestGuardFileNeedsAPyModule:
    """The DANGEROUS direction of the ``tests/test_*.py`` rule.

    A truthy guard-file answer switches off both controller gates — the
    environment requirement and the SUT pre-flight — so the rule has to be
    exact.  Measured before this pin: deleting ``and resolved.suffix == ".py"``
    left the whole browser-free suite green.
    """

    @allure.story("`tests/test_*.py` really is a browser-free selection")
    @pytest.mark.regression
    def test_a_guard_module_is_browser_free(self):
        # The CONTROL, and load-bearing: ``False`` is this predicate's
        # conservative default, so without a positive case a predicate that
        # answered False for everything would satisfy every case below.
        cfg = _config(args=("tests/test_versioning.py",),
                      resolved=("tests/test_versioning.py",))
        assert conftest.selection_is_browser_free(cfg) is True
        assert environment_is_required(cfg) is False

    @allure.story("A test_-prefixed name that is not a .py module is NOT")
    @pytest.mark.parametrize(
        "name",
        [
            "tests/test_data",         # a DIRECTORY that happens to be test_-prefixed
            "tests/test_orders.json",  # a data file, .json not .py
            "tests/conftest.py",       # a .py module directly under tests/ WITHOUT the prefix
        ],
    )
    @pytest.mark.regression
    def test_a_non_module_is_not_a_guard_file(self, name):
        # A directory and a data file, both ``test_``-prefixed and both directly
        # under tests/.  Neither is a guard module, and treating either as one
        # would silently disable the environment gate and the SUT pre-flight for
        # whatever it actually contains.
        cfg = _config(args=(name,), resolved=(name,))
        assert conftest.selection_is_browser_free(cfg) is False
        assert environment_is_required(cfg) is True


@allure.epic("Framework")
@allure.feature("Selection resolves against the INVOCATION dir")
class TestSelectionResolvesAgainstTheInvocationDir:
    """``selection_is_browser_free`` must read the invocation dir, not the cwd.

    The mirror of ``TestPathsResolveAgainstTheInvocationDir`` in
    ``test_framework_optin_units.py``, and NOT a duplicate of it: that class
    pins ``framework_tests_explicitly_requested``.  The two predicates carry the
    same resolution line separately, and mutating one was measured to leave the
    other's tests fully green — so one pin each is the minimum that covers both.
    """

    @allure.story("`cd tests && pytest unit` is a browser-free selection")
    @pytest.mark.regression
    def test_relative_to_the_invocation_dir(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        cfg = _config(args=("unit",), resolved=("unit",),
                      invocation_dir=_REPO_ROOT / "tests")
        assert conftest.selection_is_browser_free(cfg) is True
        assert environment_is_required(cfg) is False

    @allure.story("A repo-relative path survives a foreign cwd")
    @pytest.mark.regression
    def test_repo_relative_survives_a_foreign_cwd(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        cfg = _config(args=("tests/unit",), resolved=("tests/unit",))
        assert conftest.selection_is_browser_free(cfg) is True
        assert environment_is_required(cfg) is False

    @allure.story("The same spelling under a DIFFERENT invocation dir does not")
    @pytest.mark.regression
    def test_foreign_invocation_dir(self, monkeypatch, tmp_path):
        # chdir to the repo root on purpose: a cwd-reading implementation answers
        # True here, so this is red for that implementation wherever the suite ran.
        monkeypatch.chdir(_REPO_ROOT)
        cfg = _config(args=("tests/unit",), resolved=("tests/unit",),
                      invocation_dir=tmp_path)
        assert conftest.selection_is_browser_free(cfg) is False
        assert environment_is_required(cfg) is True


@allure.epic("Framework")
@allure.feature("reports/ does not accumulate empty run folders")
class TestNoReportFolderForListings:
    """Measured before this guard: 1976 run directories and 943.8 MB, 1254 of
    them created in a single day, every one of them from an invocation that could
    not write an artefact.  Nothing is deleted by the fix, and nothing may be."""

    @allure.story("A listing invocation produces no report, so it gets no folder")
    @pytest.mark.parametrize(
        "flag",
        ["collectonly", "setupplan", "showfixtures", "show_fixtures_per_test", "markers", "help"],
    )
    @pytest.mark.regression
    def test_listing_flags_produce_no_report(self, flag):
        option = SimpleNamespace(
            collectonly=False, setupplan=False, setuponly=False,
            showfixtures=False, show_fixtures_per_test=False,
        )
        setattr(option, flag, True)
        assert conftest.produces_no_report(option) is True

    @allure.story("--setup-only DOES execute fixtures, so it keeps its log folder")
    @pytest.mark.regression
    def test_setup_only_still_gets_a_folder(self):
        # The one exclusion, and it is not an oversight: --setup-only runs fixture
        # setup, so its test.log has content.  Suppressing its folder would also
        # point pytest-playwright's session-scoped delete_output_dir at reports/
        # itself instead of at this run's subfolder.
        option = SimpleNamespace(
            collectonly=False, setupplan=False, setuponly=True,
            showfixtures=False, show_fixtures_per_test=False,
        )
        assert conftest.produces_no_report(option) is False

    @allure.story("The predicate is actually WIRED to the mkdir")
    @pytest.mark.regression
    def test_listing_run_creates_no_directory_on_disk(self, tmp_path):
        """Runs a real pytest and counts folders, because the predicate alone is
        not the behaviour.

        Measured: with the call site mutated back to an unconditional ``mkdir``,
        every predicate test above still passed.  A guard that pins a helper but
        not its use pins nothing that a user can observe.
        """
        import subprocess
        import sys

        reports = _REPO_ROOT / "reports"
        before = {d.name for d in reports.iterdir() if d.is_dir()}
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/e2e", "--collect-only",
             "-q", "--no-header", "-p", "no:cacheprovider", "--env=shopmock_v1"],
            cwd=_REPO_ROOT, capture_output=True, text=True, timeout=300,
        )
        # Assert the run SUCCEEDED before counting.  The first version of this
        # test omitted this and passed for the wrong reason: skipping the mkdir
        # without also skipping the log FileHandler made --collect-only die with
        # an INTERNALERROR, and a dead run creates no folders either.
        assert run.returncode == 0, (
            "the listing itself failed:\n" + (run.stdout + run.stderr)[-2000:]
        )
        after = {d.name for d in reports.iterdir() if d.is_dir()}
        # Set difference, not a count, and only folders named for THIS listing's
        # environment: other pytest processes may be running concurrently in
        # this checkout (measured: a v2 run started in the same second and its
        # run_…_shopmock_v2 folder failed this test).  A --collect-only run
        # produces exactly none of its own.
        created = {name for name in after - before if name.endswith("_shopmock_v1")}
        assert not created, (
            "a --collect-only run created reports/ folders, so the "
            f"produces_no_report gate is not wired to the mkdir: {sorted(created)} "
            "(unless a concurrent --env=shopmock_v1 run in this checkout made it)"
        )

    @allure.story("An ordinary run always gets one")
    @pytest.mark.regression
    def test_real_run_gets_a_folder(self):
        option = SimpleNamespace(
            collectonly=False, setupplan=False, setuponly=False,
            showfixtures=False, show_fixtures_per_test=False,
        )
        assert conftest.produces_no_report(option) is False


@allure.epic("Framework")
@allure.feature("SUT pre-flight: the broken-environment notice")
class TestUnloadableEnvironmentNotice:
    """The notice must fire for exactly the runs that were EXCUSED from needing
    an environment because they only print a listing.

    Written because the predicate it guards shipped unpinned once already: the
    previous version could be replaced with ``return False`` outright, or
    reverted to the original ``--collect-only``-only bug, and the whole
    browser-free suite stayed green at 396 passed.  Every branch below is a
    mutation that used to survive.
    """

    @allure.story("Every listing mode that was excused gets told its --env is broken")
    @pytest.mark.parametrize("flag", ["collectonly", "setupplan", "showfixtures",
                                      "show_fixtures_per_test"])
    @pytest.mark.regression
    def test_listing_modes_are_warned(self, flag):
        cfg = _config(args=("tests/e2e",), resolved=("tests/e2e",))
        setattr(cfg.option, flag, True)
        assert should_warn_about_unloadable_environment(cfg) is True

    @allure.story("--setup-only is NOT a listing: it runs setup, so it fails loudly instead")
    @pytest.mark.regression
    def test_setup_only_is_not_warned_because_it_is_not_excused(self):
        # Measured: `--setup-only --env=nonexistent` exits 4, because it RUNS
        # fixture setup and env_config raises there.  A "this listing is still
        # valid" note on a run that just died with exit 4 is worse than silence,
        # and an earlier version of the predicate printed exactly that.
        cfg = _config(args=("tests/e2e",), resolved=("tests/e2e",))
        cfg.option.setuponly = True
        cfg.option.setupplan = False
        assert environment_is_required(cfg) is True, (
            "precondition: --setup-only must still REQUIRE an environment"
        )
        assert should_warn_about_unloadable_environment(cfg) is False

    @allure.story("A real run is not warned - it is failed")
    @pytest.mark.regression
    def test_real_run_is_not_warned(self):
        cfg = _config(args=("tests/e2e",), resolved=("tests/e2e",))
        assert should_warn_about_unloadable_environment(cfg) is False

    @allure.story("A browser-free selection expects no environment, so the note would be noise")
    @pytest.mark.regression
    def test_browser_free_selection_is_not_warned(self):
        cfg = _config(args=("tests/unit",), resolved=("tests/unit",))
        cfg.option.collectonly = True
        assert should_warn_about_unloadable_environment(cfg) is False

    @allure.story("A worker never emits it - the controller already answered")
    @pytest.mark.regression
    def test_worker_is_silent(self):
        cfg = _config(args=("tests/e2e",), resolved=("tests/e2e",))
        cfg.option.collectonly = True
        cfg.workerinput = {"workerid": "gw1"}
        assert should_warn_about_unloadable_environment(cfg) is False


@allure.epic("Framework")
@allure.feature("SUT pre-flight")
class TestAssertSutIsUp:
    @allure.story("A reachable SUT passes silently")
    @pytest.mark.regression
    def test_reachable_passes(self, monkeypatch):
        class _Response:
            def close(self):
                pass

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, **k: _Response()
        )
        assert_sut_is_up("http://localhost:5002")  # must not raise

    @allure.story("An HTTP error status still counts as UP")
    @pytest.mark.regression
    @pytest.mark.parametrize("status", [401, 403, 404, 500])
    def test_http_status_counts_as_up(self, monkeypatch, status):
        def _raise(*_a, **_k):
            raise urllib.error.HTTPError(
                "http://sso.example.com", status, "nope", {}, None
            )

        monkeypatch.setattr("urllib.request.urlopen", _raise)
        assert_sut_is_up("https://sso.example.com")  # the server answered

    @allure.story("A server that ends the TLS handshake is UP: it wants a client certificate")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("error", "up"),
        [
            (urllib.error.URLError(ssl.SSLError(1, "alert certificate required")), True),
            (ConnectionResetError(10054, "reset by peer"), True),  # how Windows reports it
            (urllib.error.URLError(ssl.SSLCertVerificationError(1, "self-signed")), False),
            (urllib.error.URLError(_PLAIN_HTTP), False),
        ],
        ids=["TLS alert", "connection reset", "certificate we reject", "plain HTTP behind https://"],
    )
    def test_refused_handshake_counts_as_up(self, monkeypatch, error, up):
        def _raise(*_a, **_k):
            raise error

        monkeypatch.setattr("urllib.request.urlopen", _raise)
        if up:
            assert_sut_is_up("https://mtls.example.com")
            with pytest.raises(pytest.exit.Exception):  # over plain HTTP it means "down"
                assert_sut_is_up("http://mtls.example.com")
        else:
            with pytest.raises(pytest.exit.Exception):
                assert_sut_is_up("https://mtls.example.com")

    @allure.story("The probe waits as long as the browser would")
    @pytest.mark.regression
    def test_limit_is_the_page_load_tier(self, monkeypatch):
        seen: dict = {}

        class _Response:
            def close(self):
                pass

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *_a, **k: seen.update(k) or _Response()
        )
        override_settings(Settings(page_load_timeout=42.0))
        try:
            assert_sut_is_up("http://localhost:5002")
        finally:
            reset_settings()
        assert seen["timeout"] == 42.0

    @allure.story("https://user:password@host works in the browser, so it must pass here")
    @pytest.mark.regression
    def test_the_login_in_the_address_is_left_out_and_not_printed(self, monkeypatch):
        asked = []

        def _refuse(address, **_k):
            asked.append(address)
            raise urllib.error.URLError("connection refused")

        monkeypatch.setattr("urllib.request.urlopen", _refuse)
        with pytest.raises(pytest.exit.Exception) as excinfo:
            assert_sut_is_up("https://qa:S3CRET@stage.example.com/app")
        assert asked == ["https://stage.example.com/app"]
        assert "https://qa:****@stage.example.com/app" in str(excinfo.value.msg)

    @allure.story("A transport failure stops the session, non-zero")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "error",
        [
            urllib.error.URLError("connection refused"),
            TimeoutError("timed out"),
            ValueError("unknown url type"),
        ],
    )
    def test_transport_failure_exits(self, monkeypatch, error):
        def _raise(*_a, **_k):
            raise error

        monkeypatch.setattr("urllib.request.urlopen", _raise)
        with pytest.raises(pytest.exit.Exception) as excinfo:
            assert_sut_is_up("http://localhost:5999")
        assert excinfo.value.returncode == pytest.ExitCode.USAGE_ERROR, (
            "a stopped app must not be reported as a green run"
        )
        assert "http://localhost:5999" in str(excinfo.value.msg)
        assert "run_all.py" in str(excinfo.value.msg), "the message must say how to fix it"


@allure.epic("Framework")
@allure.feature("SUT pre-flight")
class TestPreflightTlsMirrorsTheBrowser:
    """The probe must not be stricter about TLS than the browser context is.

    Pins the contract narrowed after the code review: an HTTPS SUT behind a
    self-signed / internal-CA certificate is UP when ``FW_IGNORE_HTTPS_ERRORS``
    is on, because that is exactly the posture ``build_context_args`` hands
    Playwright.
    """

    @staticmethod
    def _capture_context(monkeypatch) -> dict:
        """Record the ``context=`` kwarg the probe passes to ``urlopen``."""
        seen: dict = {}

        class _Response:
            def close(self):
                pass

        def _urlopen(url, *_a, **kwargs):
            seen["context"] = kwargs.get("context")
            return _Response()

        monkeypatch.setattr("urllib.request.urlopen", _urlopen)
        return seen

    @allure.story("HTTPS + FW_IGNORE_HTTPS_ERRORS=true → certificate not verified")
    @pytest.mark.regression
    def test_https_tolerant_when_knob_on(self, monkeypatch):
        seen = self._capture_context(monkeypatch)
        assert_sut_is_up("https://staging.example.com")  # must not raise
        context = seen["context"]
        assert context is not None, (
            "a verifying context would reject the self-signed staging certs "
            "FW_IGNORE_HTTPS_ERRORS exists to tolerate"
        )
        assert context.verify_mode is ssl.CERT_NONE
        assert context.check_hostname is False

    @allure.story("HTTPS + FW_IGNORE_HTTPS_ERRORS=false → chain verified again")
    @pytest.mark.regression
    def test_https_strict_when_knob_off(self, monkeypatch):
        override_settings(Settings(ignore_https_errors=False))
        try:
            seen = self._capture_context(monkeypatch)
            assert_sut_is_up("https://hardened.example.com")
            assert seen["context"] is None, (
                "with the knob off the probe must fall back to urlopen's "
                "default (verifying) context, matching the browser"
            )
        finally:
            reset_settings()

    @allure.story("Plain HTTP is as tolerant: it may redirect to https with an internal certificate")
    @pytest.mark.regression
    def test_http_passes_the_same_context(self, monkeypatch):
        seen = self._capture_context(monkeypatch)
        assert_sut_is_up("http://localhost:5002")
        assert seen["context"].verify_mode == ssl.CERT_NONE


def _config(numprocesses=None, workerinput=None, collectonly=False, m="", args=(),
            resolved=None, invocation_dir=_REPO_ROOT, pyargs=False):
    """Minimal stand-in for a pytest Config: only the fields the gate reads.

    ``invocation_params`` carries both ``dir`` and ``args`` because the gate
    delegates to ``selection_is_browser_free``, which resolves path arguments
    against the invocation directory.  (Deliberately NOT
    ``framework_tests_explicitly_requested``, which this docstring used to name:
    that one answers "are the framework tests INCLUDED" with a substring test,
    and reusing it here was measured to disable both fail-fasts for
    ``-m "not framework"``.)

    ``dir`` is the REPO ROOT, not ``Path.cwd()``.  The production code resolves
    path arguments against the invocation dir precisely so the gate works from
    any cwd and from the IDE; pinning the double to cwd threw that property away
    and made these tests pass only when pytest was launched from the repo root.
    Measured before the fix: ``cd tests && pytest unit/`` gave 10 failures here
    and in ``test_framework_optin_units.py`` — a false red on an invocation the
    production code goes out of its way to support.

    ``invocation_dir`` is overridable for the same reason.  At the default the
    invocation dir and the process cwd are the SAME directory, so no case using
    it can tell which of the two the predicate read; the property is observable
    only once they differ.
    """
    cfg = SimpleNamespace(
        option=SimpleNamespace(
            numprocesses=numprocesses, collectonly=collectonly, markexpr=m
        ),
        invocation_params=SimpleNamespace(dir=invocation_dir, args=tuple(args)),
    )
    # ``config.args`` is what the predicates actually read — pytest's RESOLVED
    # selection.  It defaults to *args* because for a plain path argument the two
    # are the same; pass ``resolved=`` explicitly to model a command line where
    # they DIVERGE, which is the whole point of reading the resolved one.
    cfg.args = list(args if resolved is None else resolved)
    if workerinput is not None:
        cfg.workerinput = workerinput
    cfg.getoption = lambda name, default=None: {"-m": m, "pyargs": pyargs}.get(name, default)
    return cfg


@allure.epic("Framework")
@allure.feature("SUT pre-flight: xdist safety")
class TestPreflightRunsOnController:
    """Where the probe fires, per run shape.

    ``pytest.exit`` inside an xdist worker is not a louder failure — it is a
    BROKEN one: the run ends with exit 3 and an INTERNALERROR traceback instead
    of the documented exit 4 (``USAGE_ERROR``) plus one readable line, and the
    message never reaches the terminal at all.  RUNNING.md and IND both state
    the exit-4 guarantee, and the run shape that broke it —
    ``-m "not destructive" -n auto`` — is the one RUNNING.md recommends for CI.
    """

    @allure.story("Serial run: the env_config fixture keeps the probe")
    @pytest.mark.regression
    def test_serial_does_not_hoist(self):
        assert preflight_runs_on_controller(_config()) is False

    @allure.story("Parallel controller: hoisted, so no worker ever calls exit")
    @pytest.mark.regression
    @pytest.mark.parametrize("n", [1, 2, 3, 16])
    def test_controller_under_xdist_hoists(self, n):
        # n=1 included deliberately: xdist turns ANY truthy -n into a distributed
        # run and spawns gw0, so `-n 1` is NOT serial. Treating it as such left
        # the probe in the worker — measured, exit 3 + INTERNALERROR — and
        # `-n auto` lands here on any single-vCPU CI container.
        assert preflight_runs_on_controller(_config(numprocesses=n)) is True

    @allure.story("A WORKER must never probe — pytest.exit there corrupts the session")
    @pytest.mark.regression
    def test_worker_never_hoists(self):
        # The bug this pins: exit from a worker leaves an item marked running,
        # and the controller dies on `assert not crashitem` (xdist/dsession.py).
        cfg = _config(numprocesses=None, workerinput={"workerid": "gw0", "workercount": 2})
        assert preflight_runs_on_controller(cfg) is False

    @allure.story("--collect-only never touches the SUT, parallel or not")
    @pytest.mark.regression
    def test_collect_only_does_not_probe(self):
        cfg = _config(numprocesses=4, collectonly=True)
        assert preflight_runs_on_controller(cfg) is False

    @allure.story("-m framework needs no SUT even under -n")
    @pytest.mark.regression
    def test_framework_selection_does_not_probe(self):
        cfg = _config(numprocesses=4, m="framework")
        assert preflight_runs_on_controller(cfg) is False


@allure.epic("Framework")
@allure.feature("SUT pre-flight: environment gate")
class TestEnvironmentIsRequired:
    """Who has to be able to load ``config/environments.json``.

    A bad ``--env`` used to be diagnosed at collection and then thrown away, so
    the error re-surfaced at fixture setup once per test and again on the
    ``--reruns=1`` retry: ``--env=nonexistent`` over five tests measured as
    "5 errors, 5 rerun" — ten tracebacks for one typo. It is now a single
    ``pytest.UsageError`` raised on the controller before anything is scheduled.

    The gate is answered from the COMMAND LINE on purpose. The item-level answer
    ("does the final selection contain a browser test?") only exists after
    pytest's own -k/-m deselection, in a hook xdist runs inside the workers —
    and raising there was measured to give exit 3 plus 39 INTERNALERROR lines,
    reproducing the very cascade this fix removes.
    """

    @allure.story("A browser run must be able to load the environment")
    @pytest.mark.regression
    def test_plain_run_requires_environment(self):
        assert environment_is_required(_config()) is True

    @allure.story("-m framework must keep working on a fresh clone with no config")
    @pytest.mark.regression
    def test_framework_selection_needs_no_environment(self):
        # Documented promise: no app, no credentials, no config. Eager
        # validation must not outrank it.
        assert environment_is_required(_config(m="framework")) is False

    @allure.story("A marker expression that can still admit e2e DOES need the environment")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "marker_expr",
        [
            "framework or smoke",   # selects e2e too
            "not framework",        # selects ONLY e2e — the worst case
            "e2e and not framework",
            "smoke",
        ],
    )
    def test_mixed_selection_still_requires_environment(self, marker_expr):
        # The gate used to reuse framework_tests_explicitly_requested(), an
        # INCLUSION predicate doing a substring test — so every expression here
        # switched the fail-fasts OFF for a selection full of browser tests.
        # Measured at the time: `-m "not framework"` under -n 2 against a dead
        # SUT gave exit 3 and 39 INTERNALERROR lines, and a bad --env gave the
        # per-test cascade back ("5 errors, 5 rerun").
        assert environment_is_required(_config(m=marker_expr)) is True

    @allure.story("A path list mixing unit and e2e still requires the environment")
    @pytest.mark.regression
    def test_mixed_paths_still_require_environment(self):
        cfg = _config(args=("tests/unit", "tests/e2e/test_account.py"))
        assert environment_is_required(cfg) is True

    @allure.story("A path into tests/unit/ opts out the same way the marker does")
    @pytest.mark.regression
    def test_unit_path_needs_no_environment(self):
        assert environment_is_required(_config(args=("tests/unit",))) is False

    @allure.story("--collect-only asks for a listing, not a run")
    @pytest.mark.regression
    def test_collect_only_needs_no_environment(self):
        assert environment_is_required(_config(collectonly=True)) is False

    @allure.story("--setup-only RUNS fixture setup, so it still needs the environment")
    @pytest.mark.regression
    def test_setup_only_still_requires_environment(self):
        # --setup-only skips the CALL phase but EXECUTES fixture setup, which is
        # exactly where env_config needs the environment.  While this gate
        # exempted it, `pytest --setup-only tests/e2e --env=nonexistent` produced
        # the per-test cascade the gate exists to abolish.
        cfg = _config(args=("tests/e2e",))
        cfg.option.setuponly = True
        cfg.option.setupplan = False
        assert environment_is_required(cfg) is True

    @allure.story("A fixture LISTING needs nothing either")
    @pytest.mark.parametrize("flag", ["showfixtures", "show_fixtures_per_test"])
    @pytest.mark.regression
    def test_fixture_listing_needs_no_environment(self, flag):
        # --fixtures / --fixtures-per-test collect and then only PRINT the fixture
        # graph — the same shape as --collect-only, which was exempted, while
        # these two were not.  Measured before the fix: with a bogus --env both
        # exited 4 and printed no listing at all, and the vacuous-run guard piled
        # on with a "collected but NONE executed - exiting 4" error that pytest's
        # own listing path then discarded, exiting 0.
        cfg = _config(args=("tests/e2e",), resolved=("tests/e2e",))
        cfg.option.showfixtures = False
        cfg.option.show_fixtures_per_test = False
        setattr(cfg.option, flag, True)
        assert environment_is_required(cfg) is False

    @allure.story("--setup-plan only PRINTS a plan, so it needs nothing")
    @pytest.mark.regression
    def test_setup_plan_needs_no_environment(self):
        # The distinction that makes these two flags different here, and the one
        # a first fix got wrong in each direction: `--setup-plan` sets
        # `option.setuponly` as well, which makes them look interchangeable, but
        # it executes NOTHING — it lists the fixture graph.  Demanding a working
        # environment to print that listing is a regression, and requiring one
        # for `--setup-only` is not.  Measured both ways against a bogus --env:
        # setup-only -> one UsageError; setup-plan -> the plan, no error.
        cfg = _config(args=("tests/e2e",))
        cfg.option.setuponly = True       # --setup-plan implies it
        cfg.option.setupplan = True
        assert environment_is_required(cfg) is False

    @allure.story("...and a browser-free --setup-only needs nothing either")
    @pytest.mark.regression
    def test_setup_only_on_browser_free_selection_needs_no_environment(self):
        cfg = _config(args=("tests/unit",))
        cfg.option.setuponly = True
        cfg.option.setupplan = False
        assert environment_is_required(cfg) is False

    @allure.story("A WORKER never re-answers — the controller already did")
    @pytest.mark.regression
    def test_worker_needs_no_environment(self):
        cfg = _config(workerinput={"workerid": "gw0", "workercount": 2})
        assert environment_is_required(cfg) is False


@allure.epic("Framework")
@allure.feature("SUT pre-flight: option values are not paths")
class TestSpaceSeparatedOptionValues:
    """An option's VALUE must not be mistaken for a test path.

    pytest leaves the value of a space-separated option in argv as a bare token:
    ``-n 2`` leaves ``"2"``, ``--tracing on`` leaves ``"on"``.  The browser-free
    predicate treated every non-dash token as a path and returned False on the
    first one that did not resolve into ``tests/unit`` — so
    ``pytest -n 2 tests/unit`` demanded an environment and probed the SUT, while
    ``pytest -n2 tests/unit`` (no space) worked.  That asymmetry is what hid it:
    the repo's own documented commands mostly use the joined form.

    Pinned by EXISTENCE, matching the fix: a token that is not a real path is
    skipped rather than counted against the selection.
    """

    @allure.story("An option's value in raw argv is irrelevant — the resolved selection wins")
    @pytest.mark.parametrize(
        "raw_argv",
        [
            ("-n", "2", "tests/unit"),
            ("--tracing", "on", "tests/unit"),
            ("-n", "auto", "tests/unit"),
            ("--tracing", "on", "--video", "on", "tests/unit"),
        ],
    )
    @pytest.mark.regression
    def test_option_value_in_argv_does_not_matter(self, raw_argv):
        # pytest resolves these to ['tests/unit']; the bare "2" / "on" tokens
        # never reach the predicate.  Hand-parsing argv counted them as foreign
        # paths and made a browser-free selection demand a SUT.
        cfg = _config(numprocesses=2, args=raw_argv, resolved=("tests/unit",))
        assert conftest.selection_is_browser_free(cfg) is True
        assert environment_is_required(cfg) is False

    @allure.story("A marker on a browser-free selection does not re-arm the gates")
    @pytest.mark.parametrize("marker", ["regression", "not destructive", "smoke", "v2"])
    @pytest.mark.regression
    def test_marker_does_not_defeat_a_browser_free_path(self, marker):
        # A marker expression can only REMOVE items from what the paths selected;
        # it cannot ADD a path.  An early `return False` for "any marker that is
        # not exactly `framework`" ignored that: measured, `pytest -m regression
        # tests/unit/... --env=nonexistent` exited 4 while the same command
        # without `-m` passed, and under `-n` it aborted with "SUT is not
        # answering" for a run that opens no browser.  `-m "not destructive"` is
        # the documented phase-2 marker, so this was on a shipped command shape.
        cfg = _config(numprocesses=2, m=marker, args=("tests/unit",), resolved=("tests/unit",))
        assert conftest.selection_is_browser_free(cfg) is True
        assert environment_is_required(cfg) is False

    @allure.story("...but a marker WITHOUT a browser-free path stays gated")
    @pytest.mark.parametrize("marker", ["smoke", "not framework", "regression"])
    @pytest.mark.regression
    def test_marker_alone_is_still_gated(self, marker):
        # No path argument means `config.args` is the testpaths default, which
        # admits e2e tests — the case the marker branch was written for, and the
        # one that must keep answering False.
        cfg = _config(numprocesses=2, m=marker, args=(), resolved=("tests",))
        assert conftest.selection_is_browser_free(cfg) is False

    @allure.story("An IGNORED path is not a selected path")
    @pytest.mark.parametrize(
        "raw_argv",
        [
            ("--ignore", "tests/unit"),
            ("--deselect", "tests/unit/test_base_page_units.py"),
            ("--ignore-glob", "tests/unit/*"),
        ],
    )
    @pytest.mark.regression
    def test_excluded_path_is_not_counted_as_selected(self, raw_argv):
        # The dangerous direction, and the reason the existence heuristic that
        # briefly lived here had to go: these command lines select the WHOLE e2e
        # suite, yet the excluded path appears in argv looking exactly like a
        # selected one.  pytest resolves them to the testpaths default.
        cfg = _config(numprocesses=2, args=raw_argv, resolved=("tests",))
        assert conftest.selection_is_browser_free(cfg) is False, (
            "an EXCLUDED path was counted as the selection — both controller "
            "gates would be skipped for a full e2e run"
        )
        assert conftest.framework_tests_explicitly_requested(cfg) is False, (
            "a command line that IGNORES tests/unit must not be read as opting in"
        )

    @allure.story("Still conservative wherever a browser test can survive")
    @pytest.mark.parametrize(
        "resolved",
        [("tests/e2e",), ("tests/unit", "tests/e2e"), ("tests",), ()],
    )
    @pytest.mark.regression
    def test_still_conservative(self, resolved):
        cfg = _config(numprocesses=2, args=resolved, resolved=resolved)
        assert conftest.selection_is_browser_free(cfg) is False



_VERSIONS = [v.value for v in AppVersion]
_VALID_ENTRY = {
    "APP_URL": "http://127.0.0.1:5002",
    "APP_VERSION": "v2",
    "USER_EMAIL": "customer@shopmock.test",
    "USER_NAME": "Test Customer",
}


class _FakeItem:
    def __init__(self, nodeid):
        self.nodeid = nodeid
        self.name = nodeid.rsplit("::", 1)[-1]  # the destructive-name heuristic reads it
        self._marks = set()

    def add_marker(self, m):
        self._marks.add(getattr(m, "name", str(m)))

    def get_closest_marker(self, name):
        return object() if name in self._marks else None


@allure.epic("Framework")
@allure.feature("Version deselection: unrecognised APP_VERSION")
class TestAppVersionWarning:
    """The highest-consequence guard added, and it had no coverage at all.

    `APP_VERSION` is a bare `str` on `Environment`, so nothing validates it
    against the enum. A near-miss (`"2"`, `"v2"`, a trailing space) turns version
    deselection OFF: the v2 tests are selected and then skipped one-by-one by
    their `v2_env` gate, so the run reports green having exercised ~30 fewer
    scenarios. The warning is the only thing standing between that and silence.
    """

    @staticmethod
    def _run(monkeypatch, app_version, recwarn_env="shopmock_v2"):
        from tests import conftest as cf

        monkeypatch.setattr(cf, "load_environment",
                            lambda _e: {"APP_VERSION": app_version, "APP_URL": "http://x"})
        cfg = _config(m="")
        cfg.getoption = lambda name, default=None: {"--env": recwarn_env, "-m": "", "-k": ""}.get(name, default)
        cfg.hook = SimpleNamespace(pytest_deselected=lambda **_k: None)
        items = [_FakeItem("tests/e2e/test_x.py::test_a")]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            cf.pytest_collection_modifyitems(cfg, items)
        return [str(w.message) for w in caught]

    @allure.story("A value matching no AppVersion member warns, naming it")
    @pytest.mark.regression
    @pytest.mark.parametrize("bad", [f"v{_VERSIONS[-1]}", f"{_VERSIONS[-1]} ", "no such version"])
    def test_unrecognised_value_warns(self, monkeypatch, bad):
        msgs = [m for m in self._run(monkeypatch, bad) if "matches no AppVersion" in m]
        assert msgs, f"no warning for APP_VERSION={bad!r}"
        assert repr(bad) in msgs[0], "the warning must quote the offending value"
        assert all(v in msgs[0] for v in _VERSIONS), "and list what it could have matched"

    @allure.story("A canonical value is silent")
    @pytest.mark.regression
    @pytest.mark.parametrize("good", _VERSIONS)
    def test_canonical_value_is_silent(self, monkeypatch, good):
        assert not [m for m in self._run(monkeypatch, good) if "matches no AppVersion" in m]

    @allure.story("An EMPTY value stays silent — env_config owns that error")
    @pytest.mark.regression
    def test_empty_value_is_silent(self, monkeypatch):
        # Empty means the entry failed to load or omits the key; the session-start
        # gate reports that. Warning here too would double the noise.
        assert not [m for m in self._run(monkeypatch, "") if "matches no AppVersion" in m]


@allure.epic("Framework")
@allure.feature("SUT pre-flight: environment SHAPE gate")
class TestEnvironmentShapeIsGated:
    """A loadable-but-unusable entry must also die at session start.

    ``load_environment`` only proves the file parses and the ``--env`` KEY
    exists.  The entry's shape — required keys, non-empty values, an http(s)
    ``APP_URL``, a well-formed ``USER_EMAIL`` — is ``Environment.from_dict``'s
    job, and that used to run first in the session-scoped ``env`` fixture, i.e.
    after this gate, after the SUT probe and after the browser launched.  pytest
    caches a session fixture's exception and re-raises it per test, doubled by
    ``--reruns=1``: MEASURED, one missing ``USER_NAME`` over six tests gave
    "6 errors, 6 rerun" and exit 1.  After the gate: one line, exit 4.

    Pinned by behaviour rather than by call-graph: each case asserts the
    ``UsageError`` and that its text names the offending key, so the gate keeps
    its promise however it is implemented.
    """

    @staticmethod
    def _run_gate(monkeypatch, entry):
        """Drive ``pytest_sessionstart`` with ``load_environment`` stubbed."""
        monkeypatch.setattr(conftest, "load_environment", lambda _env: entry)
        # Neither should be reachable for an invalid entry; if the gate ever
        # stops raising, these make the regression obvious instead of silent.
        monkeypatch.setattr(conftest, "assert_sut_is_up", lambda *a, **k: pytest.fail(
            "SUT probe ran for an entry that cannot build an Environment"
        ))
        session = SimpleNamespace(config=_config())
        conftest.pytest_sessionstart(session)

    @allure.story("A missing required key is one UsageError, not a per-test cascade")
    @pytest.mark.regression
    @pytest.mark.parametrize("dropped", sorted(_VALID_ENTRY))
    def test_missing_required_key_is_a_usage_error(self, monkeypatch, dropped):
        entry = {k: v for k, v in _VALID_ENTRY.items() if k != dropped}
        with pytest.raises(pytest.UsageError) as exc:
            self._run_gate(monkeypatch, entry)
        assert dropped in str(exc.value), (
            f"the gate fired but did not name the missing key {dropped!r}: {exc.value}"
        )

    @allure.story("A malformed APP_URL is caught before the SUT probe misreports it")
    @pytest.mark.regression
    def test_schemeless_app_url_is_a_usage_error(self, monkeypatch):
        # Without the gate this reached assert_sut_is_up first and was reported
        # as "SUT is not answering … start it first", sending the adopter to
        # restart a server that was already running.
        with pytest.raises(pytest.UsageError) as exc:
            self._run_gate(monkeypatch, {**_VALID_ENTRY, "APP_URL": "127.0.0.1:5002"})
        assert "APP_URL" in str(exc.value)

    @allure.story("An address with parameters or a route is refused: PATH is appended to it")
    @pytest.mark.regression
    @pytest.mark.parametrize("url", ["http://sut/?token=x", "http://sut/app#/start", "http://sut/#", "http://sut/?"])
    def test_a_copied_preview_link_is_a_usage_error(self, monkeypatch, url):
        with pytest.raises(pytest.UsageError, match=r"before any \? or #"):
            self._run_gate(monkeypatch, {**_VALID_ENTRY, "APP_URL": url})

    @allure.story("A mistyped address is caught at the same door")
    @pytest.mark.regression
    @pytest.mark.parametrize("key", ["USER_EMAIL", "ADMIN_EMAIL"])
    def test_bad_email_is_a_usage_error(self, monkeypatch, key):
        with pytest.raises(pytest.UsageError) as exc:
            self._run_gate(monkeypatch, {**_VALID_ENTRY, key: "customer@shopmock"})
        assert key in str(exc.value)

    @allure.story("A login that is not an address is fine")
    @pytest.mark.regression
    @pytest.mark.parametrize("login", ["jkowalski", "DOMAIN\\jan"])
    def test_a_plain_login_name_passes_the_gate(self, monkeypatch, login):
        self._run_gate(monkeypatch, {**_VALID_ENTRY, "USER_EMAIL": login, "ADMIN_EMAIL": login})

    @allure.story("USER_PASSWORD is NOT demanded of the raw JSON")
    @pytest.mark.regression
    def test_absent_user_password_passes_the_gate(self, monkeypatch):
        # It arrives later from TEST_PASSWORD via env_config, so requiring it
        # here would reject every correctly-written environments.json.
        monkeypatch.setattr(conftest, "load_environment", lambda _env: dict(_VALID_ENTRY))
        probed = []
        monkeypatch.setattr(conftest, "assert_sut_is_up", lambda url: probed.append(url))
        conftest.pytest_sessionstart(SimpleNamespace(config=_config()))
        assert probed == [], "serial run should leave the probe to env_config"
