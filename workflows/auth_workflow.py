"""Authentication workflow — login / logout / register orchestration.

Workflows never assert.  They drive pages from a starting point (a URL
or current page) to a known end state (a page object), and let tests
assert on what's returned.

URL construction goes through ``BasePage.navigate_to(base_url)`` which
uses each page's ``PATH`` class attribute — workflows never hardcode
URL paths.  This makes the URL → page mapping single-source-of-truth
on the page object itself.
"""
from __future__ import annotations

from typing import TypeVar
from urllib.parse import urlparse

import allure
from playwright.sync_api import Page

from config.env_model import Environment
from config.settings import get_settings
from core.base_page import BasePage, page_address
from core.page_factory import PageFactory
from pages.admin_dashboard_page import AdminDashboardPage
from pages.admin_login_page import AdminLoginPage
from pages.catalog_page import CatalogPage
from pages.login_page import LoginPage
from pages.register_page import RegisterPage

# Bound to BasePage so ``_open`` returns the SAME page class it was handed —
# callers keep their concrete type instead of a widened BasePage.
_P = TypeVar("_P", bound=BasePage)


def _session_carried_in() -> bool:
    """Can a test start already signed in?  With a saved session or a browser profile."""
    cfg = get_settings()
    return cfg.use_storage_state or cfg.use_browser_profile


class AuthWorkflow:
    """Drive customer + admin sign-in / sign-out / registration flows."""

    def __init__(self, page: Page) -> None:
        self.page = page

    @staticmethod
    def _open(page_cls: type[_P], pw_page: Page, base_url: str) -> _P:
        """Construct a page via PageFactory and navigate-and-wait.

        Thin wrapper around ``BasePage.navigate_to_and_wait`` for parity
        with the rest of ``AuthWorkflow`` (which always returns a ready
        page object).  See INTENTIONAL_DECISIONS.shared.md (Web-first navigation via
        ``wait_for_url`` + the PATH-less ``expect(anchor)`` fallback).

        Its callers need the FORM, which the SUT skips for a signed-in browser, so
        a carried-in session is dropped first.
        """
        if _session_carried_in():
            # Only the application's own cookies: those of a single-sign-on stay.
            pw_page.context.clear_cookies(domain=urlparse(base_url).hostname)
        page = PageFactory.create(page_cls, pw_page)
        return page.navigate_to_and_wait(base_url)

    @staticmethod
    def _signed_in(landed: _P, email: str) -> _P:
        """Return *landed*, or say why the sign-in did not get there.

        The page objects hand the destination back even after a rejection, so
        without this the test fails later, on a menu that is not there.  Only for
        sign-ins that must succeed: a test that expects a refusal calls
        ``sign_in_expecting_failure``.
        """
        if landed.is_page_loaded():
            return landed
        reason = landed.flash.get_first_message_text() if landed.flash.has_any() else "no message"
        raise RuntimeError(
            f"{email} is not signed in: expected {landed.PATH}, the browser is on "
            f"{landed.current_url} and the page says: {reason}"
        )

    # ── Customer ─────────────────────────────────────────────

    @allure.step("Sign in as customer")
    def login_as_customer(self, env: Environment) -> CatalogPage:
        """Open /login, sign in with env.user_*, return the landed CatalogPage.

        A carried-in session that is already theirs is used as it is.
        """
        if _session_carried_in():
            catalog = PageFactory.create(CatalogPage, self.page).navigate_to(env.app_url)
            if catalog.navbar.is_signed_in() and catalog.navbar.get_signed_in_username() == env.user_name:
                return catalog.wait_until_loaded()
        login = self._open(LoginPage, self.page, env.app_url)
        catalog = login.sign_in(env.user_email, env.user_password)
        return self._signed_in(catalog, env.user_email)

    @allure.step("Open customer login (no submit)")
    def open_customer_login(self, env: Environment) -> LoginPage:
        return self._open(LoginPage, self.page, env.app_url)

    @allure.step("Sign in with arbitrary customer credentials")
    def login_with_credentials(
        self, env: Environment, email: str, password: str
    ) -> CatalogPage:
        """Customer login with caller-supplied creds (escapes env.user_* coupling).

        Used by cross-customer tests where the env fixture only ships
        one customer account but the scenario needs a second seeded user
        (e.g. Jane vs. John ACL checks).  Takes ``env`` for parity with
        the rest of ``AuthWorkflow`` methods — the URL is read from
        ``env.app_url`` internally.
        """
        login = self._open(LoginPage, self.page, env.app_url)
        return self._signed_in(login.sign_in(email, password), email)

    @allure.step("Register new customer")
    def register_new_customer(
        self,
        env: Environment,
        *,
        email: str,
        first_name: str,
        last_name: str,
        password: str,
    ) -> CatalogPage:
        """Open /register, fill the form, submit; expect auto-login → /catalog."""
        register = self._open(RegisterPage, self.page, env.app_url)
        register.fill(
            first_name=first_name,
            last_name=last_name,
            email=email,
            password=password,
        )
        return self._signed_in(register.submit(), email)

    @allure.step("Open register (no submit)")
    def open_register(self, env: Environment) -> RegisterPage:
        return self._open(RegisterPage, self.page, env.app_url)

    # ── Admin ────────────────────────────────────────────────

    @allure.step("Sign in as admin")
    def login_as_admin(self, env: Environment) -> AdminDashboardPage:
        """Return the admin dashboard, signing in first only if needed.

        **Idempotent on purpose.**  The SUT redirects ``/admin/login`` straight
        to the dashboard for a session that is already an authenticated admin,
        so a plain ``navigate_to_and_wait`` mis-lands and raises
        ``RuntimeError: Navigation landed on '/admin', expected '/admin/login'``
        — both sides go through ``page_address``, so neither carries a trailing slash.  That mattered because
        the callers most likely to hit it are cleanup finalizers re-opening the
        admin area to undo a mutation: the cleanup then died instead of running,
        the real failure was replaced by a navigation error, and the shared
        seeded state (a blocked Jane, an orphaned SKU) leaked into the next run
        — precisely the cascade those blocks exist to prevent.

        So: navigate WITHOUT the landing assertion, and read where we ended up.
        """
        if not env.has_admin:
            raise RuntimeError(
                f"Environment {env.app_url!r} has no admin account configured: "
                "ADMIN_EMAIL is empty or absent in config/environments.json. "
                "(That one key is all ``Environment.has_admin`` tests: an "
                "entry with ADMIN_EMAIL but no ADMIN_PASSWORD gets past this "
                "gate and is refused at the sign-in.)"
            )
        login = PageFactory.create(AdminLoginPage, self.page)
        login.navigate_to(env.app_url)

        dashboard = PageFactory.create(AdminDashboardPage, self.page)
        path = AdminDashboardPage.PATH
        if page_address(self.page.url, path) == page_address(f"{env.app_url.rstrip('/')}{path}", path):
            return dashboard  # already signed in — the SUT bounced us here
        dashboard = login.sign_in(env.admin_email, env.admin_password)
        return self._signed_in(dashboard, env.admin_email)

    @allure.step("Open admin login (no submit)")
    def open_admin_login(self, env: Environment) -> AdminLoginPage:
        return self._open(AdminLoginPage, self.page, env.app_url)

    # ── Sign-out (works for both customer & admin pages) ─────

    @allure.step("Sign out via navbar")
    def logout(self, page_with_navbar: BasePage) -> BasePage:
        """Click 'Sign out' on whatever page exposes a ``navbar`` attribute.

        Returns the post-logout page object (LoginPage for customers,
        AdminLoginPage for admins) — determined by the navbar that called.
        """
        return page_with_navbar.navbar.click_sign_out()
