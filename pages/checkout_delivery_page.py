"""v2's second checkout step — ``/checkout/delivery``."""
from __future__ import annotations

from typing import Literal, TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.checkout_payment_page import CheckoutPaymentPage

DeliveryMethod = Literal["standard", "express", "pickup"]


class CheckoutDeliveryPage(BasePage):
    """Step 2/4 — delivery method selection (radio choice)."""

    PATH = "/checkout/delivery"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _form(self) -> Locator:
        return self.page.locator("[data-testid='checkout-delivery-form']")

    @property
    def _method_standard(self) -> Locator:
        return self.page.locator("[data-testid='delivery-method-standard']")

    @property
    def _method_express(self) -> Locator:
        return self.page.locator("[data-testid='delivery-method-express']")

    @property
    def _method_pickup(self) -> Locator:
        return self.page.locator("[data-testid='delivery-method-pickup']")

    @property
    def _submit_button(self) -> Locator:
        return self.page.locator("[data-testid='checkout-delivery-submit-btn']")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._form.is_visible()

    def wait_until_loaded(self) -> "CheckoutDeliveryPage":
        expect(self._form).to_be_visible()
        return self

    @allure.step("Select delivery method")
    def select_method(self, method: DeliveryMethod = "standard") -> "CheckoutDeliveryPage":
        locator_map = {
            "standard": self._method_standard,
            "express": self._method_express,
            "pickup": self._method_pickup,
        }
        if method not in locator_map:
            raise ValueError(
                f"Unknown delivery method: {method!r}. "
                f"Expected one of {sorted(locator_map)}"
            )
        locator_map[method].click()
        return self

    @allure.step("Continue to payment step")
    def click_continue(self) -> "CheckoutPaymentPage":
        """Submit delivery form → sync on payment step before returning."""
        from pages.checkout_payment_page import CheckoutPaymentPage

        self._click_and_load(self._submit_button)
        payment = PageFactory.create(CheckoutPaymentPage, self.page)
        self.page.wait_for_url(f"**{payment.PATH}", wait_until="domcontentloaded")
        return payment.wait_until_loaded()
