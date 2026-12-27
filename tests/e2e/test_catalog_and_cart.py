"""Catalog browsing + cart manipulation flows (v1 + v2)."""
from __future__ import annotations

import allure
import pytest

from test_data.products import (
    PRODUCT_NAMES,
    SKU_COFFEE_MUG,
    SKU_WIRELESS_MOUSE,
)
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("Customer Catalog & Cart")
class TestCatalogAndCart:
    """Catalog rendering, product detail navigation, cart line-item ops."""

    @allure.story("Catalog renders all seeded products")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_catalog_lists_seeded_products(self, logged_in_catalog):
        catalog = logged_in_catalog

        with allure.step("At least 20 seeded products visible, SKU-001 among them"):
            assert catalog.is_page_loaded()
            skus = catalog.get_visible_skus()
            assert len(skus) >= 20, f"Only {len(skus)} products visible, expected ≥20"
            assert SKU_WIRELESS_MOUSE in skus

    @allure.story("Clicking a product card opens its detail page")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_can_open_product_detail_from_catalog(self, logged_in_catalog):
        product = logged_in_catalog.open_product_by_sku(SKU_WIRELESS_MOUSE)

        with allure.step("Product detail rendered with correct SKU/name/stock"):
            assert product.is_page_loaded()
            assert product.get_sku() == SKU_WIRELESS_MOUSE
            assert product.get_name() == PRODUCT_NAMES[SKU_WIRELESS_MOUSE]
            assert product.is_in_stock()

    @allure.story("Adding a product computes the correct subtotal")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.destructive
    def test_add_product_to_cart_shows_correct_subtotal(self, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Open product detail and remember unit price"):
            product = catalog.open_product_by_sku(SKU_WIRELESS_MOUSE)
            unit_price = product.get_price_value()

        with allure.step("Add 2× to cart and open cart"):
            product.set_quantity(2)
            product.click_add_to_cart()
            cart = product.navbar.click_cart()

        with allure.step("Row + summary reflect qty=2 × unit_price"):
            assert cart.is_page_loaded()
            assert not cart.is_empty()
            assert cart.has_row_for_sku(SKU_WIRELESS_MOUSE)
            assert cart.get_row_quantity(SKU_WIRELESS_MOUSE) == 2
            assert cart.get_row_subtotal_value(SKU_WIRELESS_MOUSE) == unit_price * 2
            assert cart.get_item_count() == 2
            assert cart.get_total_value() == unit_price * 2

        with allure.step("Adding the same product again adds to the row"):
            product = cart.navbar.click_catalog().open_product_by_sku(SKU_WIRELESS_MOUSE)
            product.click_add_to_cart()
            assert product.navbar.click_cart().get_row_quantity(SKU_WIRELESS_MOUSE) == 3

    @allure.story("Updating cart quantity recomputes totals; quantity 0 removes the line")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.destructive
    def test_can_update_cart_quantity(self, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Add 1× Coffee Mug and remember unit price"):
            product = catalog.open_product_by_sku(SKU_COFFEE_MUG)
            unit_price = product.get_price_value()
            product.click_add_to_cart()
            cart = product.navbar.click_cart()

        with allure.step("Update quantity from 1 to 5"):
            cart.update_quantity(SKU_COFFEE_MUG, 5)

        with allure.step("Row + summary reflect qty=5 × unit_price"):
            assert cart.get_row_quantity(SKU_COFFEE_MUG) == 5
            assert cart.get_item_count() == 5
            assert cart.get_total_value() == unit_price * 5

        # ``update_quantity``'s docstring documents quantity=0 as the row-removal
        # path, and the SUT implements it (``if quantity <= 0: db.session.delete``
        # in shop.py::cart_update) — but nothing passed 0, so half of a documented
        # method was unpinned.  Extending this test rather than adding a new one:
        # the setup is identical and this test is already @destructive.
        with allure.step("Setting quantity to 0 removes the row"):
            cart.update_quantity(SKU_COFFEE_MUG, 0)
            assert not cart.has_row_for_sku(SKU_COFFEE_MUG), (
                "quantity=0 should remove the line, as update_quantity documents"
            )
            assert cart.is_empty(), "removing the only line should empty the cart"

    @allure.story("Removing a cart item keeps the others; removing the last empties the cart")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.destructive
    def test_can_remove_cart_item(self, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Add two products"):
            for sku in (SKU_WIRELESS_MOUSE, SKU_COFFEE_MUG):
                product = catalog.open_product_by_sku(sku)
                product.click_add_to_cart()
                catalog = product.navbar.click_catalog()
            cart = catalog.navbar.click_cart()
            assert cart.has_row_for_sku(SKU_WIRELESS_MOUSE)

        with allure.step("Remove one: the other stays"):
            cart.remove_item(SKU_COFFEE_MUG)
            assert not cart.has_row_for_sku(SKU_COFFEE_MUG)
            assert cart.get_row_quantity(SKU_WIRELESS_MOUSE) == 1

        with allure.step("Remove the last row and verify cart is empty"):
            cart.remove_item(SKU_WIRELESS_MOUSE)
            assert cart.is_empty()
            assert not cart.has_row_for_sku(SKU_WIRELESS_MOUSE)
            # NOT asserting get_item_count() == 0 / get_total_value() == 0.00
            # here: both page-object methods early-return those exact constants
            # when is_empty() is True, so after the assertion above they can only
            # restate it.  They read like a summary-widget check and verify no
            # markup at all — the summary is not rendered on an empty cart.  The
            # row-absence check above is the one that adds information.

    @allure.story("Cart survives logout and re-login (server-side persistence)")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.destructive
    def test_cart_survives_logout_login(self, request, page, env, customer_with_empty_cart):
        """Verify the cart is stored server-side per user, not in browser session.

        Adds items as the customer, signs out, signs back in, and asserts the
        cart still contains the exact same items + total.  Inspired by the
        legacy ``test_color_mode_persistence`` deep-round-trip scenario —
        catches bugs where the cart is accidentally tied to a session cookie
        or local storage instead of the user record.

        A finalizer empties the cart: even if a persistence assertion fails,
        the cart shouldn't carry items into the next test.
        (``customer_with_empty_cart`` would also clean before the next run,
        but the finalizer keeps this test self-contained.)
        """
        catalog = customer_with_empty_cart
        cart_after = None  # Set after re-login; the finalizer reads it then.

        def clear_the_cart() -> None:
            with allure.step("Cleanup: clear the cart for the next test"):
                # If we never reached the re-login step, cart_after is None
                # and the cart-side cleanup falls through — the next test's
                # fixture will handle it.
                if cart_after is not None and not cart_after.is_empty():
                    cart_after.clear_all_items()
        request.addfinalizer(clear_the_cart)

        with allure.step("Add 2× Wireless Mouse to cart and remember the total"):
            product = catalog.open_product_by_sku(SKU_WIRELESS_MOUSE)
            product.set_quantity(2)
            product.click_add_to_cart()
            cart = product.navbar.click_cart()
            assert cart.get_item_count() == 2
            captured_total = cart.get_total_value()

        with allure.step("Sign out — session cookie cleared"):
            login = AuthWorkflow(page).logout(cart)
            assert login.is_page_loaded(), "Did not land on /login after logout"

        with allure.step("Sign back in with the same customer"):
            catalog2 = AuthWorkflow(page).login_as_customer(env)
            cart_after = catalog2.navbar.click_cart()

        with allure.step("Cart preserved: same SKU, same quantity, same total"):
            assert not cart_after.is_empty(), "Cart should persist across sessions"
            assert cart_after.has_row_for_sku(SKU_WIRELESS_MOUSE)
            assert cart_after.get_row_quantity(SKU_WIRELESS_MOUSE) == 2
            assert cart_after.get_total_value() == captured_total
