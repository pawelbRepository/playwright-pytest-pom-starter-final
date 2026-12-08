"""Customer sign-in page — ``/login``."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages

logger = logging.getLogger(__name__)

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.catalog_page import CatalogPage


class LoginPage(BasePage):
    """Customer login form.  Successful submit lands on /catalog."""

    PATH = "/login"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        # base.html renders the CUSTOMER navbar for anonymous visitors too, so
        # /login has one.  Compose it here rather than making the test layer
        # build the component itself.  (No count: the previous "the other 22
        # pages" was wrong and would drift again, and the tempting replacement
        # "every other page that renders one" is false — RegisterPage does not
        # compose a navbar.)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    @property
    def _email_field(self) -> Locator:
        return self.page.locator("input[name='email']")

    @property
    def _password_field(self) -> Locator:
        return self.page.locator("input[name='password']")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("#login-submit")

    def is_page_loaded(self) -> bool:
        # Submit button is page-unique; /admin/login and /register also
        # carry input[name=email], so the email field alone wouldn't tell
        # those pages apart.
        return self._submit_button.is_visible()

    def wait_until_loaded(self) -> "LoginPage":
        expect(self._submit_button).to_be_visible()
        return self

    @allure.step("Sign in as customer")
    def sign_in(self, email: str, password: str) -> "CatalogPage":
        """Fill + submit; return the CatalogPage you land on.

        On rejected credentials the server re-renders /login with a flash and
        the catalog URL wait times out.  This method is the HAPPY-PATH entry:
        its three callers (all in ``workflows/auth_workflow.py``) expect a
        landing and none inspects the flash.  Use
        ``sign_in_expecting_failure`` for the rejection path — it returns
        ``self`` so the caller can read ``flash.get_danger_text()``.
        """
        from pages.catalog_page import CatalogPage

        self._email_field.fill(email)
        self._password_field.fill(password)
        self._submit_button.click()
        catalog = PageFactory.create(CatalogPage, self.page)
        try:
            self.page.wait_for_url(
                f"**{catalog.PATH}", timeout=self._ms(self._probe_timeout)
            )
        except PlaywrightTimeoutError:
            # BOTH endings arrive here: a rejected sign-in (server re-rendered
            # /login with a danger flash, so /catalog never comes) and a redirect
            # that was simply slower than the probe budget.  The bare ``pass``
            # that used to sit here left no trace of either, so a slow 302
            # resurfaced much later as "login did not land on /catalog" — an
            # assertion that sends the reader after the credentials when the real
            # story is an expired probe.  Say which budget expired, in the log.
            logger.debug(
                "Sign-in did not land on %s within the %.3gs probe timeout. "
                "Covers BOTH a rejected sign-in (server re-rendered %s with a "
                "flash) and a redirect slower than the probe budget; returning "
                "the CatalogPage either way so the caller can tell them apart "
                "via the flash / URL.",
                catalog.PATH,
                self._probe_timeout,
                self.PATH,
            )
            return catalog
        return catalog.wait_until_loaded()

    @allure.step("Sign in as customer (expecting failure, stays on /login)")
    def sign_in_expecting_failure(self, email: str, password: str) -> "LoginPage":
        """Submit expecting to remain on /login (bad password etc.).

        Returns ``self`` so callers can chain ``.flash.get_danger_text()``.
        """
        self._email_field.fill(email)
        self._password_field.fill(password)
        self._submit_button.click()
        # Gate on the PAGE-UNIQUE submit button, not on the email field.
        # ``input[name=email]`` is the one locator this class documents as NOT
        # discriminating (see is_page_loaded): /admin/login and /register carry
        # it too.  Waiting on it could not tell "rejected, still on /login" from
        # "bounced to some other form", so a wrong-page landing passed this gate
        # and only blew up later on a flash assertion.
        expect(self._submit_button).to_be_visible()
        return self
