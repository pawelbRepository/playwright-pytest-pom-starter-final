"""Single-order detail view — ``/account/orders/<id>``."""
from __future__ import annotations

from decimal import Decimal

import allure
from playwright.sync_api import Locator, Page

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from utils.money import parse_money


class OrderDetailPage(BasePage):
    """Single customer order detail."""

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _number(self) -> Locator:
        return self.page.locator("#order-detail-number")

    @property
    def _status(self) -> Locator:
        return self.page.locator("#order-detail-status")

    @property
    def _shipping(self) -> Locator:
        return self.page.locator("#order-detail-shipping")

    @property
    def _payment(self) -> Locator:
        return self.page.locator("#order-detail-payment")

    @property
    def _total(self) -> Locator:
        return self.page.locator("#order-detail-total")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._number.is_visible()

    @allure.step("Get order number from detail")
    def get_order_number(self) -> str:
        return self._number.inner_text().strip()

    @allure.step("Get order status from detail")
    def get_status(self) -> str:
        return self._status.inner_text().strip()

    @allure.step("Get order total from detail")
    def get_total_value(self) -> Decimal:
        return parse_money(self._total.inner_text())

    @allure.step("Get shipping summary from detail")
    def get_shipping_text(self) -> str:
        return self._shipping.inner_text().strip()

    @allure.step("Get payment summary from detail")
    def get_payment_text(self) -> str:
        return self._payment.inner_text().strip()
