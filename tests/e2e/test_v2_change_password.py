"""v2-only: customer can change their own password."""
from __future__ import annotations

import allure
import pytest

from test_data.users import unique_email
from tests.constants.messages import (
    ChangePasswordMessages,
    RegisterMessages,
)
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("v2: Customer Account — Change Password")
@pytest.mark.v2
@allure.tag("v2")
class TestV2ChangePassword:
    """Change password page (v2-only)."""

    @allure.story("Customer can change password — new one works on next login")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.parallel_safe
    def test_can_change_password_and_login_with_new(self, page, v2_env):
        """Uses a freshly-registered throw-away account to avoid corrupting
        the primary customer's password if anything fails mid-test."""
        fresh_email = unique_email("pwchange")
        original_pw = "OrigPw1!"
        new_pw = "NewPw1!"

        with allure.step(f"Register fresh customer {fresh_email}"):
            catalog = AuthWorkflow(page).register_new_customer(
                v2_env,
                email=fresh_email,
                first_name="PW",
                last_name="Test",
                password=original_pw,
            )
            assert catalog.is_page_loaded()

        with allure.step("Open Change password from user menu"):
            change_pw = catalog.navbar.open_change_password()
            assert change_pw.is_page_loaded()

        with allure.step(f"Submit current={original_pw!r} → new={new_pw!r}"):
            profile = change_pw.fill(
                current_password=original_pw,
                new_password=new_pw,
            ).click_submit()
            assert profile.is_page_loaded()
            assert profile.flash.has_success()
            assert ChangePasswordMessages.SUCCESS in profile.flash.get_success_text()

        with allure.step("Sign out and sign in with the NEW password"):
            AuthWorkflow(page).logout(profile)
            new_catalog = AuthWorkflow(page).login_with_credentials(
                v2_env, fresh_email, new_pw,
            )
            assert new_catalog.is_page_loaded()
            assert new_catalog.navbar.is_signed_in()

    @allure.story("Wrong current password is rejected")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_wrong_current_password_rejected(self, page, v2_env):
        catalog = AuthWorkflow(page).login_as_customer(v2_env)
        change_pw = catalog.navbar.open_change_password()

        # The new password is the customer's CURRENT one, on purpose.  This test
        # runs against the shared seeded account (unlike its two throw-away
        # siblings) because the rejection it hunts happens before any account
        # exists to throw away — and the single thing standing between it and a
        # rewritten password is ``if not check_password(...)`` in
        # ``mock_app/v2/routes/account.py``, i.e. exactly the guard under test.
        # An arbitrary value here means the day that guard regresses, the shared
        # customer's password is rewritten in the persistent v2 DB and every
        # later customer test (login, cart, checkout, wishlist, reviews) fails to
        # sign in until someone resets it by hand.  Passing the same value makes
        # a regressed guard a no-op write: the test still goes red on the missing
        # flash, and the blast radius stays at this test.  The form has no
        # "must differ" validator, so this is a legitimate submission.
        change_pw.fill(
            current_password="DEFINITELY-WRONG",
            new_password=v2_env.user_password,
        ).click_submit_expecting_failure()

        assert change_pw.is_page_loaded()
        assert change_pw.flash.has_danger()
        assert (
            ChangePasswordMessages.CURRENT_INCORRECT
            in change_pw.flash.get_danger_text()
        )

    @allure.story("Mismatched new + confirm passwords show form error")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_mismatched_new_passwords_rejected(self, page, v2_env):
        """Uses a throw-away account, like its sibling above.

        The negative path submits a VALID current password — so on the day the
        ``EqualTo`` validator regresses (the exact defect this test hunts) the
        change would actually commit.  Against the shared seeded customer that
        writes a new password into the persistent v2 DB and locks every other
        customer test out until someone resets it by hand.  A throw-away
        account keeps the blast radius at one row.
        """
        fresh_email = unique_email("pwmismatch")
        original_pw = "OrigPw1!"

        with allure.step(f"Register fresh customer {fresh_email}"):
            catalog = AuthWorkflow(page).register_new_customer(
                v2_env,
                email=fresh_email,
                first_name="PW",
                last_name="Mismatch",
                password=original_pw,
            )
        change_pw = catalog.navbar.open_change_password()

        change_pw.fill(
            current_password=original_pw,
            new_password="NewPassword1!",
            confirm_new_password="MISMATCH-1!",
        ).click_submit_expecting_failure()

        assert change_pw.is_page_loaded()
        # Form-level WTForms error rendered as <div class="form-text text-danger">
        # under the confirm_new_password field — scoped to the form so we
        # don't match accidental text-danger elsewhere on the page.
        errors = change_pw.get_form_error_texts()
        assert any(RegisterMessages.PASSWORD_MISMATCH in t for t in errors), (
            f"Expected password-mismatch error among form-text errors, got: {errors!r}"
        )

        # Side-effect check: with mismatched confirm, the password must
        # NOT have been changed.  Sign out + sign back in with the original
        # password — succeeds only if the change was correctly rejected.
        AuthWorkflow(page).logout(change_pw)
        relog = AuthWorkflow(page).login_with_credentials(
            v2_env, fresh_email, original_pw,
        )
        assert relog.is_page_loaded(), (
            "Original password should still work after rejected change."
        )
