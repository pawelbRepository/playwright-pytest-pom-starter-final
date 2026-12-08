"""v2 override for the cart page.

v2 dropped ``class="cart-row"`` on rows (replaced with ``data-testid``)
and the per-control CSS classes — these all become ``data-testid``
lookups.  v2 also adds a coupon section on the cart page.
"""
from __future__ import annotations

from decimal import Decimal

import allure
from playwright.sync_api import Locator, expect

from core.page_factory import version_page
from core.types import AppVersion
from infrastructure.action_logging import reader_step
from pages.cart_page import CartPage
from utils.money import parse_money


@version_page(CartPage, AppVersion.V2)
class V2CartPage(CartPage):
    """v2 cart — data-testid markup + coupon section."""

    # ── v2 moved chrome to data-testid ───────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='cart-title']")

    @property
    def _rows(self) -> Locator:
        return self.page.locator("[data-testid='cart-row']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='cart-empty']")

    @property
    def _summary_items(self) -> Locator:
        return self.page.locator("[data-testid='summary-items']")

    @property
    def _summary_total(self) -> Locator:
        return self.page.locator("[data-testid='summary-total']")

    @property
    def _checkout_button(self) -> Locator:
        return self.page.locator("[data-testid='checkout-btn']")

    @property
    def _continue_shopping_button(self) -> Locator:
        return self.page.locator("[data-testid='continue-shopping-btn']")

    # ── v2 row markup uses data-testid ───────────────────────
    @property
    def _row_by_sku_xpath(self) -> str:
        return (
            "//tr[@data-testid='cart-row']"
            "[.//*[@data-testid='cart-item-sku' and normalize-space(text())={sku}]]"
        )

    @property
    def _row_quantity_input_css(self) -> str:
        return "[data-testid='cart-quantity-input']"

    @property
    def _row_update_button_css(self) -> str:
        return "[data-testid='cart-update-btn']"

    @property
    def _row_remove_button_css(self) -> str:
        return "[data-testid='cart-remove-btn']"

    @property
    def _row_subtotal_css(self) -> str:
        return "[data-testid='cart-item-subtotal']"

    # ── v2-only: coupon section ──────────────────────────────
    @property
    def _coupon_code_input(self) -> Locator:
        return self.page.locator("[data-testid='coupon-code-input']")

    @property
    def _coupon_apply_button(self) -> Locator:
        return self.page.locator("[data-testid='coupon-apply-btn']")

    @property
    def _coupon_active(self) -> Locator:
        return self.page.locator("[data-testid='coupon-active']")

    @property
    def _coupon_remove_button(self) -> Locator:
        return self.page.locator("[data-testid='coupon-remove-btn']")

    @property
    def _summary_discount(self) -> Locator:
        return self.page.locator("[data-testid='summary-discount']")

    # ── v2-only: methods ─────────────────────────────────────
    def has_coupon_applied(self) -> bool:
        # coupon-active marker present iff a coupon was applied.
        return self._coupon_active.count() > 0

    @reader_step("Get active coupon text")
    def get_active_coupon_text(self) -> str:
        return self._coupon_active.inner_text().strip()

    @reader_step("Get cart discount (from summary)")
    def get_discount_value(self) -> Decimal:
        """The discount MAGNITUDE — always positive, never signed.

        The summary cell renders ``-$5.00``; ``parse_money``'s regex starts
        matching at the ``$``, so the minus never reaches the caller.  Assert
        against a positive ``Decimal`` (``total == subtotal - discount``), not
        against the literal on screen.
        """
        # Discount row omitted from the template when no coupon is applied —
        # absence is a legitimate state, so it maps to zero.
        if self._summary_discount.count() == 0:
            return Decimal("0.00")
        # A PRESENT but unparseable row is a SUT defect, not "no discount".
        # Let parse_money's ValueError out (its docstring asks callers not to
        # swallow it): collapsing both branches onto Decimal("0.00") would let
        # a broken money format pass as a passing assertion.
        return parse_money(self._summary_discount.inner_text())

    @allure.step("Apply coupon")
    def apply_coupon(self, code: str) -> "V2CartPage":
        """Type *code* and click Apply.  Server redirects back to /cart."""
        self._coupon_code_input.fill(code)
        self._coupon_apply_button.click()
        # Anchor the same-URL POST-redirect on the FLASH, not on the title.
        # ``[data-testid='cart-title']`` is on the PRE-navigation document too,
        # so expecting it is satisfied the instant it is evaluated and proves
        # nothing NEW.  What actually synchronises a same-URL POST-redirect is
        # written down once, at ``AdminProductsPage.click_delete_for``; this
        # method does not restate it.  The flash is preferred anyway because it
        # has the property a sync point needs:
        # absent before the response, present after it.  Every branch the SUT
        # can reach through this method flashes — applied, unknown code,
        # inactive code — so this waits on rejection exactly as it does on
        # success.  ONE branch does not: ``CouponForm.code`` carries
        # ``DataRequired``, so a BLANK code fails validation and the route
        # redirects without flashing.  ``apply_coupon("")`` would therefore burn
        # the full assertion tier here rather than returning; a test that wants
        # to cover the empty-input path needs its own wait, not this one.
        #
        # CAVEAT — "absent before" is a property of the DOCUMENT this click starts
        # from, not of the flash.  The flash is server-rendered and never
        # auto-dismissed, so a SECOND apply through the same page object is
        # satisfied instantly by the one the first apply left behind.  Same
        # caveat as ``ProductPage.click_add_to_cart``, and the reason
        # ``remove_coupon`` below anchors on the apply button instead.  A test
        # that chains two applies needs its own gate, not this wait.
        #
        # Reaching into the component's ``_any`` rather than growing a public
        # wait helper for a single caller.
        expect(self.flash._any.first).to_be_visible()
        return self

    @allure.step("Remove applied coupon")
    def remove_coupon(self) -> "V2CartPage":
        self._coupon_remove_button.click()
        # Anchor on the APPLY BUTTON, not on the flash — the opposite choice to
        # apply_coupon, for a reason worth spelling out.
        #
        # The flash works as a sync point only when the pre-navigation document
        # has none, and one of the two callers guarantees it does.  The e2e path
        # (``test_can_remove_applied_coupon``) reaches this method straight after
        # apply_coupon, whose own success flash is still on screen — Flask
        # flashes are consumed by the render that shows them, and no render has
        # happened since.  (The other caller, the cart-cleanup step in
        # ``customer_with_empty_cart``, arrives on a freshly-loaded /cart with no
        # flash, so it would have been fine either way — but a sync point that is
        # correct for only one of two callers is not a sync point.)
        #
        # ``expect(flash._any.first)`` would therefore be satisfied instantly
        # against the PRE-navigation document —
        # exactly the defect apply_coupon's comment describes for the title, only
        # wearing a different element.  The `assert not cart.has_coupon_applied()`
        # that follows in the test is a ``count()`` snapshot, so nothing
        # downstream re-checks either: the method would be left resting on
        # ``click()``'s post-action wait alone, which is exactly what an
        # absent-before/present-after anchor is here to survive.
        #
        # The coupon section is mutually exclusive in the template —
        # ``coupon-active`` + ``coupon-remove-btn`` under
        # ``{% if cart.active_coupon %}``, ``coupon-form`` + ``coupon-apply-btn``
        # in the ``{% else %}`` — so the apply button is absent before this click
        # and present after it.  That is the property a sync point needs.
        expect(self._coupon_apply_button).to_be_visible()
        return self
