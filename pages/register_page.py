"""Customer registration page — ``/register``.

Successful submit auto-logs the new user in and redirects to /catalog.

Locators are native Playwright ``Locator``s exposed as ``@property``
getters.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.flash_messages import FlashMessages

logger = logging.getLogger(__name__)

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.catalog_page import CatalogPage


class RegisterPage(BasePage):
    """New-customer registration form."""

    PATH = "/register"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _first_name_field(self) -> Locator:
        return self.page.locator("#first_name")

    @property
    def _last_name_field(self) -> Locator:
        return self.page.locator("#last_name")

    @property
    def _email_field(self) -> Locator:
        return self.page.locator("input[name='email']")

    @property
    def _password_field(self) -> Locator:
        return self.page.locator("#password")

    @property
    def _confirm_password_field(self) -> Locator:
        return self.page.locator("#confirm_password")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("#register-submit")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        # Use the page-unique submit button — email/password also exist
        # on /login and /admin/login, so they aren't discriminating.
        return self._submit_button.is_visible()

    def wait_until_loaded(self) -> "RegisterPage":
        expect(self._submit_button).to_be_visible()
        return self

    # ── Actions ──────────────────────────────────────────────
    @allure.step("Fill registration form")
    def fill(
        self,
        *,
        first_name: str,
        last_name: str,
        email: str,
        password: str,
        confirm_password: str | None = None,
    ) -> "RegisterPage":
        self._first_name_field.fill(first_name)
        self._last_name_field.fill(last_name)
        self._email_field.fill(email)
        self._password_field.fill(password)
        self._confirm_password_field.fill(
            password if confirm_password is None else confirm_password,
        )
        return self

    @allure.step("Submit registration (expecting success)")
    def submit(self) -> "CatalogPage":
        """Submit; on success the server auto-logs in and lands on /catalog.

        Synchronises to the post-redirect catalog page — same rationale
        as ``LoginPage.sign_in`` (avoid racing the chained navigation).
        """
        from pages.catalog_page import CatalogPage

        self._click_and_load(self._submit_button)
        catalog = PageFactory.create(CatalogPage, self.page)
        try:
            # ``domcontentloaded``: a slow image must not look like a refusal.
            self.page.wait_for_url(
                f"**{catalog.PATH}", wait_until="domcontentloaded",
                timeout=self._ms(self._probe_timeout),
            )
        except PlaywrightTimeoutError:
            # The new document is already here, so this is a refusal: the server
            # rendered the form again, with a flash.  Hand the page back anyway;
            # ``AuthWorkflow`` turns it into an error that quotes the flash.
            logger.debug(
                "Registration did not land on %s; the browser is on %s.",
                catalog.PATH, self.page.url,
            )
            return catalog
        return catalog.wait_until_loaded()

    @allure.step("Submit registration (expecting failure)")
    def submit_expecting_failure(self) -> "RegisterPage":
        """Submit; server rejects (duplicate email / mismatched password) and re-renders /register."""
        self._click_and_load(self._submit_button)
        # Gate on the PAGE-UNIQUE submit button, not on the email field.
        # ``input[name=email]`` is the one locator this class documents as NOT
        # discriminating (see is_page_loaded): /login and /admin/login carry it
        # too.  Waiting on it could not tell "rejected, still on /register" from
        # "bounced to some other form", so a wrong-page landing passed this gate
        # and only blew up later on a flash assertion.
        expect(self._submit_button).to_be_visible()
        return self
