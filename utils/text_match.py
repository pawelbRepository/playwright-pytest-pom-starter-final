"""Token-bounded text matching for defensive assertions.

The default ``substring in text`` Python check produces false positives
when the substring also appears mid-word.  These helpers require the
match to be bounded by non-word characters (or string boundaries) on
each side, mimicking a "whole-word" find — without the gotchas of
``\\b`` (which treats underscore as a word char).

The suite has exactly ONE live call-site shape: the ACL/403 assertion,
where ``"Forbidden"`` must match as a standalone word in
``page.content()`` rather than as a prefix of, say, ``"ForbiddenRoom"``.
Two call sites, both going through
``AuthorizationMessages.FORBIDDEN_PAGE`` — ``tests/e2e/test_account.py``
and ``tests/e2e/test_admin_orders_and_users.py``.  The other constants in
``tests/constants/messages.py`` need no boundary: they are asserted with a
plain ``in`` — except ``CheckoutMessages.ORDER_NUMBER_PREFIX``, which is a
prefix and uses ``str.startswith`` (three sites).

Two further shapes the boundary semantics are built for have NO call
site today, and are named so the helper is not mistaken for a
Forbidden-specific one: order numbers / SKUs without prefix collisions
(``ORD-00001`` must not match inside ``ORD-000010``), and a flash
message containing a standalone token.
"""
from __future__ import annotations

import re

# ``\W`` = Unicode non-word char (everything except Unicode letters,
# digits, and underscore).  In Python 3 ``str`` patterns this is
# Unicode-aware by default — Polish ``ą``, German ``ü``, Chinese ``中``
# count as in-token letters, not boundaries.  Letters, digits, and
# underscore stay inside a token; spaces, punctuation, brackets, and
# hyphens (when not part of the token itself) are boundaries.
_BOUNDARY = r"\W"


def is_token_in_text(text: str, token: str) -> bool:
    """Return True iff *token* appears in *text* bounded by non-token chars.

    Examples (letters + digits + underscore are in-token; everything
    else is a boundary)::

        >>> is_token_in_text("Order ORD-00001 placed", "ORD-00001")
        True
        >>> is_token_in_text("Order ORD-000010 placed", "ORD-00001")
        False  # would be True with naive ``in`` — substring collision avoided

        >>> is_token_in_text("Polski (PL)", "PL")
        True
        >>> is_token_in_text("aPLb", "PL")
        False  # surrounded by letters → not a token boundary

        >>> is_token_in_text("PL2", "PL")
        False  # digit is in-token by default → no boundary after L
    """
    if not token:
        raise ValueError("token must be a non-empty string")
    boundary = _BOUNDARY
    pattern = rf"(?:^|{boundary}){re.escape(token)}(?:{boundary}|$)"
    return bool(re.search(pattern, text))
