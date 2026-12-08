"""Admin sign-in page — ``/admin/login``.

Separate endpoint from the customer login.  A customer account submitted
here is rejected with a flash; a non-existent account or wrong password
yields the same "Invalid email or password" message as the customer side.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages

logger = logging.getLogger(__name__)

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_dashboard_page import AdminDashboardPage


class AdminLoginPage(BasePage):
    """Admin login form."""

    PATH = "/admin/login"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        # The admin navbar is NOT rendered on this page — and that ABSENCE is
        # exactly what the sign-out test asserts, via ``AdminNavbar.is_present()``
        # (which serves this negative check and the positive one in the sign-in test).  Composing it here
        # mirrors ``LoginPage``, which composes ``CustomerNavbar`` so its own
        # logout test can call ``login.navbar.is_anonymous()``.  Without it the
        # admin test had to build the component itself inside tests/e2e —
        # the layer that asserts on page-object return values and builds them
        # only where it has no alternative.  (The architecture guards under
        # tests/ DO build page objects, deliberately: that is how they exercise
        # the factory.  One e2e test does too —
        # test_checkout.py's wizard-guard test needs a page object for a view it
        # reached by URL rather than by clicking — and it goes through
        # PageFactory.create, which is what the guard demands.)
        # Composition is lazy (Locator getters), so this costs nothing on a page
        # where the navbar does not exist.
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    @property
    def _email_field(self) -> Locator:
        return self.page.locator("input[name='email']")

    @property
    def _password_field(self) -> Locator:
        return self.page.locator("input[name='password']")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("#admin-login-submit")

    def is_page_loaded(self) -> bool:
        # Page-unique signal — /login and /register also have
        # ``input[name=email]`` so we anchor on the admin-specific submit.
        return self._submit_button.is_visible()

    def wait_until_loaded(self) -> "AdminLoginPage":
        expect(self._submit_button).to_be_visible()
        return self

    @allure.step("Sign in as admin")
    def sign_in(self, email: str, password: str) -> "AdminDashboardPage":
        """Submit + wait for the post-redirect page to render.

        Same synchronisation pattern as ``LoginPage.sign_in`` — without
        the wait, callers chaining navigation immediately after race the
        still-pending 302 → /admin redirect.  On rejected credentials the
        server re-renders /admin/login with a flash and the dashboard URL
        wait times out.  This method is the HAPPY-PATH entry: its one
        caller (``workflows/auth_workflow.py::login_as_admin``) expects a
        landing and does not inspect the flash.  Use
        ``sign_in_expecting_failure`` for the rejection path.
        """
        from pages.admin_dashboard_page import AdminDashboardPage

        self._email_field.fill(email)
        self._password_field.fill(password)
        self._submit_button.click()
        dashboard = PageFactory.create(AdminDashboardPage, self.page)
        try:
            self.page.wait_for_url(
                f"**{dashboard.PATH}", timeout=self._ms(self._probe_timeout)
            )
        except PlaywrightTimeoutError:
            # Rejection path — but not ONLY that: a redirect slower than the
            # probe budget ends up here too.  The bare ``pass`` that used to sit
            # here recorded neither, so a slow 302 resurfaced much later as
            # "admin login did not land on /admin" — an assertion that sends the
            # reader after the credentials when the real story is an expired
            # probe.  Say which budget expired, in the log.
            logger.debug(
                "Admin sign-in did not land on %s within the %.3gs probe "
                "timeout. Covers BOTH a rejected sign-in (server re-rendered %s "
                "with a flash) and a redirect slower than the probe budget; "
                "returning the AdminDashboardPage either way so the caller can "
                "tell them apart via the flash / URL.",
                dashboard.PATH,
                self._probe_timeout,
                self.PATH,
            )
            return dashboard
        return dashboard.wait_until_loaded()

    @allure.step("Sign in as admin (expecting failure)")
    def sign_in_expecting_failure(self, email: str, password: str) -> "AdminLoginPage":
        self._email_field.fill(email)
        self._password_field.fill(password)
        self._submit_button.click()
        # Gate on the PAGE-UNIQUE submit button, not on the email field.
        # ``input[name=email]`` is the one locator this class documents as NOT
        # discriminating (see is_page_loaded): /login and /register carry it too.
        # Waiting on it could not tell "rejected, still on /admin/login" from
        # "bounced to some other form", so a wrong-page landing passed this gate
        # and only blew up later on a flash assertion.
        expect(self._submit_button).to_be_visible()
        return self
