"""v2 override for the order confirmation page (post-checkout landing).

v2 moved all confirmation chrome from ``id`` to ``data-testid`` lookups.
"""
from __future__ import annotations

from decimal import Decimal

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from infrastructure.action_logging import reader_step
from pages.order_confirmation_page import OrderConfirmationPage
from utils.money import parse_money


@version_page(OrderConfirmationPage, AppVersion.V2)
class V2OrderConfirmationPage(OrderConfirmationPage):
    """v2 confirmation — data-testid markup."""

    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='confirmation-title']")

    @property
    def _order_number(self) -> Locator:
        return self.page.locator("[data-testid='order-number']")

    @property
    def _order_total(self) -> Locator:
        return self.page.locator("[data-testid='order-total']")

    @property
    def _order_status(self) -> Locator:
        return self.page.locator("[data-testid='order-status']")

    @property
    def _order_shipping(self) -> Locator:
        return self.page.locator("[data-testid='order-shipping']")

    @property
    def _order_payment(self) -> Locator:
        return self.page.locator("[data-testid='order-payment']")

    @property
    def _back_to_shop_button(self) -> Locator:
        return self.page.locator("[data-testid='back-to-shop-btn']")

    @property
    def _view_orders_button(self) -> Locator:
        return self.page.locator("[data-testid='view-orders-btn']")

    # ── v2-only: the coupon line ─────────────────────────────
    # The template wraps it in ``{% if order.coupon_code %}``, so absence is a
    # real state rather than a timing question.
    @property
    def _order_coupon(self) -> Locator:
        return self.page.locator("[data-testid='order-coupon']")

    def has_coupon(self) -> bool:
        # Presence SNAPSHOT, no wait: the server has already rendered the whole
        # confirmation by the time this page object exists.
        return self._order_coupon.count() > 0

    @reader_step("Get order coupon line")
    def get_coupon_text(self) -> str:
        return self._order_coupon.inner_text().strip()

    @reader_step("Get order discount")
    def get_discount_value(self) -> Decimal:
        """The discount off this order's coupon line.

        Deliberately does NOT map "line absent" to ``0.00`` the way
        ``V2CartPage.get_discount_value`` does.  On a PLACED order the line is
        absent only when the order carries no coupon at all, and that question
        is ``has_coupon()``'s.  Letting the locator fail names the selector,
        instead of returning something that looks like a real zero discount.

        Shares ``V2CartPage.get_discount_value``'s sign convention: the value is
        the MAGNITUDE, positive, even though the cell reads ``-$5.00``.
        """
        return -parse_money(self.get_coupon_text())
