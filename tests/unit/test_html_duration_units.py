"""Browser-free unit tests for the human-readable durations in the HTML report.

``_format_duration_human`` and the two pytest-html hooks it feeds rewrite the
report's Duration column and its "N tests ran in X seconds." line.  Two things
here are easy to get wrong and invisible in a report that merely "looks fine":
the minute threshold is checked on the ROUNDED value (59.999 must not print
"60.00s"), and a summary line the hook does not recognise is left untouched
rather than guessed at — which also means a pytest-html rewording silently
switches the rewrite off, so ``TestPinnedToThePlugin`` reads the INSTALLED
plugin's source for the wording and the cell order the hooks rely on.
"""
from __future__ import annotations

import inspect
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import allure
import pytest
from py.xml import html

from tests import conftest
from tests.conftest import _format_duration_human


@allure.epic("Framework")
@allure.feature("HTML report: human-readable durations")
class TestFormatDurationHuman:
    @allure.story("Each threshold lands in the branch a stopwatch reader expects")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (0.0, "0.00s"),
            (4.712, "4.71s"),
            (59.99, "59.99s"),
            (59.999, "1min 00s"),   # rounds to 60.00 — the minute branch, not "60.00s"
            (60.0, "1min 00s"),
            (65.4, "1min 05s"),
            (1279.43, "21min 19s"),
            (3599.6, "1h 00min 00s"),
            (3600.0, "1h 00min 00s"),
            (3756.92, "1h 02min 37s"),
        ],
    )
    def test_threshold(self, seconds, expected):
        assert _format_duration_human(seconds) == expected


@allure.epic("Framework")
@allure.feature("HTML report: human-readable durations")
class TestDurationHooks:
    @allure.story("The Duration cell is replaced in place with the formatted value")
    @pytest.mark.regression
    def test_table_row_rewrites_the_duration_cell(self):
        cells = [html.td("Passed"), html.td("name"), html.td("75.20"), html.td("")]

        conftest.pytest_html_results_table_row(SimpleNamespace(duration=75.2), cells)

        assert str(cells[2]) == '<td class="col-duration">1min 15s</td>'
        assert str(cells[0]) == "<td>Passed</td>", "only the Duration cell may change"

    @allure.story("A report without a duration keeps the plugin's own cell")
    @pytest.mark.regression
    def test_table_row_without_duration_is_untouched(self):
        cells = [html.td("Passed"), html.td("name"), html.td("0.00"), html.td("")]

        conftest.pytest_html_results_table_row(SimpleNamespace(), cells)

        assert str(cells[2]) == "<td>0.00</td>"

    @allure.story("The plugin's own summary wording is rewritten with the same formatter")
    @pytest.mark.regression
    def test_summary_line_is_rewritten(self):
        # The same f-string pytest-html builds in
        # ``html_report.py::_generate_report``; that the plugin still builds
        # it is pinned by ``TestPinnedToThePlugin``.
        summary = [html.p(f"{12} tests ran in {3756.92:.2f} seconds. ")]

        conftest.pytest_html_results_summary([], summary, [])

        assert str(summary[0]) == "<p>12 tests ran in 1h 02min 37s. </p>"

    @allure.story("A summary line in an unknown shape is left as it was")
    @pytest.mark.regression
    def test_unrecognised_summary_is_untouched(self):
        summary = [html.p("12 tests took 3756.92 s")]

        conftest.pytest_html_results_summary([], summary, [])

        assert str(summary[0]) == "<p>12 tests took 3756.92 s</p>"

    @allure.story("An empty summary list is not an error")
    @pytest.mark.regression
    def test_empty_summary_is_not_an_error(self):
        summary: list = []

        conftest.pytest_html_results_summary([], summary, [])

        assert summary == []

    @allure.story("Both hooks are optional, so a run without pytest-html still collects")
    @pytest.mark.regression
    @pytest.mark.parametrize("hook", ["pytest_html_results_table_row", "pytest_html_results_summary"])
    def test_hooks_are_optional(self, hook):
        # Without optionalhook, ``-p no:html`` fails collection with
        # "unknown hook" — the plugin's package stays importable, its
        # hookspecs are simply never registered.
        assert getattr(conftest, hook).pytest_impl["optionalhook"] is True

    @allure.story("A run with both report plugins disabled still starts")
    @pytest.mark.regression
    def test_a_run_without_the_report_plugins_still_starts(self):
        # The optional hooks are half of it; the other half is pytest.ini.  A
        # plugin's option in addopts (--self-contained-html, --allure-link-pattern)
        # is "unrecognized" once that plugin is disabled, and the run dies on
        # argument parsing before a hook is ever looked at.
        repo = Path(__file__).resolve().parents[2]
        run = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q",
             "-p", "no:html", "-p", "no:allure_pytest", "-p", "no:cacheprovider",
             str(Path(__file__).resolve())],
            cwd=repo, capture_output=True, text=True, timeout=120,
        )
        assert run.returncode == 0, run.stdout[-1500:] + run.stderr[-1500:]


@allure.epic("Framework")
@allure.feature("HTML report: human-readable durations")
class TestPinnedToThePlugin:
    """The hooks parse the plugin's text and index its cell list.  Both are the
    plugin's implementation, not its contract, so they are read from the
    INSTALLED source: a pytest-html bump that rewords the line or reorders the
    cells fails here instead of quietly leaving raw seconds in the report."""

    @allure.story("The summary line still has the wording the hook recognises")
    @pytest.mark.regression
    def test_summary_wording(self):
        from pytest_html import html_report

        source = inspect.getsource(html_report.HTMLReport._generate_report)
        assert 'f"{numtests} tests ran in {suite_time_delta:.2f} seconds. "' in source

    @allure.story("The Duration cell is still the third one")
    @pytest.mark.regression
    def test_duration_is_cell_two(self):
        from pytest_html import result

        source = inspect.getsource(result.TestResult.__init__)
        cells = source[source.index("cells = ["):source.index("]", source.index("cells = ["))]
        rows = [line.strip() for line in cells.splitlines()[1:] if line.strip()]
        assert 'class_="col-duration"' in rows[2], rows
