"""v2 override for the catalog page.

v2 moved page-chrome elements (title, count, grid, empty) from ``id`` to
``data-testid`` and dropped the ``view-product-btn`` class on per-card
View links.  v2 also adds a left-sidebar filter form (search / category /
price / sort) — exposed here as extra locator getters + methods on top of
the v1 catalog interface.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, expect

from core.page_factory import version_page
from core.types import AppVersion
from pages.catalog_page import CatalogPage
from infrastructure.action_logging import named
from utils.selector_escape import css_string


@version_page(CatalogPage, AppVersion.V2)
class V2CatalogPage(CatalogPage):
    """v2 catalog — data-testid chrome + filter sidebar."""

    # ── v2 moved page chrome from id to data-testid ──────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='catalog-title']")

    @property
    def _count(self) -> Locator:
        return self.page.locator("[data-testid='catalog-count']")

    @property
    def _grid(self) -> Locator:
        return self.page.locator("[data-testid='product-grid']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='catalog-empty']")

    @property
    def _card_view_link_css(self) -> str:
        # data-sku stays on each card in v2; only the View link changed.
        return "[data-testid='product-card-view-btn']"

    # ── v2-only: filter sidebar ──────────────────────────────
    @property
    def _filter_search(self) -> Locator:
        return self.page.locator("[data-testid='filter-search-input']")

    @property
    def _filter_min_price(self) -> Locator:
        return self.page.locator("[data-testid='filter-min-price']")

    @property
    def _filter_max_price(self) -> Locator:
        return self.page.locator("[data-testid='filter-max-price']")

    @property
    def _filter_sort(self) -> Locator:
        return self.page.locator("[data-testid='filter-sort-select']")

    @property
    def _filter_apply(self) -> Locator:
        return self.page.locator("[data-testid='filter-apply-btn']")

    @property
    def _filter_reset(self) -> Locator:
        return self.page.locator("[data-testid='filter-reset-btn']")

    @property
    def _filter_category_all(self) -> Locator:
        return self.page.locator("[data-testid='filter-category-all']")

    def _filter_category(self, slug: str) -> Locator:
        return named(
            self.page.locator(
                f"[data-testid='filter-category-{css_string(slug)}']"
            ),
            f"category filter {slug}", owner=self)

    # ── v2-only: methods ─────────────────────────────────────
    @allure.step("Set search filter")
    def set_search(self, query: str) -> "V2CatalogPage":
        self._filter_search.fill(query)
        return self

    @allure.step("Set price range")
    def set_price_range(
        self,
        min_price: float | None = None,
        max_price: float | None = None,
    ) -> "V2CatalogPage":
        if min_price is not None:
            self._filter_min_price.fill(str(min_price))
        if max_price is not None:
            self._filter_max_price.fill(str(max_price))
        return self

    @allure.step("Select sort option")
    def select_sort(self, value: str) -> "V2CatalogPage":
        """Sort by name_asc / name_desc / price_asc / price_desc / newest."""
        self._filter_sort.select_option(value=value)
        return self

    @allure.step("Select category by slug")
    def select_category(self, slug: str | None) -> "V2CatalogPage":
        """``slug`` of None means All categories."""
        target = (
            self._filter_category_all if slug is None else self._filter_category(slug)
        )
        target.click()
        return self

    @allure.step("Click Apply filters")
    def click_apply_filters(self) -> "V2CatalogPage":
        self._click_and_load(self._filter_apply)
        expect(self._title).to_be_visible()
        return self

    @allure.step("Click Reset filters")
    def click_reset_filters(self) -> "V2CatalogPage":
        self._click_and_load(self._filter_reset)
        expect(self._title).to_be_visible()
        return self
