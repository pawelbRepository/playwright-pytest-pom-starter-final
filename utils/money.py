"""Money parsing utilities.

The mock-app UI renders prices as ``$24.99`` (Jinja ``"%.2f"|format`` —
no thousands separator), optionally embedded in a larger string.
``parse_money`` does NOT read grouped thousands: ``$1,234.50`` raises
``ValueError`` instead of quietly answering ``234.50``.  Widen ``_MONEY_RE``
below for a SUT that renders them (see INTENTIONAL_DECISIONS.shared.md, Money
parsing section).  Tests assert on ``Decimal`` (not float) to
avoid floating-point rounding noise in summed-total assertions, so every
page object that exposes a price needs to parse a string → ``Decimal``.

Before this helper existed the regex + parse boilerplate was duplicated
across the following page objects — centralising here removes the
duplication and gives one place to update the format if the SUT ever
switches currency:

* ``pages/product_page.py``
* ``pages/cart_page.py``
* ``pages/checkout_page.py``
* ``pages/checkout_review_page.py``
* ``pages/order_confirmation_page.py``
* ``pages/order_detail_page.py``
* ``pages/orders_page.py``
* ``pages/admin_products_page.py``

See ``INTENTIONAL_DECISIONS.shared.md`` (Money parsing centralised in utils/money.py).
"""
from __future__ import annotations

import re
from decimal import Decimal

# Optional minus, optional ``$``, then a two-decimal amount.  Matches the first
# such fragment in the input — works on plain ``"$24.99"``, embedded
# ``"Total: $24.99 (incl. tax)"``, and bare ``"24.99"`` (admin form values).
# The guards around the digits refuse a PIECE of a longer number: the tail of
# ``1,234.50`` / ``1 234.50`` / ``1'234.50`` and the head of ``12.345``.
_MONEY_RE = re.compile(
    r"(?:(?<!\w)([-\u2212]))?\$?"
    r"(?<![\d.,'\u2019])(?<!\d\s)([0-9]+\.[0-9]{2})(?!\d|[.,]\d)"
)


def parse_money(text: str) -> Decimal:
    """Parse a money string to ``Decimal``; ``-$5.00`` comes back negative.

    Raises ``ValueError`` (not a generic exception) if the text holds no
    complete ``DD.DD`` amount — callers should let it propagate so a
    broken price selector, or a format this helper does not know, surfaces as
    a real test failure rather than as a plausible wrong number.
    """
    m = _MONEY_RE.search(text or "")
    if not m:
        raise ValueError(f"Couldn't parse money from {text!r}")
    amount = Decimal(m.group(2))
    return -amount if m.group(1) else amount
