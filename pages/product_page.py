"""Product detail page — ``/product/<id>``.

After 'Add to cart' the mock app redirects back to the same product
page with a success flash, so ``click_add_to_cart`` returns ProductPage.

Locators are native Playwright ``Locator``s exposed as ``@property``
getters; the v2 override redefines the ones that moved to data-testid
and adds wishlist + review locators/methods.
"""
from __future__ import annotations

import re
from decimal import Decimal

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from utils.money import parse_money

# SKU label is "SKU: <value>" — pure string parsing, not money.
_SKU_RE = re.compile(r"SKU:\s*(\S+)")


class ProductPage(BasePage):
    """Single-product detail page."""

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _name(self) -> Locator:
        return self.page.locator("#product-name")

    @property
    def _sku(self) -> Locator:
        return self.page.locator("#product-sku")

    @property
    def _price(self) -> Locator:
        return self.page.locator("#product-price")

    @property
    def _stock(self) -> Locator:
        return self.page.locator("#product-stock")

    @property
    def _quantity_input(self) -> Locator:
        return self.page.locator("#quantity")

    @property
    def _add_to_cart_button(self) -> Locator:
        return self.page.locator(".add-to-cart-btn")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._name.is_visible()

    def wait_until_loaded(self) -> "ProductPage":
        expect(self._name).to_be_visible()
        return self

    # ── Queries ──────────────────────────────────────────────
    @reader_step("Get product name")
    def get_name(self) -> str:
        return self._name.inner_text().strip()

    @reader_step("Get product SKU")
    def get_sku(self) -> str:
        raw = self._sku.inner_text().strip()
        m = _SKU_RE.search(raw)
        return m.group(1) if m else raw

    @reader_step("Get product price (raw)")
    def get_price_text(self) -> str:
        return self._price.inner_text().strip()

    @reader_step("Get product price (Decimal)")
    def get_price_value(self) -> Decimal:
        return parse_money(self.get_price_text())

    @reader_step("Get stock text")
    def get_stock_text(self) -> str:
        return self._stock.inner_text().strip()

    def is_in_stock(self) -> bool:
        return "out of stock" not in self.get_stock_text().lower()

    def is_add_to_cart_available(self) -> bool:
        # The template renders the button DISABLED for out-of-stock products
        # (and omits it entirely for anonymous viewers), so "available" means
        # present AND enabled — not mere presence.
        return self._add_to_cart_button.is_visible() and self._add_to_cart_button.is_enabled()

    # ── Actions ──────────────────────────────────────────────
    @allure.step("Set quantity")
    def set_quantity(self, quantity: int) -> "ProductPage":
        self._quantity_input.fill(str(quantity))
        return self

    @allure.step("Click Add to cart")
    def click_add_to_cart(self) -> "ProductPage":
        """Submit add-to-cart; mock redirects back to the same product page.

        Anchor the post-redirect sync on the success flash (server-rendered
        on the redirect response) rather than the product name — the name
        is already in DOM before the submit, so it doesn't prove the
        redirect completed.

        CAVEAT — that argument holds for the FIRST add only.  The flash is
        server-rendered and never auto-dismissed, so a SECOND add through
        the same page object is satisfied instantly by the stale flash the
        first one left behind, and the wait proves nothing.  No test
        repeats the action today; one that wants to needs a real
        navigation gate (``with self.page.expect_navigation():``) instead.
        """
        self._add_to_cart_button.click()
        # Inherit the 5 s action default: this is a MUST-PASS post-redirect
        # sync, not an optional-element probe — the 2 s probe tier wrongly
        # narrowed its tolerance below every other click's.
        self.flash.wait_for_success()
        return self
