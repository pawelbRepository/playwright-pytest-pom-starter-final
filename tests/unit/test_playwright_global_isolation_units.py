"""The browser-free suite must not leave the process instrumented.

``infrastructure.action_logging.enable_action_logging`` rebinds methods on the
imported Playwright classes and has no inverse — correct for production, where
it happens once and the process then exits, but browser-free tests reach it too.
Measured with ``FW_LOG_ACTIONS=false`` exported: before the isolation fixture, a
run of the unit suite ended with ``Locator.click`` wrapped and ``_PATCHED``
True, so the knob did not mean what it says for anything that ran afterwards.

These drive the REAL fixture through ``__wrapped__`` — the idiom
``test_settings_knobs_units.py`` already uses on ``settings`` — rather than a
copy of its body, so they pin the wiring rather than a helper.
"""
from __future__ import annotations

from types import SimpleNamespace

import allure
import pytest
from playwright.sync_api import Locator

import infrastructure.action_logging as action_logging
from tests import conftest


def _request(*, framework: bool):
    """The two attributes the fixture reads, and nothing else."""
    node = SimpleNamespace(
        get_closest_marker=lambda name: (
            pytest.mark.framework if (framework and name == "framework") else None
        ),
        stash=pytest.Stash(),
    )
    return SimpleNamespace(node=node)


@allure.epic("Framework")
@allure.feature("Browser-free tests leave the Playwright classes pristine")
class TestPlaywrightGlobalIsolation:
    @allure.story("An install inside the window is undone on the way out")
    @pytest.mark.regression
    def test_install_is_undone(self):
        click_before, flag_before = Locator.click, action_logging._PATCHED
        gen = conftest._framework_tests_leave_playwright_pristine.__wrapped__(
            _request(framework=True)
        )
        next(gen)  # setup: snapshot taken

        # An e2e test earlier in the same session (``-m "framework or smoke"``)
        # leaves the process instrumented, and enable_action_logging() then
        # short-circuits: clearing the flag makes the install happen inside the
        # window in both cases.
        action_logging._PATCHED = False
        action_logging.enable_action_logging()
        assert action_logging._PATCHED is True and Locator.click is not click_before, (
            "precondition: the install must actually happen inside the window, "
            "or this test proves nothing"
        )

        with pytest.raises(StopIteration):
            next(gen)  # teardown: restore

        assert action_logging._PATCHED is flag_before
        assert Locator.click is click_before, "the wrapper survived teardown"

    @allure.story("An attribute ADDED inside the window is removed too")
    @pytest.mark.regression
    def test_added_attributes_are_removed(self):
        # The contract is "put the class dict back", not "rebind the names
        # enable_action_logging happens to know" — so a wrapper added by a future
        # upstream version is undone for free, with no second copy of the patch
        # set to keep in sync.
        gen = conftest._framework_tests_leave_playwright_pristine.__wrapped__(
            _request(framework=True)
        )
        next(gen)
        Locator._fw_probe_attribute = object()
        with pytest.raises(StopIteration):
            next(gen)
        assert not hasattr(Locator, "_fw_probe_attribute")

    @allure.story("_PATCHED is restored to what it was, not forced to False")
    @pytest.mark.regression
    def test_patched_flag_is_restored_not_cleared(self):
        # Load-bearing, and the opposite of the obvious implementation: putting
        # the classes back while leaving the flag True would make the session's
        # own enable_action_logging() short-circuit, i.e. no trail at all — worse
        # than the leak this undoes.  So the flag must track the snapshot in BOTH
        # directions.
        saved = action_logging._PATCHED
        try:
            action_logging._PATCHED = True
            gen = conftest._framework_tests_leave_playwright_pristine.__wrapped__(
                _request(framework=True)
            )
            next(gen)
            action_logging._PATCHED = False
            with pytest.raises(StopIteration):
                next(gen)
            assert action_logging._PATCHED is True, (
                "the flag was forced rather than restored"
            )
        finally:
            action_logging._PATCHED = saved

    @allure.story("A NON-framework test is passed through untouched")
    @pytest.mark.regression
    def test_e2e_tests_are_not_isolated(self):
        # For an e2e test the session-wide install IS the thing under test, so
        # the fixture must take the early return.  Without this case a fixture
        # that isolated everything would satisfy the three above while breaking
        # every browser test.
        saved = action_logging._PATCHED
        try:
            gen = conftest._framework_tests_leave_playwright_pristine.__wrapped__(
                _request(framework=False)
            )
            next(gen)
            action_logging._PATCHED = True
            with pytest.raises(StopIteration):
                next(gen)
            assert action_logging._PATCHED is True, (
                "an e2e test's install was rolled back; the marker gate is gone"
            )
        finally:
            action_logging._PATCHED = saved
