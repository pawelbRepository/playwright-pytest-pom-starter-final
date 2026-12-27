"""v2-only: admin category create/edit form."""
from __future__ import annotations

from typing import TYPE_CHECKING

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.admin_navbar import AdminNavbar
from pages.components.flash_messages import FlashMessages

# Navigation targets: imported lazily INSIDE the methods that return them
# (a module-level import would be a page-to-page cycle), so the names are
# invisible to static analysis.  Re-declaring them here makes the ``-> "XPage"``
# annotations resolvable — IDE navigation, autocomplete and type checkers all
# follow them — at zero runtime cost: TYPE_CHECKING is False when Python runs.
if TYPE_CHECKING:
    from pages.admin_categories_page import AdminCategoriesPage


class AdminCategoryFormPage(BasePage):
    """Create/edit category form (v2-only)."""

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        self.navbar: AdminNavbar = PageFactory.create(AdminNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _slug_input(self) -> Locator:
        return self.page.locator("[data-testid='admin-category-slug-input']")

    @property
    def _name_input(self) -> Locator:
        return self.page.locator("[data-testid='admin-category-name-input']")

    @property
    def _save_button(self) -> Locator:
        return self.page.locator("[data-testid='admin-category-save-btn']")

    @property
    def _cancel_button(self) -> Locator:
        return self.page.locator("[data-testid='admin-category-cancel-btn']")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        return self._slug_input.is_visible()

    def wait_until_loaded(self) -> "AdminCategoryFormPage":
        expect(self._slug_input).to_be_visible()
        return self

    @allure.step("Fill category form")
    def fill(self, *, slug: str, name: str) -> "AdminCategoryFormPage":
        self._slug_input.fill(slug)
        self._name_input.fill(name)
        return self

    @allure.step("Click Save (expecting success)")
    def click_save(self) -> "AdminCategoriesPage":
        """Submit and expect redirect to /admin/categories on success.

        Synchronises to the post-redirect page before returning: waits
        for the categories URL so callers' first reads (``flash``,
        ``has_category``) see the new DOM rather than racing the form
        page.  Symmetric with ``AdminProductFormPage.click_save``.
        """
        from pages.admin_categories_page import AdminCategoriesPage

        self._click_and_load(self._save_button)
        categories = PageFactory.create(AdminCategoriesPage, self.page)
        self.page.wait_for_url(f"**{categories.PATH}", wait_until="domcontentloaded")
        return categories.wait_until_loaded()

    @allure.step("Click Save (expecting failure)")
    def click_save_expecting_failure(self) -> "AdminCategoryFormPage":
        self._click_and_load(self._save_button)
        expect(self._slug_input).to_be_visible()
        return self

    @allure.step("Click Cancel")
    def click_cancel(self) -> "AdminCategoriesPage":
        """Cancel and sync to the categories list.

        Symmetric with ``click_save`` per INTENTIONAL_DECISIONS
        (Web-first navigation via ``wait_for_url`` + the PATH-less
        ``expect(anchor)`` fallback).
        """
        from pages.admin_categories_page import AdminCategoriesPage

        self._click_and_load(self._cancel_button)
        categories = PageFactory.create(AdminCategoriesPage, self.page)
        self.page.wait_for_url(f"**{categories.PATH}", wait_until="domcontentloaded")
        return categories.wait_until_loaded()
