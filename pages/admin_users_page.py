"""Admin user list — ``/admin/users``.

Read-only in v1 (block/unblock lands in v2).  Provides lookups by
email and role-reading helpers for cross-role assertion tests.
"""
from __future__ import annotations

from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import xpath_literal


class AdminUsersPage(BasePage):
    """Admin user list."""

    PATH = "/admin/users"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#admin-users-title")

    @property
    def _row_any(self) -> Locator:
        return self.page.locator("tr.admin-user-row")

    # Row-relative child selectors + by-email XPath template — declared as
    # overridable getters so the v2 markup (data-testid) swaps them in.
    @property
    def _row_email_css(self) -> str:
        return ".admin-user-email"

    @property
    def _row_role_css(self) -> str:
        return ".admin-user-role"

    @property
    def _row_by_email_xpath(self) -> str:
        return (
            "//tr[contains(@class, 'admin-user-row')]"
            "[.//td[contains(@class, 'admin-user-email') "
            "and normalize-space(text())={email}]]"
        )

    def _row_for_email(self, email: str) -> Locator:
        return named(
            self.page.locator(
                f"xpath={self._row_by_email_xpath.format(email=xpath_literal(email))}"
            ),
            f"user row {email}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "AdminUsersPage":
        expect(self._title).to_be_visible()
        return self

    @reader_step("Get visible user emails (admin)")
    def get_visible_emails(self) -> list[str]:
        """Return the email on every admin user row, in DOM order.

        No web-first settle here, unlike every sibling list reader — and the
        asymmetry is deliberate, not an oversight.  It has now been re-filed
        twice as one, so the reason lives in the register: see
        INTENTIONAL_DECISIONS.shared.md, *Either-branch readiness for list
        readers*, which lists the sites and explains the idiom.

        Those readers open with ``row.or_(empty).first.wait_for(...)`` because
        each of their pages renders one of TWO mutually exclusive branches, and
        an ``is_empty()`` snapshot taken before either has painted answers False
        and quietly returns ``[]``.  This table has no empty-state branch to race:
        the admin user list always carries the seeded accounts, so there is no
        second marker to disambiguate against.  Its only caller also arrives via
        ``AdminNavbar.open_users``, whose ``_click_and_load`` waits for the complete
        document, and asserts ``is_page_loaded()`` before reading.

        Adding ``expect(self._row_any.first).to_be_visible()`` for symmetry would
        hard-code "an admin user list is never empty" — true of this SUT, and a
        full assertion-tier timeout inside a getter for an adopter whose table
        legitimately is.
        """
        return [
            text.strip()
            for text in self._row_any.locator(self._row_email_css).all_inner_texts()
        ]

    # NOTE — this read is MASKED when FW_MASK_PERSONAL_DATA is on, even though a
    # role ("Admin" / "Customer") is not personal data.  The row locator is
    # ``named("user row <email>")`` and its selector interpolates the address, so
    # the mask's haystack carries an ``email`` token and asterisks the child
    # read.  Accepted, not overlooked: the email in that label is real PII and is
    # exactly what the label is there to protect; losing the role word from the
    # trail is the cheaper side of that trade.  Measured: of the ``@property``
    # value reads in ``pages/``, the seven that mask are all genuine PII; this
    # builder-based read is the one place a non-PII value gets asterisked.
    @reader_step("Get role for user by email (admin)")
    def get_role_for(self, email: str) -> str:
        return (
            self._row_for_email(email).locator(self._row_role_css).inner_text().strip()
        )
