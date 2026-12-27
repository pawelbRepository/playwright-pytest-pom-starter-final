"""``config/categories.json`` puts every kind of failure into one category.

The messages below come from a real run, cut to the part the patterns read.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import allure
import pytest

_FILE = Path(__file__).resolve().parents[2] / "config" / "categories.json"
_CATEGORIES = json.loads(_FILE.read_text("utf-8")) if _FILE.exists() else []
_NAMES = "Application or browser failed", "Element or page not there in time", "Wrong value or state"
_FAILED, _MISSING, _WRONG = _NAMES
_PW = "playwright._impl._errors."


@allure.epic("Framework")
@allure.feature("Allure categories")
@pytest.mark.regression
@pytest.mark.skipif(
    tuple(category["name"] for category in _CATEGORIES) != _NAMES, reason="this project has its own categories",
)
@pytest.mark.parametrize(("status", "message", "expected"), [
    # The application answered with an error or not at all; the browser is gone or not installed.
    ("broken", _PW + "Error: Page.goto: net::ERR_CONNECTION_REFUSED at http://x/cart\nCall log:\n", [_FAILED]),
    ("broken", _PW + "Error: Page.goto: NS_ERROR_CONNECTION_REFUSED\nCall log:\n", [_FAILED]),       # Firefox
    ("broken", _PW + "Error: Page.goto: Could not connect to server\nCall log:\n", [_FAILED]),     # WebKit
    ("broken", _PW + "Error: APIRequestContext.get: connect ECONNREFUSED 127.0.0.1:5999\nCall log:\n", [_FAILED]),
    ("broken", _PW + "Error: APIRequestContext.get: read ECONNRESET\nCall log:\n", [_FAILED]),
    ("broken", _PW + "Error: APIRequestContext.get: getaddrinfo ENOTFOUND shop.example\nCall log:\n", [_FAILED]),
    ("broken", _PW + "Error: APIRequestContext.get: socket hang up\nCall log:\n", [_FAILED]),
    ("broken", _PW + "Error: Locator.inner_text: Target crashed \nCall log:\n", [_FAILED]),
    ("broken", _PW + "TargetClosedError: Page.goto: Target page, context or browser has been closed", [_FAILED]),
    ("broken", _PW + "Error: BrowserType.launch: Chromium distribution 'chrome' is not found at C:\\chrome.exe\n", [_FAILED]),
    ("broken", _PW + "Error: BrowserType.launch: Executable doesn't exist at C:\\headless_shell.exe\n", [_FAILED]),
    ("broken", "core.base_page.NavigationHTTPError: Navigation to http://x/boom returned HTTP 500. The", [_FAILED]),
    ("broken", "RuntimeError: Download 'report.csv' could not be fetched: HTTP 500 for http://x/report.csv", [_FAILED]),
    # An element or a page that did not come.
    ("failed", "AssertionError: Locator expected to be visible\nActual value: None\nError: element(s) not found \nCall log:\n", [_MISSING]),
    ("broken", _PW + "TimeoutError: Locator.click: Timeout 5000ms exceeded.\nCall log:\n", [_MISSING]),
    ("broken", "RuntimeError: Navigation landed on '/login', expected '/cart' (opened http://x/cart).", [_MISSING]),
    ("broken", "RuntimeError: jkowalski is not signed in: expected /catalog, the browser is on http://x/login", [_MISSING]),
    ("failed", "AssertionError: the banner is shown\nActual value: None\nError: element(s) not found \nCall log:\n", [_MISSING]),
    # It came, with something else in it.
    ("failed", "AssertionError: assert '4' == '5'\n  \n  - 5\n  + 4", [_WRONG]),
    ("failed", "AssertionError: Locator expected to have text '5'\nActual value: 4 \nCall log:\n", [_WRONG]),
    ("failed", "AssertionError: Locator expected to be visible\nActual value: hidden \nCall log:\n", [_WRONG]),
    # Left to Allure's own "Test defects" and "Product defects".
    ("broken", _PW + "Error: Locator.click: Error: strict mode violation: locator(\".row\") resolved to 2 elements:\n", []),
    ("broken", "KeyError: 'sum'", []),
    ("failed", "Failed: the log of the shop shows an AssertionError", []),
    # The words of another category further down, in the text of the page.
    ("broken", _PW + "TimeoutError: Locator.click: Timeout 5000ms exceeded.\n<p>Your account has been closed</p>", [_MISSING]),
    ("failed", "AssertionError: assert 'TimeoutError: x' == ''\n", [_WRONG]),
])
def test_every_failure_has_one_category(status, message, expected) -> None:
    # Allure 2 matches the whole message, Allure 3 looks for the pattern in it.
    for match in (re.fullmatch, re.search):
        assert [
            category["name"] for category in _CATEGORIES
            if status in category["matchedStatuses"] and match(category["messageRegex"], message)
        ] == expected
