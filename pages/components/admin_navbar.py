"""Admin top navbar — present on every /admin/* page.

Embedded in pages via composition: admin pages own a
``self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page)`` and proxy
frequently used checks/navigation through it.

Locators are native Playwright ``Locator``s (id-based — the v2 override
swaps them to ``data-testid`` and adds the Categories nav link).
Cross-page navigation waits on the destination's ``PATH`` via
``wait_for_url`` so the navbar never reaches into another page's
internals.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import named, reader_step

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_dashboard_page import AdminDashboardPage
    from pages.admin_login_page import AdminLoginPage
    from pages.admin_orders_page import AdminOrdersPage
    from pages.admin_products_page import AdminProductsPage
    from pages.admin_users_page import AdminUsersPage


class AdminNavbar(BasePage):
    """Top navbar on admin pages."""

    # ── Locators ─────────────────────────────────────────────
    @property
    def _root(self) -> Locator:
        return self.page.locator("#admin-navbar")

    @property
    def _dashboard_link(self) -> Locator:
        return self.page.locator("#admin-nav-dashboard")

    @property
    def _products_link(self) -> Locator:
        return self.page.locator("#admin-nav-products")

    @property
    def _orders_link(self) -> Locator:
        return self.page.locator("#admin-nav-orders")

    @property
    def _users_link(self) -> Locator:
        return self.page.locator("#admin-nav-users")

    @property
    def _user_menu_toggle(self) -> Locator:
        return self.page.locator("#admin-user-menu-toggle")

    @property
    def _logout_button(self) -> Locator:
        # logout-button id is shared with the customer navbar — only one
        # navbar is rendered per page, so no DOM conflict.
        return self.page.locator("#logout-button")

    # ── State ────────────────────────────────────────────────
    def is_present(self) -> bool:
        # Instant presence snapshot — used by negative assertions ("not
        # present" on customer pages where the admin navbar is not
        # rendered).
        return self._root.count() > 0

    @reader_step("Get signed-in username (admin navbar)")
    def get_signed_in_username(self) -> str:
        """Text on the admin user-menu toggle (full name of the signed-in admin).

        Re-labelled for the read, exactly as ``CustomerNavbar`` does: the
        auto-tag says ``user menu toggle``, which names the ELEMENT and not the
        PII it holds, so the name logged in clear even with
        FW_MASK_PERSONAL_DATA on.
        """
        return (
            named(self._user_menu_toggle, "signed-in full name", owner=self)
            .inner_text().strip()
        )

    # ── Navigation ───────────────────────────────────────────
    @allure.step("Open admin user menu (internal step)")
    def _open_user_menu(self) -> None:
        """Internal helper — see CustomerNavbar._open_user_menu for rationale."""
        self._user_menu_toggle.click()
        expect(self._logout_button).to_be_visible()

    @allure.step("Click sign out from admin")
    def click_sign_out(self) -> "AdminLoginPage":
        from pages.admin_login_page import AdminLoginPage

        self._open_user_menu()
        self._click_and_load(self._logout_button)
        login = PageFactory.create(AdminLoginPage, self.page)
        self.page.wait_for_url(f"**{login.PATH}", wait_until="domcontentloaded")
        return login.wait_until_loaded()

    @allure.step("Open admin Products list")
    def open_products(self) -> "AdminProductsPage":
        from pages.admin_products_page import AdminProductsPage

        self._click_and_load(self._products_link)
        products = PageFactory.create(AdminProductsPage, self.page)
        self.page.wait_for_url(f"**{products.PATH}", wait_until="domcontentloaded")
        return products.wait_until_loaded()

    @allure.step("Open admin Orders list")
    def open_orders(self) -> "AdminOrdersPage":
        from pages.admin_orders_page import AdminOrdersPage

        self._click_and_load(self._orders_link)
        orders = PageFactory.create(AdminOrdersPage, self.page)
        self.page.wait_for_url(f"**{orders.PATH}", wait_until="domcontentloaded")
        return orders.wait_until_loaded()

    @allure.step("Open admin Users list")
    def open_users(self) -> "AdminUsersPage":
        from pages.admin_users_page import AdminUsersPage

        self._click_and_load(self._users_link)
        users = PageFactory.create(AdminUsersPage, self.page)
        self.page.wait_for_url(f"**{users.PATH}", wait_until="domcontentloaded")
        return users.wait_until_loaded()

    @allure.step("Open admin Dashboard")
    def open_dashboard(self) -> "AdminDashboardPage":
        from pages.admin_dashboard_page import AdminDashboardPage

        self._click_and_load(self._dashboard_link)
        dashboard = PageFactory.create(AdminDashboardPage, self.page)
        self.page.wait_for_url(f"**{dashboard.PATH}", wait_until="domcontentloaded")
        return dashboard.wait_until_loaded()

    # NOTE: ``open_categories`` is intentionally NOT defined here.
    # The Categories nav link only exists in the v2 admin navbar markup
    # — see ``V2AdminNavbar.open_categories`` for the implementation.
    # Tests gating this method should request the ``v2_env`` fixture so
    # they never reach this base class on a v1 env.
