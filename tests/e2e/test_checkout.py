"""End-to-end checkout flow — cart → /checkout → confirmation."""
from __future__ import annotations

import allure
import pytest

from core.page_factory import PageFactory
from pages.checkout_delivery_page import CheckoutDeliveryPage
from pages.checkout_page import CheckoutPage
from pages.checkout_payment_page import CheckoutPaymentPage
from pages.checkout_review_page import CheckoutReviewPage
from pages.checkout_shipping_page import CheckoutShippingPage
from test_data.checkout_data import EXPRESS_SHIPPING_COST, VALID_CARD
from test_data.coupons import COUPON_WELCOME10, expected_discount
from test_data.products import SKU_WIRELESS_MOUSE
from tests.constants.messages import CheckoutMessages
from tests.constants.order_status import STATUS_PAID
from workflows.catalog_workflow import CatalogWorkflow
from workflows.checkout_workflow import CheckoutWorkflow


@allure.epic("ShopMock")
@allure.feature("Customer Checkout")
@pytest.mark.destructive
class TestCheckout:
    """End-to-end checkout, version-aware via CheckoutWorkflow.

    On ``--env=shopmock_v1`` this drives the single-page ``/checkout`` form;
    on ``--env=shopmock_v2`` the SAME tests drive the 4-step wizard
    (shipping → delivery → payment → review), because
    ``CheckoutWorkflow.complete_checkout`` dispatches on
    ``Settings.app_version``.  This class is therefore the happy-path
    coverage for BOTH checkout shapes (not v1-only).
    """

    @allure.story("Customer completes checkout and sees order confirmation")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_customer_can_complete_checkout(self, page, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Add 2× Wireless Mouse to cart"):
            cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
                catalog, SKU_WIRELESS_MOUSE, quantity=2,
            )
            expected_total = cart.get_total_value()

        with allure.step("Drive checkout to completion"):
            confirmation = CheckoutWorkflow(page).complete_checkout(cart)

        with allure.step("Confirmation page shows ORD-#####, PAID, correct total + card last4"):
            assert confirmation.is_page_loaded()
            assert confirmation.get_order_number().startswith(CheckoutMessages.ORDER_NUMBER_PREFIX)
            assert confirmation.get_status() == STATUS_PAID
            assert confirmation.get_total_value() == expected_total
            assert VALID_CARD.last4 in confirmation.get_payment_summary()

    @allure.story("Cart is emptied after a successful checkout")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_cart_is_empty_after_successful_checkout(self, page, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Place a single-item order"):
            cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
                catalog, SKU_WIRELESS_MOUSE, quantity=1,
            )
            confirmation = CheckoutWorkflow(page).complete_checkout(cart)
            assert confirmation.is_page_loaded()

        with allure.step("Return to cart and verify it is empty"):
            cart_after = confirmation.navbar.click_cart()
            assert cart_after.is_empty(), "Cart should be empty after checkout"

    @allure.testcase("SM-TC-003")
    @allure.story("Checkout on an empty cart bounces back to the catalog")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_checkout_with_an_empty_cart_is_rejected(
        self, env, customer_with_empty_cart,
    ):
        """The rejection path both versions share.

        (The v2-only step guards have their own test below.)  Every happy-path
        test in this class walks the flow forwards, so the guard both versions
        implement —

            if not cart.items:
                flash("Your cart is empty.", "warning")
                return redirect(url_for("shop.catalog"))

        — had no coverage at all: deleting those three lines from the SUT would
        have left the whole suite green while v1 started accepting empty orders
        outright and v2 dropped the warning on its way into the wizard.

        Reached by URL rather than by clicking, because there is no button to
        click: the cart template puts "Proceed to checkout" inside
        ``{% if cart.items %}``, so an empty cart renders the empty-state
        placeholder instead (``#cart-empty`` in v1, ``data-testid="cart-empty"``
        in v2).  ``/checkout`` is the entry point in BOTH versions — v1 serves
        the single-page form there, v2 forwards to ``/checkout/shipping`` — and
        the empty-cart guard sits on that shared route, so this one test covers
        both without a version branch.
        """
        catalog = customer_with_empty_cart

        with allure.step("Open /checkout directly on an empty cart"):
            catalog.open(f"{env.app_url.rstrip('/')}{CheckoutPage.PATH}")

        with allure.step("Bounced back to the catalog, carrying the empty-cart warning"):
            assert catalog.is_page_loaded(), (
                "an empty-cart checkout should redirect to the catalog"
            )
            # Presence first, text second — the same order every other
            # rejection-path test uses.  ``get_first_message_text`` reads
            # ``.first.inner_text()``, which auto-waits: on a half-regression
            # that keeps the redirect but drops the flash it would burn the
            # action tier and die with "Timeout ... waiting for locator
            # ('.flash-message').first", naming a selector instead of the defect.
            assert catalog.flash.has_any(), "empty-cart bounce carried no flash at all"
            assert CheckoutMessages.EMPTY_CART in catalog.flash.get_first_message_text()

    @allure.testcase("SM-TC-002")
    @allure.story("Express delivery adds its shipping cost to the order total")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.v2
    @allure.tag("v2")
    def test_express_delivery_adds_shipping_cost(
        self, page, v2_env, customer_with_empty_cart,
    ):
        """v2 four-step wizard only: express delivery lands its cost on the total.

        Standard / pickup are $0 (which is why the happy-path test sees
        total == cart subtotal); express is the one method with a cost.
        Mirrors the sibling Playwright-TS test.
        """
        catalog = customer_with_empty_cart

        with allure.step("Add 1× Wireless Mouse and remember the subtotal"):
            cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
                catalog, SKU_WIRELESS_MOUSE, quantity=1,
            )
            subtotal = cart.get_total_value()

        with allure.step("Checkout choosing express delivery"):
            confirmation = CheckoutWorkflow(page).complete_checkout(
                cart, delivery_method="express",
            )

        # Interpolated, not spelled out: a step title carrying its own copy of
        # the rate narrates one number in the Allure report while the assertion
        # below checks another the day the seeded rate moves — green suite,
        # lying report, which is exactly why the literal was extracted.
        with allure.step(
            f"Confirmation total = subtotal + ${EXPRESS_SHIPPING_COST} express shipping"
        ):
            assert confirmation.is_page_loaded()
            assert confirmation.get_total_value() == subtotal + EXPRESS_SHIPPING_COST

    @allure.testcase("SM-TC-005")
    @allure.story("A cart coupon lands on the placed order as a discount")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.v2
    @allure.tag("v2")
    def test_coupon_discount_lands_on_the_placed_order(
        self, page, v2_env, customer_with_empty_cart,
    ):
        """The THIRD term of the v2 order total.

        ``test_customer_can_complete_checkout`` pins subtotal and the sibling
        above pins shipping; the discount was asserted only on the CART, never
        on an order — so a checkout that dropped the coupon on the way through
        would have passed everything.  Express delivery is chosen deliberately
        so that no term of ``subtotal - discount + shipping`` is zero, and an
        assertion cannot be satisfied by two mistakes cancelling out.
        """
        catalog = customer_with_empty_cart

        with allure.step("Add 2x Wireless Mouse, capture the PRE-coupon subtotal"):
            cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
                catalog, SKU_WIRELESS_MOUSE, quantity=2,
            )
            # BEFORE applying the coupon, on purpose: the v2 template renders
            # ``_summary_total`` as cart.total, which is already post-discount.
            subtotal = cart.get_total_value()

        with allure.step(f"Apply {COUPON_WELCOME10} and check out with express delivery"):
            cart = cart.apply_coupon(COUPON_WELCOME10)
            confirmation = CheckoutWorkflow(page).complete_checkout(
                cart, delivery_method="express",
            )

        with allure.step(
            f"Order carries the coupon; "
            f"total = subtotal - discount + ${EXPRESS_SHIPPING_COST}"
        ):
            discount = expected_discount(subtotal, COUPON_WELCOME10)
            assert confirmation.is_page_loaded()
            assert confirmation.has_coupon(), "the placed order shows no coupon line"
            assert COUPON_WELCOME10 in confirmation.get_coupon_text()
            assert confirmation.get_discount_value() == discount
            assert confirmation.get_total_value() == subtotal - discount + EXPRESS_SHIPPING_COST

    @allure.story("A wizard step opened out of order bounces back to step 1")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.v2
    @allure.tag("v2")
    @pytest.mark.parametrize(
        "step_path",
        [
            CheckoutDeliveryPage.PATH,
            CheckoutPaymentPage.PATH,
            CheckoutReviewPage.PATH,
        ],
        ids=["delivery", "payment", "review"],
    )
    def test_v2_wizard_step_opened_out_of_order_returns_to_shipping(
        self, page, v2_env, customer_with_one_item_in_cart, step_path,
    ):
        """The v2 wizard's step-order guards — the sibling of the empty-cart test.

        ``test_checkout_with_an_empty_cart_is_rejected`` covers the guard BOTH
        versions share.  v2 then added three more on top of it, one per step
        after the first::

            state = session.get(CHECKOUT_SESSION_KEY, {})
            if "shipping" not in state:                       # /checkout/delivery
                return redirect(url_for("shop.checkout_shipping"))

        — and they had no Playwright coverage at all: deleting all three from
        the SUT left the whole suite green, while ``GET /checkout/review`` with
        no session state stopped redirecting and started raising ``KeyError:
        'delivery'`` on ``_shipping_cost(state["delivery"]["method"])``, the
        first subscript past the guard — a 500 in the money flow.  (Measured,
        by deleting the three guards and re-running: all three parameters go
        red, this one on the HTTP-500 guard in ``BasePage.open``.)  (``mock_app``'s own
        ``smoke_v2`` probes one of the three server-side; the suite that judges
        this framework saw none of them.)

        Same direct-URL idiom as the empty-cart test, for the same reason:
        there is no button that skips a step, so the only way to ask the
        question is to ask the URL.  On the default ephemeral context each test
        gets a fresh cookie jar, so the session carries no wizard state and
        every step is "out of order".  (With ``FW_USE_BROWSER_PROFILE`` on, a
        profile deliberately preserves cookies between runs — this test assumes
        the default.)

        The cart must hold an item, and ``customer_with_one_item_in_cart`` is
        what guarantees it.  An EMPTY cart hits the EARLIER guard
        (``if not cart.items: redirect(shop.catalog)``) and lands on the
        catalog, where the shipping form does not exist — so the test would go
        RED against a perfectly healthy SUT, blaming the step guards for a
        cart-state problem.
        """
        cart = customer_with_one_item_in_cart

        with allure.step(f"Open {step_path} directly, with no wizard state"):
            cart.open(f"{v2_env.app_url.rstrip('/')}{step_path}")

        with allure.step(f"Bounced back to step 1 ({CheckoutShippingPage.PATH})"):
            shipping = PageFactory.create(CheckoutShippingPage, page)
            assert shipping.is_page_loaded(), (
                f"{step_path} opened without its prerequisite steps should "
                f"redirect to {CheckoutShippingPage.PATH}; landed on "
                f"{shipping.current_url!r} instead"
            )
