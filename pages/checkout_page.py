"""Single-page checkout — ``/checkout`` (v1).

Holds shipping + mock payment + summary on one form.  v2 splits this into a
4-step wizard (shipping -> delivery -> payment -> review) driven by
``CheckoutWorkflow`` across separate page objects; ``CheckoutPage`` itself has
no ``@version_page`` override.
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
from test_data.checkout_types import MockCard, ShippingAddress
from utils.money import parse_money

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.cart_page import CartPage
    from pages.order_confirmation_page import OrderConfirmationPage


class CheckoutPage(BasePage):
    """Single-page checkout form."""

    PATH = "/checkout"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#checkout-title")

    @property
    def _shipping_full_name(self) -> Locator:
        return self.page.locator("#shipping_full_name")

    @property
    def _shipping_address(self) -> Locator:
        return self.page.locator("#shipping_address")

    @property
    def _shipping_city(self) -> Locator:
        return self.page.locator("#shipping_city")

    @property
    def _shipping_zip(self) -> Locator:
        return self.page.locator("#shipping_zip")

    @property
    def _shipping_country(self) -> Locator:
        return self.page.locator("#shipping_country")

    @property
    def _card_number(self) -> Locator:
        return self.page.locator("#card_number")

    @property
    def _card_expiry(self) -> Locator:
        return self.page.locator("#card_expiry")

    @property
    def _card_cvv(self) -> Locator:
        return self.page.locator("#card_cvv")

    @property
    def _summary_total(self) -> Locator:
        return self.page.locator("#checkout-total")

    @property
    def _place_order_button(self) -> Locator:
        return self.page.locator("#place-order-btn")

    @property
    def _back_to_cart_button(self) -> Locator:
        return self.page.locator("#back-to-cart-btn")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "CheckoutPage":
        expect(self._title).to_be_visible()
        return self

    @reader_step("Get checkout total")
    def get_total_value(self) -> Decimal:
        return parse_money(self._summary_total.inner_text())

    @allure.step("Fill shipping address")
    def fill_shipping(self, address: ShippingAddress) -> "CheckoutPage":
        # Server pre-populates Full name with the customer's full_name,
        # so fill() must clear before typing — Playwright's fill does
        # this internally.
        self._shipping_full_name.fill(address.full_name)
        self._shipping_address.fill(address.address)
        self._shipping_city.fill(address.city)
        self._shipping_zip.fill(address.zip_code)
        self._shipping_country.fill(address.country)
        return self

    @allure.step("Fill payment card (mock)")
    def fill_payment(self, card: MockCard) -> "CheckoutPage":
        self._card_number.fill(card.number)
        self._card_expiry.fill(card.expiry)
        self._card_cvv.fill(card.cvv)
        return self

    @allure.step("Click Place order")
    def click_place_order(self) -> "OrderConfirmationPage":
        """Submit single-page checkout → sync on confirmation before returning."""
        from pages.order_confirmation_page import OrderConfirmationPage

        self._click_and_load(self._place_order_button)
        confirmation = PageFactory.create(OrderConfirmationPage, self.page)
        # OrderConfirmationPage has no static PATH (order id in URL); sync on
        # its title via web-first expect instead of wait_for_url.
        return confirmation.wait_until_loaded()

    @allure.step("Click Back to cart")
    def click_back_to_cart(self) -> "CartPage":
        from pages.cart_page import CartPage

        # v1 single-page checkout form is tall; on narrower viewports
        # the Back-to-cart button can sit below the fold.  Scroll first
        # so the footer doesn't intercept.
        self._back_to_cart_button.scroll_into_view_if_needed()
        self._click_and_load(self._back_to_cart_button)
        cart = PageFactory.create(CartPage, self.page)
        # Post-navigation sync.  ``cart.page`` IS ``self.page`` — use self for
        # clarity, and take the pattern from PATH so the route has one owner.
        self.page.wait_for_url(f"**{cart.PATH}", wait_until="domcontentloaded")
        return cart.wait_until_loaded()
