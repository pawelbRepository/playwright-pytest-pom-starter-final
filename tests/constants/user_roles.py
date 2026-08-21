"""Role / user-status / product-status display strings.

These are the **rendered text values** shown in admin tables (e.g. the
Role column shows literal "Admin" / "Customer", the Status column shows
"Active" / "Blocked").  Tests assert on these as substrings or equality
checks, so centralising the literals here keeps templates and tests in
sync — one place to update if the mock app rewords a badge.

Symmetric with ``tests/constants/order_status.py`` (which holds order
lifecycle statuses).
"""
from __future__ import annotations


# Admin Users page — Role column badge text
ROLE_ADMIN = "Admin"
ROLE_CUSTOMER = "Customer"

# Admin Products page — Status column badge text
PRODUCT_STATUS_ACTIVE = "Active"
# A product can be set inactive via the admin form's "Active" checkbox; the
# Status column then renders "Hidden" (both v1 and v2). No PRODUCT_STATUS_HIDDEN
# constant is defined because no current test asserts on the Hidden badge.
