"""v2's final checkout step — ``/checkout/review``.

Reviews the data captured in shipping/delivery/payment and submits.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from utils.money import parse_money

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.order_confirmation_page import OrderConfirmationPage


class CheckoutReviewPage(BasePage):
    """Step 4/4 — review + place order."""

    PATH = "/checkout/review"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _form(self) -> Locator:
        return self.page.locator("[data-testid='checkout-place-order-form']")

    @property
    def _shipping_address(self) -> Locator:
        return self.page.locator("[data-testid='review-shipping-address']")

    @property
    def _payment_card(self) -> Locator:
        return self.page.locator("[data-testid='review-payment-card']")

    @property
    def _total(self) -> Locator:
        return self.page.locator("[data-testid='review-total']")

    @property
    def _place_order_button(self) -> Locator:
        return self.page.locator("[data-testid='place-order-btn']")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._form.is_visible()

    def wait_until_loaded(self) -> "CheckoutReviewPage":
        expect(self._form).to_be_visible()
        return self

    @reader_step("Get total from review step")
    def get_total_value(self) -> Decimal:
        return parse_money(self._total.inner_text())

    @reader_step("Get payment card from review step")
    def get_payment_card_text(self) -> str:
        return self._payment_card.inner_text().strip()

    @reader_step("Get shipping address from review step")
    def get_shipping_text(self) -> str:
        return self._shipping_address.inner_text().strip()

    @allure.step("Click Place order")
    def click_place_order(self) -> "OrderConfirmationPage":
        """Submit review → sync on the confirmation page before returning."""
        from pages.order_confirmation_page import OrderConfirmationPage

        self._click_and_load(self._place_order_button)
        confirmation = PageFactory.create(OrderConfirmationPage, self.page)
        # OrderConfirmationPage has no static PATH (order id in URL); sync on
        # its title via web-first expect instead of wait_for_url.
        return confirmation.wait_until_loaded()
