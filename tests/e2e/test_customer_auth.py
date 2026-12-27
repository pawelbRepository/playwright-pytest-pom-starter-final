"""Customer authentication — sign in, sign out, register, negatives."""
from __future__ import annotations

import allure
import pytest

from test_data.users import CUSTOMER_JOHN, SeedUser, unique_email
from tests.constants.messages import AuthMessages, RegisterMessages
from workflows.auth_workflow import AuthWorkflow

# Throw-away credentials for the registration happy-path test.  Kept as a
# module constant rather than buried in the test body so a password-policy
# change (e.g. new special-char requirement) is a one-line fix.
_TEST_REGISTER_PASSWORD = "RegPass123!"


@allure.epic("ShopMock")
@allure.feature("Customer Authentication")
class TestCustomerAuth:
    """Customer-facing sign-in, sign-out, and registration."""

    @allure.story("Customer can sign in and see catalog")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_customer_can_sign_in_and_see_catalog(self, page, env):
        catalog = AuthWorkflow(page).login_as_customer(env)

        with allure.step("Catalog page loaded and navbar shows signed-in user"):
            assert catalog.is_page_loaded(), "Catalog page didn't render after login"
            assert catalog.navbar.is_signed_in(), "Navbar still shows anonymous state"
            assert catalog.navbar.get_signed_in_username() == CUSTOMER_JOHN.full_name, (
                f"Expected navbar username '{CUSTOMER_JOHN.full_name}', "
                f"got '{catalog.navbar.get_signed_in_username()}'"
            )

    @allure.story("Customer can sign out and return to login")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_customer_can_sign_out(self, page, env):
        with allure.step("Sign in as customer"):
            catalog = AuthWorkflow(page).login_as_customer(env)
            assert catalog.navbar.is_signed_in()

        with allure.step("Click Sign out → land on /login as anonymous"):
            login = AuthWorkflow(page).logout(catalog)
            assert login.is_page_loaded(), "Logout did not land on /login"
            assert login.navbar.is_anonymous(), (
                "Navbar still shows signed-in state after logout"
            )

    @allure.story("Registration with a fresh email auto-logs the user in")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_customer_can_register_and_be_logged_in(self, page, env):
        fresh_email = unique_email("newcustomer")
        # Build the expected display name through SeedUser.full_name so a
        # change to the "first last" composition logic in the dataclass
        # propagates here automatically.
        new_user = SeedUser(
            email=fresh_email, first_name="Reg", last_name="Tester",
        )

        with allure.step(f"Register new account ({fresh_email})"):
            catalog = AuthWorkflow(page).register_new_customer(
                env,
                email=new_user.email,
                first_name=new_user.first_name,
                last_name=new_user.last_name,
                password=_TEST_REGISTER_PASSWORD,
            )

        with allure.step("Verify auto-login landed on /catalog with new user signed in"):
            assert catalog.is_page_loaded(), "Did not land on /catalog after registration"
            assert catalog.navbar.is_signed_in(), "Registered user is not auto-signed-in"
            assert catalog.navbar.get_signed_in_username() == new_user.full_name
            # Welcome flash is the user-visible confirmation that registration
            # actually went through the success branch (not silently rendered
            # the form again on a validation failure).
            assert catalog.flash.has_success(), "Expected a welcome flash after registration"
            assert RegisterMessages.WELCOME in catalog.flash.get_success_text()

        with allure.step("Sign out and back in with the password that was typed"):
            AuthWorkflow(page).logout(catalog)
            catalog = AuthWorkflow(page).login_with_credentials(
                env, new_user.email, _TEST_REGISTER_PASSWORD,
            )
            assert catalog.navbar.get_signed_in_username() == new_user.full_name

    @allure.story("Duplicate email is rejected with danger flash")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_register_rejects_duplicate_email(self, page, env):
        """Symmetric counterpart to ``test_duplicate_sku_is_rejected`` /
        ``test_duplicate_slug_rejected`` — the SUT's duplicate-email branch
        in ``mock_app/v2/routes/auth.py`` was uncovered until this test.

        Not marked ``destructive`` — the server short-circuits before
        writing to the ``users`` table when the email collides.
        """
        register = AuthWorkflow(page).open_register(env)

        with allure.step(f"Submit /register form with seeded email {CUSTOMER_JOHN.email}"):
            register.fill(
                first_name="Dup",
                last_name="Attempt",
                email=CUSTOMER_JOHN.email,
                password=_TEST_REGISTER_PASSWORD,
            ).submit_expecting_failure()

        with allure.step("Still on /register + danger flash names the duplicate-email reason"):
            assert register.is_page_loaded(), "Should still be on /register"
            assert register.flash.has_danger(), "Expected a danger flash"
            assert RegisterMessages.ACCOUNT_EXISTS in register.flash.get_danger_text()

    @allure.story("Two different passwords create no account")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_register_rejects_different_passwords(self, page, env):
        email = unique_email("mismatch")
        register = AuthWorkflow(page).open_register(env)
        register.fill(
            first_name="Two", last_name="Passwords", email=email,
            password=_TEST_REGISTER_PASSWORD, confirm_password="Different1!",
        ).submit_expecting_failure()

        with allure.step("Nobody can sign in with that address"):
            login = AuthWorkflow(page).open_customer_login(env)
            login.sign_in_expecting_failure(email, _TEST_REGISTER_PASSWORD)
            assert AuthMessages.INVALID_CREDENTIALS in login.flash.get_danger_text()

    @allure.story("Wrong password is rejected with danger flash")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_login_rejects_wrong_password(self, page, env):
        login = AuthWorkflow(page).open_customer_login(env)
        login.sign_in_expecting_failure(env.user_email, "definitely-wrong")

        with allure.step("Page still /login + danger flash with expected message"):
            assert login.is_page_loaded(), "Should still be on /login"
            assert login.flash.has_danger(), "Expected a danger flash message"
            assert AuthMessages.INVALID_CREDENTIALS in login.flash.get_danger_text()

    @allure.story("Admin account is rejected on the customer login form")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_customer_login_rejects_admin_account(
        self, require_admin_credentials, page, env,
    ):
        # This is the only E2E test that reads env.admin_password —
        # test_admin_auth.py signs in with a deliberately wrong one, and the only
        # other reader is a unit test working off a fake Environment, which needs
        # no credential at all.  Hence the lazy gate: in a customer-only run
        # TEST_ADMIN_PASSWORD is unset, env_config leaves ADMIN_PASSWORD empty,
        # and the SUT's DataRequired then re-renders /login with NO flash at all
        # — the assertion below would fail on a configuration problem rather
        # than skip.  See INTENTIONAL_DECISIONS.shared.md (Login-less SUT support).
        login = AuthWorkflow(page).open_customer_login(env)
        login.sign_in_expecting_failure(env.admin_email, env.admin_password)

        with allure.step("Flash explains the admin-on-customer-login rejection"):
            assert login.is_page_loaded()
            assert login.flash.has_any(), "Expected a flash explaining the rejection"
            first = login.flash.get_first_message_text()
            assert AuthMessages.CUSTOMER_LOGIN_REJECTS_ADMIN in first, (
                f"Unexpected flash text: {first!r}"
            )
