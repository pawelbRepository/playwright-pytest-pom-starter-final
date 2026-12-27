"""v2's first checkout step — ``/checkout/shipping``.

v2 splits the v1 single-page checkout into 4 sequential pages.  This
page object captures the shipping-address step.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from test_data.checkout_types import ShippingAddress

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.checkout_delivery_page import CheckoutDeliveryPage


class CheckoutShippingPage(BasePage):
    """Step 1/4 of the v2 multi-step checkout."""

    PATH = "/checkout/shipping"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _form(self) -> Locator:
        return self.page.locator("[data-testid='checkout-shipping-form']")

    @property
    def _full_name(self) -> Locator:
        return self.page.locator("[data-testid='shipping-full-name-input']")

    @property
    def _address(self) -> Locator:
        return self.page.locator("[data-testid='shipping-address-input']")

    @property
    def _city(self) -> Locator:
        return self.page.locator("[data-testid='shipping-city-input']")

    @property
    def _zip(self) -> Locator:
        return self.page.locator("[data-testid='shipping-zip-input']")

    @property
    def _country(self) -> Locator:
        return self.page.locator("[data-testid='shipping-country-input']")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("[data-testid='checkout-shipping-submit-btn']")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._form.is_visible()

    def wait_until_loaded(self) -> "CheckoutShippingPage":
        expect(self._form).to_be_visible()
        return self

    @allure.step("Fill shipping form (step 1)")
    def fill_shipping(self, address: ShippingAddress) -> "CheckoutShippingPage":
        self._full_name.fill(address.full_name)
        self._address.fill(address.address)
        self._city.fill(address.city)
        self._zip.fill(address.zip_code)
        self._country.fill(address.country)
        return self

    @allure.step("Continue to delivery step")
    def click_continue(self) -> "CheckoutDeliveryPage":
        """Submit shipping form → sync on delivery step before returning.

        Without the explicit wait, callers race the POST → 302 → GET
        ``/checkout/delivery`` redirect and the next ``fill_*`` call
        could read the previous page's DOM.
        """
        from pages.checkout_delivery_page import CheckoutDeliveryPage

        self._click_and_load(self._submit_button)
        delivery = PageFactory.create(CheckoutDeliveryPage, self.page)
        self.page.wait_for_url(f"**{delivery.PATH}", wait_until="domcontentloaded")
        return delivery.wait_until_loaded()
