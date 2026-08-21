"""v2 override for the admin users list.

v2 adds Block/Unblock buttons + blocked/active badges per user row.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, expect

from core.page_factory import version_page
from core.types import AppVersion
from pages.admin_users_page import AdminUsersPage
from infrastructure.action_logging import named
from utils.selector_escape import xpath_literal


@version_page(AdminUsersPage, AppVersion.V2)
class V2AdminUsersPage(AdminUsersPage):
    """v2 admin users list: rows and block/unblock controls use ``data-testid``."""

    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='admin-users-title']")

    @property
    def _row_any(self) -> Locator:
        return self.page.locator("[data-testid='admin-user-row']")

    @property
    def _row_email_css(self) -> str:
        return "[data-testid='admin-user-email']"

    @property
    def _row_role_css(self) -> str:
        return "[data-testid='admin-user-role']"

    @property
    def _row_by_email_xpath(self) -> str:
        return (
            "//tr[@data-testid='admin-user-row']"
            "[.//td[@data-testid='admin-user-email' "
            "and normalize-space(text())={email}]]"
        )

    # ── v2-only: block/unblock ────────────────────────────────
    @property
    def _row_blocked_badge_css(self) -> str:
        return "[data-testid='admin-user-blocked']"

    @property
    def _row_active_badge_css(self) -> str:
        return "[data-testid='admin-user-active']"

    @property
    def _row_toggle_block_button_xpath_suffix(self) -> str:
        return "//button[@data-testid='admin-user-toggle-block-btn']"

    def _row_toggle_block_btn_for(self, email: str) -> Locator:
        return named(
            self.page.locator(
                "xpath="
                + self._row_by_email_xpath.format(email=xpath_literal(email))
                + self._row_toggle_block_button_xpath_suffix
            ),
            f"toggle-block button {email}", owner=self)

    def is_blocked(self, email: str) -> bool:
        """Return True if the user's row shows a 'Blocked' badge.

        No defensive ``has_user`` fast-path — if the email is missing
        from the table, the row wait times out with a clear "row not
        found" signal.  A silent ``return False`` here would mask broken
        seed data (Jane removed by an earlier failed test).
        """
        row = self._row_for_email(email)
        expect(row).to_be_visible()
        return row.locator(self._row_blocked_badge_css).count() > 0

    def is_active(self, email: str) -> bool:
        """Return True if the user's row shows an 'Active' badge.

        See ``is_blocked`` for the rationale on the lack of defensive
        ``has_user`` short-circuit.
        """
        row = self._row_for_email(email)
        expect(row).to_be_visible()
        return row.locator(self._row_active_badge_css).count() > 0

    @allure.step("Toggle block for user")
    def toggle_block_for(self, email: str) -> "V2AdminUsersPage":
        """Click the Block/Unblock button for *email*.

        The ``expect`` at the end is NOT what pins the refresh: ``_title`` renders
        identically before and after the same-URL POST-redirect, so it is
        satisfiable against the pre-navigation document.  ``click()``'s implicit
        navigation wait is what synchronises this; the assertion is a cheap "the
        page still renders" anchor.  Same shape, and same caveat, as
        ``AdminProductsPage.click_delete_for``.

        Scrolls the row into view before clicking — the users table grows
        unbounded across runs (every ``unique_email`` registration test
        appends a row), so the seeded Jane/customer rows can drift below
        the fold and get intercepted by the footer.  Same fix pattern as
        ``V2ProductPage.submit_review``.
        """
        toggle_btn = self._row_toggle_block_btn_for(email)
        toggle_btn.scroll_into_view_if_needed()
        toggle_btn.click()
        expect(self._title).to_be_visible()
        return self
