"""Admin view of a single order — ``/admin/orders/<id>``.

Read-only in v1 (status transitions land in v2).  Page exposes the
minimum needed to verify the page renders and shows the right order.
"""
from __future__ import annotations

from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import reader_step
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages


class AdminOrderDetailPage(BasePage):
    """Admin's view of a single order."""

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _card(self) -> Locator:
        return self.page.locator("#admin-order-detail-card")

    @property
    def _number(self) -> Locator:
        # The card body renders exactly ONE h1 (the order number).  Deliberately
        # no ``.first``: these are strict locators, so a template that grows a
        # second h1 fails loudly with a strict-mode violation naming both
        # matches, instead of quietly reading whichever happens to come first.
        # (The comment here used to say "the first h1", which promised a
        # ``.first`` the selector does not have.)
        return self.page.locator("#admin-order-detail-card h1")

    @property
    def _status(self) -> Locator:
        # Likewise exactly one ``.badge`` in the card — the status pill.  Strict
        # by design, for the same reason as ``_number`` above.
        return self.page.locator("#admin-order-detail-card .badge")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._card.is_visible()

    def wait_until_loaded(self) -> "AdminOrderDetailPage":
        expect(self._card).to_be_visible()
        return self

    @reader_step("Get order number from detail")
    def get_order_number(self) -> str:
        return self._number.inner_text().strip()

    @reader_step("Get order status from detail")
    def get_status(self) -> str:
        return self._status.inner_text().strip()
