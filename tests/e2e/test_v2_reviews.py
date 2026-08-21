"""v2-only: product reviews — list, already-reviewed marker, submit."""
from __future__ import annotations

import allure
import pytest

from test_data.products import (
    SKU_MECHANICAL_KEYBOARD,
    SKU_WIRELESS_MOUSE,
)
from test_data.users import CUSTOMER_JANE, unique_email
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("v2: Product Reviews")
@pytest.mark.v2
@allure.tag("v2")
class TestV2Reviews:
    """Product review section (v2-only)."""

    @allure.story("Seeded reviews are visible on the product page")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_seeded_reviews_are_visible(self, page, v2_env):
        """SKU-001 has 2 seeded reviews (jane + customer).  Both seeded
        users have reviewed it, so whoever signs in sees the
        "already-reviewed" placeholder — the signed-in user is irrelevant
        here: this test asserts only the count of rendered review cards.
        """
        catalog = AuthWorkflow(page).login_with_credentials(
            v2_env, CUSTOMER_JANE.email, v2_env.user_password,
        )
        # Jane is the ONE seeded account test_v2_user_block.py blocks and
        # unblocks.  If a previous run crashed between those two toggles she is
        # still blocked, this sign-in silently stays on /login, and the failure
        # then surfaces further down — on ``has_reviews()`` or on the exact
        # review-count assertion — pointing at the review seed rather than at the
        # leftover block.  Assert the landing so the diagnosis matches the cause.
        assert catalog.is_page_loaded(), (
            f"{CUSTOMER_JANE.email} did not reach the catalog — she may be left "
            f"blocked by an interrupted test_v2_user_block run"
        )
        product = catalog.open_product_by_sku(SKU_WIRELESS_MOUSE)

        assert product.is_page_loaded()
        assert product.has_reviews(), "Expected reviews section visible for seeded SKU-001"
        # SKU-001 is seeded with exactly 2 reviews (jane + customer); assert the
        # exact count so a dropped per-product filter or a lost seed row fails
        # the test instead of slipping past a weaker ">= 1".
        assert product.get_review_count() == 2

    @allure.story("'Already reviewed' marker shown when user reviewed before")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_already_reviewed_marker_shown(self, page, v2_env):
        # John (customer@) has a seeded review on SKU-001.
        catalog = AuthWorkflow(page).login_as_customer(v2_env)
        product = catalog.open_product_by_sku(SKU_WIRELESS_MOUSE)
        assert product.has_already_reviewed(), (
            "Customer who reviewed SKU-001 in the seed should see the marker"
        )

    @allure.story("Customer can submit a review for a not-yet-reviewed product")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.parallel_safe
    def test_customer_can_submit_review(self, page, v2_env):
        """Registers a throw-away reviewer so the submit path runs EVERY time.

        The previous shape signed in the shared seeded customer and branched
        on ``has_already_reviewed()``.  The SUT exposes no way to delete a
        review and the v2 DB persists between runs, so from the second run
        onwards this took the already-reviewed branch, where the assertion
        merely restated the condition the ``if`` had just tested — a CRITICAL
        smoke story that exercised no POST at all.  A freshly-registered
        account has no reviews by construction, so the submit path is always
        the one under test.

        ``parallel_safe``: the only mutated entities are the throw-away
        account and its own review row; no other test writes reviews for
        ``SKU_MECHANICAL_KEYBOARD``.
        """
        fresh_email = unique_email("reviewer")

        with allure.step(f"Register fresh customer {fresh_email}"):
            catalog = AuthWorkflow(page).register_new_customer(
                v2_env,
                email=fresh_email,
                first_name="Rev",
                last_name="Test",
                password="RevPw1!",
            )
            assert catalog.is_page_loaded()

        product = catalog.open_product_by_sku(SKU_MECHANICAL_KEYBOARD)
        assert not product.has_already_reviewed(), (
            f"Freshly-registered {fresh_email} must not carry a review for "
            f"{SKU_MECHANICAL_KEYBOARD} — check the per-user review filter"
        )
        count_before = product.get_review_count()

        with allure.step("Submit the review"):
            product.submit_review(
                rating=5,
                title="Solid keyboard",
                body="Tactile, quiet enough, RGB looks good.",
            )

        assert product.has_already_reviewed(), (
            "Already-reviewed marker must appear after a successful submit"
        )
        assert product.get_review_count() == count_before + 1
