"""Every route of the admin area, for the permission tests.

Id 0 never exists, so a shop that forgets the permission check answers 404
instead of deleting a product or blocking a user.  Each entry is
``(method, path)``; a view that takes GET and POST is listed once, with GET.
"""
from __future__ import annotations

ADMIN_ROUTES: tuple[tuple[str, str], ...] = (
    ("GET", "/admin/"),
    ("GET", "/admin/products"),
    ("GET", "/admin/products/new"),
    ("GET", "/admin/products/0/edit"),
    ("POST", "/admin/products/0/delete"),
    ("GET", "/admin/orders"),
    ("GET", "/admin/orders/0"),
    ("GET", "/admin/users"),
)

ADMIN_ROUTES_V2: tuple[tuple[str, str], ...] = ADMIN_ROUTES + (
    ("GET", "/admin/categories"),
    ("GET", "/admin/categories/new"),
    ("GET", "/admin/categories/0/edit"),
    ("POST", "/admin/categories/0/delete"),
    ("POST", "/admin/users/0/toggle-block"),
)
