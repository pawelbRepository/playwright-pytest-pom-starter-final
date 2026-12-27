"""v2-only: /account/change-password page.

Locators are native Playwright ``Locator``s exposed as ``@property``
getters.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.profile_page import ProfilePage


class ChangePasswordPage(BasePage):
    """Customer change-password page."""

    PATH = "/account/change-password"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='change-password-title']")

    @property
    def _current_input(self) -> Locator:
        return self.page.locator("[data-testid='current-password-input']")

    @property
    def _new_input(self) -> Locator:
        return self.page.locator("[data-testid='new-password-input']")

    @property
    def _confirm_new_input(self) -> Locator:
        return self.page.locator("[data-testid='confirm-new-password-input']")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("[data-testid='change-password-submit-btn']")

    # WTForms field-level validation errors render as
    # ``<div class="form-text text-danger">…</div>`` inside the form.
    # Anchored at the form root to avoid catching unrelated text-danger
    # nodes elsewhere on the page.
    @property
    def _form_errors(self) -> Locator:
        return self.page.locator(
            "[data-testid='change-password-form'] .form-text.text-danger"
        )

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "ChangePasswordPage":
        expect(self._title).to_be_visible()
        return self

    # ── Actions ──────────────────────────────────────────────
    @allure.step("Fill change-password form")
    def fill(
        self,
        *,
        current_password: str,
        new_password: str,
        confirm_new_password: str | None = None,
    ) -> "ChangePasswordPage":
        self._current_input.fill(current_password)
        self._new_input.fill(new_password)
        self._confirm_new_input.fill(
            new_password if confirm_new_password is None else confirm_new_password,
        )
        return self

    @allure.step("Submit change-password (expecting success → /account/profile)")
    def click_submit(self) -> "ProfilePage":
        """Submit → sync on profile page before returning.

        Mirrors the pattern used by ``AdminProductFormPage.click_save``:
        without the wait, callers race the POST → 302 → GET
        ``/account/profile`` redirect.
        """
        from pages.profile_page import ProfilePage

        self._click_and_load(self._submit_button)
        profile = PageFactory.create(ProfilePage, self.page)
        self.page.wait_for_url(f"**{profile.PATH}", wait_until="domcontentloaded")
        return profile.wait_until_loaded()

    @allure.step("Submit change-password (expecting failure)")
    def click_submit_expecting_failure(self) -> "ChangePasswordPage":
        self._click_and_load(self._submit_button)
        expect(self._title).to_be_visible()
        return self

    @reader_step("Get change-password field errors")
    def get_form_error_texts(self) -> list[str]:
        """Return all field-level validation error texts in the form.

        WTForms renders each field's errors as a ``.form-text.text-danger``
        ``<div>`` directly under the input.  We collect them as a flat
        list so tests can assert via ``any(EXPECTED in t for t in ...)``
        — order of fields is irrelevant for the assertion.

        Returns an empty list if the form has no errors (rather than
        raising), so callers can use the result in a boolean / membership
        test without an extra try/except.
        """
        # Playwright's ``locator(...).all()`` returns ``[]`` immediately
        # when nothing matches, so an empty form yields an empty list.
        return [el.inner_text().strip() for el in self._form_errors.all()]
