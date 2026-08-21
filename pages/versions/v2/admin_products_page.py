"""v2 override for the admin products list page.

Row lookup by SKU keeps the ``data-sku`` attribute (v2 preserves it on
each <tr>), but every within-row class selector flips to data-testid.
"""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.admin_products_page import AdminProductsPage


@version_page(AdminProductsPage, AppVersion.V2)
class V2AdminProductsPage(AdminProductsPage):
    """v2 admin products list: rows and row controls addressed by ``data-testid``."""

    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='admin-products-title']")

    @property
    def _new_button(self) -> Locator:
        return self.page.locator("[data-testid='admin-new-product-btn']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='admin-products-empty']")

    # The by-SKU template still works with the data-sku attr present in v2.
    @property
    def _row_by_sku_css(self) -> str:
        return "tr[data-testid='admin-product-row'][data-sku='{sku}']"

    # Within-row selectors flip from class-based to data-testid.
    @property
    def _row_name_css(self) -> str:
        return "[data-testid='admin-product-name']"

    @property
    def _row_price_css(self) -> str:
        return "[data-testid='admin-product-price']"

    @property
    def _row_stock_css(self) -> str:
        return "[data-testid='admin-product-stock']"

    @property
    def _row_status_css(self) -> str:
        return "[data-testid='admin-product-status']"

    @property
    def _row_edit_button_css(self) -> str:
        return "[data-testid='admin-product-edit-btn']"

    @property
    def _row_delete_button_css(self) -> str:
        return "[data-testid='admin-product-delete-btn']"
