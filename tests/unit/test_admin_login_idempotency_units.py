"""Browser-free pins for ``AuthWorkflow.login_as_admin``'s idempotency branch.

``login_as_admin`` navigates to the admin login page and then checks where the
SUT actually put it: when a live session is already in play the app bounces the
request to ``/admin/``, and re-filling the form there would fail on markup that
is not rendered.  The branch that notices this shipped entirely unpinned —
reverting it left the whole browser-free suite green — while four shipped e2e
tests depend on it, each signing a customer in through a fixture and then
calling ``login_as_admin`` without signing out.

Everything here drives the REAL ``AuthWorkflow.login_as_admin`` against a fake
Playwright page, so it pins the wiring rather than a helper.  Expected values are
written out as literals rather than derived from ``AdminDashboardPage.PATH``: a
test that reads the constant it is meant to protect moves with it and cannot
fail, which this repo has been bitten by.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import allure
import pytest

# The ShopMock pages are the EXAMPLE layer.  An adopter who deletes them must
# still get a green ``pytest -m framework`` — see CONTRIBUTING Section 11 — so
# this module stands down rather than erroring at collection.
_EXAMPLE_LAYER = "ShopMock example layer not present — nothing here to pin"
pytest.importorskip("workflows.auth_workflow", reason=_EXAMPLE_LAYER)
pytest.importorskip("pages.admin_login_page", reason=_EXAMPLE_LAYER)
pytest.importorskip("pages.admin_dashboard_page", reason=_EXAMPLE_LAYER)

from config.env_model import Environment
from config.settings import Settings
from pages.admin_dashboard_page import AdminDashboardPage
from pages.admin_login_page import AdminLoginPage
from pages.catalog_page import CatalogPage
from pages.components.customer_navbar import CustomerNavbar
from pages.login_page import LoginPage
from workflows.auth_workflow import AuthWorkflow

_BASE = "http://sut.example"


def _fake_page(url: str) -> MagicMock:
    """Everything ``login_as_admin`` touches on a Playwright page, and no more.

    ``goto().status`` is not decoration: ``BasePage.open`` evaluates
    ``response.status >= 400``, and a bare ``MagicMock`` raises ``TypeError``
    there.  ``set_default_timeout`` / ``set_default_navigation_timeout`` are
    absorbed by the mock (page objects set both at construction).
    """
    page = MagicMock()
    page.url = url
    page.goto.return_value.status = 200
    return page


def _env(*, admin: bool = True, app_url: str = _BASE) -> Environment:
    return Environment.from_dict(
        {
            "APP_URL": app_url,
            "APP_VERSION": "2.0",
            "USER_EMAIL": "customer@example.com",
            "USER_NAME": "Test Customer",
            "USER_PASSWORD": "pw",
            "ADMIN_EMAIL": "admin@example.com" if admin else "",
            "ADMIN_PASSWORD": "adminpw" if admin else "",
        }
    )


@allure.epic("Framework")
@allure.feature("Admin sign-in is idempotent over a live session")
class TestAdminLoginIdempotency:
    @allure.story("Already bounced to the dashboard -> the form is never touched")
    @pytest.mark.parametrize(
        "landed_on",
        [
            f"{_BASE}/admin/",
            f"{_BASE}/admin",
            f"{_BASE}/admin/?tab=orders",
        ],
    )
    @pytest.mark.regression
    def test_already_on_dashboard_skips_the_form(self, monkeypatch, landed_on):
        # Parametrised over the URLs the SUT can bounce TO — a trailing slash, a
        # bare path, a query string — because the branch normalises before
        # comparing and each of those is a way that normalisation can break.
        def _boom(*_a, **_k):
            raise AssertionError(
                "sign_in was called although the SUT had already landed us on "
                "the dashboard; the idempotency branch is gone"
            )

        monkeypatch.setattr(AdminLoginPage, "sign_in", _boom)
        page = _fake_page(landed_on)

        result = AuthWorkflow(page).login_as_admin(_env())

        assert isinstance(result, AdminDashboardPage)
        # It still NAVIGATES — the bounce is what tells it the session is live,
        # so skipping the navigation would remove the very signal it reads.
        page.goto.assert_called_once()
        assert page.goto.call_args.args[0] == f"{_BASE}/admin/login"

    @allure.story("The same under an address with a path of its own")
    @pytest.mark.regression
    def test_already_on_dashboard_under_a_path(self, monkeypatch):
        def _boom(*_a, **_k):
            raise AssertionError("sign_in was called although the browser is on the dashboard")

        monkeypatch.setattr(AdminLoginPage, "sign_in", _boom)

        result = AuthWorkflow(_fake_page(f"{_BASE}/app/admin/")).login_as_admin(_env(app_url=f"{_BASE}/app"))

        assert isinstance(result, AdminDashboardPage)

    @allure.story("Anywhere else -> the credentials are submitted as usual")
    @pytest.mark.parametrize(
        "landed_on",
        [
            f"{_BASE}/admin/login",
            f"{_BASE}/admin/products",
            f"{_BASE}/login",
        ],
    )
    @pytest.mark.regression
    def test_not_on_dashboard_submits_the_form(self, monkeypatch, landed_on):
        # The positive control, and it is load-bearing: without it a mutation
        # making the branch ALWAYS return the dashboard would satisfy every case
        # above while never signing anyone in.
        submitted = SimpleNamespace(is_page_loaded=lambda: True)
        calls: list[tuple[str, str]] = []

        def _record(self, email, password):
            calls.append((email, password))
            return submitted

        monkeypatch.setattr(AdminLoginPage, "sign_in", _record)
        env = _env()

        result = AuthWorkflow(_fake_page(landed_on)).login_as_admin(env)

        assert calls == [(env.admin_email, env.admin_password)]
        assert result is submitted

    @allure.story("A refused sign-in fails at once and quotes the page")
    @pytest.mark.parametrize("flash", ["Invalid email or password.", None])
    @pytest.mark.regression
    def test_refused_sign_in_says_why(self, monkeypatch, flash):
        # The page object returns the dashboard even after a refusal; handing it
        # on would move the failure to the first click on a menu that is not there.
        refused = SimpleNamespace(
            is_page_loaded=lambda: False,
            PATH="/admin/",
            current_url=f"{_BASE}/admin/login",
            flash=SimpleNamespace(
                has_any=lambda: flash is not None, get_first_message_text=lambda: flash
            ),
        )
        monkeypatch.setattr(AdminLoginPage, "sign_in", lambda *_a: refused)

        with pytest.raises(RuntimeError) as failure:
            AuthWorkflow(_fake_page(f"{_BASE}/admin/login")).login_as_admin(_env())

        message = str(failure.value)
        assert "admin@example.com" in message and f"{_BASE}/admin/login" in message
        assert (flash or "no message") in message
        assert "adminpw" not in message

    @allure.story("Missing admin credentials fail BEFORE any navigation")
    @pytest.mark.regression
    def test_missing_admin_credentials_fail_before_navigating(self):
        # Ordering matters: failing after the navigation would leave the browser
        # on a page the caller did not ask for, and the message would arrive
        # after a timeout rather than immediately.
        page = _fake_page(f"{_BASE}/admin/login")

        with pytest.raises(RuntimeError, match="ADMIN_EMAIL"):
            AuthWorkflow(page).login_as_admin(_env(admin=False))

        page.goto.assert_not_called()


@allure.epic("Framework")
@allure.feature("Customer sign-in with a session carried in from outside")
class TestCarriedInSession:
    @allure.story("Used when it is this customer's, dropped when it is not")
    @pytest.mark.parametrize(
        ("knobs", "signed_in_as", "form_used", "cookies_dropped"),
        [
            ({}, "Test Customer", True, False),  # an ordinary run never looks
            ({"use_storage_state": True}, "Test Customer", False, False),
            ({"use_browser_profile": True}, "Test Customer", False, False),
            ({"use_storage_state": True}, "Somebody Else", True, True),
            ({"use_storage_state": True}, None, True, True),
        ],
        ids=["switches off", "saved session", "browser profile", "other user", "expired"],
    )
    @pytest.mark.regression
    def test_customer_sign_in(self, monkeypatch, knobs, signed_in_as, form_used, cookies_dropped):
        submitted = SimpleNamespace(is_page_loaded=lambda: True)
        monkeypatch.setattr("workflows.auth_workflow.get_settings", lambda: Settings(**knobs))
        monkeypatch.setattr(CustomerNavbar, "is_signed_in", lambda _self: signed_in_as is not None)
        monkeypatch.setattr(CustomerNavbar, "get_signed_in_username", lambda _self: signed_in_as)
        monkeypatch.setattr(CatalogPage, "wait_until_loaded", lambda page: page)
        monkeypatch.setattr(LoginPage, "wait_until_loaded", lambda page: page)
        monkeypatch.setattr(LoginPage, "sign_in", lambda *_a: submitted)
        page = _fake_page(f"{_BASE}/login")

        result = AuthWorkflow(page).login_as_customer(_env())

        assert (result is submitted) is form_used
        assert isinstance(result, CatalogPage) is not form_used
        assert page.context.clear_cookies.called is cookies_dropped
