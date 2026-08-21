"""v2 override for the admin orders list."""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.admin_orders_page import AdminOrdersPage


@version_page(AdminOrdersPage, AppVersion.V2)
class V2AdminOrdersPage(AdminOrdersPage):
    """v2 admin orders list: rows and controls addressed by ``data-testid``."""

    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='admin-orders-title']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='admin-orders-empty']")

    @property
    def _row_any(self) -> Locator:
        return self.page.locator("[data-testid='admin-order-row']")

    # Within-row CSS — all data-testid in v2.
    @property
    def _row_number_css(self) -> str:
        return "[data-testid='admin-order-row-number']"

    @property
    def _row_customer_css(self) -> str:
        return "[data-testid='admin-order-row-customer']"

    @property
    def _row_by_number_xpath(self) -> str:
        return (
            "//tr[@data-testid='admin-order-row']"
            "[.//*[@data-testid='admin-order-row-number' "
            # slot receives a COMPLETE xpath_literal(...) (quotes included) from
            # the base-class builder — do not hand-quote it here
            "and normalize-space(text())={number}]]"
        )

    @property
    def _row_view_button_xpath_suffix(self) -> str:
        return "//a[@data-testid='admin-order-row-view-btn']"
