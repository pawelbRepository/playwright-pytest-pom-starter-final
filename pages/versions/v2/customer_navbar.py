"""v2 override for the customer navbar.

v2 keeps all v1 id attributes, so v1 selectors work — the override exists
ONLY to expose v2-only navigation: the Wishlist link + its badge, and the
Change Password menu item.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator

from core.page_factory import PageFactory, version_page
from core.types import AppVersion
from infrastructure.action_logging import reader_step
from pages.components.customer_navbar import CustomerNavbar

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.change_password_page import ChangePasswordPage
    from pages.wishlist_page import WishlistPage


@version_page(CustomerNavbar, AppVersion.V2)
class V2CustomerNavbar(CustomerNavbar):
    """v2 customer navbar — adds wishlist + change-password navigation."""

    @property
    def _wishlist_link(self) -> Locator:
        return self.page.locator("[data-testid='nav-wishlist']")

    @property
    def _wishlist_badge(self) -> Locator:
        return self.page.locator("[data-testid='wishlist-badge']")

    @property
    def _menu_change_password(self) -> Locator:
        return self.page.locator("[data-testid='menu-change-password']")

    @reader_step("Get wishlist count (navbar badge)")
    def get_wishlist_count(self) -> int:
        """Count from the wishlist badge — 0 if no badge (empty wishlist)."""
        if self._wishlist_badge.count() == 0:
            return 0
        return int(self._wishlist_badge.inner_text().strip())

    @allure.step("Click Wishlist link in navbar")
    def click_wishlist(self) -> "WishlistPage":
        from pages.wishlist_page import WishlistPage

        self._click_and_load(self._wishlist_link)
        wishlist = PageFactory.create(WishlistPage, self.page)
        self.page.wait_for_url(f"**{wishlist.PATH}", wait_until="domcontentloaded")
        return wishlist.wait_until_loaded()

    @allure.step("Open Change password from user menu")
    def open_change_password(self) -> "ChangePasswordPage":
        from pages.change_password_page import ChangePasswordPage

        self._open_user_menu()
        self._click_and_load(self._menu_change_password)
        change_password = PageFactory.create(ChangePasswordPage, self.page)
        self.page.wait_for_url(f"**{change_password.PATH}", wait_until="domcontentloaded")
        return change_password.wait_until_loaded()
