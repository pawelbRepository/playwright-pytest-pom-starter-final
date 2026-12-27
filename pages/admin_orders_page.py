"""Admin orders list — ``/admin/orders``.

Lists every order from every customer; read-only navigation in v1.
v2 adds status-transition actions in the order detail view —
see ``pages/versions/v2/admin_order_detail_page.py``.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import xpath_literal

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_order_detail_page import AdminOrderDetailPage


class AdminOrdersPage(BasePage):
    """Admin's all-orders list."""

    PATH = "/admin/orders"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#admin-orders-title")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("#admin-orders-empty")

    @property
    def _row_any(self) -> Locator:
        return self.page.locator("tr.admin-order-row")

    # Row-relative child selectors + by-number XPath template — declared as
    # overridable getters so the v2 markup (data-testid) swaps them in.
    @property
    def _row_number_css(self) -> str:
        return ".admin-order-number"

    @property
    def _row_customer_css(self) -> str:
        return ".admin-order-customer"

    @property
    def _row_by_number_xpath(self) -> str:
        return (
            "//tr[contains(@class, 'admin-order-row')]"
            "[.//span[contains(@class, 'admin-order-number') "
            "and normalize-space(text())={number}]]"
        )

    @property
    def _row_view_button_xpath_suffix(self) -> str:
        return "//a[contains(@class, 'admin-order-view-btn')]"

    def _row_view_btn_for(self, number: str) -> Locator:
        return named(
            self.page.locator(
                "xpath="
                + self._row_by_number_xpath.format(number=xpath_literal(number))
                + self._row_view_button_xpath_suffix
            ),
            f"order {number} view button", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "AdminOrdersPage":
        expect(self._title).to_be_visible()
        return self

    def is_empty(self) -> bool:
        # Instant DOM check — see CartPage.is_empty docstring.
        return self._empty.count() > 0

    @reader_step("Get visible order numbers (admin)")
    def get_visible_order_numbers(self) -> list[str]:
        """Return every order number in the admin table, in DOM order.

        Waits (web-first) for a row or the empty-state marker before reading —
        the same idiom as ``CatalogPage.get_visible_skus``.  ``is_empty()`` is a
        ``count()`` SNAPSHOT, not a wait: on a table that has not painted yet it
        answers False, ``.all()`` then matches nothing, and the caller is quietly
        told "no orders" instead of being made to wait.  The wait settles the
        view; the guard below then only has to say WHICH of the two mutually
        exclusive branches rendered.
        """
        self._row_any.or_(self._empty).first.wait_for(state="visible")
        if self.is_empty():
            return []
        # One round trip for the whole column, as in ``OrdersPage``: every run
        # adds orders, and a read per row slows down with each of them.
        return [
            text.strip()
            for text in self._row_any.locator(self._row_number_css).all_inner_texts()
        ]

    @reader_step("Get visible customer emails (admin orders)")
    def get_visible_customer_emails(self) -> list[str]:
        """Return the customer email on every admin order row, in DOM order.

        Same snapshot-vs-wait reasoning as ``get_visible_order_numbers`` above:
        settle the view first, then let the guard pick the branch.
        """
        self._row_any.or_(self._empty).first.wait_for(state="visible")
        if self.is_empty():
            return []
        # ``named``: the selector says "customer", not "email", so without the
        # label these addresses would log in CLEAR with FW_MASK_PERSONAL_DATA on.
        emails = named(
            self._row_any.locator(self._row_customer_css), "customer email", owner=self
        )
        return [text.strip() for text in emails.all_inner_texts()]

    @allure.step("Click View for order (admin)")
    def click_view_for(self, number: str) -> "AdminOrderDetailPage":
        from pages.admin_order_detail_page import AdminOrderDetailPage

        # Many orders may accumulate — make sure the target row is in viewport.
        view_btn = self._row_view_btn_for(number)
        view_btn.scroll_into_view_if_needed()
        self._click_and_load(view_btn)
        detail = PageFactory.create(AdminOrderDetailPage, self.page)
        # Detail page has no static PATH (order id in URL); sync on its card.
        return detail.wait_until_loaded()
