"""Browser-free unit tests for the verdict trail in ``test.log``.

Two hooks put a test's verdict next to its action trail: ``pytest_assertion_pass``
logs every PASSING ``assert`` with the values it compared, and
``pytest_runtest_makereport`` logs a failure with its phase and attempt number.
Both are silent when mis-wired rather than broken — the first needs
``enable_assertion_pass_hook`` in ``pytest.ini`` or it never fires — so the
wiring is pinned here along with the output, and so is the one secret the
``Settings`` repr could otherwise hand to that log.
"""
from __future__ import annotations

import logging
from types import SimpleNamespace

import allure
import pytest

from config.settings import Settings
from tests import conftest


def _item(nodeid: str = "tests/e2e/test_x.py::test_y", markers: tuple[str, ...] = (), **extra):
    return SimpleNamespace(
        nodeid=nodeid,
        funcargs={},
        get_closest_marker=lambda name: object() if name in markers else None,
        **extra,
    )


@allure.epic("Framework")
@allure.feature("Verdict trail: passing assertions")
class TestAssertionPassLog:
    @allure.story("A passing assert is logged with its expression and the values compared")
    @pytest.mark.regression
    def test_passing_assert_is_logged(self, caplog):
        caplog.set_level(logging.INFO, logger=conftest.logger.name)

        conftest.pytest_assertion_pass(_item(), 12, "total == 2", "2 == 2\n +  where 2 = total")

        assert [r.getMessage() for r in caplog.records] == [
            "ASSERT OK tests/e2e/test_x.py::test_y (line 12): total == 2  =>  "
            "2 == 2 +  where 2 = total"
        ]

    @allure.story("Whitespace inside the compared values is logged as it was")
    @pytest.mark.regression
    def test_inner_whitespace_survives(self, caplog):
        caplog.set_level(logging.INFO, logger=conftest.logger.name)

        conftest.pytest_assertion_pass(_item(), 4, "label == expected", "'a  b' == 'a  b'")

        assert caplog.records[0].getMessage().endswith("=>  'a  b' == 'a  b'")

    @allure.story("With masking on, the compared values stay out of the log")
    @pytest.mark.regression
    @pytest.mark.parametrize("knobs", [{"mask_personal_data": True}, {"log_locate_values": False}])
    def test_values_are_withheld(self, caplog, monkeypatch, knobs):
        caplog.set_level(logging.INFO, logger=conftest.logger.name)
        monkeypatch.setattr(conftest, "get_settings", lambda: Settings(**knobs))

        conftest.pytest_assertion_pass(_item(), 7, "name == expected", "'John Doe' == 'John Doe'")

        assert "name == expected" in caplog.text
        assert "John Doe" not in caplog.text

    @allure.story("A browser-free framework test's passing asserts are not logged")
    @pytest.mark.regression
    def test_framework_tests_are_not_logged(self, caplog):
        caplog.set_level(logging.INFO, logger=conftest.logger.name)

        conftest.pytest_assertion_pass(
            _item("tests/unit/test_x.py::test_y", markers=("framework",)), 3, "a == a", "1 == 1",
        )

        assert caplog.records == []

    @allure.story("Failure-only detail pytest attaches to a PASS is not logged as fact")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("orig", "expl", "expected"),
        [
            # Exactly what pytest 9 hands this hook for a passing ``not in`` —
            # its second half claims the opposite of what just passed.
            ('"zz" not in "abc def"',
             "'zz' not in 'abc def'\n  \n  'zz' is contained here:\n    abc def",
             "'zz' not in 'abc def'"),
            ("[1, 2] == [1, 2]",
             "[1, 2] == [1, 2]\n  \n  Full diff:\n    [\n        1,\n        2,\n    ]",
             "[1, 2] == [1, 2]"),
            ('"a" in "cat" and f() > 1',
             "('a' in 'cat' and 2 > 1)\n +  where 2 = f()",
             "('a' in 'cat' and 2 > 1) +  where 2 = f()"),
            # Under -vv the "Full diff" marks its lines with "+" too.
            ("[40.0, 12.5] == [40, 12.5]",
             "[40.0, 12.5] == [40, 12.5]\n  \n  Full diff:\n    [\n  -     40,\n"
             "  +     40.0,\n  ?       ++\n        12.5,\n    ]",
             "[40.0, 12.5] == [40, 12.5]"),
            ("x == y",
             "'a' == 'a'\n +  where 'a' = f()\n +  and   'a' = g()",
             "'a' == 'a' +  where 'a' = f() +  and   'a' = g()"),
        ],
        ids=["not-in", "equal-list", "where-kept", "full-diff-plus-dropped", "and-kept"],
    )
    def test_only_values_and_where_lines_are_logged(self, caplog, orig, expl, expected):
        caplog.set_level(logging.INFO, logger=conftest.logger.name)

        conftest.pytest_assertion_pass(_item(), 3, orig, expl)

        assert caplog.records[0].getMessage().split("  =>  ", 1)[1] == expected

    @allure.story("A huge explanation is cut, so a PASS cannot flood the log")
    @pytest.mark.regression
    def test_long_explanation_is_truncated(self, caplog):
        caplog.set_level(logging.INFO, logger=conftest.logger.name)

        conftest.pytest_assertion_pass(_item(), 1, "a == b", "x" * (conftest._ASSERT_LOG_LIMIT + 50))

        detail = caplog.records[0].getMessage().split("  =>  ", 1)[1]
        assert detail == "x" * conftest._ASSERT_LOG_LIMIT + " …"

    @allure.story("pytest.ini switches the hook on and keeps compared items untruncated")
    @pytest.mark.regression
    def test_ini_enables_the_hook(self, request):
        assert request.config.getini("enable_assertion_pass_hook") is True
        assert int(request.config.getini("verbosity_assertions")) == 2

    @allure.story("The client-certificate passphrase never appears in the Settings repr")
    @pytest.mark.regression
    def test_passphrase_is_kept_out_of_repr(self):
        # No ``assert`` on the value itself: this very hook would log it.
        settings = Settings(client_cert_passphrase="hunter2-passphrase")

        assert "hunter2-passphrase" not in repr(settings)


@allure.epic("Framework")
@allure.feature("Verdict trail: failures")
class TestFailureLog:
    @allure.story("A failure is logged with its phase and attempt number")
    @pytest.mark.regression
    def test_failure_is_logged_with_phase_and_attempt(self, monkeypatch, caplog):
        monkeypatch.setattr(
            conftest, "get_settings", lambda: SimpleNamespace(screenshot_on_failure=False)
        )
        report = SimpleNamespace(
            failed=True, when="call", longreprtext="AssertionError: 1 != 2", nodeid="n", longrepr=None, sections=[],
        )
        hook = conftest.pytest_runtest_makereport(_item(execution_count=2), SimpleNamespace(excinfo=None))
        next(hook)

        with caplog.at_level(logging.ERROR, logger=conftest.logger.name):
            with pytest.raises(StopIteration):
                hook.send(SimpleNamespace(get_result=lambda: report))

        assert [r.getMessage() for r in caplog.records] == [
            "FAILED tests/e2e/test_x.py::test_y (call, attempt 2):\nAssertionError: 1 != 2"
        ]

    @allure.story("A passing report logs nothing at ERROR")
    @pytest.mark.regression
    def test_passing_report_logs_no_failure(self, caplog):
        report = SimpleNamespace(failed=False, when="call", longreprtext="", longrepr=None, sections=[])
        hook = conftest.pytest_runtest_makereport(_item(), SimpleNamespace(excinfo=None))
        next(hook)

        with caplog.at_level(logging.ERROR, logger=conftest.logger.name):
            with pytest.raises(StopIteration):
                hook.send(SimpleNamespace(get_result=lambda: report))

        assert caplog.records == []
