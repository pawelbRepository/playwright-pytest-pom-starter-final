"""Admin product list — ``/admin/products``.

Per-row actions look products up by ``data-sku`` on the <tr> (v1 has
it; cart pages don't).  Delete triggers a JavaScript ``confirm()``
dialog — we pre-empt it with an inline script override before
clicking so the test never sees the modal.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages
from utils.money import parse_money
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import css_string

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_product_form_page import AdminProductFormPage


class AdminProductsPage(BasePage):
    """Admin list of all products with edit/delete actions."""

    PATH = "/admin/products"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#admin-products-title")

    @property
    def _new_button(self) -> Locator:
        return self.page.locator("#admin-new-product-btn")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("#admin-products-empty")

    # Row-by-SKU CSS template + row-relative control selectors — declared
    # as overridable getters so the v2 markup (data-testid) swaps them in.
    @property
    def _row_by_sku_css(self) -> str:
        return "tr.admin-product-row[data-sku='{sku}']"

    @property
    def _row_name_css(self) -> str:
        return ".admin-product-name"

    @property
    def _row_price_css(self) -> str:
        return ".admin-product-price"

    @property
    def _row_stock_css(self) -> str:
        return ".admin-product-stock"

    @property
    def _row_status_css(self) -> str:
        return ".admin-product-status"

    @property
    def _row_edit_button_css(self) -> str:
        return ".admin-product-edit-btn"

    @property
    def _row_delete_button_css(self) -> str:
        return ".admin-product-delete-btn"

    def _row_for_sku(self, sku: str) -> Locator:
        return named(
            self.page.locator(self._row_by_sku_css.format(sku=css_string(sku))),
            f"product row {sku}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "AdminProductsPage":
        expect(self._title).to_be_visible()
        return self

    def is_empty(self) -> bool:
        # Instant DOM check — see CartPage.is_empty docstring.
        return self._empty.count() > 0

    def has_product(self, sku: str) -> bool:
        """True if a product row for *sku* is present in the table."""
        return self._row_for_sku(sku).count() > 0

    # ── Per-row reads ────────────────────────────────────────

    @reader_step("Get admin row name for SKU")
    def get_row_name(self, sku: str) -> str:
        return self._row_for_sku(sku).locator(self._row_name_css).inner_text().strip()

    @reader_step("Get admin row price for SKU")
    def get_row_price(self, sku: str) -> Decimal:
        text = self._row_for_sku(sku).locator(self._row_price_css).inner_text()
        return parse_money(text)

    @reader_step("Get admin row stock for SKU")
    def get_row_stock(self, sku: str) -> int:
        text = self._row_for_sku(sku).locator(self._row_stock_css).inner_text()
        return int(text.strip())

    @reader_step("Get admin row status for SKU")
    def get_row_status(self, sku: str) -> str:
        return (
            self._row_for_sku(sku).locator(self._row_status_css).inner_text().strip()
        )

    # ── Navigation ───────────────────────────────────────────

    @allure.step("Click + New product")
    def click_new_product(self) -> "AdminProductFormPage":
        from pages.admin_product_form_page import AdminProductFormPage

        self._click_and_load(self._new_button)
        form = PageFactory.create(AdminProductFormPage, self.page)
        # Form has no static PATH (new/edit share a template); sync on its
        # SKU field via web-first expect instead of wait_for_url.
        return form.wait_until_loaded()

    @allure.step("Click Edit for SKU")
    def click_edit_for(self, sku: str) -> "AdminProductFormPage":
        from pages.admin_product_form_page import AdminProductFormPage

        # Products table grows over time (seed + per-test CREATE rows);
        # scroll the row into view so the footer doesn't intercept the click.
        edit_btn = self._row_for_sku(sku).locator(self._row_edit_button_css)
        edit_btn.scroll_into_view_if_needed()
        self._click_and_load(edit_btn)
        form = PageFactory.create(AdminProductFormPage, self.page)
        # Form has no static PATH; sync on its SKU field.
        return form.wait_until_loaded()

    @allure.step("Click Delete for SKU")
    def click_delete_for(self, sku: str) -> "AdminProductsPage":
        """Click Delete, accept the browser's "are you sure?" and wait for the list.

        A delete that stopped asking is a defect of its own, so it is reported
        instead of being accepted in silence.
        """
        delete_btn = self._row_for_sku(sku).locator(self._row_delete_button_css)
        delete_btn.scroll_into_view_if_needed()
        _, question = self.expect_dialog_accept(lambda: self._click_and_load(delete_btn))
        if not question:
            raise RuntimeError(f"Deleting {sku} did not ask for confirmation.")
        expect(self._title).to_be_visible()
        return self
