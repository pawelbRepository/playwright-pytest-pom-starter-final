"""v2 override for the customer order detail page.

v2 moved all order-detail chrome from ``id`` to ``data-testid`` lookups.
"""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.order_detail_page import OrderDetailPage


@version_page(OrderDetailPage, AppVersion.V2)
class V2OrderDetailPage(OrderDetailPage):
    """v2 order detail — data-testid markup."""

    @property
    def _number(self) -> Locator:
        return self.page.locator("[data-testid='order-detail-number']")

    @property
    def _status(self) -> Locator:
        return self.page.locator("[data-testid='order-detail-status']")

    @property
    def _shipping(self) -> Locator:
        return self.page.locator("[data-testid='order-detail-shipping']")

    @property
    def _payment(self) -> Locator:
        return self.page.locator("[data-testid='order-detail-payment']")

    @property
    def _total(self) -> Locator:
        return self.page.locator("[data-testid='order-detail-total']")

    @property
    def _line_cells(self) -> Locator:
        return self.page.locator("[data-testid='order-detail-row'] td")
