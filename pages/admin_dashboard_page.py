"""Admin dashboard landing — ``/admin/``.

Read-only metrics + recent orders snapshot.  Page knows how to read its
own counters and exposes the admin navbar via composition.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages


class AdminDashboardPage(BasePage):
    """Admin landing page after successful /admin/login."""

    PATH = "/admin/"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#admin-dashboard-title")

    @property
    def _stat_products_value(self) -> Locator:
        return self.page.locator("#stat-products .stat-value")

    @property
    def _stat_orders_value(self) -> Locator:
        return self.page.locator("#stat-orders .stat-value")

    @property
    def _stat_customers_value(self) -> Locator:
        return self.page.locator("#stat-customers .stat-value")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    # ── Queries ──────────────────────────────────────────────
    @allure.step("Get product count from dashboard")
    def get_product_count(self) -> int:
        return int(self._stat_products_value.inner_text().strip())

    @allure.step("Get order count from dashboard")
    def get_order_count(self) -> int:
        return int(self._stat_orders_value.inner_text().strip())

    @allure.step("Get customer count from dashboard")
    def get_customer_count(self) -> int:
        return int(self._stat_customers_value.inner_text().strip())
