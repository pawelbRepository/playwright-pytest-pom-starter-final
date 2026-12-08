"""v2-only: wishlist add/remove + badge reflection."""
from __future__ import annotations

import allure
import pytest

from test_data.products import SKU_MECHANICAL_KEYBOARD, SKU_NOTEBOOK_A5
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("v2: Wishlist")
@pytest.mark.v2
@pytest.mark.destructive
@allure.tag("v2")
class TestV2Wishlist:
    """Wishlist (v2-only) — add/remove from product page, view list."""

    @allure.story("Add product to wishlist from product detail page")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_can_add_product_to_wishlist(self, page, v2_env, customer_with_empty_wishlist):
        catalog = customer_with_empty_wishlist

        with allure.step("Open product detail (not yet in wishlist)"):
            product = catalog.open_product_by_sku(SKU_NOTEBOOK_A5)
            assert not product.is_in_wishlist()

        with allure.step("Click 'Add to wishlist' → button flips to Remove"):
            product.click_add_to_wishlist()
            assert product.is_in_wishlist()

        with allure.step("Wishlist page lists the SKU"):
            wishlist = product.navbar.click_wishlist()
            assert wishlist.is_page_loaded()
            assert wishlist.has_product(SKU_NOTEBOOK_A5)

    @allure.story("Wishlist badge in navbar reflects count")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_wishlist_badge_reflects_count(self, page, v2_env, customer_with_empty_wishlist):
        catalog = customer_with_empty_wishlist
        assert catalog.navbar.get_wishlist_count() == 0

        with allure.step("Add 2 products → badge shows 2"):
            # No defensive ``if not p.is_in_wishlist()`` — the
            # ``customer_with_empty_wishlist`` fixture guarantees a clean
            # start, so a SKU already on the wishlist here would mean the
            # fixture is broken.  Let the click_add_to_wishlist surface
            # that as a failure instead of papering over it.
            for sku in (SKU_NOTEBOOK_A5, SKU_MECHANICAL_KEYBOARD):
                p = catalog.open_product_by_sku(sku)
                p.click_add_to_wishlist()
                catalog = p.navbar.click_catalog()
            assert catalog.navbar.get_wishlist_count() == 2

    @allure.testcase("SM-TC-009")
    @allure.story("Remove item from wishlist page")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_can_remove_item_from_wishlist(self, page, v2_env, customer_with_empty_wishlist):
        catalog = customer_with_empty_wishlist

        with allure.step("Add one product"):
            product = catalog.open_product_by_sku(SKU_NOTEBOOK_A5)
            product.click_add_to_wishlist()

        with allure.step("Open wishlist, remove product, verify gone"):
            wishlist = product.navbar.click_wishlist()
            assert wishlist.has_product(SKU_NOTEBOOK_A5)
            wishlist.remove_item(SKU_NOTEBOOK_A5)
            assert not wishlist.has_product(SKU_NOTEBOOK_A5)
            assert wishlist.is_empty()

    @allure.testcase("SM-TC-008")
    @allure.story("Wishlist survives logout and re-login")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_wishlist_survives_logout_login(
        self, request, page, v2_env, customer_with_empty_wishlist,
    ):
        """Persistence round-trip: wishlist is stored server-side per user,
        not in browser session cookies.  Mirror of test_cart_survives_logout_login
        for v2's wishlist feature."""
        catalog = customer_with_empty_wishlist
        wishlist = None  # Set after re-login; the finalizer reads it then.

        def clear_the_wishlist() -> None:
            with allure.step("Cleanup: clear the wishlist for the next test"):
                if wishlist is not None and not wishlist.is_empty():
                    wishlist.clear_all_items()
        request.addfinalizer(clear_the_wishlist)

        with allure.step("Add product to wishlist"):
            product = catalog.open_product_by_sku(SKU_NOTEBOOK_A5)
            product.click_add_to_wishlist()
            assert product.is_in_wishlist()

        with allure.step("Sign out — session cookie cleared"):
            login = AuthWorkflow(page).logout(product)
            assert login.is_page_loaded()

        with allure.step("Sign back in as same customer"):
            catalog2 = AuthWorkflow(page).login_as_customer(v2_env)
            wishlist = catalog2.navbar.click_wishlist()

        with allure.step("Wishlist preserved: still contains the SKU"):
            assert wishlist.is_page_loaded()
            assert wishlist.has_product(SKU_NOTEBOOK_A5)
            # Equality (not >=1): catches a regression where the
            # post-login wishlist accidentally reads another user's
            # rows.  The fixture guarantees we started empty + added
            # exactly one SKU, so the badge must be exactly 1.
            # Symmetric with test_cart_survives_logout_login.
            assert catalog2.navbar.get_wishlist_count() == 1
