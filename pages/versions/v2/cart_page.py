"""v2 override for the cart page.

v2 dropped ``class="cart-row"`` on rows (replaced with ``data-testid``)
and the per-control CSS classes — these all become ``data-testid``
lookups.  v2 also adds a coupon section on the cart page.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, expect

from core.page_factory import PageFactory, version_page
from core.types import AppVersion
from infrastructure.action_logging import reader_step
from pages.cart_page import CartPage
from utils.money import parse_money

# For annotations only: the import inside the method avoids a page-to-page cycle.
if TYPE_CHECKING:
    from pages.checkout_shipping_page import CheckoutShippingPage


@version_page(CartPage, AppVersion.V2)
class V2CartPage(CartPage):
    """v2 cart — data-testid markup + coupon section."""

    # ── v2 moved chrome to data-testid ───────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='cart-title']")

    @property
    def _rows(self) -> Locator:
        return self.page.locator("[data-testid='cart-row']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='cart-empty']")

    @property
    def _summary_items(self) -> Locator:
        return self.page.locator("[data-testid='summary-items']")

    @property
    def _summary_total(self) -> Locator:
        return self.page.locator("[data-testid='summary-total']")

    @property
    def _checkout_button(self) -> Locator:
        return self.page.locator("[data-testid='checkout-btn']")

    @property
    def _continue_shopping_button(self) -> Locator:
        return self.page.locator("[data-testid='continue-shopping-btn']")

    # ── v2 row markup uses data-testid ───────────────────────
    @property
    def _row_by_sku_xpath(self) -> str:
        return (
            "//tr[@data-testid='cart-row']"
            "[.//*[@data-testid='cart-item-sku' and normalize-space(text())={sku}]]"
        )

    @property
    def _row_quantity_input_css(self) -> str:
        return "[data-testid='cart-quantity-input']"

    @property
    def _row_update_button_css(self) -> str:
        return "[data-testid='cart-update-btn']"

    @property
    def _row_remove_button_css(self) -> str:
        return "[data-testid='cart-remove-btn']"

    @property
    def _row_subtotal_css(self) -> str:
        return "[data-testid='cart-item-subtotal']"

    # ── v2-only: coupon section ──────────────────────────────
    @property
    def _coupon_code_input(self) -> Locator:
        return self.page.locator("[data-testid='coupon-code-input']")

    @property
    def _coupon_apply_button(self) -> Locator:
        return self.page.locator("[data-testid='coupon-apply-btn']")

    @property
    def _coupon_active(self) -> Locator:
        return self.page.locator("[data-testid='coupon-active']")

    @property
    def _coupon_remove_button(self) -> Locator:
        return self.page.locator("[data-testid='coupon-remove-btn']")

    @property
    def _summary_discount(self) -> Locator:
        return self.page.locator("[data-testid='summary-discount']")

    # ── v2-only: methods ─────────────────────────────────────
    def has_coupon_applied(self) -> bool:
        # coupon-active marker present iff a coupon was applied.
        return self._coupon_active.count() > 0

    @reader_step("Get active coupon text")
    def get_active_coupon_text(self) -> str:
        return self._coupon_active.inner_text().strip()

    @reader_step("Get cart discount (from summary)")
    def get_discount_value(self) -> Decimal:
        """The discount MAGNITUDE — always positive, never signed.

        The summary cell renders ``-$5.00`` and ``parse_money`` keeps the sign,
        so it is turned around here.  Assert against a positive ``Decimal``
        (``total == subtotal - discount``), not against the literal on screen.
        """
        # Discount row omitted from the template when no coupon is applied —
        # absence is a legitimate state, so it maps to zero.
        if self._summary_discount.count() == 0:
            return Decimal("0.00")
        # A PRESENT but unparseable row is a SUT defect, not "no discount".
        # Let parse_money's ValueError out (its docstring asks callers not to
        # swallow it): collapsing both branches onto Decimal("0.00") would let
        # a broken money format pass as a passing assertion.
        return -parse_money(self._summary_discount.inner_text())

    @allure.step("Apply coupon")
    def apply_coupon(self, code: str) -> "V2CartPage":
        """Type *code* and click Apply.  Server redirects back to /cart."""
        self._coupon_code_input.fill(code)
        self._click_and_load(self._coupon_apply_button)
        # Every answer flashes: applied, unknown, inactive.  (A BLANK code never
        # leaves the browser, the field is required: the line above then fails.)
        self.flash.wait_for_any()
        return self

    @allure.step("Remove applied coupon")
    def remove_coupon(self) -> "V2CartPage":
        self._click_and_load(self._coupon_remove_button)
        # The template shows EITHER the active coupon OR the form, so the apply
        # button is back only once the server has really removed the coupon.
        expect(self._coupon_apply_button).to_be_visible()
        return self

    # ── Navigation ───────────────────────────────────────────
    @allure.step("Click Proceed to checkout")
    def click_checkout(self) -> "CheckoutShippingPage":
        """v2 checkout is a wizard: ``/checkout`` redirects to its first step."""
        from pages.checkout_shipping_page import CheckoutShippingPage

        self._click_and_load(self._checkout_button)
        shipping = PageFactory.create(CheckoutShippingPage, self.page)
        self.page.wait_for_url(f"**{shipping.PATH}", wait_until="domcontentloaded")
        return shipping.wait_until_loaded()
