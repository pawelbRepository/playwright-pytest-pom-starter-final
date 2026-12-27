"""Single-order detail view — ``/account/orders/<id>``."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from utils.money import parse_money


@dataclass(frozen=True)
class OrderLine:
    """One line of a placed order, as its detail page shows it."""

    name: str
    quantity: int
    subtotal: Decimal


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

    @property
    def _line_cells(self) -> Locator:
        return self.page.locator("#order-detail-items tbody td")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._number.is_visible()

    def wait_until_loaded(self) -> "OrderDetailPage":
        expect(self._number).to_be_visible()
        return self

    @reader_step("Get order number from detail")
    def get_order_number(self) -> str:
        return self._number.inner_text().strip()

    @reader_step("Get order status from detail")
    def get_status(self) -> str:
        return self._status.inner_text().strip()

    @reader_step("Get order total from detail")
    def get_total_value(self) -> Decimal:
        return parse_money(self._total.inner_text())

    @reader_step("Get shipping summary from detail")
    def get_shipping_text(self) -> str:
        return self._shipping.inner_text().strip()

    @reader_step("Get payment summary from detail")
    def get_payment_text(self) -> str:
        return self._payment.inner_text().strip()

    @reader_step("Get order lines from detail")
    def get_lines(self) -> list[OrderLine]:
        """The ordered products, in DOM order: name, quantity, line subtotal."""
        cells = [text.strip() for text in self._line_cells.all_inner_texts()]
        # Columns: Product | Unit price | Qty | Subtotal.
        return [
            OrderLine(name, int(quantity), parse_money(subtotal))
            for name, _unit_price, quantity, subtotal in zip(*[iter(cells)] * 4, strict=True)
        ]
