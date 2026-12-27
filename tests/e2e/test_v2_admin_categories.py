"""v2-only: admin category CRUD."""
from __future__ import annotations

import allure
import pytest

from test_data.categories import (
    CATEGORY_ELECTRONICS,
    CATEGORY_OFFICE,
    unique_slug,
)
from tests.constants.messages import AdminCategoryMessages


@allure.epic("ShopMock")
@allure.feature("v2: Admin Categories")
@pytest.mark.v2
@allure.tag("v2")
class TestV2AdminCategories:
    """Admin category list + form (v2-only)."""

    @allure.story("Admin can open categories list (seeded categories visible)")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_can_open_categories_list(self, v2_env, admin_at_dashboard):
        categories = admin_at_dashboard.navbar.open_categories()

        assert categories.is_page_loaded()
        # v2 seed has 5 categories: electronics, office, travel, lifestyle, stationery
        assert categories.has_category(CATEGORY_ELECTRONICS)
        assert categories.has_category(CATEGORY_OFFICE)

    @allure.story("Admin can create a category")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.parallel_safe
    def test_admin_can_create_category(self, request, v2_env, admin_at_dashboard):
        """Create + verify, with idempotent cleanup in a finalizer."""
        slug = unique_slug("create")
        categories = admin_at_dashboard.navbar.open_categories()

        def delete_the_category() -> None:
            with allure.step("Cleanup: delete created category (idempotent)"):
                categories.navigate_to_and_wait(v2_env.app_url)
                if categories.has_category(slug):
                    categories.click_delete_for(slug)
        request.addfinalizer(delete_the_category)

        with allure.step(f"Create category slug={slug}"):
            form = categories.click_new()
            categories = form.fill(slug=slug, name="Created Test Cat").click_save()

        with allure.step("Verify in list + success flash"):
            assert categories.flash.has_success()
            assert categories.has_category(slug)
            assert categories.get_row_name(slug) == "Created Test Cat"

    @allure.story("Admin can edit a category's name")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_admin_can_edit_category(self, request, v2_env, admin_at_dashboard):
        """Create + edit + verify, with idempotent cleanup in a finalizer."""
        slug = unique_slug("edit")
        categories = admin_at_dashboard.navbar.open_categories()

        def delete_the_category() -> None:
            with allure.step("Cleanup: delete edited category (idempotent)"):
                categories.navigate_to_and_wait(v2_env.app_url)
                if categories.has_category(slug):
                    categories.click_delete_for(slug)
        request.addfinalizer(delete_the_category)

        with allure.step("Set up: create category to edit"):
            form = categories.click_new()
            categories = form.fill(slug=slug, name="Before Edit").click_save()

        with allure.step("Edit name (slug stays the same)"):
            form = categories.click_edit_for(slug)
            categories = form.fill(slug=slug, name="After Edit").click_save()

        with allure.step("Verify edit reflected"):
            assert categories.has_category(slug)
            assert categories.get_row_name(slug) == "After Edit"

    @allure.story("Admin can delete a category")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_admin_can_delete_category(self, request, v2_env, admin_at_dashboard):
        """Symmetric counterpart to test_admin_can_delete_product — the
        DELETE leg of CRUD was missing as a dedicated scenario (it was
        only happening implicitly as cleanup of other tests).  This test
        exercises create → delete explicitly and asserts the row
        disappears from the list."""
        slug = unique_slug("delete")
        categories = admin_at_dashboard.navbar.open_categories()

        def delete_the_category() -> None:
            # Should already be deleted — this catches a click_delete_for
            # that failed mid-way.
            with allure.step("Cleanup: ensure the test category is gone (idempotent)"):
                categories.navigate_to_and_wait(v2_env.app_url)
                if categories.has_category(slug):
                    categories.click_delete_for(slug)
        request.addfinalizer(delete_the_category)

        with allure.step("Set up: create a category to delete"):
            form = categories.click_new()
            categories = form.fill(slug=slug, name="To Be Deleted").click_save()
            assert categories.has_category(slug)

        with allure.step("Delete and verify the row is gone"):
            categories.click_delete_for(slug)
            assert not categories.has_category(slug), (
                f"Deleted slug {slug!r} should be gone from the list"
            )

    @allure.story("Duplicate slug is rejected with danger flash")
    @allure.severity(allure.severity_level.MINOR)
    @pytest.mark.regression
    def test_duplicate_slug_rejected(self, v2_env, admin_at_dashboard):
        # Seeded slug — duplicate attempt should be rejected.
        categories = admin_at_dashboard.navbar.open_categories()

        with allure.step(f"Attempt to create category with seeded slug={CATEGORY_ELECTRONICS!r}"):
            form = categories.click_new()
            form.fill(slug=CATEGORY_ELECTRONICS, name="Dup attempt").click_save_expecting_failure()

            assert form.is_page_loaded()
            assert form.flash.has_danger()
            assert AdminCategoryMessages.SLUG_ALREADY_EXISTS in form.flash.get_danger_text()
