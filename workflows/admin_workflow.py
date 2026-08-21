"""Admin product CRUD workflows."""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Page

if TYPE_CHECKING:
    from pages.admin_product_form_page import AdminProductFormPage
    from pages.admin_products_page import AdminProductsPage


class AdminWorkflow:
    """Compose admin product CRUD from page-level steps.

    These workflows always start from a known page (typically
    AdminProductsPage) and return one too — keeping flow boundaries
    clean for test composition.
    """

    def __init__(self, page: Page) -> None:
        self.page = page

    @allure.step("Create product (admin)")
    def create_product(
        self,
        products_page: "AdminProductsPage",
        *,
        sku: str,
        name: str,
        price: Decimal | float | str,
        stock: int,
        description: str = "",
    ) -> "AdminProductsPage":
        """From AdminProductsPage: click New → fill → Save → AdminProductsPage."""
        form = products_page.click_new_product()
        form.fill(sku=sku, name=name, description=description, price=price, stock=stock)
        return form.click_save()

    @allure.step("Edit product (admin)")
    def edit_product(
        self,
        products_page: "AdminProductsPage",
        *,
        sku: str,
        new_name: str | None = None,
        new_price: Decimal | float | str | None = None,
        new_stock: int | None = None,
    ) -> "AdminProductsPage":
        """From AdminProductsPage: open Edit for SKU, apply non-None updates, Save."""
        form = products_page.click_edit_for(sku)
        if new_name is not None:
            form.set_name(new_name)
        if new_price is not None:
            form.set_price(new_price)
        if new_stock is not None:
            form.set_stock(new_stock)
        return form.click_save()

    @allure.step("Delete product (admin)")
    def delete_product(self, products_page: "AdminProductsPage", *, sku: str) -> "AdminProductsPage":
        """From AdminProductsPage: click Delete (JS confirm auto-accepted)."""
        return products_page.click_delete_for(sku)

    @allure.step("Create product (expecting failure)")
    def try_create_product_expecting_failure(
        self,
        products_page: "AdminProductsPage",
        *,
        sku: str,
        name: str,
        price: Decimal | float | str,
        stock: int,
    ) -> "AdminProductFormPage":
        """Submit create form and expect it to stay on the form (validation error)."""
        form = products_page.click_new_product()
        form.fill(sku=sku, name=name, price=price, stock=stock)
        return form.click_save_expecting_failure()
