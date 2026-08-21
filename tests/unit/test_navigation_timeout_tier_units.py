"""The navigation tier must actually reach Playwright.

Playwright keeps **two** page-level defaults, and they are set by two different
methods:

* ``set_default_timeout``            → actions, locators, ``expect`` on a locator
* ``set_default_navigation_timeout`` → ``goto``, ``wait_for_url``,
  ``wait_for_load_state``, ``go_back`` / ``go_forward``

Only the first was ever set, so all 28 bare ``wait_for_url`` calls in ``pages/``
bounded a full page load with ``FW_DEFAULT_TIMEOUT`` (5 s) while the documented
tier for navigation is ``FW_PAGE_LOAD_TIMEOUT`` (30 s).  It surfaced as
``TimeoutError: Timeout 5000.0ms exceeded ... waiting for navigation to
"**/checkout/review"`` — a message that reads like a broken app rather than a
budget six times too small for what it is bounding.

The failure mode is silent by nature: nothing raises, tests simply become
fragile on a slower runner.  So it is pinned by recording what BasePage tells
Playwright, not by grepping for the call.
"""
from __future__ import annotations

from types import SimpleNamespace

import allure
import pytest

from config.settings import Settings
from core.base_page import BasePage


class _RecordingPage:
    """A Page stand-in that records the two defaults BasePage sets."""

    def __init__(self) -> None:
        self.action_timeout_ms: float | None = None
        self.navigation_timeout_ms: float | None = None
        self.context = SimpleNamespace(pages=[])

    def set_default_timeout(self, value):
        self.action_timeout_ms = value

    def set_default_navigation_timeout(self, value):
        self.navigation_timeout_ms = value


@pytest.fixture
def settings_override(monkeypatch):
    """Rebind the Settings that BasePage reads, without touching the env."""

    def _apply(**kwargs):
        cfg = Settings(**kwargs)
        monkeypatch.setattr("core.base_page.get_settings", lambda: cfg)
        return cfg

    return _apply


@allure.epic("Framework")
@allure.feature("Timeout tiers: navigation")
class TestNavigationTimeoutTier:
    @allure.story("A page object binds BOTH defaults, from their own tiers")
    @pytest.mark.regression
    def test_both_defaults_are_bound(self, settings_override):
        settings_override(default_timeout=5.0, page_load_timeout=30.0)
        page = _RecordingPage()
        BasePage(page)
        assert page.action_timeout_ms == 5_000.0
        assert page.navigation_timeout_ms == 30_000.0, (
            "navigation fell back to the action tier — a page load would be "
            "bounded by FW_DEFAULT_TIMEOUT instead of FW_PAGE_LOAD_TIMEOUT"
        )

    @allure.story("Both tiers stay env-tunable, in SECONDS")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "tiers",
        [
            # Whole consistent sets: Settings cross-validates the ordering
            # (probe <= default, assertion <= page_load) and rejects a partial
            # override that would invert it — so the tiers are moved together.
            {"probe_timeout": 1.0, "default_timeout": 2.0,
             "assertion_timeout": 10.0, "page_load_timeout": 10.0},
            {"probe_timeout": 2.0, "default_timeout": 5.0,
             "assertion_timeout": 30.0, "page_load_timeout": 30.0},
            {"probe_timeout": 0.5, "default_timeout": 0.5,
             "assertion_timeout": 30.0, "page_load_timeout": 60.0},
        ],
    )
    def test_tiers_follow_settings(self, settings_override, tiers):
        settings_override(**tiers)
        page = _RecordingPage()
        BasePage(page)
        assert page.action_timeout_ms == tiers["default_timeout"] * 1000.0
        assert page.navigation_timeout_ms == tiers["page_load_timeout"] * 1000.0

    @allure.story("An explicit ctor timeout moves ACTIONS only, never navigation")
    @pytest.mark.regression
    def test_ctor_timeout_does_not_move_navigation(self, settings_override):
        # The ctor override exists for a page that needs a longer/shorter action
        # budget.  Letting it drag the navigation tier along would make the two
        # knobs impossible to reason about independently.
        settings_override(default_timeout=5.0, page_load_timeout=30.0)
        page = _RecordingPage()
        BasePage(page, timeout=1.0)
        assert page.action_timeout_ms == 1_000.0
        assert page.navigation_timeout_ms == 30_000.0

    @allure.story("Re-pointing at another window re-applies both defaults")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "method,kwargs",
        [("switch_to_window", {"index": 1}), ("close_current_window_and_switch", {})],
    )
    def test_window_switch_reapplies_both(self, settings_override, method, kwargs):
        # Both defaults are PER PAGE.  A freshly-adopted window that only gets the
        # action default silently reverts to Playwright's own 30 s for navigation.
        settings_override(default_timeout=5.0, page_load_timeout=30.0)
        first, second = _RecordingPage(), _RecordingPage()
        first.context = SimpleNamespace(pages=[first, second])
        second.context = first.context
        first.bring_to_front = lambda: None
        second.bring_to_front = lambda: None
        # A REALISTIC close: it must drop the page from the context, or the
        # close case re-adopts ``first`` — the very page ``BasePage.__init__``
        # already stamped — and the assertions below pass without the production
        # code doing anything.  Proven by mutation: with both re-apply calls
        # removed from ``close_current_window_and_switch``, the old no-op stub
        # still went green.
        first.close = lambda: first.context.pages.remove(first)

        base = BasePage(first)
        getattr(base, method)(**kwargs)

        # Either way the target is the OTHER page, freshly adopted.
        target = second
        assert target.action_timeout_ms == 5_000.0
        assert target.navigation_timeout_ms == 30_000.0
