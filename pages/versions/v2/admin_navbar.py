"""v2 override for the admin navbar component.

In v2 the admin navbar dropped the ``id`` attributes from nav-link
items (Dashboard / Products / Orders / Users), the user-menu toggle,
and the logout button — only ``data-testid`` remains.  This override
swaps every getter to a ``data-testid`` selector.  v2 also introduces
a new Categories nav link.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator

from core.page_factory import PageFactory, version_page
from core.types import AppVersion
from pages.components.admin_navbar import AdminNavbar

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_categories_page import AdminCategoriesPage


@version_page(AdminNavbar, AppVersion.V2)
class V2AdminNavbar(AdminNavbar):
    """v2 admin navbar — data-testid only on nav items / menu / logout."""

    @property
    def _root(self) -> Locator:
        return self.page.locator("[data-testid='admin-navbar']")

    @property
    def _dashboard_link(self) -> Locator:
        return self.page.locator("[data-testid='admin-nav-dashboard']")

    @property
    def _products_link(self) -> Locator:
        return self.page.locator("[data-testid='admin-nav-products']")

    @property
    def _orders_link(self) -> Locator:
        return self.page.locator("[data-testid='admin-nav-orders']")

    @property
    def _users_link(self) -> Locator:
        return self.page.locator("[data-testid='admin-nav-users']")

    # v2-only — Categories nav link doesn't exist in v1 markup.
    @property
    def _categories_link(self) -> Locator:
        return self.page.locator("[data-testid='admin-nav-categories']")

    @property
    def _user_menu_toggle(self) -> Locator:
        return self.page.locator("[data-testid='admin-user-menu-toggle']")

    @property
    def _logout_button(self) -> Locator:
        # v2 uses 'logout-btn' (not 'logout-button' like v1) — shared with
        # the customer navbar.  Only one navbar is rendered per page so no
        # collision.
        return self.page.locator("[data-testid='logout-btn']")

    @allure.step("Open admin Categories (v2-only)")
    def open_categories(self) -> "AdminCategoriesPage":
        """Click the Categories nav link — v2-only navbar entry.

        Defined in this v2 override (rather than on the base
        ``AdminNavbar``) because the corresponding link is rendered
        only by ``mock_app/v2/templates/_navbar_admin.html``.  Tests
        reaching for this method must be on a v2 env.
        """
        from pages.admin_categories_page import AdminCategoriesPage

        self._click_and_load(self._categories_link)
        categories = PageFactory.create(AdminCategoriesPage, self.page)
        self.page.wait_for_url(f"**{categories.PATH}", wait_until="domcontentloaded")
        return categories.wait_until_loaded()
