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
from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.admin_dashboard_page import AdminDashboardPage
from pages.admin_login_page import AdminLoginPage
from pages.catalog_page import CatalogPage
from pages.login_page import LoginPage
from pages.register_page import RegisterPage

# Bound to BasePage so ``_open`` returns the SAME page class it was handed —
# callers keep their concrete type instead of a widened BasePage.
_P = TypeVar("_P", bound=BasePage)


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
        """
        page = PageFactory.create(page_cls, pw_page)
        return page.navigate_to_and_wait(base_url)

    # ── Customer ─────────────────────────────────────────────

    @allure.step("Sign in as customer")
    def login_as_customer(self, env: Environment) -> CatalogPage:
        """Open /login, sign in with env.user_*, return the landed CatalogPage."""
        login = self._open(LoginPage, self.page, env.app_url)
        return login.sign_in(env.user_email, env.user_password)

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
        return login.sign_in(email, password)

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
        return register.submit()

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
        — both sides go through ``_norm``, so neither carries a trailing slash.  That mattered because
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
                "(That one key is all ``Environment.has_admin`` tests, so an "
                "entry carrying ADMIN_EMAIL but no ADMIN_PASSWORD gets past "
                "this gate and fails LATER — the sign-in silently does not "
                "land, and the caller trips on the first dashboard read.)"
            )
        login = PageFactory.create(AdminLoginPage, self.page)
        login.navigate_to(env.app_url)

        dashboard = PageFactory.create(AdminDashboardPage, self.page)
        if urlparse(self.page.url).path.rstrip("/") == AdminDashboardPage.PATH.rstrip("/"):
            return dashboard  # already signed in — the SUT bounced us here
        return login.sign_in(env.admin_email, env.admin_password)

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
