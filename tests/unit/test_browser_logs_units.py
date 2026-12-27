"""What a failure says about the browser: the console and the requests that failed."""
from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import allure
import playwright.sync_api
import pytest

from tests import conftest
from utils import screenshot

_FAILED = [
    ("GET", "https://shop.example/", 200, None),
    ("POST", "https://bob:pw@shop.example/api/login?token=abc#top", 404, None),
    ("GET", "https://api.example/refused", None, "net::ERR_CONNECTION_REFUSED"),
    ("GET", "https://api.example/slow", None, None),
]


def _page(**methods) -> MagicMock:
    page = MagicMock(spec=playwright.sync_api.Page)
    page.console_messages.return_value = [SimpleNamespace(type="error", text="boom")]
    page.page_errors.return_value = ["Error: thrown"]
    page.requests.return_value = [
        SimpleNamespace(
            method=method, url=url, failure=failure,
            existing_response=status and SimpleNamespace(status=status),
        )
        for method, url, status, failure in _FAILED
    ]
    for name, effect in methods.items():
        getattr(page, name).side_effect = effect
    return page


@pytest.fixture
def attached(monkeypatch) -> list[str]:
    texts: list[str] = []
    monkeypatch.setattr(screenshot.allure, "attach", lambda text, **_kwargs: texts.append(text))
    return texts


@allure.epic("Framework")
@allure.feature("Failure artifacts")
@pytest.mark.regression
class TestBrowserLogs:
    @allure.story("A tab without our listener is asked for its console; failed requests are named")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_a_second_tab_and_the_failed_requests(self, attached):
        screenshot.attach_browser_logs(_page())
        assert attached == [
            "[ERROR] boom\n"
            "[PAGEERROR] Error: thrown\n"
            "[HTTP 404] POST https://shop.example/api/login\n"
            "[net::ERR_CONNECTION_REFUSED] GET https://api.example/refused\n"
            "[NO ANSWER] GET https://api.example/slow"
        ]

    @allure.story("A closed page still gives the console we buffered")
    @allure.severity(allure.severity_level.NORMAL)
    def test_a_closed_page_keeps_the_buffer(self, attached):
        closed = playwright.sync_api.Error("Target page, context or browser has been closed")
        page = _page(requests=closed, console_messages=closed)
        screenshot.setup_console_logging(page)
        on_console = next(c.args[1] for c in page.on.call_args_list if c.args[0] == "console")
        on_console(SimpleNamespace(type="log", text="before closing"))
        screenshot.attach_browser_logs(page)
        assert attached == ["[LOG] before closing"]

    @allure.story("Playwright records why a request failed only while someone listens")
    @allure.severity(allure.severity_level.NORMAL)
    def test_the_context_has_a_requestfailed_listener(self):
        page = _page()
        screenshot.setup_console_logging(page)
        assert [call.args[0] for call in page.context.on.call_args_list] == ["requestfailed"]

    @allure.story("expect(page) leaves a line in the trail")
    @allure.severity(allure.severity_level.NORMAL)
    def test_expect_page_is_logged(self, caplog):
        if not hasattr(conftest, "_ExpectProxy"):
            pytest.skip("this run was started with FW_LOG_ACTIONS=false")
        expect = conftest._ExpectProxy(MagicMock())
        with caplog.at_level(logging.INFO, logger="core.actions"):
            expect(_page()).to_have_url("**/orders")
        assert "Expect page to have url = '**/orders'" in caplog.text
