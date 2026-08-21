"""Order-status enums asserted by the order-detail and admin views.

v1 has a flat NEW → PAID → SHIPPED → DELIVERED progression.  v2 adds
the CANCELLED terminal state (admin can cancel a PAID order before it
ships).

Tests that assert ``status in <set>`` use these constants instead of
hardcoding tuples.  Note both current call sites deliberately assert against
``ORDER_STATUSES_V2`` — the SUPERSET — so one constant serves both versions and
a v2-only ``CANCELLED`` never fails a shared assertion.  (The two versions do
NOT share a database: ``mock_app/v1/config.py`` points at ``v1.db`` and
``mock_app/v2/config.py`` at ``v2.db``, so a v1 read cannot in fact return
``CANCELLED``.)
``ORDER_STATUSES_V1`` stays as the definitional base the superset is built
from, and is what you narrow to if a test ever needs v1-only strictness.
"""
from __future__ import annotations

# Customer-facing terminal+intermediate statuses on v1.
ORDER_STATUSES_V1: tuple[str, ...] = ("NEW", "PAID", "SHIPPED", "DELIVERED")

# v2 adds the admin-driven cancellation state.
ORDER_STATUSES_V2: tuple[str, ...] = ORDER_STATUSES_V1 + ("CANCELLED",)

# Convenience aliases for individual statuses — saves a magic string at
# the call site.
STATUS_PAID = "PAID"
STATUS_SHIPPED = "SHIPPED"
STATUS_DELIVERED = "DELIVERED"
STATUS_CANCELLED = "CANCELLED"
