"""v2's third checkout step — ``/checkout/payment``."""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from test_data.checkout_types import MockCard

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.checkout_review_page import CheckoutReviewPage


class CheckoutPaymentPage(BasePage):
    """Step 3/4 — mock card details (any well-formed input succeeds)."""

    PATH = "/checkout/payment"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _form(self) -> Locator:
        return self.page.locator("[data-testid='checkout-payment-form']")

    @property
    def _card_number(self) -> Locator:
        return self.page.locator("[data-testid='payment-card-number-input']")

    @property
    def _card_expiry(self) -> Locator:
        return self.page.locator("[data-testid='payment-card-expiry-input']")

    @property
    def _card_cvv(self) -> Locator:
        return self.page.locator("[data-testid='payment-card-cvv-input']")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("[data-testid='checkout-payment-submit-btn']")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._form.is_visible()

    def wait_until_loaded(self) -> "CheckoutPaymentPage":
        expect(self._form).to_be_visible()
        return self

    @allure.step("Fill payment card (step 3)")
    def fill_payment(self, card: MockCard) -> "CheckoutPaymentPage":
        self._card_number.fill(card.number)
        self._card_expiry.fill(card.expiry)
        self._card_cvv.fill(card.cvv)
        return self

    @allure.step("Continue to review step")
    def click_continue(self) -> "CheckoutReviewPage":
        """Submit payment form → sync on review step before returning."""
        from pages.checkout_review_page import CheckoutReviewPage

        self._click_and_load(self._submit_button)
        review = PageFactory.create(CheckoutReviewPage, self.page)
        self.page.wait_for_url(f"**{review.PATH}", wait_until="domcontentloaded")
        return review.wait_until_loaded()
