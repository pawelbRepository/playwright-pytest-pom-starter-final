"""Admin product CRUD — create, edit, delete, duplicate-SKU rejection."""
from __future__ import annotations

from decimal import Decimal

import allure
import pytest

from test_data.products import (
    SKU_WIRELESS_MOUSE,
    unique_sku,
)
from tests.constants.messages import AdminProductMessages
from tests.constants.user_roles import PRODUCT_STATUS_ACTIVE
from workflows.admin_workflow import AdminWorkflow
from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("Admin Product Management")
class TestAdminProducts:
    """Product CRUD from the admin panel + SKU uniqueness rule."""

    @allure.story("Admin can open the products list and see seeded products")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_admin_can_open_products_list(self, admin_at_dashboard):
        products = admin_at_dashboard.navbar.open_products()

        with allure.step("Products page rendered with seeded SKU-001 visible"):
            assert products.is_page_loaded()
            assert not products.is_empty()
            assert products.has_product(SKU_WIRELESS_MOUSE), (
                "Seeded SKU-001 should be visible in admin products list"
            )

    @allure.story("Admin can create a new product with unique SKU")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.parallel_safe
    def test_admin_can_create_product(self, request, page, env, admin_at_dashboard):
        """Create + verify, with idempotent cleanup in a finalizer.

        Without it, a failed assertion in the verify block leaves a
        ``CREATE-…`` SKU in the seed DB — builds up admin-products list
        bloat across runs.
        """
        new_sku = unique_sku("CREATE")
        products = admin_at_dashboard.navbar.open_products()

        def delete_the_product() -> None:
            with allure.step("Cleanup: delete the test product (idempotent)"):
                products.navigate_to_and_wait(env.app_url)
                if products.has_product(new_sku):
                    AdminWorkflow(page).delete_product(products, sku=new_sku)
        request.addfinalizer(delete_the_product)

        with allure.step(f"Create product with SKU {new_sku}"):
            products = AdminWorkflow(page).create_product(
                products,
                sku=new_sku,
                name="Created by Test",
                description="E2E-created product",
                price=Decimal("12.34"),
                stock=7,
            )

        with allure.step("Success flash + product visible with expected fields"):
            assert products.is_page_loaded()
            assert products.flash.has_success()
            assert products.has_product(new_sku)
            assert products.get_row_name(new_sku) == "Created by Test"
            assert products.get_row_price(new_sku) == Decimal("12.34")
            assert products.get_row_stock(new_sku) == 7
            assert products.get_row_status(new_sku) == PRODUCT_STATUS_ACTIVE

    @allure.story("Admin can edit an existing product's name + price")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_admin_can_edit_product(self, request, page, env, admin_at_dashboard):
        """Create + edit + verify, with cleanup in a finalizer."""
        sku = unique_sku("EDIT")
        products = admin_at_dashboard.navbar.open_products()

        def delete_the_product() -> None:
            with allure.step("Cleanup: delete the test product (idempotent)"):
                products.navigate_to_and_wait(env.app_url)
                if products.has_product(sku):
                    AdminWorkflow(page).delete_product(products, sku=sku)
        request.addfinalizer(delete_the_product)

        with allure.step("Set up: create a product to edit"):
            products = AdminWorkflow(page).create_product(
                products, sku=sku, name="Before Edit", price=Decimal("1.00"), stock=3,
                description="Not edited",
            )

        with allure.step("Apply edits: name + price"):
            products = AdminWorkflow(page).edit_product(
                products, sku=sku, new_name="After Edit", new_price=Decimal("99.99"),
            )

        with allure.step("Verify edits reflected in the list row"):
            assert products.flash.has_success()
            assert products.get_row_name(sku) == "After Edit"
            assert products.get_row_price(sku) == Decimal("99.99")

        with allure.step("What was not edited is still there"):
            assert products.get_row_stock(sku) == 3
            assert products.click_edit_for(sku).get_description() == "Not edited"

    @allure.story("Admin can delete a product")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    @pytest.mark.parallel_safe
    def test_admin_can_delete_product(self, request, page, env, admin_at_dashboard):
        """Create + delete, with idempotent cleanup in a finalizer.

        Symmetric with the sibling create/edit tests in this file: if
        the delete step itself raises (a flaky click on a table that
        re-rendered after the flash dismissed), the ``DELETE-…`` SKU
        would leak into the admin products list without it.  The delete
        IS the body, but the cleanup hedges against the delete being the
        failure mode.
        """
        sku = unique_sku("DELETE")
        products = admin_at_dashboard.navbar.open_products()

        def delete_the_product() -> None:
            with allure.step("Cleanup: ensure the test product is gone (idempotent)"):
                products.navigate_to_and_wait(env.app_url)
                if products.has_product(sku):
                    AdminWorkflow(page).delete_product(products, sku=sku)
        request.addfinalizer(delete_the_product)

        with allure.step("Set up: create a product to delete"):
            products = AdminWorkflow(page).create_product(
                products, sku=sku, name="To Be Deleted", price=Decimal("5.00"), stock=1,
            )
            assert products.has_product(sku)

        with allure.step("Delete and verify the row is gone + flash present"):
            products = AdminWorkflow(page).delete_product(products, sku=sku)
            # ``has_any`` already covers ``has_info`` (info is a subtype of
            # "any flash") — keep just ``has_any`` for the assertion.
            assert products.flash.has_any(), "Expected a flash message after delete"
            assert not products.has_product(sku), "Deleted SKU should be gone from the list"

    @allure.story("Duplicate SKU is rejected with danger flash")
    @allure.severity(allure.severity_level.MINOR)
    @pytest.mark.regression
    def test_duplicate_sku_is_rejected(self, page, admin_at_dashboard):
        # SKU-001 is seeded — definitely already exists.
        products = admin_at_dashboard.navbar.open_products()

        with allure.step("Attempt to create with seeded SKU-001"):
            form = AdminWorkflow(page).try_create_product_expecting_failure(
                products,
                sku=SKU_WIRELESS_MOUSE,
                name="Dup attempt",
                price=Decimal("1.00"),
                stock=1,
            )

        with allure.step("Form stays open + danger flash about duplicate SKU"):
            assert form.is_page_loaded(), "Should still be on the product form"
            assert form.flash.has_danger()
            assert AdminProductMessages.SKU_ALREADY_EXISTS in form.flash.get_danger_text()

    @allure.story("Admin-created product is immediately visible to the customer")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    @pytest.mark.parallel_safe
    def test_admin_created_product_visible_to_customer(
        self, request, require_admin_credentials, page, env,
    ):
        """Cross-session round-trip: admin creates a product, signs out;
        customer signs in fresh and sees the product in the catalog.

        Inspired by the legacy ``color_mode_persistence`` deep scenario —
        verifies the DB write actually propagates and there's no caching
        between the admin and customer sessions.  A finalizer deletes the
        product so the seeded catalog isn't polluted after a failure.
        """
        new_sku = unique_sku("SYNC")

        def delete_the_product() -> None:
            with allure.step("Cleanup: admin re-signs-in and deletes the product"):
                # login_as_admin handles the session swap (admin route logs
                # the new user in over whatever cookie is currently set).
                cleanup_dashboard = AuthWorkflow(page).login_as_admin(env)
                cleanup_products = cleanup_dashboard.navbar.open_products()
                if cleanup_products.has_product(new_sku):
                    AdminWorkflow(page).delete_product(cleanup_products, sku=new_sku)
        request.addfinalizer(delete_the_product)

        with allure.step("Admin signs in and creates a new product"):
            dashboard = AuthWorkflow(page).login_as_admin(env)
            products = dashboard.navbar.open_products()
            products = AdminWorkflow(page).create_product(
                products,
                sku=new_sku,
                name="Sync Test Product",
                description="cross-session visibility check",
                price=Decimal("19.99"),
                stock=10,
            )
            assert products.has_product(new_sku)

        with allure.step("Admin signs out"):
            AuthWorkflow(page).logout(products)

        with allure.step("Customer signs in and sees the new product in catalog"):
            catalog = AuthWorkflow(page).login_as_customer(env)
            assert catalog.has_product(new_sku), (
                f"Product {new_sku} created by admin should be visible to customer"
            )

        with allure.step("Customer opens product detail and sees expected fields"):
            product = catalog.open_product_by_sku(new_sku)
            assert product.get_name() == "Sync Test Product"
            assert product.get_price_value() == Decimal("19.99")
            # Side-channel: in-stock signal also propagated (stock=10).
            assert product.is_in_stock(), "stock=10 should render as in-stock"
