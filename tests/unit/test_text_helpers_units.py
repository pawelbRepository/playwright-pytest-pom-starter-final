"""The two pure text helpers every price and ACL check goes through.

``parse_money`` must either read the whole amount or refuse: a plausible wrong
number is the one answer a test cannot see through.  ``is_token_in_text`` must
match whole words only.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from utils.text_match import is_token_in_text


@pytest.fixture
def parse_money():
    """Skips when ``utils/money.py`` is gone: an adopter may replace it (CONTRIBUTING 11)."""
    return pytest.importorskip("utils.money").parse_money


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("$24.99", "24.99"),
        ("24.99", "24.99"),
        ("$0.05", "0.05"),
        ("$1234.50", "1234.50"),
        ("Total: $24.99 (incl. tax)", "24.99"),
        ("2 $10.00", "10.00"),
        ("$24.99.", "24.99"),
        ("-$5.00", "-5.00"),
        ("\u2212$5.00", "-5.00"),
        ("WELCOME10 (-$5.00)", "-5.00"),
        ("SKU-12.50", "12.50"),  # a hyphen inside a word is not a minus
    ],
)
def test_parse_money_reads_the_whole_amount(parse_money, text, amount):
    assert parse_money(text) == Decimal(amount)


@pytest.mark.parametrize(
    "text",
    [
        "$1,234.50", "1 234.50", "1\u00a0234.50", "1'234.50", "1\u2019234.50",
        "1.234,50", "$12.345", "$12", "Free", "", None,
    ],
)
def test_parse_money_refuses_what_it_cannot_read_whole(parse_money, text):
    with pytest.raises(ValueError, match="Couldn't parse money"):
        parse_money(text)


@pytest.mark.parametrize(
    ("text", "token", "found"),
    [
        ("Order ORD-00001 paid", "ORD-00001", True),
        ("Order ORD-000010 paid", "ORD-00001", False),
        ("403 Forbidden", "Forbidden", True),
        ("<h1>Forbidden</h1>", "Forbidden", True),
        ("Welcome to the ForbiddenRoom", "Forbidden", False),
    ],
)
def test_is_token_in_text_matches_whole_tokens_only(text, token, found):
    assert is_token_in_text(text, token) is found
