"""Customer profile view/edit — ``/account/profile``.

Locators are native Playwright ``Locator``s exposed as ``@property``
getters; the v2 override redefines the ones that moved to data-testid.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages


class ProfilePage(BasePage):
    """Customer's profile page (name + readonly email)."""

    PATH = "/account/profile"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#profile-title")

    @property
    def _email_readonly(self) -> Locator:
        return self.page.locator("#email-readonly")

    @property
    def _first_name(self) -> Locator:
        return self.page.locator("#first_name")

    @property
    def _last_name(self) -> Locator:
        return self.page.locator("#last_name")

    @property
    def _save_button(self) -> Locator:
        return self.page.locator("#profile-save-btn")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "ProfilePage":
        expect(self._title).to_be_visible()
        return self

    # ── Queries ──────────────────────────────────────────────
    @reader_step("Get profile email (read-only field)")
    def get_email_readonly(self) -> str:
        return self._email_readonly.input_value()

    @reader_step("Get profile first name")
    def get_first_name_value(self) -> str:
        return self._first_name.input_value()

    @reader_step("Get profile last name")
    def get_last_name_value(self) -> str:
        return self._last_name.input_value()

    # ── Actions ──────────────────────────────────────────────
    @allure.step("Set first name")
    def set_first_name(self, value: str) -> "ProfilePage":
        self._first_name.fill(value)
        return self

    @allure.step("Set last name")
    def set_last_name(self, value: str) -> "ProfilePage":
        self._last_name.fill(value)
        return self

    @allure.step("Click Save (profile)")
    def click_save(self) -> "ProfilePage":
        """Submit the profile form; server redirects back to /account/profile."""
        self._click_and_load(self._save_button)
        # Server returns 302 → GET /account/profile with the updated form.
        expect(self._title).to_be_visible()
        return self
