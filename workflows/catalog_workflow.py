"""Catalog browsing workflow — open product, add to cart."""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Page

if TYPE_CHECKING:
    from pages.cart_page import CartPage
    from pages.catalog_page import CatalogPage


class CatalogWorkflow:
    """Higher-level catalog interactions composed from page-level steps."""

    def __init__(self, page: Page) -> None:
        self.page = page

    @allure.step("Add product to cart by SKU and view cart")
    def add_to_cart_and_view_cart(
        self,
        catalog_page: "CatalogPage",
        sku: str,
        quantity: int = 1,
    ) -> "CartPage":
        """From CatalogPage: open product → set qty → add to cart → open cart."""
        product = catalog_page.open_product_by_sku(sku)
        if quantity != 1:
            product.set_quantity(quantity)
        product.click_add_to_cart()
        return product.navbar.click_cart()
