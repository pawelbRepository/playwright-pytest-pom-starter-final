"""The framework-test isolation fixture must RESTORE the singleton, not drop it.

``_framework_tests_ignore_ambient_env`` (autouse, in ``tests/conftest.py``)
strips ``FW_*`` and resets the ``Settings`` singleton so a framework test sees
DEFAULTS rather than the developer's shell.  The subtle half is the way out: the
``settings`` fixture that installed the session-wide override is **session**
scoped, so it will not run again.  A bare ``reset_settings()`` in teardown
therefore does not restore anything — it DISCARDS the override, and every later
consumer (a subsequent e2e test resolving page objects through ``PageFactory``,
``pytest_sessionfinish`` writing ``environment.properties``) silently falls back
to bare defaults: ``app_version`` from ``environments.json`` gone, ``--browser``
gone, ``--slowmo`` gone.

These tests pin the save/restore contract at the unit level, plus the
``current_settings()`` accessor it depends on — the one question
``get_settings()`` cannot answer, because asking it installs an instance.
"""
from __future__ import annotations

import allure
import pytest

from config.settings import (
    Settings,
    current_settings,
    get_settings,
    override_settings,
    reset_settings,
)
from core.types import AppVersion, Browser

_FIRST, _LAST = (list(AppVersion)[i] for i in (0, -1))   # the default, and another if there is one


@allure.epic("Framework")
@allure.feature("Settings singleton")
class TestCurrentSettingsAccessor:
    @allure.story("current_settings() reports an installed instance")
    @pytest.mark.regression
    def test_returns_installed_instance(self):
        try:
            installed = Settings(app_version=_LAST)
            override_settings(installed)
            assert current_settings() is installed
        finally:
            reset_settings()

    @allure.story("current_settings() reports None WITHOUT building one")
    @pytest.mark.regression
    def test_reports_none_and_does_not_build(self):
        reset_settings()
        assert current_settings() is None
        # The crucial half: merely asking must not install an instance, or the
        # save/restore dance would resurrect a singleton it was meant to clear.
        assert current_settings() is None


@allure.epic("Framework")
@allure.feature("Settings singleton")
class TestIsolationFixtureRestoresOverride:
    """Replays exactly what the autouse fixture does around a framework test."""

    @staticmethod
    def _isolate_and_restore(body) -> None:
        """The fixture's shape: snapshot → reset → <test> → reset → restore."""
        saved = current_settings()
        reset_settings()
        try:
            body()
        finally:
            reset_settings()
            if saved is not None:
                override_settings(saved)

    @allure.story("A session override survives the isolation window")
    @pytest.mark.regression
    def test_session_override_survives(self):
        try:
            session_override = Settings(
                app_version=_LAST, browser=Browser.FIREFOX, slow_mo_ms=400,
            )
            override_settings(session_override)

            seen: dict = {}

            def _framework_test_body() -> None:
                # Inside the window the test must see DEFAULTS, not the override.
                seen["inside"] = get_settings()

            self._isolate_and_restore(_framework_test_body)

            assert seen["inside"].app_version is _FIRST, (
                "a framework test must see defaults, not the session override"
            )
            assert current_settings() is session_override, (
                "the session override must be RESTORED — the settings fixture is "
                "session-scoped and will not rebuild it"
            )
            restored = get_settings()
            assert restored.app_version is _LAST
            assert restored.browser is Browser.FIREFOX
            assert restored.slow_mo_ms == 400
        finally:
            reset_settings()

    @allure.story("With nothing installed, the window leaves nothing behind")
    @pytest.mark.regression
    def test_no_override_leaves_singleton_clear(self):
        reset_settings()
        self._isolate_and_restore(lambda: get_settings())
        assert current_settings() is None, (
            "restoring must not install an instance that was never there"
        )
