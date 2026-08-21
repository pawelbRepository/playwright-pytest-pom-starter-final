"""pytest-html must rewrite its OWN copies, not the objects pytest still owns.

The plugin keeps every report it is handed and, at sessionfinish, relabels the
last one per nodeid as a synthetic ``call`` row.  That object is the TEARDOWN
report, which pytest's terminal reporter also holds — so ``--durations`` walked
the same object twice and listed every test twice, the phantom row carrying
whole-test time under the ``call`` label.

Measured: with the plugin loaded and no patch, a run of one unit module produced
a duplicated nodeid in ``--durations``; with ``-p no:html`` it produced none.
"""
from __future__ import annotations

from types import SimpleNamespace

import allure
import pytest


@allure.epic("Framework")
@allure.feature("Report isolation: pytest-html holds clones")
class TestReportIsolation:
    @allure.story("The registered plugin stores copies, not pytest's own objects")
    @pytest.mark.regression
    def test_pytest_html_holds_clones(self, request):
        # Observes the REGISTERED hook rather than the class attribute: patching
        # the class is the mechanism, but what matters is what the live plugin
        # actually does with a report handed to it.
        if hasattr(request.config, "workerinput"):
            pytest.skip(
                "xdist worker — pytest-html only builds its HTMLReport on the "
                "controller, so there is nothing registered here to observe"
            )
        if not request.config.pluginmanager.hasplugin("html"):
            pytest.skip("pytest-html not loaded (-p no:html) — nothing to observe")

        html = getattr(request.config, "_html", None)
        assert html is not None, (
            "pytest-html is loaded but registered no HTMLReport — this guard "
            "would see nothing, so it fails rather than passing quietly"
        )

        # Hand the live hook a sentinel and see what it keeps, rather than
        # reading back what it stored for THIS test.  The read-back shape looks
        # more end-to-end but cannot work: pytest-rerunfailures owns
        # ``pytest_runtest_protocol`` and buffers an item's reports until it has
        # decided whether to retry, so during our own ``call`` phase nothing has
        # reached the plugin yet — ``html.reports[our nodeid]`` is ``[]``.  That
        # made this guard fail on every FIRST attempt and pass only on the rerun,
        # off the previous attempt's leftovers: a green bought with its own red,
        # and an assertion that never once ran against a report from this run.
        probe_id = f"{request.node.nodeid}::__clone_probe__"
        handed = SimpleNamespace(nodeid=probe_id, when="call", outcome="passed")
        try:
            html.pytest_runtest_logreport(handed)
            stored = html.reports[probe_id]
            assert stored, (
                "pytest-html stored nothing for a report handed straight to its "
                "logreport hook — the cloning replacement is not installed"
            )
            for kept in stored:
                assert kept is not handed, (
                    "pytest-html holds the very report object it was handed. Its "
                    "sessionfinish rewrite relabels that object 'call', so "
                    "--durations lists every test twice — once for real and once "
                    "as a phantom carrying setup+call+teardown time."
                )
        finally:
            # Never leave the sentinel behind: ``_post_process_reports`` walks
            # ``reports`` at sessionfinish and would build a row out of it.
            html.reports.pop(probe_id, None)

    @allure.story("The patch is installed on the plugin class")
    @pytest.mark.regression
    def test_the_clone_patch_is_installed(self):
        # Cheap and it localises the failure: if this is red and the test above
        # is green, the patch was removed and the sibling is passing for some
        # other reason.
        import inspect

        try:
            from pytest_html.html_report import HTMLReport
        except Exception:  # pragma: no cover — plugin absent
            pytest.skip("pytest-html not installed")

        src = inspect.getsource(HTMLReport.pytest_runtest_logreport)
        assert "copy.copy" in src, (
            "pytest-html's logreport hook is no longer the cloning replacement "
            "installed in tests/conftest.py"
        )
