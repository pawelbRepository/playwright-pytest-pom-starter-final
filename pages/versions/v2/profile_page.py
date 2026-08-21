"""v2 override for the customer profile page.

v2 moved the profile chrome (title, read-only email, save button) from
``id`` to ``data-testid`` — redefined here as native getters.  The name
inputs are the exception: they KEEP their ``id``s, because ``<label for=…>``
still points at them, and only GAIN a ``data-testid`` alongside.  Overriding
those two is therefore a consistency choice, not a necessity — the inherited
v1 getters would still match.
"""
from __future__ import annotations

from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.profile_page import ProfilePage


@version_page(ProfilePage, AppVersion.V2)
class V2ProfilePage(ProfilePage):
    """v2 profile — data-testid chrome."""

    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='profile-title']")

    @property
    def _email_readonly(self) -> Locator:
        return self.page.locator("[data-testid='profile-email-readonly']")

    @property
    def _first_name(self) -> Locator:
        return self.page.locator("[data-testid='profile-first-name-input']")

    @property
    def _last_name(self) -> Locator:
        return self.page.locator("[data-testid='profile-last-name-input']")

    @property
    def _save_button(self) -> Locator:
        return self.page.locator("[data-testid='profile-save-btn']")
