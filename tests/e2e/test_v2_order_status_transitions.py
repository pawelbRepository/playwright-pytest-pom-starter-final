"""v2-only: admin order status transitions (PAID → SHIPPED → DELIVERED)."""
from __future__ import annotations

import allure
import pytest

from test_data.products import SKU_WIRELESS_MOUSE
from tests.constants.order_status import (
    ORDER_STATUSES_V2,
    STATUS_CANCELLED,
    STATUS_DELIVERED,
    STATUS_PAID,
    STATUS_SHIPPED,
)
from workflows.auth_workflow import AuthWorkflow
from workflows.catalog_workflow import CatalogWorkflow
from workflows.checkout_workflow import CheckoutWorkflow


def _place_fresh_paid_order(page, customer_with_empty_cart) -> str:
    """Place a fresh order as the seeded customer and return its number."""
    catalog = customer_with_empty_cart
    cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
        catalog, SKU_WIRELESS_MOUSE, quantity=1,
    )
    confirmation = CheckoutWorkflow(page).complete_checkout(cart)
    return confirmation.get_order_number()


@allure.epic("ShopMock")
@allure.feature("v2: Admin Order Status Transitions")
@pytest.mark.v2
@pytest.mark.destructive
@allure.tag("v2")
class TestV2OrderStatusTransitions:
    """Admin can advance order status through the defined flow."""

    @allure.story("Admin transitions PAID → SHIPPED")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_can_transition_paid_to_shipped(
        self, require_admin_credentials, page, v2_env, customer_with_empty_cart,
    ):
        with allure.step("Customer places fresh PAID order"):
            order_number = _place_fresh_paid_order(page, customer_with_empty_cart)

        with allure.step("Sign in as admin, open the order"):
            dashboard = AuthWorkflow(page).login_as_admin(v2_env)
            orders = dashboard.navbar.open_orders()
            detail = orders.click_view_for(order_number)
            assert detail.get_status() == STATUS_PAID

        with allure.step(f"Transition {STATUS_PAID} → {STATUS_SHIPPED}"):
            assert detail.has_transition_to(STATUS_SHIPPED)
            detail.transition_to(STATUS_SHIPPED)
            assert detail.get_status() == STATUS_SHIPPED

    @allure.testcase("SM-TC-012")
    @allure.story("Admin transitions SHIPPED → DELIVERED → final")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_admin_can_transition_to_delivered_final(
        self, require_admin_credentials, page, v2_env, customer_with_empty_cart,
    ):
        with allure.step(f"Setup: {STATUS_PAID} order → {STATUS_SHIPPED}"):
            order_number = _place_fresh_paid_order(page, customer_with_empty_cart)
            dashboard = AuthWorkflow(page).login_as_admin(v2_env)
            orders = dashboard.navbar.open_orders()
            detail = orders.click_view_for(order_number)
            detail.transition_to(STATUS_SHIPPED)

        with allure.step(f"{STATUS_SHIPPED} → {STATUS_DELIVERED}"):
            assert detail.has_transition_to(STATUS_DELIVERED)
            detail.transition_to(STATUS_DELIVERED)
            assert detail.get_status() == STATUS_DELIVERED

        with allure.step(f"{STATUS_DELIVERED} is final — no further transition buttons"):
            assert detail.is_status_final()
            assert not any(detail.has_transition_to(status) for status in ORDER_STATUSES_V2)

    @allure.testcase("SM-TC-013")
    @allure.story("PAID order can be cancelled (alternate branch)")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_admin_can_cancel_paid_order(
        self, require_admin_credentials, page, v2_env, customer_with_empty_cart,
    ):
        order_number = _place_fresh_paid_order(page, customer_with_empty_cart)
        dashboard = AuthWorkflow(page).login_as_admin(v2_env)
        orders = dashboard.navbar.open_orders()
        detail = orders.click_view_for(order_number)

        with allure.step(f"{STATUS_CANCELLED} is an allowed transition from {STATUS_PAID}"):
            assert detail.has_transition_to(STATUS_CANCELLED)
            detail.transition_to(STATUS_CANCELLED)
            assert detail.get_status() == STATUS_CANCELLED
            assert detail.is_status_final()
            assert not any(detail.has_transition_to(status) for status in ORDER_STATUSES_V2)

        with allure.step("The server refuses a change the page does not offer"):
            assert detail.request_transition(STATUS_SHIPPED) == 200
            detail.refresh()
            assert detail.get_status() == STATUS_CANCELLED
