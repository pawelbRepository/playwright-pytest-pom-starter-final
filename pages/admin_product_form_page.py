"""Admin product create/edit form — shared between two routes.

* GET ``/admin/products/new``       → empty form, title "Create product"
* GET ``/admin/products/<id>/edit`` → pre-populated, title "Edit product"

Both POST back to themselves on success and redirect to /admin/products
on save.  Validation errors (e.g. duplicate SKU) re-render the form
with a danger flash.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_products_page import AdminProductsPage


class AdminProductFormPage(BasePage):
    """Create or edit a product."""

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _sku(self) -> Locator:
        return self.page.locator("#sku")

    @property
    def _name(self) -> Locator:
        return self.page.locator("#name")

    @property
    def _description(self) -> Locator:
        return self.page.locator("#description")

    @property
    def _price(self) -> Locator:
        return self.page.locator("#price")

    @property
    def _stock(self) -> Locator:
        return self.page.locator("#stock")

    @property
    def _save_button(self) -> Locator:
        return self.page.locator("#admin-product-save-btn")

    @property
    def _cancel_button(self) -> Locator:
        return self.page.locator("#admin-product-cancel-btn")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._sku.is_visible()

    def wait_until_loaded(self) -> "AdminProductFormPage":
        expect(self._sku).to_be_visible()
        return self

    # ── Field setters (chainable) ────────────────────────────

    @allure.step("Set SKU")
    def set_sku(self, value: str) -> "AdminProductFormPage":
        self._sku.fill(value)
        return self

    @allure.step("Set product name")
    def set_name(self, value: str) -> "AdminProductFormPage":
        self._name.fill(value)
        return self

    @allure.step("Set description")
    def set_description(self, value: str) -> "AdminProductFormPage":
        self._description.fill(value)
        return self

    @allure.step("Set price")
    def set_price(self, value: Decimal | float | str) -> "AdminProductFormPage":
        self._price.fill(str(value))
        return self

    @allure.step("Set stock")
    def set_stock(self, value: int) -> "AdminProductFormPage":
        self._stock.fill(str(value))
        return self

    @reader_step("Get description field")
    def get_description(self) -> str:
        return self._description.input_value()

    # ── Composite fill ───────────────────────────────────────

    @allure.step("Fill product form")
    def fill(
        self,
        *,
        sku: str,
        name: str,
        price: Decimal | float | str,
        stock: int,
        description: str = "",
    ) -> "AdminProductFormPage":
        self.set_sku(sku)
        self.set_name(name)
        self.set_description(description)
        self.set_price(price)
        self.set_stock(stock)
        return self

    # ── Submit ───────────────────────────────────────────────

    @allure.step("Click Save (expecting success)")
    def click_save(self) -> "AdminProductsPage":
        """Submit and expect redirect to /admin/products on success.

        Synchronises to the post-redirect page before returning: waits
        for the products URL so callers' first reads (``flash``,
        ``has_product``) see the new DOM rather than racing the
        previous form page.
        """
        from pages.admin_products_page import AdminProductsPage

        self._click_and_load(self._save_button)
        products = PageFactory.create(AdminProductsPage, self.page)
        self.page.wait_for_url(f"**{products.PATH}", wait_until="domcontentloaded")
        return products.wait_until_loaded()

    @allure.step("Click Save (expecting failure)")
    def click_save_expecting_failure(self) -> "AdminProductFormPage":
        """Submit and expect to stay on the form (validation error)."""
        self._click_and_load(self._save_button)
        expect(self._sku).to_be_visible()
        return self

    @allure.step("Click Cancel")
    def click_cancel(self) -> "AdminProductsPage":
        """Cancel the form and synchronise to the products page.

        Cancel triggers a GET → render to ``/admin/products``; callers
        chaining ``.cancel().has_product(...)`` would otherwise race
        the redirect.  Symmetric with ``click_save`` per
        INTENTIONAL_DECISIONS (Web-first navigation via ``wait_for_url`` +
        the PATH-less ``expect(anchor)`` fallback).
        """
        from pages.admin_products_page import AdminProductsPage

        self._click_and_load(self._cancel_button)
        products = PageFactory.create(AdminProductsPage, self.page)
        self.page.wait_for_url(f"**{products.PATH}", wait_until="domcontentloaded")
        return products.wait_until_loaded()
