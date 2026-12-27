"""v2 override for the product detail page.

Product-detail chrome moved from ``id`` to ``data-testid``, and the
add-to-cart button from a class selector to a ``data-testid``.  The
quantity input still carries ``id="quantity"`` (its ``<label for=>``
needs it), but the canonical v2 lookup goes through ``data-testid``.
v2 also adds wishlist add/remove and a review section (list + form).
"""
from __future__ import annotations

import re

import allure
from playwright.sync_api import Locator, expect

from core.page_factory import version_page
from core.types import AppVersion
from pages.product_page import ProductPage
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import css_string


@version_page(ProductPage, AppVersion.V2)
class V2ProductPage(ProductPage):
    """v2 product detail — data-testid chrome + wishlist + reviews."""

    # ── v2 moved chrome to data-testid ───────────────────────
    @property
    def _name(self) -> Locator:
        return self.page.locator("[data-testid='product-name']")

    @property
    def _sku(self) -> Locator:
        return self.page.locator("[data-testid='product-sku']")

    @property
    def _price(self) -> Locator:
        return self.page.locator("[data-testid='product-price']")

    @property
    def _stock(self) -> Locator:
        return self.page.locator("[data-testid='product-stock']")

    @property
    def _quantity_input(self) -> Locator:
        return self.page.locator("[data-testid='quantity-input']")

    @property
    def _add_to_cart_button(self) -> Locator:
        return self.page.locator("[data-testid='add-to-cart-btn']")

    # ── v2-only: wishlist (server renders ONE of add/remove) ─
    @property
    def _wishlist_add_button(self) -> Locator:
        return self.page.locator("[data-testid='wishlist-add-btn']")

    @property
    def _wishlist_remove_button(self) -> Locator:
        return self.page.locator("[data-testid='wishlist-remove-btn']")

    # ── v2-only: reviews ─────────────────────────────────────
    @property
    def _reviews_list(self) -> Locator:
        return self.page.locator("[data-testid='reviews-list']")

    @property
    def _review_card_any(self) -> Locator:
        return self.page.locator("[data-testid='review-card']")

    @property
    def _review_already_submitted(self) -> Locator:
        return self.page.locator("[data-testid='review-already-submitted']")

    @property
    def _review_title_input(self) -> Locator:
        return self.page.locator("[data-testid='review-title-input']")

    @property
    def _review_body_input(self) -> Locator:
        return self.page.locator("[data-testid='review-body-input']")

    @property
    def _review_submit_button(self) -> Locator:
        return self.page.locator("[data-testid='review-submit-btn']")

    def _review_rating(self, value: int) -> Locator:
        return named(
            self.page.locator(
                f"[data-testid='review-rating-{css_string(str(value))}']"
            ),
            f"review rating {value}", owner=self)

    def _review_card_titled(self, title: str) -> Locator:
        return named(
            self._review_card_any.filter(
                has=self.page.locator("[data-testid='review-title']").filter(
                    has_text=re.compile(rf"^\s*{re.escape(title)}\s*$"))),
            f"review {title}", owner=self)

    @property
    def _review_stars_css(self) -> str:
        return "[data-testid='rating-stars']"

    @property
    def _review_body_css(self) -> str:
        return "[data-testid='review-body']"

    # ── v2-only: wishlist methods ────────────────────────────
    def is_in_wishlist(self) -> bool:
        """True if the product is already in the SIGNED-IN CUSTOMER's wishlist.

        For a signed-in customer the server renders EITHER the Add button OR the
        Remove button — never both — so an instant presence snapshot is
        unambiguous.

        There is a THIRD state the two-way phrasing used to hide: the whole block
        sits inside ``{% if current_user.is_authenticated and not
        current_user.is_admin %}``, so an anonymous visitor **or an admin** sees
        neither button.  This then returns False meaning "no Remove button
        rendered", which is not the same as "not in the wishlist" — read it as a
        customer-scoped question and do not call it from an admin context.
        """
        return self._wishlist_remove_button.count() > 0

    @allure.step("Add product to wishlist")
    def click_add_to_wishlist(self) -> "V2ProductPage":
        self._click_and_load(self._wishlist_add_button)
        expect(self._wishlist_remove_button).to_be_visible()
        return self

    @allure.step("Remove product from wishlist")
    def click_remove_from_wishlist(self) -> "V2ProductPage":
        self._click_and_load(self._wishlist_remove_button)
        expect(self._wishlist_add_button).to_be_visible()
        return self

    # ── v2-only: review methods ──────────────────────────────
    def has_already_reviewed(self) -> bool:
        # For a signed-in customer the template renders EITHER the review form OR
        # the "already submitted" placeholder — instant presence snapshot.
        #
        # Third state, same as is_in_wishlist above: the review-form card is
        # wrapped in `{% if current_user.is_authenticated and not
        # current_user.is_admin %}`, so an anonymous visitor or an admin sees
        # neither marker and this returns False — "no placeholder rendered",
        # NOT "this user may still review".  Customer-scoped by construction.
        return self._review_already_submitted.count() > 0

    def has_reviews(self) -> bool:
        # Template renders EITHER the reviews list OR the empty-state.
        return self._reviews_list.count() > 0

    @reader_step("Get review count")
    def get_review_count(self) -> int:
        if not self.has_reviews():
            return 0
        return self._review_card_any.count()

    @reader_step("Get review with title")
    def get_review(self, title: str) -> tuple[int, str]:
        """Rating and text of the review with this *title*."""
        card = self._review_card_titled(title)
        rating = card.locator(self._review_stars_css).get_attribute("data-rating")
        return int(rating or 0), card.locator(self._review_body_css).inner_text().strip()

    @allure.step("Submit product review")
    def submit_review(self, *, rating: int, title: str, body: str) -> "V2ProductPage":
        """Fill + submit the review form.

        ``rating`` accepts 1-5, matching ``ReviewForm.rating``'s choices:
        the template renders one radio per choice, so every value has its
        own ``review-rating-<n>`` test id and ``_review_rating`` builds the
        locator for any of them.

        The form sits at the bottom of /product/<id>, below the full
        reviews list — on products with several reviews the submit button
        is far below the fold, so it is scrolled into view first.
        """
        if not 1 <= rating <= 5:
            raise ValueError(
                f"rating must be 1-5 (ReviewForm.rating choices); got {rating}"
            )
        self._review_rating(rating).click()
        self._review_title_input.fill(title)
        self._review_body_input.fill(body)
        self._review_submit_button.scroll_into_view_if_needed()
        self._click_and_load(self._review_submit_button)
        # Post-submit sync anchors on the placeholder that REPLACES the form,
        # because that only exists once the POST + redirect landed.  ``_name``
        # would not prove anything — the product name is already in the DOM
        # before the submit (the same trap ``ProductPage.click_add_to_cart``
        # calls out in its own docstring).
        expect(self._review_already_submitted).to_be_visible()
        return self
