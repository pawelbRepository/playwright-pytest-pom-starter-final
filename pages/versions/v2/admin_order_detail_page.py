"""v2 override for the admin single-order detail page.

v2 adds status-transition action buttons — exposed here as new locators
and methods.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, expect

from core.page_factory import version_page
from core.types import AppVersion
from pages.admin_order_detail_page import AdminOrderDetailPage
from infrastructure.action_logging import named
from utils.selector_escape import css_string


@version_page(AdminOrderDetailPage, AppVersion.V2)
class V2AdminOrderDetailPage(AdminOrderDetailPage):
    """v2 admin order detail: status controls move to ``data-testid`` markers."""

    # ── v2 moved chrome to data-testid ───────────────────────
    @property
    def _card(self) -> Locator:
        return self.page.locator("[data-testid='admin-order-detail-card']")

    @property
    def _number(self) -> Locator:
        return self.page.locator("[data-testid='admin-order-detail-number']")

    @property
    def _status(self) -> Locator:
        return self.page.locator("[data-testid='admin-order-detail-status']")

    # ── v2-only: status-transition actions ────────────────────
    @property
    def _csrf_token(self) -> Locator:
        # The one of the sign-out form: a final order has no status form.
        return self.page.locator("[data-testid='admin-navbar'] input[name='csrf_token']").first

    @property
    def _status_final_marker(self) -> Locator:
        return self.page.locator("[data-testid='admin-order-status-final']")

    def _status_button_for(self, target: str) -> Locator:
        return named(
            self.page.locator(
                f"[data-testid='admin-order-status-btn-{css_string(target)}']"
            ),
            f"status button {target}", owner=self)

    def is_status_final(self) -> bool:
        # Marker present only when order is in a terminal state (DELIVERED,
        # CANCELLED).  Used negatively after most transitions
        # (``assert not is_status_final()``) — an instant presence snapshot.
        return self._status_final_marker.count() > 0

    def has_transition_to(self, target: str) -> bool:
        # The transition button is server-rendered only for valid next
        # states.  Used by ``assert not has_transition_to(X)`` to verify a
        # state is unreachable from the current one.
        return self._status_button_for(target).count() > 0

    @allure.step("Click status transition")
    def transition_to(self, target: str) -> "V2AdminOrderDetailPage":
        """Click the 'Mark as <target>' button.  Server redirects back
        to /admin/orders/<id> with the new status applied."""
        self._click_and_load(self._status_button_for(target))
        # Server redirects to the SAME URL (/admin/orders/<id>), so
        # wait_for_url can't gate it and the order number is invariant —
        # anchor the web-first wait on the status badge showing the NEW value.
        expect(self._status).to_have_text(target)
        return self

    @allure.step("Send a status change the page offers no button for")
    def request_transition(self, target: str) -> int:
        """POST what the missing button would send; return the HTTP status.

        400 means a rejected CSRF token, so the rule itself was not reached.
        Reload the page to see what the server did.
        """
        form = {"csrf_token": self._csrf_token.input_value(), "target": target}
        response = self.page.context.request.post(self.page.url, form=form)
        try:
            return response.status
        finally:
            response.dispose()
