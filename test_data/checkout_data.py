"""Sample data for checkout flows — shipping address + mock card.

The mock app accepts any well-formed values, so these constants double
as "valid input" for happy-path tests.  Anything intentionally invalid
should live next to the negative test that uses it.

The dataclasses themselves live in :mod:`test_data.checkout_types`, a leaf
module with no first-party imports, because ``pages/`` needs the TYPES as
parameter annotations but must not pull the seeded accounts in with them.
They are re-exported here so every existing
``from test_data.checkout_data import MockCard, ShippingAddress`` keeps
working — the data and its shape stay one import away from each other.
"""
from __future__ import annotations

from decimal import Decimal

from test_data.checkout_types import MockCard, ShippingAddress
from test_data.users import CUSTOMER_JOHN

__all__ = [
    "DEFAULT_SHIPPING",
    "EXPRESS_SHIPPING_COST",
    "VALID_CARD",
    "MockCard",
    "ShippingAddress",
]


# The v2 wizard's express delivery surcharge, defined by the SUT in
# ``mock_app/v2/models.py`` (the delivery-method table).  Named rather than
# inlined because two
# separate checkout assertions add it to an expected total: with the literal
# repeated, a change to the seeded rate turned one test red and left the other
# silently asserting the old arithmetic.  Same reasoning as
# ``test_data.coupons.expected_discount``.
EXPRESS_SHIPPING_COST = Decimal("9.90")


# ``full_name`` is sourced from the seeded customer so a rename of
# ``CUSTOMER_JOHN.first/last_name`` propagates through checkout assertions
# automatically — eliminates a typical "two sources of truth" bug.
DEFAULT_SHIPPING = ShippingAddress(
    full_name=CUSTOMER_JOHN.full_name,
    address="221B Baker Street",
    city="London",
    zip_code="NW1 6XE",
    country="United Kingdom",
)

# A public test number whose first and last four digits DIFFER: with 4242…4242 a
# confirmation that shows the wrong four, or the whole number, looks right.
VALID_CARD = MockCard(
    number="4000056655665556",
    expiry="12/30",
    cvv="123",
)
