"""Checkout value TYPES — a leaf module with no first-party imports.

Split out of ``checkout_data.py`` deliberately.  Three page objects
(``checkout_page``, ``checkout_payment_page``, ``checkout_shipping_page``)
need these dataclasses as PARAMETER TYPES, and importing them used to drag
``test_data.users`` — and with it the seeded ShopMock accounts — into the
``pages/`` layer.  That was the only back-edge in the dependency graph: an
adopter rewriting ``test_data/users.py`` for their own SUT would break three
page objects that never wanted the accounts in the first place.

Keeping the types here and the INSTANCES (``DEFAULT_SHIPPING`` / ``VALID_CARD``,
which legitimately read from the seeded customer) in ``checkout_data.py`` means
``pages/`` imports data SHAPES only, and the graph stays
``tests → workflows → pages → components → core``.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ShippingAddress:
    """One shipping address, as the checkout form expects it.

    Frozen so a test cannot mutate the shared default in place and leak the
    change into the next test.
    """

    full_name: str
    address: str
    city: str
    zip_code: str
    country: str


@dataclass(frozen=True)
class MockCard:
    """A throw-away payment card for the mock checkout — never a real one.

    ``expiry`` is ``MM/YY``; ``last4`` derives the digits the confirmation page
    echoes back, so tests assert on it instead of re-slicing the number.
    """

    number: str
    expiry: str       # MM/YY
    cvv: str

    @property
    def last4(self) -> str:
        """Last 4 digits of the card number — used in confirmation pages."""
        return self.number[-4:]
