"""v2 override for the admin product create/edit form."""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.admin_product_form_page import AdminProductFormPage


@version_page(AdminProductFormPage, AppVersion.V2)
class V2AdminProductFormPage(AdminProductFormPage):
    """v2 admin product form: canonical lookups move to ``data-testid``.

    The field ``id`` attributes survive (Flask-WTF still emits them), but
    this override addresses everything through ``data-testid``.
    """

    # Form fields keep their id attributes (Flask-WTF still emits them in v2)
    # but the canonical v2 lookup is via data-testid.
    @property
    def _sku(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-sku-input']")

    @property
    def _name(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-name-input']")

    @property
    def _description(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-description-input']")

    @property
    def _price(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-price-input']")

    @property
    def _stock(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-stock-input']")

    @property
    def _save_button(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-save-btn']")

    @property
    def _cancel_button(self) -> Locator:
        return self.page.locator("[data-testid='admin-product-cancel-btn']")
