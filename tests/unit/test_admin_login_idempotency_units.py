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
from pages.admin_dashboard_page import AdminDashboardPage
from pages.admin_login_page import AdminLoginPage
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


def _env(*, admin: bool = True) -> Environment:
    return Environment.from_dict(
        {
            "APP_URL": _BASE,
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
        submitted = object()
        calls: list[tuple[str, str]] = []

        def _record(self, email, password):
            calls.append((email, password))
            return submitted

        monkeypatch.setattr(AdminLoginPage, "sign_in", _record)
        env = _env()

        result = AuthWorkflow(_fake_page(landed_on)).login_as_admin(env)

        assert calls == [(env.admin_email, env.admin_password)]
        assert result is submitted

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
