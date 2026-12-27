"""Admin authentication — happy path + negative (customer credentials)."""
from __future__ import annotations

import allure
import pytest

from test_data.users import ADMIN
from tests.constants.messages import AuthMessages
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("Admin Authentication")
class TestAdminAuth:
    """Admin sign-in via /admin/login and negative paths."""

    @allure.story("Admin can sign in and see dashboard with counters")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_can_sign_in_and_see_dashboard(self, admin_at_dashboard):
        dashboard = admin_at_dashboard

        with allure.step("Dashboard rendered and navbar shows admin user"):
            assert dashboard.is_page_loaded(), "Admin dashboard did not render"
            assert dashboard.navbar.is_present(), "Admin navbar not visible"
            assert dashboard.navbar.get_signed_in_username() == ADMIN.full_name

        with allure.step("Counters reflect seeded data"):
            # Mock seeds 20 products + 3 users + 1 order.  Assert ranges
            # so re-runs that add data still pass.
            assert dashboard.get_product_count() >= 20, "Expected 20+ seeded products"
            assert dashboard.get_customer_count() >= 2, "Expected 2+ seeded customers"

        with allure.step("The order counter and the order list agree"):
            count = dashboard.get_order_count()
            assert count >= 1, "Expected the seeded order"
            assert len(dashboard.navbar.open_orders().get_visible_order_numbers()) == count

    @allure.story("Admin can sign out back to admin login")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_admin_can_sign_out(self, page, admin_at_dashboard):
        login = AuthWorkflow(page).logout(admin_at_dashboard)
        assert login.is_page_loaded(), "Logout did not land on /admin/login"
        # On /admin/login the admin navbar is NOT rendered — only
        # authenticated admin pages have it.  Verifying it's absent
        # confirms the session is cleared (regression hedge:
        # session-cookie-not-cleared would still show the navbar on a
        # redirect that landed on /admin/login).
        assert not login.navbar.is_present(), \
            "Admin session still active after sign-out (admin navbar still rendered)"

    @allure.story("Customer account is rejected on /admin/login")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_admin_login_rejects_customer_account(self, page, env):
        admin_login = AuthWorkflow(page).open_admin_login(env)
        admin_login.sign_in_expecting_failure(env.user_email, env.user_password)

        with allure.step("Page still /admin/login + danger flash explains rejection"):
            assert admin_login.is_page_loaded(), "Should still be on /admin/login"
            assert admin_login.flash.has_danger(), "Expected a danger flash"
            assert AuthMessages.ADMIN_LOGIN_REJECTS_CUSTOMER in admin_login.flash.get_danger_text()

    @allure.story("Wrong admin password is rejected with danger flash")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_admin_login_rejects_wrong_password(self, page, env):
        admin_login = AuthWorkflow(page).open_admin_login(env)
        admin_login.sign_in_expecting_failure(env.admin_email, "definitely-wrong")

        with allure.step("Page still /admin/login + danger flash"):
            assert admin_login.is_page_loaded()
            assert admin_login.flash.has_danger()
            assert AuthMessages.INVALID_CREDENTIALS in admin_login.flash.get_danger_text()
