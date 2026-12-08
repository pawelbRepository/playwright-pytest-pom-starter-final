"""v2 override for the customer orders history page.

v2 moved the orders chrome (title, table, rows, empty) from ``id`` /
class selectors to ``data-testid`` lookups, including the per-row number
text and the View link.
"""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.orders_page import OrdersPage


@version_page(OrdersPage, AppVersion.V2)
class V2OrdersPage(OrdersPage):
    """v2 orders history — data-testid markup."""

    # ── v2 moved chrome to data-testid ───────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='orders-title']")

    @property
    def _row_any(self) -> Locator:
        return self.page.locator("[data-testid='order-row']")

    @property
    def _first_view_button(self) -> Locator:
        return self.page.locator(
            "xpath=(//tr[@data-testid='order-row'])[1]"
            "//a[@data-testid='order-row-view-btn']"
        )

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='orders-empty']")

    @property
    def _export_csv_button(self) -> Locator:
        return self.page.locator("[data-testid='orders-export-csv']")

    # ── v2 row markup uses data-testid ───────────────────────
    @property
    def _row_by_number_xpath(self) -> str:
        # v2 rows use data-testid="order-row" and the number text lives in
        # a child with data-testid="order-row-number".
        return (
            "//tr[@data-testid='order-row']"
            "[.//*[@data-testid='order-row-number' "
            "and normalize-space(text())={number}]]"
        )

    @property
    def _row_view_button_xpath_suffix(self) -> str:
        return "//a[@data-testid='order-row-view-btn']"

    @property
    def _row_number_css(self) -> str:
        return "[data-testid='order-row-number']"

    @property
    def _row_total_css(self) -> str:
        return "[data-testid='order-row-total']"
