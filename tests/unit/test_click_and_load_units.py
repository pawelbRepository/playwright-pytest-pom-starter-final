"""``BasePage._click_and_load``: the click every link and form submit goes through.

What it must keep: the click runs INSIDE the wait for the new document and does
not wait for that document itself, a failure says whose it was, and the action
log still names the page-object method rather than the helper.
"""
from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import allure
import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core.base_page import BasePage, NavigationHTTPError
from infrastructure import action_logging


def _page(events: list[str], *, navigation_error: Exception | None = None, response=None) -> MagicMock:
    page = MagicMock()
    wait = page.expect_navigation.return_value

    def _enter(*_a):
        events.append("wait starts")
        return SimpleNamespace(value=response)

    wait.__enter__.side_effect = _enter

    def _exit(exc_type, *_a):
        events.append("wait ends")
        if exc_type is None and navigation_error is not None:
            raise navigation_error
        return False

    wait.__exit__.side_effect = lambda *a: _exit(*a[-3:])
    return page


@allure.epic("Framework")
@allure.feature("Clicks that load a document")
class TestClickAndLoad:
    @pytest.mark.regression
    def test_the_click_runs_inside_the_wait_for_the_document(self):
        events: list[str] = []
        locator = MagicMock()
        locator.click.side_effect = lambda **options: events.append(f"click {options}")

        page = _page(events)
        BasePage(page)._click_and_load(locator)

        # ``no_wait_after``: without it the click waits for the server's answer
        # too, inside the 5 s action tier.
        assert events == ["wait starts", "click {'no_wait_after': True}", "wait ends"]
        # The WHOLE document: ``commit`` would return while it is still arriving.
        page.expect_navigation.assert_called_once_with(wait_until="domcontentloaded")

    @pytest.mark.regression
    def test_a_click_that_loads_nothing_explains_itself(self):
        error = PlaywrightTimeoutError("Timeout 30000ms exceeded.")
        page = BasePage(_page([], navigation_error=error))

        with pytest.raises(PlaywrightTimeoutError) as failure:
            page._click_and_load(MagicMock())

        assert "no new document" in "".join(failure.value.__notes__)

    @pytest.mark.regression
    def test_a_click_that_failed_keeps_its_own_message(self):
        locator = MagicMock()
        locator.click.side_effect = PlaywrightTimeoutError("Locator.click: Timeout 5000ms exceeded.")

        with pytest.raises(PlaywrightTimeoutError) as failure:
            BasePage(_page([]))._click_and_load(locator)

        assert not getattr(failure.value, "__notes__", []), "the click failed, not the navigation"

    @pytest.mark.regression
    @pytest.mark.parametrize("status", [200, 403, 500])
    def test_a_server_error_behind_the_click_is_named(self, status):
        response = SimpleNamespace(status=status, url="http://sut.example/checkout")
        page = BasePage(_page([], response=response))
        if status < 500:
            page._click_and_load(MagicMock())
        else:
            with pytest.raises(NavigationHTTPError, match="/checkout, which returned HTTP 500"):
                page._click_and_load(MagicMock())

    @pytest.mark.regression
    def test_the_action_log_names_the_page_object_method(self, caplog):
        action_logging.enable_action_logging()

        class _Button:
            """Just enough of a Locator for the wrapper; the real click rejects it."""

            _fw_name = "save button"
            click = action_logging.Locator.click

        def click_save(page: BasePage) -> None:  # stands in for a page object
            with pytest.raises(Exception):
                page._click_and_load(_Button())

        with caplog.at_level(logging.INFO, logger="core.actions"):
            click_save(BasePage(_page([])))

        callers = {record.funcName for record in caplog.records if "Click" in record.getMessage()}
        assert callers == {"click_save"}
