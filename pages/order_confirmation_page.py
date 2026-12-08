"""Order confirmation page (post-checkout landing).

Renders the just-placed order: number, total, status, shipping,
payment last4, items.  Acts as the bridge between Checkout flow and
the customer's order history.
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
    from pages.catalog_page import CatalogPage
    from pages.orders_page import OrdersPage


class OrderConfirmationPage(BasePage):
    """Confirmation landing after Place order."""

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#confirmation-title")

    @property
    def _order_number(self) -> Locator:
        return self.page.locator("#order-number")

    @property
    def _order_total(self) -> Locator:
        # SEEDED DEFECT (broken_intentionally) — one of two teaching canaries.
        # The v1 template renders `id="order-total"`; this selector matches
        # nothing, so `get_total_value()` below dies inside Playwright with
        # `Locator.inner_text: Timeout 5000ms exceeded` and a call log naming the
        # selector.  That is the "the element is not there" failure mode.
        #
        # Its counterpart in pages/versions/v2/product_page.py::get_review_count
        # fails the OTHER way — a plausible wrong number and a plain
        # `assert 3 == 2`, with no timeout and no driver stack.  Together they
        # cover the two shapes almost every UI failure takes.
        #
        # Deliberately v1-only: V2OrderConfirmationPage overrides this getter
        # with the correct `[data-testid='order-total']`, so `--env=shopmock_v2`
        # stays green — which is itself the point about version overrides.
        # See README "Seeded defects (teaching canaries)".
        return self.page.locator("#order-total_broken_intentionally")

    @property
    def _order_status(self) -> Locator:
        return self.page.locator("#order-status")

    @property
    def _order_shipping(self) -> Locator:
        return self.page.locator("#order-shipping")

    @property
    def _order_payment(self) -> Locator:
        return self.page.locator("#order-payment")

    @property
    def _back_to_shop_button(self) -> Locator:
        return self.page.locator("#back-to-shop-btn")

    @property
    def _view_orders_button(self) -> Locator:
        return self.page.locator("#view-orders-btn")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "OrderConfirmationPage":
        expect(self._title).to_be_visible()
        return self

    @reader_step("Get order number from confirmation")
    def get_order_number(self) -> str:
        return self._order_number.inner_text().strip()

    @reader_step("Get order status from confirmation")
    def get_status(self) -> str:
        return self._order_status.inner_text().strip()

    @reader_step("Get order total from confirmation")
    def get_total_value(self) -> Decimal:
        return parse_money(self._order_total.inner_text())

    @reader_step("Get payment summary from confirmation")
    def get_payment_summary(self) -> str:
        return self._order_payment.inner_text().strip()

    @reader_step("Get shipping summary from confirmation")
    def get_shipping_summary(self) -> str:
        return self._order_shipping.inner_text().strip()

    @allure.step("Click Back to shop")
    def click_back_to_shop(self) -> "CatalogPage":
        from pages.catalog_page import CatalogPage

        self._back_to_shop_button.click()
        catalog = PageFactory.create(CatalogPage, self.page)
        self.page.wait_for_url(f"**{catalog.PATH}")
        return catalog.wait_until_loaded()

    @allure.step("Click View my orders")
    def click_view_orders(self) -> "OrdersPage":
        from pages.orders_page import OrdersPage

        self._view_orders_button.click()
        orders = PageFactory.create(OrdersPage, self.page)
        self.page.wait_for_url(f"**{orders.PATH}")
        return orders.wait_until_loaded()
