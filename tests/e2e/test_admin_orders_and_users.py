"""Admin views — orders list, order detail, users list, cross-role 403."""
from __future__ import annotations

import allure
import pytest

from config.env_model import Environment
from core.types import AppVersion
from test_data.admin_routes import ADMIN_ROUTES, ADMIN_ROUTES_V2
from test_data.users import ADMIN, CUSTOMER_JANE, CUSTOMER_JOHN
from tests.constants.messages import (
    AuthorizationMessages,
    CheckoutMessages,
)
from tests.constants.order_status import ORDER_STATUSES_V2
from tests.constants.user_roles import ROLE_ADMIN, ROLE_CUSTOMER
from utils.text_match import is_token_in_text
from workflows.auth_workflow import AuthWorkflow


def _admin_routes(env: Environment) -> tuple[tuple[str, str], ...]:
    return ADMIN_ROUTES_V2 if env.app_version == AppVersion.V2 else ADMIN_ROUTES


@allure.epic("ShopMock")
@allure.feature("Admin Orders & Users")
class TestAdminOrdersAndUsers:
    """Admin's read-only views over orders and users + cross-role authz."""

    @allure.story("Admin's order list carries orders placed by other accounts")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_sees_all_orders(self, admin_at_dashboard, env):
        """The admin's whole reason for this view: seeing what OTHERS ordered.

        The story used to promise "all customers' orders" while the body only
        checked that every number started with ``ORD-`` — true of a list showing
        the admin's own orders, or one customer's, or a single row.  The claim a
        reader took from the report was not the claim the test made.

        Proving "ALL customers" would need a second customer's order in the
        seed; both versions seed exactly one order, for ``customer@shopmock.io``.
        So this asserts the property the seeded data CAN support and that the
        permission actually rests on: the list contains an order belonging to an
        account that is not the signed-in admin.  ``get_visible_customer_emails``
        was built for exactly this and had no caller until now.
        """
        orders = admin_at_dashboard.navbar.open_orders()

        with allure.step("Orders page non-empty; every number starts with ORD-"):
            assert orders.is_page_loaded()
            assert not orders.is_empty()
            numbers = orders.get_visible_order_numbers()
            # Without this, a drifted row selector yields [] and the all(...)
            # below passes vacuously — a CRITICAL smoke test going green having
            # read zero orders.  is_empty() does not catch it: it looks for the
            # empty-state placeholder, which the server does not render while
            # orders exist.
            assert numbers, "admin orders table should render at least one row"
            assert all(
                n.startswith(CheckoutMessages.ORDER_NUMBER_PREFIX) for n in numbers
            )

        with allure.step("At least one row belongs to a customer, not to the admin"):
            emails = orders.get_visible_customer_emails()
            # One assertion, not two: ``user_email`` and ``admin_email`` differ
            # in every shipped environment, so finding the customer's address
            # here ALREADY witnesses "a row that is not the admin's".  The
            # any(...) that used to follow could only fire after this one had
            # already failed — a second proof in shape only.
            assert env.user_email in emails, (
                f"the admin's order list should carry the seeded customer's order; "
                f"customer emails on screen: {emails}"
            )

    @allure.story("Admin can open a specific order's detail page")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_admin_can_view_order_detail(self, admin_at_dashboard):
        orders = admin_at_dashboard.navbar.open_orders()
        numbers = orders.get_visible_order_numbers()
        assert numbers, "Need at least one order to test detail view"
        target = numbers[0]

        with allure.step(f"Click View for {target}"):
            detail = orders.click_view_for(target)

        with allure.step("Detail page renders with matching number + valid status"):
            assert detail.is_page_loaded()
            assert detail.get_order_number() == target
            # V2 statuses cover all known terminal states (incl. CANCELLED
            # produced by test_v2_order_status_transitions on shared DB).
            assert detail.get_status() in ORDER_STATUSES_V2

    @allure.story("Admin's user list contains seeded users with correct roles")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_sees_seeded_users(self, admin_at_dashboard):
        users = admin_at_dashboard.navbar.open_users()

        with allure.step("All seeded emails present in the list"):
            assert users.is_page_loaded()
            emails = users.get_visible_emails()
            assert ADMIN.email in emails
            assert CUSTOMER_JOHN.email in emails
            assert CUSTOMER_JANE.email in emails

        with allure.step("Roles correctly distinguish admin from customer"):
            assert users.get_role_for(ADMIN.email) == ROLE_ADMIN
            assert users.get_role_for(CUSTOMER_JOHN.email) == ROLE_CUSTOMER

    @allure.story("Customer hitting any admin route gets 403")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_customer_blocked_from_every_admin_route(self, page, env):
        with allure.step("Sign in as a regular customer"):
            navbar = AuthWorkflow(page).login_as_customer(env).navbar

        with allure.step("Every admin route answers 403"):
            base = env.app_url.rstrip("/")
            statuses = {
                f"{method} {path}": navbar.request_status(method, f"{base}{path}")
                for method, path in _admin_routes(env)
            }
            opened = {route: status for route, status in statuses.items() if status != 403}
            assert not opened, f"admin routes that do not refuse a customer: {opened}"

        with allure.step("In the browser: the Forbidden page"):
            page.goto(f"{base}/admin/products")
            assert is_token_in_text(page.content(), AuthorizationMessages.FORBIDDEN_PAGE), (
                f"Expected 403 page, got URL {page.url!r}"
            )

    @allure.story("Anonymous visitor hitting any admin route is sent to sign in")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_anonymous_visitor_blocked_from_every_admin_page(self, page, env):
        navbar = AuthWorkflow(page).open_customer_login(env).navbar
        base = env.app_url.rstrip("/")
        statuses = {
            path: navbar.request_status(method, f"{base}{path}")
            for method, path in _admin_routes(env) if method == "GET"
        }
        opened = {path: status for path, status in statuses.items() if status != 302}
        assert not opened, f"admin pages that do not redirect an anonymous visitor: {opened}"
