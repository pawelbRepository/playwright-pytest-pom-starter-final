"""A run that collects tests and executes none must not exit 0.

With `TEST_PASSWORD` unset the `env_config` gate skips every e2e test and pytest
exits **0** — measured before this guard: `6 skipped`, exit code 0. On CI a
secret that was renamed, or scoped away from a fork, therefore produced a GREEN
BUILD having executed nothing, which is indistinguishable from success in every
dashboard that reads the exit code.

The framework already refuses that shape twice: the SUT pre-flight exits 4
rather than letting a stopped app cascade, and the framework tests are
DESELECTED rather than skipped, precisely so they cannot show green unexecuted.
`_is_vacuous_run` is the third door, and the exit code matches the first one —
**4 (USAGE_ERROR)**, because nothing failed; the run was misconfigured.

The predicate is pinned here rather than the hook, so the cases stay readable
and fast. The wiring itself (`pytest_runtest_logreport` setting the flag, and
`pytest_sessionfinish` escalating the status) was verified end-to-end across six
run shapes: all-skipped serial and under `-n 2` both give 4; a normal e2e run,
`-m framework` and `--collect-only` stay 0; an empty selection stays 5.
"""
from __future__ import annotations

import logging
import pathlib
from types import SimpleNamespace

import allure
import pytest

from tests import conftest
from tests.conftest import _is_vacuous_run, _missing_passwords


def _session(
    collected: int = 6,
    collectonly: bool = False,
    setuponly: bool = False,
    showfixtures: bool = False,
    show_fixtures_per_test: bool = False,
    workerinput: dict | None = None,
):
    """Minimal stand-in: only the fields the predicate reads.

    Every exemption is settable, deliberately.  The count is not written down
    here — it has been wrong twice — but the rule is: whenever the predicate
    grows a branch, this helper grows the matching parameter and a case pins it.
    That rule was learned the hard way twice.  First ``setuponly`` and the
    worker gate went in unpinned.  Then the fixture-listing pair went in
    unpinned as well, and deleting BOTH new lines from the predicate left the
    whole browser-free suite at 393 passed, exit 0 — because this helper did not
    even define the attributes, so ``getattr(option, ..., False)`` answered
    False for every case and the branches were unreachable from here.
    """
    config = SimpleNamespace(
        option=SimpleNamespace(
            collectonly=collectonly,
            setuponly=setuponly,
            showfixtures=showfixtures,
            show_fixtures_per_test=show_fixtures_per_test,
        )
    )
    if workerinput is not None:
        config.workerinput = workerinput
    return SimpleNamespace(testscollected=collected, config=config)


@allure.epic("Framework")
@allure.feature("A run that lost tests to a missing password")
class TestLostToAMissingPassword:
    """Something passed, but the tests of one account were skipped for want of its password."""

    _NO_PASSWORD = "TEST_PASSWORD environment variable is not set. Export it…"
    _NO_ADMIN = "TEST_ADMIN_PASSWORD environment variable is not set — required for admin tests."
    _NO_MANAGER = "TEST_MANAGER_PASSWORD environment variable is not set"   # a role a project added

    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("reasons", "status", "workerinput", "lost"),
        [
            ([_NO_PASSWORD], 0, None, ["TEST_PASSWORD"]),
            ([_NO_MANAGER, _NO_ADMIN], 0, None, ["TEST_ADMIN_PASSWORD", "TEST_MANAGER_PASSWORD"]),
            (["v2-only test; current env app_version='1.0'"], 0, None, []),
            ([], 0, None, []),
            ([_NO_ADMIN], 1, None, []),   # a real failure wins
            ([_NO_ADMIN], 0, {"workerid": "gw0"}, []),
        ],
        ids=["customer", "two roles", "other skip", "nothing skipped", "already failed", "xdist worker"],
    )
    def test_only_the_missing_password_counts(
        self, monkeypatch, reasons, status, workerinput, lost,
    ):
        monkeypatch.setattr(conftest, "_skip_reasons", reasons)
        assert _missing_passwords(_session(workerinput=workerinput), status) == lost

    @pytest.mark.regression
    def test_setup_only_loses_nothing(self, monkeypatch):
        monkeypatch.setattr(conftest, "_skip_reasons", [self._NO_PASSWORD])
        assert _missing_passwords(_session(setuponly=True), 0) == []

    @pytest.mark.regression
    def test_the_fixtures_of_the_framework_say_it_that_way(self, monkeypatch):
        """The guard reads the text of the skip: a reworded one would end green."""
        monkeypatch.setattr(conftest, "load_environment", lambda _env: {})
        monkeypatch.delenv("TEST_PASSWORD", raising=False)
        request = SimpleNamespace(config=SimpleNamespace(getoption=lambda _name: "any"))
        with pytest.raises(pytest.skip.Exception) as customer:
            conftest.env_config.__wrapped__(request)
        with pytest.raises(pytest.skip.Exception) as admin:
            conftest.require_admin_credentials.__wrapped__({"ADMIN_EMAIL": "a@example.com"})
        monkeypatch.setattr(conftest, "_skip_reasons", [customer.value.msg, admin.value.msg])
        assert _missing_passwords(_session(), 0) == ["TEST_ADMIN_PASSWORD", "TEST_PASSWORD"]

    @pytest.mark.regression
    def test_the_session_ends_with_exit_code_four(self, monkeypatch, caplog):
        monkeypatch.setattr(conftest, "_executed_any", True)
        monkeypatch.setattr(conftest, "_skip_reasons", [self._NO_ADMIN])
        monkeypatch.setattr(conftest, "attach_allure_environment", lambda *_a: None)
        session = _session()
        session.exitstatus = 0
        session.config.stash = pytest.Stash()
        session.config.getoption = lambda *_a, **_k: None
        with caplog.at_level(logging.ERROR):
            conftest.pytest_sessionfinish(session, 0)
        assert session.exitstatus == 4
        assert "TEST_ADMIN_PASSWORD is not set" in caplog.text
        assert '-m "not admin"' in caplog.text
        assert session.config.stash[conftest._exit_reason_key] in caplog.text

    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("plugin", "log_cli", "said"),
        [(True, True, []), (True, False, ["why"]), (False, None, ["why"])],
        ids=["live log", "log_cli=false", "-p no:logging"],
    )
    def test_the_console_says_why_without_the_live_log(self, plugin, log_cli, said):
        def getini(name):
            assert plugin, f"without its plugin pytest does not know {name}"
            return log_cli

        config = SimpleNamespace(
            stash={conftest._exit_reason_key: "why"}, getini=getini,
            pluginmanager=SimpleNamespace(has_plugin=lambda _name: plugin),
        )
        lines = []
        conftest.pytest_terminal_summary(SimpleNamespace(write_line=lambda text, **_: lines.append(text)), config)
        assert lines == said


@allure.epic("Framework")
@allure.feature("Vacuous-run guard")
class TestVacuousRunGuard:
    @pytest.fixture(autouse=True)
    def _no_test_executed(self, monkeypatch):
        """Default every case to "nothing ran"; cases that need the opposite flip it."""
        monkeypatch.setattr(conftest, "_executed_any", False)

    @allure.story("Collected but all skipped, exit 0 -> vacuous")
    @pytest.mark.regression
    def test_all_skipped_is_vacuous(self):
        assert _is_vacuous_run(_session(collected=6), pytest.ExitCode.OK) is True

    @allure.story("A fixture LISTING is never vacuous")
    @pytest.mark.parametrize(
        "flag", ["showfixtures", "show_fixtures_per_test"]
    )
    @pytest.mark.regression
    def test_fixture_listing_is_not_vacuous(self, flag):
        # --fixtures / --fixtures-per-test collect and then only PRINT the
        # fixture graph, so "collected but none executed" is their normal shape,
        # not a broken run.  Without the exemption the guard logged its loud
        # "exiting 4" on a perfectly good listing -- and was wrong about its own
        # effect too, since pytest's listing path returns 0 and discards
        # session.exitstatus.
        session = _session(collected=6, **{flag: True})
        assert _is_vacuous_run(session, pytest.ExitCode.OK) is False

    @allure.story("At least one test body ran -> not vacuous")
    @pytest.mark.regression
    def test_executed_is_not_vacuous(self, monkeypatch):
        monkeypatch.setattr(conftest, "_executed_any", True)
        assert _is_vacuous_run(_session(collected=6), pytest.ExitCode.OK) is False

    @allure.story("An already-failing run is left alone")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "status",
        [
            pytest.ExitCode.TESTS_FAILED,
            pytest.ExitCode.INTERNAL_ERROR,
            pytest.ExitCode.USAGE_ERROR,
            pytest.ExitCode.NO_TESTS_COLLECTED,
        ],
    )
    def test_non_zero_status_is_left_alone(self, status):
        # Nothing to escalate — and overwriting, say, INTERNAL_ERROR with
        # USAGE_ERROR would hide the more serious outcome.
        assert _is_vacuous_run(_session(collected=6), status) is False

    @allure.story("--collect-only executes nothing BY DESIGN")
    @pytest.mark.regression
    def test_collect_only_is_not_vacuous(self):
        assert _is_vacuous_run(_session(collected=6, collectonly=True), pytest.ExitCode.OK) is False

    @allure.story("An empty selection belongs to pytest's own exit 5")
    @pytest.mark.regression
    def test_nothing_collected_is_not_vacuous(self):
        # `pytest -k nope` already reports NO_TESTS_COLLECTED; claiming it here
        # would relabel a well-understood outcome.
        assert _is_vacuous_run(_session(collected=0), pytest.ExitCode.OK) is False

    @allure.story("--setup-only / --setup-plan list fixtures and never reach the call phase")
    @pytest.mark.regression
    def test_setup_only_is_not_vacuous(self):
        # Both are the standard way to debug a fixture graph, and NEITHER ever
        # produces a `when == "call"` report — so without this exemption a
        # perfectly successful listing exits 4.  `--setup-plan` implies
        # `setuponly`, so the single flag covers both.
        assert _is_vacuous_run(_session(setuponly=True), pytest.ExitCode.OK) is False

    @allure.story("A WORKER never decides the session's exit code")
    @pytest.mark.regression
    def test_xdist_worker_is_not_vacuous(self):
        # Under -n every worker runs its own sessionfinish, and a worker that
        # happened to receive only skipped items would escalate the WHOLE run.
        # The controller owns the outcome; this is a role gate, not an exemption.
        assert _is_vacuous_run(
            _session(workerinput={"workerid": "gw0", "workercount": 2}),
            pytest.ExitCode.OK,
        ) is False

    @allure.story("The escalated code is USAGE_ERROR (4), matching the SUT pre-flight")
    @pytest.mark.regression
    def test_exit_code_is_four(self):
        # Pinned as a NUMBER: CI parses the integer, and the whole point is that
        # 4 means "you started this wrong" while 1 means "the SUT broke".
        assert int(pytest.ExitCode.USAGE_ERROR) == 4


@allure.epic("Framework")
@allure.feature("Vacuous-run guard: wiring")
class TestVacuousRunWiring:
    """The predicate above is useless if nothing arms or applies it.

    Pinning only `_is_vacuous_run` left both ends unverified: that
    `pytest_runtest_logreport` keys on the `call` phase (a fixture-level skip
    never produces one — that is the whole mechanism), and that
    `pytest_sessionfinish` actually assigns `session.exitstatus`.
    """

    @allure.story("Only a call-phase report counts as 'a test ran'")
    @pytest.mark.regression
    @pytest.mark.parametrize("when,expected", [("setup", False), ("teardown", False), ("call", True)])
    def test_logreport_keys_on_call_phase(self, monkeypatch, when, expected):
        monkeypatch.setattr(conftest, "_executed_any", False)
        conftest.pytest_runtest_logreport(SimpleNamespace(when=when))
        assert conftest._executed_any is expected

    @allure.story("sessionfinish escalates the exit status of a vacuous run")
    @pytest.mark.regression
    def test_sessionfinish_sets_exitstatus(self, monkeypatch, caplog):
        # Driving the real hook down the vacuous branch makes it log its real
        # ERROR — "N test(s) were collected but NONE executed ... Exiting 4" —
        # into the LIVE run's console and test.log, where it reads as a genuine
        # failure of the very green run that is proving the guard works.
        # Silenced here rather than asserted on: the exit status below is the
        # contract; the wording of the message is not.
        caplog.set_level(logging.CRITICAL, logger=conftest.logger.name)
        monkeypatch.setattr(conftest, "_executed_any", False)
        monkeypatch.setattr(conftest, "_is_vacuous_run", lambda s, e: True)
        # Keep the Allure/settings side of the hook out of the way.
        monkeypatch.setattr(conftest, "attach_allure_environment", lambda *a, **k: None)
        monkeypatch.setattr(conftest, "reset_settings", lambda: None)
        config = SimpleNamespace(
            stash={},
            option=SimpleNamespace(collectonly=False, numprocesses=None),
            getoption=lambda *_a, **_k: None,
        )
        session = SimpleNamespace(
            testscollected=6, exitstatus=pytest.ExitCode.OK, config=config,
        )
        conftest.pytest_sessionfinish(session, pytest.ExitCode.OK)
        assert session.exitstatus == pytest.ExitCode.USAGE_ERROR

    @staticmethod
    def _sessionfinish_with_failing_write(
        monkeypatch, vacuous: bool, exc: Exception, allure_dir: str | None = "reports/allure",
    ):
        """Drive the hook with the Allure write raising ``exc``.

        ``allure_dir`` must be stashed for the write to be attempted at all: the
        hook skips both artefact writes when it is None (a listing run), so a
        helper that stashed nothing would exercise the skip and never reach the
        ``except`` clause these tests are about.  It used to stash nothing and
        still reach the write, because ``attach_allure_environment`` treated None
        as "use the default" — the very fallback that made every ``--collect-only``
        recreate ``reports/allure-results/``.  Pass ``allure_dir=None`` to pin
        that skip instead.
        """
        monkeypatch.setattr(conftest, "_is_vacuous_run", lambda s, e: vacuous)
        monkeypatch.setattr(conftest, "_is_xdist_controller", lambda _c: False)

        def _boom(*_a, **_k):
            raise exc

        monkeypatch.setattr(conftest, "attach_allure_environment", _boom)
        reset_calls = []
        monkeypatch.setattr(conftest, "reset_settings", lambda: reset_calls.append(1))
        config = SimpleNamespace(
            stash={} if allure_dir is None else {conftest._allure_dir_key: allure_dir},
            option=SimpleNamespace(collectonly=False, numprocesses=None),
            getoption=lambda *_a, **_k: None,
        )
        session = SimpleNamespace(
            testscollected=6, exitstatus=pytest.ExitCode.OK, config=config,
        )
        conftest.pytest_sessionfinish(session, pytest.ExitCode.OK)
        return session, reset_calls

    @allure.story("sessionstart resets the flag BEFORE any early return")
    @pytest.mark.regression
    def test_sessionstart_resets_executed_any(self, monkeypatch, caplog):
        # Silenced for the same reason as the two cases below: driving the real
        # hook with a stub config makes it log ``--env=None could not be loaded
        # (KeyError: "Unknown environment 'None'")`` into the LIVE run's console
        # and test.log, where a WARNING nobody can trace back to a double is
        # indistinguishable from a real one.  The flag below is the contract.
        caplog.set_level(logging.CRITICAL, logger=conftest.logger.name)
        # An in-process rerun (PyCharm "rerun failed", VS Code) reuses the module,
        # so a True left over from the previous session would disarm the guard for
        # exactly one run — the hardest kind of gap to notice, because it only
        # shows on the second run in a process.  The reset must therefore happen
        # before every early return in the hook, not after the gates.
        monkeypatch.setattr(conftest, "_executed_any", True)
        monkeypatch.setattr(conftest, "environment_is_required", lambda _c: False)
        # invocation_params/args are REQUIRED, not decoration: pytest_sessionstart
        # reaches the selection predicates, which resolve paths against them.  An
        # earlier version of this double omitted both and passed only because a
        # gate short-circuited before them; the next change to that gate turned it
        # into an AttributeError that looked like a production bug.
        config = SimpleNamespace(
            stash={},
            args=["tests/e2e"],
            option=SimpleNamespace(collectonly=False, numprocesses=None),
            invocation_params=SimpleNamespace(
                dir=pathlib.Path(__file__).resolve().parents[2], args=("tests/e2e",)
            ),
            getoption=lambda *_a, **_k: None,
        )
        conftest.pytest_sessionstart(SimpleNamespace(config=config))
        assert conftest._executed_any is False, (
            "a stale _executed_any survived session start — the next vacuous run "
            "would report green"
        )

    @allure.story("A failed artefact write must not disarm the guard")
    @pytest.mark.regression
    def test_write_failure_still_escalates_a_vacuous_run(self, monkeypatch, caplog):
        # Silenced for the same reason as test_sessionfinish_sets_exitstatus:
        # this case drives BOTH the artefact-write warning and the vacuous-run
        # ERROR into the live run's report.
        caplog.set_level(logging.CRITICAL, logger=conftest.logger.name)
        # The write sits ABOVE the escalation in the same hook.  Unguarded, an
        # OSError escaped before the check ran, so a full disk silently turned
        # the "collected but executed nothing" guard off — the two failures
        # compound into exactly the green-looking empty run it exists to stop.
        session, resets = self._sessionfinish_with_failing_write(
            monkeypatch, vacuous=True, exc=OSError("No space left on device"),
        )
        assert session.exitstatus == pytest.ExitCode.USAGE_ERROR, (
            "an Allure metadata write failure disarmed the vacuous-run guard"
        )
        assert resets == [1], "reset_settings must still run"

    @allure.story("A failed artefact write must not fail an otherwise-green run")
    @pytest.mark.regression
    def test_write_failure_leaves_a_good_run_green(self, monkeypatch, caplog):
        # The fabricated PermissionError below is REPORTED by the hook as
        # "Could not write Allure metadata ... reports/ is read-only" — a
        # WARNING about a directory that is perfectly writable, landing in the
        # green run that is proving the tolerance works.  Same one line as its
        # vacuous-run twin above; nothing here asserts on log content.
        caplog.set_level(logging.CRITICAL, logger=conftest.logger.name)
        session, resets = self._sessionfinish_with_failing_write(
            monkeypatch, vacuous=False, exc=PermissionError("reports/ is read-only"),
        )
        assert session.exitstatus == pytest.ExitCode.OK, (
            "losing report garnish must not turn a passing session red"
        )
        assert resets == [1]

    @allure.story("A listing run writes NO artefact, not a degraded one")
    @pytest.mark.regression
    def test_no_allure_dir_means_no_write_at_all(self, monkeypatch):
        # ``pytest_configure`` stashes None for --collect-only / --setup-plan /
        # --fixtures precisely so nothing is written.  ``attach_allure_environment``
        # falls back to ``settings.allure_results_dir`` when handed None, so an
        # unguarded call turned "write nothing" back into "mkdir + write a
        # DEGRADED environment.properties" (no URL, no Version, import-time
        # default browser/timeout) — every listing recreating the folder that
        # ``produces_no_report`` exists to suppress.  The sibling categories.json
        # copy was already guarded; the guard belongs on both.
        #
        # The write is monkeypatched to RAISE: if the hook calls it despite the
        # None, the exception is the failure signal — no assertion needed on a
        # call counter that a future refactor could quietly stop feeding.
        session, resets = self._sessionfinish_with_failing_write(
            monkeypatch, vacuous=False, exc=TypeError("must not be called"),
            allure_dir=None,
        )
        assert session.exitstatus == pytest.ExitCode.OK
        assert resets == [1], "reset_settings must still run on the skip path"

    @allure.story("A bug in OUR code still surfaces — only IO is tolerated")
    @pytest.mark.regression
    def test_non_io_error_is_not_swallowed(self, monkeypatch):
        # The narrow ``except OSError`` is the point: widening it to Exception
        # would hide a TypeError from attach_allure_environment's own signature.
        with pytest.raises(TypeError):
            self._sessionfinish_with_failing_write(
                monkeypatch, vacuous=False, exc=TypeError("attach_allure_environment() bug"),
            )


@allure.epic("Framework")
@allure.feature("Vacuous-run guard: skip-reason capture")
class TestSkipReasonCapture:
    """A fully-skipped run's error names the GATE(S) that actually fired,
    instead of always guessing ``TEST_PASSWORD`` — a run skipped for an
    unrelated reason used to print that one hard-coded guess, sending the
    reader after the wrong variable."""

    @pytest.fixture(autouse=True)
    def _reset(self, monkeypatch):
        monkeypatch.setattr(conftest, "_skip_reasons", [])

    @staticmethod
    def _skip_report(reason: str):
        return SimpleNamespace(
            when="setup", skipped=True, longrepr=("f.py", 1, f"Skipped: {reason}"),
        )

    @staticmethod
    def _session():
        config = SimpleNamespace(
            stash={},
            option=SimpleNamespace(collectonly=False, numprocesses=None),
            getoption=lambda *_a, **_k: None,
        )
        return SimpleNamespace(testscollected=1, exitstatus=pytest.ExitCode.OK, config=config)

    @allure.story("A parseable pytest.skip(...) message is captured")
    @pytest.mark.regression
    def test_setup_skip_reason_is_captured(self):
        conftest.pytest_runtest_logreport(self._skip_report("TEST_ADMIN_PASSWORD is not set"))
        assert conftest._skip_reasons == ["TEST_ADMIN_PASSWORD is not set"]

    @allure.story("The same message seen twice is recorded once")
    @pytest.mark.regression
    def test_duplicate_reasons_are_not_repeated(self):
        report = self._skip_report("same reason")
        conftest.pytest_runtest_logreport(report)
        conftest.pytest_runtest_logreport(report)
        assert conftest._skip_reasons == ["same reason"]

    @allure.story("A call-phase (executed) report is never mistaken for a skip")
    @pytest.mark.regression
    def test_call_phase_report_is_not_treated_as_a_skip(self, monkeypatch):
        # The hook also sets the run-level _executed_any flag; undo it after.
        monkeypatch.setattr(conftest, "_executed_any", conftest._executed_any)
        conftest.pytest_runtest_logreport(SimpleNamespace(when="call", skipped=False))
        assert conftest._skip_reasons == []

    @allure.story("The message shows at most the cap and COUNTS the rest instead of dropping them")
    @pytest.mark.regression
    def test_overflow_is_counted_not_dropped(self, monkeypatch, caplog):
        for i in range(conftest._SKIP_REASONS_CAP + 5):
            conftest.pytest_runtest_logreport(self._skip_report(f"reason {i}"))
        monkeypatch.setattr(conftest, "_is_vacuous_run", lambda s, e: True)
        monkeypatch.setattr(conftest, "attach_allure_environment", lambda *a, **k: None)
        monkeypatch.setattr(conftest, "reset_settings", lambda: None)
        with caplog.at_level(logging.ERROR, logger=conftest.logger.name):
            conftest.pytest_sessionfinish(self._session(), pytest.ExitCode.OK)
        (message,) = [r.getMessage() for r in caplog.records if "NONE executed" in r.getMessage()]
        shown = [f"reason {i}" for i in range(conftest._SKIP_REASONS_CAP)]
        assert all(f"- {r}\n" in message or message.endswith(f"- {r}") for r in shown[:-1]), message
        assert f"reason {conftest._SKIP_REASONS_CAP}" not in message, "the cap must hold"
        assert "… and 5 more distinct reason(s)" in message

    @allure.story("pytest's own 'Skipped: ' prefix is stripped, tuple or bare longrepr")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "longrepr,expected",
        [
            (("f.py", 1, "Skipped: reason text"), "reason text"),
            (("f.py", 1, "no prefix here"), "no prefix here"),
            ("Skipped: bare string longrepr", "bare string longrepr"),
            (None, ""),
        ],
    )
    def test_skip_reason_text_parses_every_longrepr_shape(self, longrepr, expected):
        assert conftest._skip_reason_text(SimpleNamespace(longrepr=longrepr)) == expected

    @allure.story("An xfail(run=False) report is named by its reason, never by its traceback")
    @pytest.mark.regression
    def test_xfail_not_run_is_not_a_traceback(self):
        # Its longrepr is a full exception repr; stringifying it put a
        # multi-line traceback into the "no test executed" message.
        traceback_like = SimpleNamespace(__str__=lambda self: "Traceback ...\n  File ...")
        report = SimpleNamespace(longrepr=traceback_like, wasxfail="[NOTRUN] flaky on CI")
        assert conftest._skip_reason_text(report) == "xfail(run=False): [NOTRUN] flaky on CI"

    @allure.story("sessionstart clears any reasons left over from a prior in-process run")
    @pytest.mark.regression
    def test_sessionstart_resets_skip_reasons(self, monkeypatch, caplog):
        caplog.set_level(logging.CRITICAL, logger=conftest.logger.name)
        monkeypatch.setattr(conftest, "_skip_reasons", ["stale reason from last run"])
        # sessionstart also resets the run-level _executed_any flag; undo it after.
        monkeypatch.setattr(conftest, "_executed_any", conftest._executed_any)
        monkeypatch.setattr(conftest, "environment_is_required", lambda _c: False)
        config = SimpleNamespace(
            stash={},
            args=["tests/e2e"],
            option=SimpleNamespace(collectonly=False, numprocesses=None),
            invocation_params=SimpleNamespace(
                dir=pathlib.Path(__file__).resolve().parents[2], args=("tests/e2e",)
            ),
            getoption=lambda *_a, **_k: None,
        )
        conftest.pytest_sessionstart(SimpleNamespace(config=config))
        assert conftest._skip_reasons == []

    @allure.story("A vacuous run's error message names the captured reason(s)")
    @pytest.mark.regression
    def test_sessionfinish_message_includes_captured_reasons(self, monkeypatch, caplog):
        monkeypatch.setattr(conftest, "_is_vacuous_run", lambda s, e: True)
        monkeypatch.setattr(conftest, "_skip_reasons", ["TEST_ADMIN_PASSWORD is not set"])
        monkeypatch.setattr(conftest, "attach_allure_environment", lambda *a, **k: None)
        monkeypatch.setattr(conftest, "reset_settings", lambda: None)
        with caplog.at_level(logging.ERROR, logger=conftest.logger.name):
            conftest.pytest_sessionfinish(self._session(), pytest.ExitCode.OK)
        messages = [record.getMessage() for record in caplog.records]
        assert any("TEST_ADMIN_PASSWORD is not set" in m for m in messages), messages
        assert not any("Usual cause" in m for m in messages), (
            "with a captured reason the message must not fall back to the guess"
        )

    @allure.story("With nothing captured, the message falls back to the historical guess")
    @pytest.mark.regression
    def test_sessionfinish_message_falls_back_without_a_captured_reason(self, monkeypatch, caplog):
        monkeypatch.setattr(conftest, "_is_vacuous_run", lambda s, e: True)
        monkeypatch.setattr(conftest, "attach_allure_environment", lambda *a, **k: None)
        monkeypatch.setattr(conftest, "reset_settings", lambda: None)
        with caplog.at_level(logging.ERROR, logger=conftest.logger.name):
            conftest.pytest_sessionfinish(self._session(), pytest.ExitCode.OK)
        assert any("TEST_PASSWORD is not set" in r.getMessage() for r in caplog.records)
