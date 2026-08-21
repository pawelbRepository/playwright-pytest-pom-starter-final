"""Money parsing utilities.

The mock-app UI renders prices as ``$24.99`` (Jinja ``"%.2f"|format`` —
no thousands separator), optionally embedded in a larger string.
``parse_money`` intentionally does NOT handle grouped thousands
(``$1,234.50``); widen ``_MONEY_RE`` below if a localised SUT ever
renders them (see INTENTIONAL_DECISIONS.shared.md, Money parsing section).  Tests assert on ``Decimal`` (not float) to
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

# Optional leading ``$`` + two-decimal money amount.  Matches the first
# such fragment in the input — works on plain ``"$24.99"``, embedded
# ``"Total: $24.99 (incl. tax)"``, and bare ``"24.99"`` (admin form values).
_MONEY_RE = re.compile(r"\$?([0-9]+\.[0-9]{2})")


def parse_money(text: str) -> Decimal:
    """Parse a money string to ``Decimal``.

    Raises ``ValueError`` (not a generic exception) if the text doesn't
    contain a ``DD.DD`` fragment — callers should let it propagate so a
    broken price selector surfaces as a real test failure rather than
    silently returning 0.
    """
    m = _MONEY_RE.search(text or "")
    if not m:
        raise ValueError(f"Couldn't parse money from {text!r}")
    return Decimal(m.group(1))
