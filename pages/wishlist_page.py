"""Customer wishlist — ``/account/wishlist`` (v2-only).

Locators are native Playwright ``Locator``s exposed as ``@property``
getters; card lookup by SKU is a method and the row-relative remove
button is an overridable selector getter.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import css_string


class WishlistPage(BasePage):
    """Read + clean operations on the customer's wishlist."""

    PATH = "/account/wishlist"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='wishlist-title']")

    @property
    def _card_any(self) -> Locator:
        return self.page.locator("[data-testid='wishlist-card']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='wishlist-empty']")

    # Row-relative remove-button selector, factored into a getter for
    # consistency with the cart/orders page objects (wishlist is v2-only, so
    # there is no v1/v2 override to swap it in).
    @property
    def _card_remove_button_css(self) -> str:
        return "[data-testid='wishlist-card-remove-btn']"

    def _card_for_sku(self, sku: str) -> Locator:
        return named(
            self.page.locator(
                f"[data-testid='wishlist-card'][data-testid-sku='{css_string(sku)}']"
            ),
            f"wishlist card {sku}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "WishlistPage":
        expect(self._title).to_be_visible()
        return self

    def is_empty(self) -> bool:
        # Instant DOM check — the list and the empty placeholder are
        # mutually exclusive in the template, so polling for the
        # placeholder on a populated wishlist would just timeout to
        # False.  See CartPage.is_empty docstring.
        return self._empty.count() > 0

    # ── Queries ──────────────────────────────────────────────
    @reader_step("Get visible wishlist SKUs")
    def get_visible_skus(self) -> list[str]:
        """Return every wishlist SKU, in DOM order.

        Waits (web-first) for a card or the empty-state marker before reading —
        the same idiom as ``CatalogPage.get_visible_skus``, anchored on a card
        rather than on the container that wraps the cards: a card is a strictly
        stronger anchor than any wrapper it sits inside, so no getter for the
        wrapper is needed here.

        ``is_empty()`` is a ``count()`` SNAPSHOT, not a
        wait: before either branch has painted it answers False, ``.all()`` then
        matches nothing, and the caller is quietly told "empty wishlist"
        instead of being made to wait.  The wait settles the view; the guard
        below then only has to say WHICH of the two mutually exclusive branches
        rendered.
        """
        self._card_any.or_(self._empty).first.wait_for(state="visible")
        if self.is_empty():
            return []
        cards = self._card_any.all()
        return [
            sku for c in cards
            if (sku := c.get_attribute("data-testid-sku"))
        ]

    def has_product(self, sku: str) -> bool:
        """True if a wishlist card for *sku* is present in the grid."""
        return self._card_for_sku(sku).count() > 0

    # ── Actions ──────────────────────────────────────────────
    @allure.step("Remove SKU from wishlist")
    def remove_item(self, sku: str) -> "WishlistPage":
        btn = self._card_for_sku(sku).locator(self._card_remove_button_css)
        btn.scroll_into_view_if_needed()
        self._click_and_load(btn)
        expect(self._title).to_be_visible()
        return self

    @allure.step("Clear all wishlist items")
    def clear_all_items(self) -> "WishlistPage":
        """Remove every wishlist entry.  Noop if already empty.

        Bounded for the same reason as ``CartPage.clear_all_items``: an accepted
        click that the server does not act on would otherwise hang the run
        instead of failing it.

        Raises:
            RuntimeError: on any of three distinct dead ends — the card
                locator matching nothing while the empty-state marker is
                also absent (the two selectors disagree; nothing was
                clicked, so this is markup, not the server); a card
                carrying no ``data-testid-sku``, leaving no key to remove
                it by (markup again); or the wishlist still reporting
                items after N+1 removals, which is the server accepting
                the remove without applying it.
        """
        for _ in range(self._card_any.count() + 1):
            if self.is_empty():
                return self
            cards = self._card_any.all()
            # Below: two MARKUP failures, not server failures.  They used to
            # ``break`` into the bottom message, which blames the server for
            # "accepting the remove and not applying it" — a click that never
            # happened.  That sent the reader to the Flask route for a selector
            # problem.  Each now says what is actually wrong.
            if not cards:
                raise RuntimeError(
                    "Wishlist is not empty (no empty-state marker) yet the card "
                    "locator matches nothing — the two disagree, so one of the "
                    "selectors no longer matches the template. Nothing was "
                    "clicked; this is a locator/markup problem, not the server."
                )
            sku = cards[0].get_attribute("data-testid-sku")
            if not sku:
                raise RuntimeError(
                    "Wishlist card is missing its 'data-testid-sku' attribute, so "
                    "there is no key to remove it by. Nothing was clicked; the "
                    "template changed shape."
                )
            self.remove_item(sku)
        if not self.is_empty():
            raise RuntimeError(
                f"Wishlist still reports {self._card_any.count()} item(s) after "
                f"removing every card — the remove action is being accepted but "
                f"the server is not applying it."
            )
        return self
