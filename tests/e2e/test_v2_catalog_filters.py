"""v2-only: catalog filters — search / category / price / sort."""
from __future__ import annotations

import allure
import pytest

from test_data.categories import CATEGORY_ELECTRONICS
from test_data.products import (
    SKU_COFFEE_MUG,
    SKU_HEADPHONES,
    SKU_MECHANICAL_KEYBOARD,
    SKU_MONITOR_27,
    SKU_NOTEBOOK_A5,
    SKU_WIRELESS_MOUSE,
)


@allure.epic("ShopMock")
@allure.feature("v2: Catalog Filters")
@pytest.mark.v2
@allure.tag("v2")
class TestV2CatalogFilters:
    """v2 catalog filter sidebar."""

    @allure.story("Search by name returns only matching products")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.smoke
    def test_can_search_by_name(self, v2_env, logged_in_catalog):
        catalog = logged_in_catalog
        catalog.set_search("keyboard").click_apply_filters()

        skus = catalog.get_visible_skus()
        assert SKU_MECHANICAL_KEYBOARD in skus
        assert SKU_WIRELESS_MOUSE not in skus

    @allure.story("Filter by category narrows to chosen category")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_can_filter_by_category(self, v2_env, logged_in_catalog):
        catalog = logged_in_catalog
        catalog.select_category(CATEGORY_ELECTRONICS).click_apply_filters()

        skus = catalog.get_visible_skus()
        assert SKU_WIRELESS_MOUSE in skus       # electronics
        assert SKU_MONITOR_27 in skus           # electronics
        assert SKU_COFFEE_MUG not in skus       # office

    @allure.testcase("SM-TC-015")
    @allure.story("Price filter hides items outside the range")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_can_filter_by_price_range(self, v2_env, logged_in_catalog):
        catalog = logged_in_catalog

        with allure.step("Lower bound: min_price hides items below it"):
            catalog.set_price_range(min_price=100).click_apply_filters()
            skus = catalog.get_visible_skus()
            assert SKU_MONITOR_27 in skus          # $279.50 — above min
            assert SKU_COFFEE_MUG not in skus      # $9.99   — below min

        with allure.step("Upper bound: max_price hides items above it"):
            # Reset first so the prior min_price doesn't linger and make the
            # range empty; then exercise the max_price clause on its own.
            catalog.click_reset_filters()
            catalog.set_price_range(max_price=50).click_apply_filters()
            skus = catalog.get_visible_skus()
            assert SKU_COFFEE_MUG in skus          # $9.99   — under max
            assert SKU_MONITOR_27 not in skus      # $279.50 — above max (guards the max_price clause)

    @allure.story("Sort by price descending puts the highest first")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_can_sort_by_price_descending(self, v2_env, logged_in_catalog):
        catalog = logged_in_catalog
        catalog.select_sort("price_desc").click_apply_filters()

        skus = catalog.get_visible_skus()
        # Two products: the monitor alone also leads the default order, by name.
        assert skus[:2] == [SKU_MONITOR_27, SKU_HEADPHONES], (
            f"The two most expensive products should come first, got {skus[:3]}"
        )

    @allure.story("Reset filters restores the full catalog")
    @allure.severity(allure.severity_level.MINOR)
    @pytest.mark.regression
    def test_can_reset_filters(self, v2_env, logged_in_catalog):
        """Narrow to nothing, then Reset brings back seeded products from
        three categories.

        Named products, not a count or the whole list: the parallel_safe admin
        product tests add and delete catalog products while this one runs, so
        any exact count or list comparison is a race under ``-n``.
        """
        catalog = logged_in_catalog
        hidden = {SKU_WIRELESS_MOUSE, SKU_COFFEE_MUG, SKU_NOTEBOOK_A5}

        catalog.set_search("definitely-not-a-real-keyword").click_apply_filters()
        assert catalog.get_visible_skus() == []

        catalog.click_reset_filters()
        assert hidden <= set(catalog.get_visible_skus())
