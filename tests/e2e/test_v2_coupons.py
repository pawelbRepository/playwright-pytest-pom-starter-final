"""v2-only: coupon code apply / reject / remove in cart."""
from __future__ import annotations

from decimal import Decimal

import allure
import pytest

from test_data.coupons import (
    COUPON_EXPIRED,
    COUPON_INVALID,
    COUPON_PERCENT_OFF,
    COUPON_SAVE20,
    COUPON_WELCOME10,
    expected_discount,
)
from test_data.products import SKU_WIRELESS_MOUSE
from tests.constants.messages import CouponMessages
from workflows.catalog_workflow import CatalogWorkflow


@allure.epic("ShopMock")
@allure.feature("v2: Cart Coupons")
@pytest.mark.v2
@pytest.mark.destructive
@allure.tag("v2")
class TestV2Coupons:
    """Coupon application on the cart page (v2-only)."""

    @allure.story("WELCOME10 applies a 10% discount")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.smoke
    def test_can_apply_valid_coupon(self, page, v2_env, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Add 2× Wireless Mouse to cart, capture subtotal"):
            cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
                catalog, SKU_WIRELESS_MOUSE, quantity=2,
            )
            subtotal_before = cart.get_total_value()

        with allure.step(f"Apply {COUPON_WELCOME10} — 10% off"):
            cart.apply_coupon(COUPON_WELCOME10)
            assert cart.has_coupon_applied()
            assert COUPON_WELCOME10 in cart.get_active_coupon_text()

        with allure.step("Discount = 10% of subtotal; total = subtotal - discount"):
            # The rounding rule lives in test_data/coupons.py, next to the
            # percentages, so this test and the placed-order test in
            # test_checkout.py cannot drift apart from the SUT independently.
            discount = expected_discount(subtotal_before, COUPON_WELCOME10)
            assert cart.get_discount_value() == discount
            assert cart.get_total_value() == subtotal_before - discount

    @allure.story("Invalid coupon code is rejected with danger flash")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_invalid_coupon_rejected(self, v2_env, customer_with_one_item_in_cart):
        cart = customer_with_one_item_in_cart

        cart.apply_coupon(COUPON_INVALID)

        assert not cart.has_coupon_applied()
        assert cart.flash.has_danger()
        assert CouponMessages.NOT_FOUND in cart.flash.get_danger_text()

    @allure.testcase("SM-TC-006")
    @allure.story("Inactive coupon (EXPIRED) is rejected")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_inactive_coupon_rejected(self, v2_env, customer_with_one_item_in_cart):
        cart = customer_with_one_item_in_cart

        cart.apply_coupon(COUPON_EXPIRED)

        assert not cart.has_coupon_applied()
        assert cart.flash.has_danger()
        assert CouponMessages.INACTIVE in cart.flash.get_danger_text()

    @allure.testcase("SM-TC-007")
    @allure.story("Applied coupon can be removed")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_can_remove_applied_coupon(self, v2_env, customer_with_one_item_in_cart):
        cart = customer_with_one_item_in_cart

        with allure.step("Apply then remove"):
            subtotal = cart.get_total_value()
            cart.apply_coupon(COUPON_SAVE20)
            percent = COUPON_PERCENT_OFF[COUPON_SAVE20]
            assert cart.flash.get_success_text() == CouponMessages.APPLIED.format(
                code=COUPON_SAVE20, percent=percent,
            )
            assert cart.has_coupon_applied()
            assert cart.get_active_coupon_text() == f"{COUPON_SAVE20} — {percent}% off"
            assert cart.get_discount_value() == expected_discount(subtotal, COUPON_SAVE20)
            cart.remove_coupon()
            assert not cart.has_coupon_applied()
            assert cart.get_discount_value() == Decimal("0.00")
