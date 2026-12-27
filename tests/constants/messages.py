"""Centralised UI text constants asserted by ShopMock E2E tests.

Tests import symbolic names rather than string literals.  When the
mock app changes a message ("Invalid email or password" →
"Wrong credentials"), the fix is one edit here — not a grep+edit
across every test file.

Each value is a **substring expected to appear** in the matching UI
text (flash message, page source, etc.).  Tests assert with
``in`` or — when boundary safety matters — with
``utils.text_match.is_token_in_text``.
"""
from __future__ import annotations


class AuthMessages:
    """Login + logout flash messages (customer and admin)."""

    INVALID_CREDENTIALS = "Invalid email or password"
    CUSTOMER_LOGIN_REJECTS_ADMIN = "for customers only"
    ADMIN_LOGIN_REJECTS_CUSTOMER = "does not have admin privileges"
    USER_BLOCKED = "blocked"  # case-insensitive substring; flash says "has been blocked"


class RegisterMessages:
    """New-account registration messages."""

    ACCOUNT_EXISTS = "already exists"
    PASSWORD_MISMATCH = "Passwords must match"
    WELCOME = "Welcome to ShopMock"


class ProfileMessages:
    """Customer profile-edit messages."""

    PROFILE_UPDATED = "Profile updated"


class ChangePasswordMessages:
    """Customer change-password (v2) flash + form-error messages."""

    SUCCESS = "Password changed successfully"
    CURRENT_INCORRECT = "Current password is incorrect"
    # Form-level mismatch error reuses RegisterMessages.PASSWORD_MISMATCH.


class CouponMessages:
    """v2 cart coupon flash messages."""

    NOT_FOUND = "does not exist"          # invalid code, e.g. "NOPE"
    INACTIVE = "no longer valid"          # disabled / EXPIRED coupon
    APPLIED = "Coupon '{code}' applied — {percent}% off."


class CheckoutMessages:
    """Checkout + order-confirmation messages."""

    # All seeded + freshly placed orders use this prefix in their
    # display number (e.g. "ORD-00007").
    ORDER_NUMBER_PREFIX = "ORD-"

    # Flashed by ``/checkout`` in BOTH versions when the cart holds nothing,
    # just before the redirect back to the catalog.  Substring, not the whole
    # sentence: the flash reads "Your cart is empty."
    EMPTY_CART = "cart is empty"


class AdminProductMessages:
    """Admin product CRUD flash messages."""

    SKU_ALREADY_EXISTS = "already exists"


class AdminCategoryMessages:
    """Admin category CRUD (v2) flash messages."""

    SLUG_ALREADY_EXISTS = "already exists"


class AuthorizationMessages:
    """Cross-role / cross-customer ACL — Flask default 403 page."""

    # The Flask default 403 page renders <h1>Forbidden</h1>.  Tests assert
    # against this exact word; use ``is_token_in_text`` to avoid matching
    # accidental substrings like 'ForbiddenRoom' if a SUT page ever
    # contained one.
    FORBIDDEN_PAGE = "Forbidden"
