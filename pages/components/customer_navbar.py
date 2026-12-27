"""Customer top navbar — present on every customer-facing page.

Embedded in pages via composition: pages own a
``self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page)`` and proxy
frequently used checks/navigation through it.

Locators are native Playwright ``Locator``s (id-based — v2 keeps the v1
ids, so the v2 override only *adds* wishlist + change-password nav).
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
    from pages.cart_page import CartPage
    from pages.catalog_page import CatalogPage
    from pages.login_page import LoginPage
    from pages.orders_page import OrdersPage
    from pages.profile_page import ProfilePage


class CustomerNavbar(BasePage):
    """Top navbar visible to customers (anonymous + signed-in)."""

    # ── Locators ─────────────────────────────────────────────
    @property
    def _brand_link(self) -> Locator:
        return self.page.locator("#brand-link")

    @property
    def _sign_in_link(self) -> Locator:
        return self.page.locator("#nav-login")

    @property
    def _catalog_link(self) -> Locator:
        return self.page.locator("#nav-catalog")

    @property
    def _cart_link(self) -> Locator:
        return self.page.locator("#nav-cart")

    @property
    def _cart_badge(self) -> Locator:
        return self.page.locator("#cart-badge")

    @property
    def _user_menu_toggle(self) -> Locator:
        return self.page.locator("#user-menu-toggle")

    @property
    def _menu_profile(self) -> Locator:
        return self.page.locator("#menu-profile")

    @property
    def _menu_orders(self) -> Locator:
        return self.page.locator("#menu-orders")

    @property
    def _logout_button(self) -> Locator:
        return self.page.locator("#logout-button")

    @property
    def _csrf_token(self) -> Locator:
        return self.page.locator("#user-menu input[name='csrf_token']")

    # ── State ────────────────────────────────────────────────
    def is_signed_in(self) -> bool:
        """True if the user-menu toggle is shown (logged-in state).

        Server-side Jinja renders **either** the toggle (logged in) **or**
        the Sign-in link (anonymous) — never both — so an instant
        visibility snapshot is unambiguous once navigation has settled.
        """
        return self._user_menu_toggle.is_visible()

    def is_anonymous(self) -> bool:
        """True if the Sign-in link is shown (anonymous state)."""
        return self._sign_in_link.is_visible()

    @reader_step("Get signed-in username (navbar)")
    def get_signed_in_username(self) -> str:
        """Text on the user-menu toggle (full name of the signed-in user).

        Re-labelled for the read: the auto-tag says ``user menu toggle``, which
        describes the ELEMENT and not the PII it holds, so the name logged in
        clear even with FW_MASK_PERSONAL_DATA on.  ``named`` puts the keyword
        into what ``_mask_loc`` searches.
        """
        return (
            named(self._user_menu_toggle, "signed-in full name", owner=self)
            .inner_text().strip()
        )

    @reader_step("Get cart item count (navbar badge)")
    def get_cart_item_count(self) -> int:
        """Number from the cart badge — 0 if the badge is absent.

        The badge is server-rendered, present iff the cart has items, so a
        ``count()`` check distinguishes the empty cart from a populated one
        without waiting.
        """
        if self._cart_badge.count() == 0:
            return 0
        return int(self._cart_badge.inner_text().strip())

    # ── Navigation ───────────────────────────────────────────
    @allure.step("Send a request as the current user")
    def request_status(self, method: str, url: str, form: dict[str, str] | None = None) -> int:
        """Send a request the screen offers no button for; return its HTTP status.

        For permission checks: same cookies as the page, redirects not followed.
        A POST carries the CSRF token of the page's own sign-out form - without
        it the server answers 400 before it looks at permissions.
        """
        if method != "GET":
            form = {"csrf_token": self._csrf_token.input_value(), **(form or {})}
        response = self.page.context.request.fetch(url, method=method, form=form, max_redirects=0)
        try:
            return response.status
        finally:
            response.dispose()

    @allure.step("Open user menu (internal step)")
    def _open_user_menu(self) -> None:
        """Open the dropdown and wait for its items to be actionable.

        Underscore-private: only a stepping-stone for the public
        ``click_sign_out`` / ``open_profile`` / ``open_orders`` navigators.
        """
        self._user_menu_toggle.click()
        expect(self._logout_button).to_be_visible()

    @allure.step("Click sign out")
    def click_sign_out(self) -> "LoginPage":
        from pages.login_page import LoginPage

        self._open_user_menu()
        self._click_and_load(self._logout_button)
        login = PageFactory.create(LoginPage, self.page)
        self.page.wait_for_url(f"**{login.PATH}", wait_until="domcontentloaded")
        return login.wait_until_loaded()

    @allure.step("Click cart")
    def click_cart(self) -> "CartPage":
        from pages.cart_page import CartPage

        self._click_and_load(self._cart_link)
        cart = PageFactory.create(CartPage, self.page)
        self.page.wait_for_url(f"**{cart.PATH}", wait_until="domcontentloaded")
        return cart.wait_until_loaded()

    @allure.step("Click Shop (catalog) in navbar")
    def click_catalog(self) -> "CatalogPage":
        from pages.catalog_page import CatalogPage

        self._click_and_load(self._catalog_link)
        catalog = PageFactory.create(CatalogPage, self.page)
        self.page.wait_for_url(f"**{catalog.PATH}", wait_until="domcontentloaded")
        return catalog.wait_until_loaded()

    @allure.step("Click brand (also goes to catalog)")
    def click_brand(self) -> "CatalogPage":
        from pages.catalog_page import CatalogPage

        self._click_and_load(self._brand_link)
        catalog = PageFactory.create(CatalogPage, self.page)
        self.page.wait_for_url(f"**{catalog.PATH}", wait_until="domcontentloaded")
        return catalog.wait_until_loaded()

    @allure.step("Open profile from user menu")
    def open_profile(self) -> "ProfilePage":
        from pages.profile_page import ProfilePage

        self._open_user_menu()
        self._click_and_load(self._menu_profile)
        profile = PageFactory.create(ProfilePage, self.page)
        self.page.wait_for_url(f"**{profile.PATH}", wait_until="domcontentloaded")
        return profile.wait_until_loaded()

    @allure.step("Open my orders from user menu")
    def open_orders(self) -> "OrdersPage":
        from pages.orders_page import OrdersPage

        self._open_user_menu()
        self._click_and_load(self._menu_orders)
        orders = PageFactory.create(OrdersPage, self.page)
        self.page.wait_for_url(f"**{orders.PATH}", wait_until="domcontentloaded")
        return orders.wait_until_loaded()
