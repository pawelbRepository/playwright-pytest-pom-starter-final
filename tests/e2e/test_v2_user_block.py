"""v2-only: admin can block/unblock customers, blocked users can't log in."""
from __future__ import annotations

import allure
import pytest

from test_data.users import CUSTOMER_JANE
from tests.constants.messages import AuthMessages
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("v2: Admin User Block")
@pytest.mark.v2
@pytest.mark.destructive
@allure.tag("v2")
class TestV2UserBlock:
    """v2 admin block/unblock customer lifecycle."""

    @allure.story("Admin can block a customer and unblock them")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_can_toggle_block_for_customer(self, v2_env, admin_at_dashboard):
        """Toggle Jane block → assert blocked → restore baseline.

        The cleanup that *restores Jane to Active* lives in ``finally``
        — without it, a failing block-assertion would leave Jane
        permanently blocked and cascade-fail every downstream test that
        signs in as Jane (test_v2_reviews seeded reviews, test_account
        cross-customer ACL, etc.).

        Defensive pre-test cleanup: when an earlier rerun crashed mid-test
        (e.g. a flaky click or timeout after toggling but before unblock),
        Jane lands in this run already blocked.  Reset
        her to active before the body so the "should start active"
        assertion isn't poisoned by leftover state.
        """
        users = admin_at_dashboard.navbar.open_users()

        # Pre-test defensive reset (idempotent — no-op if already active).
        if users.is_blocked(CUSTOMER_JANE.email):
            users.toggle_block_for(CUSTOMER_JANE.email)

        try:
            with allure.step(f"Block {CUSTOMER_JANE.email}"):
                assert users.is_active(CUSTOMER_JANE.email), "Jane should start active"
                users.toggle_block_for(CUSTOMER_JANE.email)
                assert users.is_blocked(CUSTOMER_JANE.email)
        finally:
            with allure.step(f"Cleanup: unblock {CUSTOMER_JANE.email} to restore baseline"):
                if users.is_blocked(CUSTOMER_JANE.email):
                    users.toggle_block_for(CUSTOMER_JANE.email)
                assert users.is_active(CUSTOMER_JANE.email)

    @allure.story("Blocked customer cannot log in")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.regression
    def test_blocked_customer_cannot_log_in(
        self, require_admin_credentials, page, v2_env,
    ):
        """Block Jane, verify login is rejected, restore baseline in ``finally``.

        The ``try:`` deliberately covers the **block step too** — without it,
        a failure in ``toggle_block_for`` / ``is_blocked`` / ``logout`` would
        leave Jane permanently blocked and cascade-fail every downstream
        test using ``CUSTOMER_JANE`` (reviews, cross-customer ACL, etc.).
        The ``blocked`` flag avoids paying a cleanup login when no block
        was actually applied.
        """
        blocked = False

        try:
            with allure.step(f"Admin blocks {CUSTOMER_JANE.email}"):
                dashboard = AuthWorkflow(page).login_as_admin(v2_env)
                users = dashboard.navbar.open_users()
                # Pre-test defensive: when a prior crashed rerun left
                # Jane blocked, the toggle below would *un*block her.
                # Reset to active first to keep the toggle semantically
                # meaningful (we want this test to actually block).
                if users.is_blocked(CUSTOMER_JANE.email):
                    users.toggle_block_for(CUSTOMER_JANE.email)
                users.toggle_block_for(CUSTOMER_JANE.email)
                blocked = True  # toggle completed — finally MUST run unblock
                assert users.is_blocked(CUSTOMER_JANE.email)
                AuthWorkflow(page).logout(users)

            with allure.step("Jane tries to sign in → rejected"):
                login = AuthWorkflow(page).open_customer_login(v2_env)
                login.sign_in_expecting_failure(
                    CUSTOMER_JANE.email, v2_env.user_password,
                )
                assert login.is_page_loaded(), "Should still be on /login"
                assert login.flash.has_danger()
                first = login.flash.get_first_message_text().lower()
                assert AuthMessages.USER_BLOCKED in first, (
                    f"Blocked user should see lockout message, got: {first!r}"
                )
        finally:
            if blocked:
                with allure.step(f"Cleanup: unblock {CUSTOMER_JANE.email}"):
                    dashboard = AuthWorkflow(page).login_as_admin(v2_env)
                    users = dashboard.navbar.open_users()
                    if users.is_blocked(CUSTOMER_JANE.email):
                        users.toggle_block_for(CUSTOMER_JANE.email)
                    assert users.is_active(CUSTOMER_JANE.email)
