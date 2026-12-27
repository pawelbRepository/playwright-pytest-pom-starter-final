"""Two tests that fail ON PURPOSE — see README, "Seeded defects".

The file name does not match ``test_*.py``, so no ordinary run collects it.
Name it to see the two shapes almost every UI failure takes:

    pytest tests/demo_seeded_defects.py --env=shopmock_v1    # the selector
    pytest tests/demo_seeded_defects.py --env=shopmock_v2    # the wrong value
"""
from __future__ import annotations

import allure
import pytest

from infrastructure.action_logging import named
from pages.order_confirmation_page import OrderConfirmationPage
from pages.versions.v2.product_page import V2ProductPage
from test_data.products import SKU_WIRELESS_MOUSE
from tests.e2e import conftest as shop
from workflows.catalog_workflow import CatalogWorkflow
from workflows.checkout_workflow import CheckoutWorkflow

# A conftest serves only its own folder, and this file is outside tests/e2e.
logged_in_catalog = shop.logged_in_catalog
customer_with_empty_cart = shop.customer_with_empty_cart


@allure.epic("ShopMock")
@allure.feature("Seeded defects (teaching canaries)")
@pytest.mark.destructive
class TestSeededDefects:

    @allure.story("A selector that matches nothing fails inside Playwright")
    @pytest.mark.v1_only
    def test_broken_selector(self, page, customer_with_empty_cart, monkeypatch):
        """``Locator.inner_text: Timeout 5000ms exceeded`` + a call log naming the selector."""
        monkeypatch.setattr(OrderConfirmationPage, "_order_total", property(lambda self: named(
            self.page.locator("#order-total_broken_intentionally"), "order total", owner=self)))

        cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
            customer_with_empty_cart, SKU_WIRELESS_MOUSE, quantity=2)
        expected_total = cart.get_total_value()
        confirmation = CheckoutWorkflow(page).complete_checkout(cart)

        assert confirmation.get_total_value() == expected_total

    @allure.story("A reader that returns the wrong value fails in the test")
    @pytest.mark.v2
    def test_off_by_one_reader(self, logged_in_catalog, monkeypatch):
        """A plain ``assert 3 == 2``: no timeout, no driver frame."""
        real = V2ProductPage.get_review_count
        monkeypatch.setattr(V2ProductPage, "get_review_count", lambda self: real(self) + 1)

        product = logged_in_catalog.open_product_by_sku(SKU_WIRELESS_MOUSE)

        assert product.get_review_count() == 2
