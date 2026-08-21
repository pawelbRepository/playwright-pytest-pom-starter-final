"""Customer order history — ``/account/orders``."""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from utils.money import parse_money
from infrastructure.action_logging import named
from utils.selector_escape import xpath_literal

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.order_detail_page import OrderDetailPage


class OrdersPage(BasePage):
    """List of all orders for the signed-in customer (most-recent first)."""

    PATH = "/account/orders"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#orders-title")

    @property
    def _row_any(self) -> Locator:
        # Each row has data-order-id + .order-number text inside.
        return self.page.locator("tr.order-row")

    @property
    def _first_view_button(self) -> Locator:
        # First row's View button — used for "click the latest order" flows.
        return self.page.locator(
            "xpath=(//tr[contains(@class, 'order-row')])[1]"
            "//a[contains(@class, 'order-view-btn')]"
        )

    @property
    def _empty(self) -> Locator:
        return self.page.locator("#orders-empty")

    # Row-by-number XPath template + row-relative control selectors —
    # declared as overridable getters so the v2 markup (data-testid)
    # swaps them in.
    @property
    def _row_by_number_xpath(self) -> str:
        # Find the row by the ORD-##### text it contains.
        return (
            "//tr[contains(@class, 'order-row')]"
            "[.//span[contains(@class, 'order-number') "
            "and normalize-space(text())={number}]]"
        )

    @property
    def _row_view_button_xpath_suffix(self) -> str:
        # XPath suffix appended for the View link within a row.
        return "//a[contains(@class, 'order-view-btn')]"

    @property
    def _row_number_css(self) -> str:
        return ".order-number"

    @property
    def _row_total_css(self) -> str:
        return ".order-total"

    def _row_for_number(self, order_number: str) -> Locator:
        """Locator for the orders row containing *order_number*."""
        return named(
            self.page.locator(
                f"xpath={self._row_by_number_xpath.format(number=xpath_literal(order_number))}"
            ),
            f"order row {order_number}", owner=self)

    def _row_view_btn_for_number(self, order_number: str) -> Locator:
        """Locator for the View link within the row for *order_number*.

        Composes the row XPath + suffix from overridable getters so the v2
        markup (``[data-testid='order-row-view-btn']``) takes effect.
        """
        xpath = (
            self._row_by_number_xpath.format(number=xpath_literal(order_number))
            + self._row_view_button_xpath_suffix
        )
        return named(self.page.locator(f"xpath={xpath}"),
                     f"order {order_number} view button", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def is_empty(self) -> bool:
        # Instant DOM check — see CartPage.is_empty docstring.
        return self._empty.count() > 0

    @allure.step("Get visible order numbers")
    def get_visible_order_numbers(self) -> list[str]:
        """Return every order number (e.g. 'ORD-00001') from the table, in DOM order.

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
        return [
            row.locator(self._row_number_css).inner_text().strip()
            for row in self._row_any.all()
        ]

    @allure.step("Get total for order number")
    def get_total_for(self, order_number: str) -> Decimal:
        cell = self._row_for_number(order_number).locator(self._row_total_css)
        return parse_money(cell.inner_text())

    @allure.step("Click View for order number")
    def click_view_for(self, order_number: str) -> "OrderDetailPage":
        from pages.order_detail_page import OrderDetailPage

        # Orders table grows with each checkout test; scroll the row
        # into view so the footer doesn't intercept the click.
        view_btn = self._row_view_btn_for_number(order_number)
        view_btn.scroll_into_view_if_needed()
        view_btn.click()
        detail = PageFactory.create(OrderDetailPage, self.page)
        # Post-navigation sync — OrderDetailPage has no static PATH
        # (order id in URL), so sync on its number via web-first expect.
        expect(detail._number).to_be_visible()
        return detail

    @allure.step("Click View on first (newest) order")
    def click_view_first(self) -> "OrderDetailPage":
        from pages.order_detail_page import OrderDetailPage

        # Scroll into view in case of many orders accumulated across runs.
        self._first_view_button.scroll_into_view_if_needed()
        self._first_view_button.click()
        detail = PageFactory.create(OrderDetailPage, self.page)
        # Post-navigation sync.
        expect(detail._number).to_be_visible()
        return detail
