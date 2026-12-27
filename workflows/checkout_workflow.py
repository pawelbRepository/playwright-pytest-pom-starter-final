"""Checkout workflow — version-aware (single-page in v1, 4-step in v2)."""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Page

from config.settings import get_settings
from core.types import AppVersion
from test_data.checkout_data import (
    DEFAULT_SHIPPING,
    VALID_CARD,
    MockCard,
    ShippingAddress,
)

if TYPE_CHECKING:
    from pages.cart_page import CartPage
    from pages.checkout_delivery_page import DeliveryMethod
    from pages.order_confirmation_page import OrderConfirmationPage
    from pages.versions.v2.cart_page import V2CartPage


class CheckoutWorkflow:
    """Drives cart → /checkout(/*) → confirmation across both versions.

    v1: ``/checkout`` is a single-page form.
    v2: ``/checkout`` redirects to ``/checkout/shipping`` and the flow
        spans four pages — shipping → delivery → payment → review.

    Tests call ``complete_checkout`` and the workflow dispatches to the
    right page-object sequence based on ``Settings.app_version``.
    """

    def __init__(self, page: Page) -> None:
        self.page = page

    @allure.step("Complete checkout (version-aware)")
    def complete_checkout(
        self,
        cart_page: "CartPage",
        *,
        shipping: ShippingAddress = DEFAULT_SHIPPING,
        card: MockCard = VALID_CARD,
        delivery_method: "DeliveryMethod" = "standard",
    ) -> "OrderConfirmationPage":
        if get_settings().app_version == AppVersion.V2:
            return self._complete_checkout_v2(
                cart_page,
                shipping=shipping,
                card=card,
                delivery_method=delivery_method,
            )
        return self._complete_checkout_v1(cart_page, shipping=shipping, card=card)

    @allure.step("Complete checkout (v1 — single page)")
    def _complete_checkout_v1(
        self, cart_page: "CartPage", *, shipping: ShippingAddress, card: MockCard,
    ) -> "OrderConfirmationPage":
        checkout = cart_page.click_checkout()
        checkout.fill_shipping(shipping).fill_payment(card)
        return checkout.click_place_order()

    @allure.step("Complete checkout (v2 — 4-step wizard)")
    def _complete_checkout_v2(
        self,
        cart_page: "V2CartPage",
        *,
        shipping: ShippingAddress,
        card: MockCard,
        delivery_method: "DeliveryMethod",
    ) -> "OrderConfirmationPage":
        """Click checkout → land on shipping step → walk all 4 pages."""
        shipping_page = cart_page.click_checkout()

        with allure.step("Step 1: shipping"):
            shipping_page.fill_shipping(shipping)
            delivery_page = shipping_page.click_continue()

        with allure.step("Step 2: delivery"):
            delivery_page.select_method(delivery_method)
            payment_page = delivery_page.click_continue()

        with allure.step("Step 3: payment"):
            payment_page.fill_payment(card)
            review_page = payment_page.click_continue()

        with allure.step("Step 4: place order"):
            return review_page.click_place_order()
