"""v2-only: /admin/categories list with CRUD navigation."""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import css_string

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_category_form_page import AdminCategoryFormPage


class AdminCategoriesPage(BasePage):
    """Admin category list (v2-only)."""

    PATH = "/admin/categories"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='admin-categories-title']")

    @property
    def _new_button(self) -> Locator:
        return self.page.locator("[data-testid='admin-new-category-btn']")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("[data-testid='admin-categories-empty']")

    # Row-by-slug CSS template + row-relative control selectors.
    @property
    def _row_by_slug_css(self) -> str:
        return "[data-testid='admin-category-row'][data-slug='{slug}']"

    @property
    def _row_name_css(self) -> str:
        return "[data-testid='admin-category-name']"

    @property
    def _row_edit_button_css(self) -> str:
        return "[data-testid='admin-category-edit-btn']"

    @property
    def _row_delete_button_css(self) -> str:
        return "[data-testid='admin-category-delete-btn']"

    def _row_for_slug(self, slug: str) -> Locator:
        return named(
            self.page.locator(self._row_by_slug_css.format(slug=css_string(slug))),
            f"category row {slug}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._title.is_visible()

    def wait_until_loaded(self) -> "AdminCategoriesPage":
        expect(self._title).to_be_visible()
        return self

    def is_empty(self) -> bool:
        # Instant DOM check — see CartPage.is_empty docstring.
        return self._empty.count() > 0

    def has_category(self, slug: str) -> bool:
        """True if a category row for *slug* is present in the table."""
        return self._row_for_slug(slug).count() > 0

    @reader_step("Get row name for category slug")
    def get_row_name(self, slug: str) -> str:
        return self._row_for_slug(slug).locator(self._row_name_css).inner_text().strip()

    @allure.step("Click + New category")
    def click_new(self) -> "AdminCategoryFormPage":
        from pages.admin_category_form_page import AdminCategoryFormPage

        self._click_and_load(self._new_button)
        form = PageFactory.create(AdminCategoryFormPage, self.page)
        # Form has no static PATH (new/edit share a template); sync on its
        # slug field via web-first expect instead of wait_for_url.
        return form.wait_until_loaded()

    @allure.step("Click Edit for category slug")
    def click_edit_for(self, slug: str) -> "AdminCategoryFormPage":
        from pages.admin_category_form_page import AdminCategoryFormPage

        edit_btn = self._row_for_slug(slug).locator(self._row_edit_button_css)
        edit_btn.scroll_into_view_if_needed()
        self._click_and_load(edit_btn)
        form = PageFactory.create(AdminCategoryFormPage, self.page)
        # Form has no static PATH; sync on its slug field.
        return form.wait_until_loaded()

    @allure.step("Click Delete for category slug")
    def click_delete_for(self, slug: str) -> "AdminCategoriesPage":
        """Click Delete, accept the confirmation (see ``AdminProductsPage``)."""
        delete_btn = self._row_for_slug(slug).locator(self._row_delete_button_css)
        delete_btn.scroll_into_view_if_needed()
        _, question = self.expect_dialog_accept(lambda: self._click_and_load(delete_btn))
        if not question:
            raise RuntimeError(f"Deleting category {slug} did not ask for confirmation.")
        expect(self._title).to_be_visible()
        return self
