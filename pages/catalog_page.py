"""Shop catalog — ``/catalog``.

Lists active products as a grid; entry point for the customer shopping
flow.  v1 has no filters/search/sort — those land in v2 as version
overrides under ``pages/versions/v2/``.

Locators are native Playwright ``Locator``s exposed as ``@property``
getters; the v2 override redefines only the ones whose markup changed.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import css_string

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.product_page import ProductPage


class CatalogPage(BasePage):
    """Product catalog grid landing page."""

    PATH = "/catalog"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#catalog-title")

    @property
    def _count(self) -> Locator:
        return self.page.locator("#catalog-count")

    @property
    def _grid(self) -> Locator:
        return self.page.locator("#product-grid")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("#catalog-empty")

    @property
    def _product_cards(self) -> Locator:
        return self.page.locator("[data-sku]")

    @property
    def _card_view_link_css(self) -> str:
        return ".view-product-btn"

    def _card_for_sku(self, sku: str) -> Locator:
        return named(
            self.page.locator(f'[data-sku="{css_string(sku)}"]'),
            f"product card {sku}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "CatalogPage":
        expect(self._title).to_be_visible()
        return self

    # ── Queries ──────────────────────────────────────────────
    @reader_step("Get visible product count from catalog")
    def get_visible_product_count(self) -> int:
        """Return the number from 'N products' in the page header."""
        return int(self._count.inner_text().strip().split()[0])

    @reader_step("Get all visible SKUs from catalog")
    def get_visible_skus(self) -> list[str]:
        """Return every ``data-sku`` value from the grid, in DOM order.

        Waits (web-first) for the product grid or the empty-state marker
        before reading.  Playwright re-resolves the Locator on every call,
        so a single ``.all()`` is deterministic.
        """
        self._grid.or_(self._empty).first.wait_for(state="visible")
        return [
            sku
            for card in self._product_cards.all()
            if (sku := card.get_attribute("data-sku"))
        ]

    def has_product(self, sku: str) -> bool:
        """True if a product card for *sku* is present in the grid."""
        return self._card_for_sku(sku).count() > 0

    @allure.step("Open product detail for SKU")
    def open_product_by_sku(self, sku: str) -> "ProductPage":
        """Click the View link on the card for *sku*; return ProductPage."""
        from pages.product_page import ProductPage

        view = self._card_for_sku(sku).locator(self._card_view_link_css)
        # Cards near the bottom of the 20-item grid sit below the fold on a
        # 1920x1080 window; Playwright auto-scrolls on click — the explicit
        # hint documents intent and survives viewport changes.
        view.scroll_into_view_if_needed()
        self._click_and_load(view)
        self.page.wait_for_url("**/product/**", wait_until="domcontentloaded")
        return PageFactory.create(ProductPage, self.page).wait_until_loaded()
