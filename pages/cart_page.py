"""Cart page — ``/cart``.

Tabular view of cart items with per-row update/remove, a summary block,
and Checkout / Continue-shopping buttons.

Row-level operations look up the row by the SKU text it contains (an
XPath the v2 override redefines for its data-testid markup); the controls
inside a row are reached with row-relative CSS getters that the v2
override also redefines.
"""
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
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import xpath_literal

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.catalog_page import CatalogPage
    from pages.checkout_page import CheckoutPage


class CartPage(BasePage):
    """Customer cart with line items + summary."""

    PATH = "/cart"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#cart-title")

    @property
    def _rows(self) -> Locator:
        return self.page.locator("tr.cart-row")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("#cart-empty")

    @property
    def _summary_items(self) -> Locator:
        return self.page.locator("#summary-items")

    @property
    def _summary_total(self) -> Locator:
        return self.page.locator("#summary-total")

    @property
    def _checkout_button(self) -> Locator:
        return self.page.locator("#checkout-btn")

    @property
    def _continue_shopping_button(self) -> Locator:
        return self.page.locator("#continue-shopping-btn")

    # Row-by-SKU XPath template + row-relative control selectors — declared
    # as overridable getters so the v2 markup (data-testid) swaps them in.
    @property
    def _row_by_sku_xpath(self) -> str:
        return (
            "//tr[contains(@class, 'cart-row')]"
            "[.//div[normalize-space(text())={sku}]]"
        )

    @property
    def _row_quantity_input_css(self) -> str:
        return ".cart-quantity-input"

    @property
    def _row_update_button_css(self) -> str:
        return ".cart-update-btn"

    @property
    def _row_remove_button_css(self) -> str:
        return ".cart-remove-btn"

    @property
    def _row_subtotal_css(self) -> str:
        return ".cart-item-subtotal"

    def _row_for_sku(self, sku: str) -> Locator:
        """Locator for the cart row containing *sku*.

        Native Locators re-resolve on every action, so a single XPath
        lookup is deterministic across the server-rendered redirects that
        each cart mutation triggers.
        """
        return named(
            self.page.locator(
                f"xpath={self._row_by_sku_xpath.format(sku=xpath_literal(sku))}"
            ),
            f"cart row {sku}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        # Title renders in both populated and empty states — a stable load
        # signal independent of cart contents.
        return self._title.is_visible()

    def wait_until_loaded(self) -> "CartPage":
        expect(self._title).to_be_visible()
        return self

    def is_empty(self) -> bool:
        """True iff the cart shows its empty-state placeholder.

        The template renders EITHER the cart table OR the ``cart-empty``
        placeholder — never both — so an instant presence check is correct
        and fast.
        """
        return self._empty.count() > 0

    def has_row_for_sku(self, sku: str) -> bool:
        return self._row_for_sku(sku).count() > 0

    # ── Per-row reads ────────────────────────────────────────
    @reader_step("Get cart row quantity for SKU")
    def get_row_quantity(self, sku: str) -> int:
        qty_input = self._row_for_sku(sku).locator(self._row_quantity_input_css)
        return int(qty_input.input_value() or "0")

    @reader_step("Get cart row subtotal for SKU")
    def get_row_subtotal_value(self, sku: str) -> Decimal:
        cell = self._row_for_sku(sku).locator(self._row_subtotal_css)
        return parse_money(cell.inner_text())

    # ── Per-row actions ──────────────────────────────────────
    @allure.step("Update cart quantity for SKU")
    def update_quantity(self, sku: str, quantity: int) -> "CartPage":
        """Set ``sku`` line to ``quantity`` and click Update.

        If quantity is 0 the mock removes the row.  Lands back on /cart
        (server redirects).  Scrolls the row into view first so a long
        cart doesn't push the controls below the footer.
        """
        row = self._row_for_sku(sku)
        qty_input = row.locator(self._row_quantity_input_css)
        qty_input.scroll_into_view_if_needed()
        qty_input.fill(str(quantity))
        row.locator(self._row_update_button_css).click()
        expect(self._title).to_be_visible()
        return self

    @allure.step("Remove cart row for SKU")
    def remove_item(self, sku: str) -> "CartPage":
        remove_btn = self._row_for_sku(sku).locator(self._row_remove_button_css)
        remove_btn.scroll_into_view_if_needed()
        remove_btn.click()
        expect(self._title).to_be_visible()
        return self

    @allure.step("Clear all items from cart")
    def clear_all_items(self) -> "CartPage":
        """Remove every line until the cart is empty.  Noop if already empty.

        Re-queries on each iteration because each removal triggers a
        server-rendered redirect that replaces the previous DOM.

        BOUNDED on purpose.  A plain ``while not self.is_empty()`` spins forever
        when the click lands (the button IS actionable) but the server declines
        to change state — a 403 after a role change, a validation refusal.
        ``expect(self._title)`` does not bound it either: the title renders in
        both states.  ``pytest.ini`` sets no timeout, so the symptom would be a
        HUNG job rather than a red test, and this runs inside session fixtures.
        One extra iteration over the starting row count is enough for the happy
        path; anything beyond it is a stuck server, so say so.

        Raises:
            RuntimeError: on either of two dead ends — the row locator
                matching nothing while the empty-state marker is also
                absent (the two selectors disagree; nothing was clicked,
                so this is markup, not the server); or the cart still
                reporting rows after N+1 removals, which is the server
                accepting the remove without applying it.
        """
        for _ in range(self._rows.count() + 1):
            if self.is_empty():
                return self
            rows = self._rows.all()
            if not rows:
                raise RuntimeError(
                    "Cart is not empty (no empty-state marker) yet the row "
                    "locator matches nothing — the two disagree, so one of the "
                    "selectors no longer matches the template. Nothing was "
                    "clicked; this is a locator/markup problem, not the server."
                )
            rows[0].locator(self._row_remove_button_css).click()
            expect(self._title).to_be_visible()
        if not self.is_empty():
            raise RuntimeError(
                f"Cart still reports {self._rows.count()} row(s) after clearing "
                f"every line — the remove action is being accepted but the server "
                f"is not applying it (session expired? role changed?)."
            )
        return self

    # ── Summary reads ────────────────────────────────────────
    @reader_step("Get cart item count (from summary)")
    def get_item_count(self) -> int:
        if self.is_empty():
            return 0
        return int(self._summary_items.inner_text().strip())

    @reader_step("Get cart total (from summary)")
    def get_total_value(self) -> Decimal:
        if self.is_empty():
            return Decimal("0.00")
        return parse_money(self._summary_total.inner_text())

    # ── Navigation ───────────────────────────────────────────
    @allure.step("Click Proceed to checkout")
    def click_checkout(self) -> "CheckoutPage":
        """v1 single-page checkout.  (v2 uses the wizard — see
        ``click_checkout_unsynced`` + CheckoutWorkflow.)"""
        from pages.checkout_page import CheckoutPage

        self._checkout_button.click()
        checkout = PageFactory.create(CheckoutPage, self.page)
        self.page.wait_for_url(f"**{checkout.PATH}")
        return checkout.wait_until_loaded()

    @allure.step("Click checkout (raw, UNSYNCED)")
    def click_checkout_unsynced(self) -> None:
        """Click checkout WITHOUT settling the redirect - the caller must sync.

        Named for the contract, not the widget: every other ``click_*`` in the
        page layer returns a settled destination page object, and a name one
        word away from ``click_checkout`` made this the easier autocomplete
        reach for exactly the caller who cannot afford it.

        v1 lands on the single-page ``/checkout``; v2 redirects to
        ``/checkout/shipping`` — CheckoutWorkflow instantiates the right
        page object for the active version.
        """
        self._checkout_button.click()

    @allure.step("Click Continue shopping")
    def click_continue_shopping(self) -> "CatalogPage":
        from pages.catalog_page import CatalogPage

        self._continue_shopping_button.click()
        catalog = PageFactory.create(CatalogPage, self.page)
        self.page.wait_for_url(f"**{catalog.PATH}")
        return catalog.wait_until_loaded()
