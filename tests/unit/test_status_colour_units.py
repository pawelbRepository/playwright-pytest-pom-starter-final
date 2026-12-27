"""The verbose status words must follow pytest's own colour decision.

``pytest_report_teststatus`` in ``tests/conftest.py`` replaces pytest's terse
``.`` / ``F`` / ``s`` with spelled-out ``PASSED`` / ``FAILED`` / ``SKIPPED``.
The words are the point and stay unconditional; the COLOUR is the part that has
to be conditional.

The first version hardcoded the escapes, which meant `\\033[92m` was written
into `pytest > out.txt`, into CI logs and into `reports/` even under
``--color=no`` — invisible noise rather than colour.  It also skews pytest's
own column arithmetic, because pytest measures status width in bytes and the
escapes are counted but not shown.

Asking the terminal reporter rather than deciding ourselves is what makes
``--color=no`` AND the ``auto``-mode redirect-to-a-file case both work: pytest
has already resolved both by the time the hook runs.
"""
from __future__ import annotations

from types import SimpleNamespace

import allure
import pytest

from tests.conftest import GREEN, RESET, _markup_enabled, pytest_report_teststatus


def _config(*, markup: bool | None):
    """A stand-in config whose terminalreporter reports *markup*.

    ``markup=None`` models the reporter being absent entirely (``-p no:terminal``,
    or a very early hook call) — the hook must degrade to plain text, not crash.
    """
    reporter = None if markup is None else SimpleNamespace(_tw=SimpleNamespace(hasmarkup=markup))
    return SimpleNamespace(
        pluginmanager=SimpleNamespace(get_plugin=lambda name: reporter)
    )


def _report(outcome: str, when: str = "call"):
    return SimpleNamespace(
        when=when,
        passed=outcome == "passed",
        failed=outcome == "failed",
        skipped=outcome == "skipped",
    )


@allure.epic("Framework")
@allure.feature("Terminal status words")
class TestStatusWordsAreUnconditional:
    @allure.story("The spelled-out word is returned whether or not colour is on")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("outcome", "word", "letter"),
        [("passed", "PASSED", "."), ("failed", "FAILED", "F"), ("skipped", "SKIPPED", "s")],
    )
    def test_word_survives_both_modes(self, outcome, word, letter):
        for markup in (True, False):
            category, got_letter, shown = pytest_report_teststatus(
                _report(outcome), _config(markup=markup)
            )
            assert category == outcome
            assert got_letter == letter
            assert word in shown, "the verbose word is the feature; it is never dropped"

    @allure.story("Only the 'call' phase is rewritten")
    @pytest.mark.regression
    @pytest.mark.parametrize("when", ["setup", "teardown"])
    def test_other_phases_left_to_pytest(self, when):
        assert pytest_report_teststatus(_report("passed", when=when), _config(markup=True)) is None

    @allure.story("An xfail keeps pytest's own word")
    @pytest.mark.regression
    @pytest.mark.parametrize("outcome", ["skipped", "passed"])   # xfailed, xpassed
    def test_xfail_left_to_pytest(self, outcome):
        report = _report(outcome)
        report.wasxfail = "BUG-1"
        assert pytest_report_teststatus(report, _config(markup=True)) is None


@allure.epic("Framework")
@allure.feature("Terminal status words")
class TestColourFollowsPytest:
    @allure.story("Markup ON → the word is coloured")
    @pytest.mark.regression
    def test_coloured_when_pytest_would(self):
        _, _, shown = pytest_report_teststatus(_report("passed"), _config(markup=True))
        assert shown == f"{GREEN}PASSED{RESET}"

    @allure.story("Markup OFF → not a single escape byte")
    @pytest.mark.regression
    @pytest.mark.parametrize("outcome", ["passed", "failed", "skipped"])
    def test_no_escapes_when_markup_off(self, outcome):
        # The regression that mattered: escapes reaching a file under
        # --color=no, where they are noise rather than colour.
        _, _, shown = pytest_report_teststatus(_report(outcome), _config(markup=False))
        assert "\033" not in shown, f"ANSI escape leaked into a non-colour stream: {shown!r}"

    @allure.story("A missing terminal reporter degrades to plain text")
    @pytest.mark.regression
    def test_absent_reporter_is_not_an_error(self):
        assert _markup_enabled(_config(markup=None)) is False
        _, _, shown = pytest_report_teststatus(_report("passed"), _config(markup=None))
        assert shown == "PASSED"
