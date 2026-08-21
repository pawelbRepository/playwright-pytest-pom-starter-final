"""v2 override for the admin dashboard page.

v2 dropped the ``id`` attributes from the title, the stats container
and each stat card, and replaced the value elements' ``stat-value``
CLASS with a ``data-testid`` (the values never carried an ``id``).  Only ``data-testid`` remains.
"""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.admin_dashboard_page import AdminDashboardPage


@version_page(AdminDashboardPage, AppVersion.V2)
class V2AdminDashboardPage(AdminDashboardPage):
    """v2 admin dashboard — data-testid only."""

    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='admin-dashboard-title']")

    @property
    def _stat_products_value(self) -> Locator:
        return self.page.locator("[data-testid='stat-products-value']")

    @property
    def _stat_orders_value(self) -> Locator:
        return self.page.locator("[data-testid='stat-orders-value']")

    @property
    def _stat_customers_value(self) -> Locator:
        return self.page.locator("[data-testid='stat-customers-value']")
