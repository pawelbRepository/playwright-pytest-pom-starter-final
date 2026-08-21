"""v2 cart coupon codes — synced with ``mock_app/v2/seed.py``.

Tests reference coupons by symbolic constant; if the mock changes the
literal code (e.g. WELCOME10 → WELCOME15), one edit here fixes every
test that uses it.
"""
from __future__ import annotations

from decimal import Decimal

# Active 10% discount — used as the canonical happy-path coupon.
COUPON_WELCOME10 = "WELCOME10"

# Active 20% discount — used for "second valid coupon" coverage.
COUPON_SAVE20 = "SAVE20"

# Coupon present in DB but flagged inactive — used for the
# "inactive/disabled" rejection scenario.
COUPON_EXPIRED = "EXPIRED"

# Arbitrary string guaranteed NOT to exist in DB — used for the
# "code not found" rejection scenario.
COUPON_INVALID = "NOPE-INVALID-CODE"

# ACTIVE codes only, and that is the point: ``mock_app/v2/seed.py`` seeds
# EXPIRED at 50% but flagged inactive, and ``Cart.discount_for`` returns 0.00
# for an inactive coupon — so listing it here would make the helper below lie
# about that one code.
COUPON_PERCENT_OFF: dict[str, int] = {
    COUPON_WELCOME10: 10,
    COUPON_SAVE20: 20,
}


def expected_discount(subtotal: "Decimal", code: str) -> "Decimal":
    """What the SUT charges off *subtotal* for an ACTIVE *code*.

    Mirrors ``Cart.discount_for`` in ``mock_app/v2/models.py``: percent of
    subtotal, quantized to cents.  ONE copy, so a rounding change in the SUT
    moves the cart test and the placed-order test together instead of moving
    one and leaving the other quietly wrong.
    """
    return (subtotal * Decimal(COUPON_PERCENT_OFF[code]) / Decimal(100)).quantize(
        Decimal("0.01")
    )
