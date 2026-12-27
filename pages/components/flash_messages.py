"""Flash messages component — Bootstrap alerts shown after form actions.

ShopMock emits a flash alert on most state changes (login success/failure,
cart updated, product created, …).  Pages compose this so tests can assert
behaviour by message text instead of brittle DOM digging.
"""
from __future__ import annotations

from playwright.sync_api import Locator

from core.base_page import BasePage
from infrastructure.action_logging import reader_step


class FlashMessages(BasePage):
    """Read-only view over the flash-message stack at the top of <main>.

    Flash messages are **server-rendered** — present in the DOM the moment
    the page response arrives, never injected later via JS.  Presence
    checks are therefore instant ``count()`` snapshots: the page-object
    action that triggered the flash has already settled its navigation
    before these run, so there is nothing to wait for.
    """

    @property
    def _any(self) -> Locator:
        return self.page.locator(".flash-message")

    @property
    def _success(self) -> Locator:
        return self.page.locator(".flash-message[data-flash-category='success']")

    @property
    def _danger(self) -> Locator:
        return self.page.locator(".flash-message[data-flash-category='danger']")

    def has_any(self) -> bool:
        return self._any.count() > 0

    def has_success(self) -> bool:
        return self._success.count() > 0

    def has_danger(self) -> bool:
        return self._danger.count() > 0

    @reader_step("Get first flash message text")
    def get_first_message_text(self) -> str:
        return self._any.first.inner_text().strip()

    @reader_step("Get danger flash text")
    def get_danger_text(self) -> str:
        return self._danger.first.inner_text().strip()

    @reader_step("Get success flash text")
    def get_success_text(self) -> str:
        return self._success.first.inner_text().strip()

    def wait_for_any(self, timeout: float | None = None) -> None:
        """Web-first wait for a flash of any kind."""
        self._any.first.wait_for(state="visible", timeout=self._ms(timeout))

    def wait_for_success(self, timeout: float | None = None) -> None:
        """Web-first wait for a success flash (server-rendered on response)."""
        self._success.first.wait_for(state="visible", timeout=self._ms(timeout))
