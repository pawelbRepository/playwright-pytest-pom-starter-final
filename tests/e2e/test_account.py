"""Customer account — profile edit, orders history, cross-customer ACL."""
from __future__ import annotations

from decimal import Decimal

import allure
import pytest

from test_data.products import SKU_NOTEBOOK_A5
from test_data.users import CUSTOMER_JANE, CUSTOMER_JOHN
from tests.constants.messages import (
    AuthorizationMessages,
    CheckoutMessages,
    ProfileMessages,
)
from tests.constants.order_status import ORDER_STATUSES_V2
from utils.text_match import is_token_in_text
from workflows.auth_workflow import AuthWorkflow
from workflows.catalog_workflow import CatalogWorkflow
from workflows.checkout_workflow import CheckoutWorkflow


@allure.epic("ShopMock")
@allure.feature("Customer Account")
class TestCustomerAccount:
    """Profile, order history, and cross-customer ACL."""

    @allure.story("Customer can edit profile and changes persist")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.destructive
    def test_customer_can_edit_profile(self, request, page, env):
        """Edit name → assert persisted → restore.

        A finalizer restores the name so a failed persistence check
        doesn't leave John with "EditedFirst/EditedLast" — that would
        cascade-fail every downstream test asserting against
        ``CUSTOMER_JOHN.full_name`` (e.g. test_customer_auth signed-in
        username assertion).
        """
        catalog = AuthWorkflow(page).login_as_customer(env)
        profile = catalog.navbar.open_profile()

        with allure.step("Verify email is read-only and matches seeded customer"):
            assert profile.get_email_readonly() == CUSTOMER_JOHN.email

        # PRE-TEST defensive reset (IND: cleanup + pre-test reset) — hard-set to
        # canonical baseline BEFORE editing, so a crashed prior run that left John
        # as "EditedFirst/EditedLast" doesn't poison this run.
        profile.set_first_name(CUSTOMER_JOHN.first_name).set_last_name(CUSTOMER_JOHN.last_name).click_save()

        def restore_johns_name() -> None:
            with allure.step("Cleanup: restore canonical first/last to avoid cross-test pollution"):
                # Restore to the CONSTANT, not to values read back after the
                # pre-test reset above.  That read was a round-trip, not a capture:
                # on the happy path it only echoed what the reset had just written,
                # and in the one scenario the reset exists for (a crashed prior run
                # left John as "EditedFirst/EditedLast") a reset that silently
                # failed to commit would have it capture the POISONED names — and
                # this cleanup would then faithfully restore the poison,
                # cascade-failing every downstream test that asserts against
                # CUSTOMER_JOHN.full_name.  The seed constant is the only
                # known-good source for what John must be left as.
                profile.set_first_name(CUSTOMER_JOHN.first_name).set_last_name(CUSTOMER_JOHN.last_name).click_save()
                # Defensive: confirm restore succeeded so any later test
                # reading CUSTOMER_JOHN.full_name finds the seeded value.
                assert profile.get_first_name_value() == CUSTOMER_JOHN.first_name
                assert profile.get_last_name_value() == CUSTOMER_JOHN.last_name
        request.addfinalizer(restore_johns_name)

        with allure.step("Edit and save"):
            profile.set_first_name("EditedFirst").set_last_name("EditedLast").click_save()
            assert profile.flash.has_success()
            assert ProfileMessages.PROFILE_UPDATED in profile.flash.get_success_text()

        with allure.step("Server-rendered form reflects DB after redirect"):
            assert profile.get_first_name_value() == "EditedFirst"
            assert profile.get_last_name_value() == "EditedLast"

    @allure.story("Customer's order history lists at least the seeded order, and is scoped to that customer")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_orders_list_shows_seeded_order(self, page, env):
        catalog = AuthWorkflow(page).login_as_customer(env)
        orders = catalog.navbar.open_orders()

        with allure.step("Orders page non-empty, every number prefixed with ORD-"):
            assert orders.is_page_loaded()
            assert not orders.is_empty()
            numbers = orders.get_visible_order_numbers()
            # Same vacuous-all() hedge its admin twin carries
            # (test_admin_orders_and_users.py): a drifted row selector returns []
            # and the all(...) below is trivially True, so the test goes green
            # having read zero orders.  is_empty() does NOT cover it — that looks
            # for the empty-state placeholder, which the server does not render
            # while orders exist, so both assertions pass while the page object
            # sees nothing.
            assert numbers, "customer orders table should render at least one row"
            assert all(
                n.startswith(CheckoutMessages.ORDER_NUMBER_PREFIX) for n in numbers
            )

        with allure.step("Scoping: opened order belongs to John, not another customer"):
            # Regression hedge: an ``account.orders`` query that accidentally
            # drops the ``filter_by(user_id=current_user.id)`` clause (and
            # returns Order.query.all()) would still pass the prefix check
            # above.  The seeded order + DEFAULT_SHIPPING used by every
            # checkout test both encode John's full name in shipping —
            # whoever's order surfaces first MUST belong to John when we
            # are logged in as John.
            detail = orders.click_view_first()
            assert detail.is_page_loaded()
            assert CUSTOMER_JOHN.full_name in detail.get_shipping_text(), (
                f"Expected the first order to belong to John "
                f"({CUSTOMER_JOHN.full_name!r}) — shipping text was "
                f"{detail.get_shipping_text()!r}.  This signals a broken "
                f"per-user scoping query in account.orders."
            )

    @allure.story("The orders CSV export lists exactly the orders the history table shows")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_orders_csv_export_matches_the_order_history(self, page, env):
        """Read-only: an export changes nothing, so no axis-2 marker.

        The CSV is read over the session from the download's URL — the browser
        itself never writes it (``FW_ACCEPT_DOWNLOADS`` is off) — and compared
        with the table on the page: two independent renderings of the same
        orders, so a dropped row, a reordering or a wrong total on either side
        is caught.
        """
        catalog = AuthWorkflow(page).login_as_customer(env)
        orders = catalog.navbar.open_orders()
        table = orders.get_order_totals()
        assert table, "the seeded order should give John at least one row to export"

        with allure.step("Export CSV and compare it with the table"):
            export = orders.export_csv()
            assert export.header == ["Order #", "Date", "Items", "Total", "Status"]
            assert [row["Order #"] for row in export.rows] == list(table)
            assert {row["Order #"]: Decimal(row["Total"]) for row in export.rows} == table

    @allure.story("Customer can open detail of one of their own orders")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_customer_can_view_own_order_detail(self, page, env):
        catalog = AuthWorkflow(page).login_as_customer(env)
        orders = catalog.navbar.open_orders()
        assert not orders.is_empty()
        # Capture the row we are about to click, so the detail assertion can
        # discriminate.  Without it this test cannot fail on a SUT regression:
        # the ORD- prefix is already pinned for every row by the sibling that
        # runs before it, and ``in ORDER_STATUSES_V2`` enumerates every status
        # the flow can produce.  The admin twin
        # (test_admin_orders_and_users.py::test_admin_can_view_order_detail)
        # already asserts this row-to-detail correspondence.
        #
        # Read the list, THEN subscript it: ``is_empty()`` above is a count()
        # snapshot with no wait, so it cannot carry the weight of a bare ``[0]``
        # — an unpainted or genuinely empty table would raise IndexError instead
        # of failing with a message. ``get_visible_order_numbers`` settles the
        # view itself and returns [] on the empty branch.
        numbers = orders.get_visible_order_numbers()
        assert numbers, "the customer's orders table should carry the seeded order"
        target = numbers[0]

        detail = orders.click_view_first()

        with allure.step(f"Order detail page loaded and shows {target}"):
            assert detail.is_page_loaded()
            assert detail.get_order_number() == target, (
                "the detail page shows a different order than the row clicked"
            )
            # Both v1 and v2 statuses accepted — v2 may have CANCELLED orders
            # produced by test_v2_order_status_transitions running before us.
            assert detail.get_status() in ORDER_STATUSES_V2

    @allure.testcase("SM-TC-001")
    @allure.story("Newly placed order shows up in /account/orders")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.destructive
    def test_new_order_appears_in_history_after_checkout(self, page, customer_with_empty_cart):
        catalog = customer_with_empty_cart

        with allure.step("Place a one-item order"):
            cart = CatalogWorkflow(page).add_to_cart_and_view_cart(
                catalog, SKU_NOTEBOOK_A5, quantity=1,
            )
            confirmation = CheckoutWorkflow(page).complete_checkout(cart)
            new_order_number = confirmation.get_order_number()

        with allure.step("Verify the new ORD-##### appears in /account/orders"):
            orders = confirmation.click_view_orders()
            assert orders.is_page_loaded()
            assert new_order_number in orders.get_visible_order_numbers()

    @allure.testcase("SM-TC-004")
    @allure.story("Customer cannot read another customer's order — 403")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_customer_cannot_view_another_customers_order(self, page, env):
        with allure.step("Sign in as John, open an order, capture the URL"):
            john_catalog = AuthWorkflow(page).login_as_customer(env)
            john_orders = john_catalog.navbar.open_orders()
            assert not john_orders.is_empty(), "John should have at least the seeded order"
            john_detail = john_orders.click_view_first()
            forbidden_url = page.url
            assert "/account/orders/" in forbidden_url

        with allure.step("Logout and sign in as Jane (sync on landed catalog)"):
            AuthWorkflow(page).logout(john_detail)
            # Jane signs in with ``env.user_password`` — i.e. TEST_PASSWORD,
            # the SAME secret as John.  The seeded fixtures give both customers
            # one password on purpose, so the environment carries one variable
            # instead of one per seeded user.  There is no per-user password
            # field: ``Environment`` has one ``user_password``, fed from the
            # TEST_PASSWORD env var (``environments.json`` holds a placeholder,
            # and keys it does not know are dropped).  An adopter whose second
            # account has its own password adds a field to the ``Environment``
            # dataclass, reads it in ``from_dict``, and feeds it from a new env
            # var — NOT a ``Settings`` field: ``Settings`` is the ``FW_*``
            # namespace, which carries SUT-shaped config rather than per-account
            # test credentials.  (Its one secret, ``client_cert_passphrase``, is
            # an infrastructure credential, not a login.)
            jane_catalog = AuthWorkflow(page).login_with_credentials(
                env, CUSTOMER_JANE.email, env.user_password,
            )
            assert jane_catalog.is_page_loaded(), (
                f"Jane login didn't land on /catalog (URL: {page.url!r}). "
                "On --env=shopmock_v2 the most likely cause is that Jane is "
                "still BLOCKED from a crashed run of test_v2_user_block.py "
                "(blocking is a v2-only feature) — unblock her in the admin "
                "user list, or re-run that module, which resets her "
                "defensively before it starts."
            )
            assert jane_catalog.navbar.is_signed_in(), (
                f"Jane is not signed in after login (URL: {page.url!r})"
            )
            assert jane_catalog.navbar.get_signed_in_username() == CUSTOMER_JANE.full_name, (
                f"Wrong user signed in: {jane_catalog.navbar.get_signed_in_username()!r}"
            )

        with allure.step("Direct navigation to John's order URL → 403 page"):
            page.goto(forbidden_url)
            content = page.content()
            # Token-bounded match guards against a hypothetical 'ForbiddenRoom'
            # substring collision in some other page chrome.
            assert is_token_in_text(content, AuthorizationMessages.FORBIDDEN_PAGE), (
                f"Expected 403 Forbidden page, got URL {page.url!r}\n"
                f"Page source preview: {content[:500]!r}"
            )
