"""Escaping helpers for runtime values interpolated into selector syntax.

Adopted from a sibling framework that hit the same defect:
the dynamic row/card builder methods interpolate runtime strings (SKU, email,
order number, slug) into XPath and CSS selectors.  Raw interpolation turns an
apostrophe in an email (``o'brien@…``) into an XPath PARSE ERROR (not a clean
no-match), and a double quote in a SKU (``27" Monitor``) breaks a CSS attribute
selector the same way.  Test-controlled data softens the risk but does not
remove it — ``unique_email(prefix)`` / ``unique_sku(prefix)`` accept arbitrary
caller strings.

Two helpers, one per selector language:

* :func:`xpath_literal` — returns a COMPLETE XPath string literal (quotes
  included).  Use it in place of a hand-quoted ``'{value}'``::

      f"xpath=//tr[td[normalize-space(text())={xpath_literal(email)}]]"

  XPath 1.0 has no escape sequences inside literals, so a value containing
  BOTH quote kinds is emitted as a ``concat('…', "'", '…')`` expression —
  the standard workaround.

* :func:`css_string` — escapes a value for interpolation INSIDE a quoted CSS
  attribute string (single- or double-quoted)::

      f'[data-sku="{css_string(sku)}"]'

  CSS string syntax allows backslash-escaping any character, so escaping the
  backslash itself plus both quote kinds is always safe regardless of which
  quote style surrounds the interpolation.
"""
from __future__ import annotations


def xpath_literal(value: str) -> str:
    """Return *value* as a complete XPath 1.0 string literal (quotes included)."""
    if "'" not in value:
        return f"'{value}'"
    if '"' not in value:
        return f'"{value}"'
    # Both quote kinds present: build concat('…', "'", '…') from
    # single-quote-free chunks joined by explicit "'" literals.
    parts = value.split("'")
    pieces: list[str] = []
    for i, part in enumerate(parts):
        if part:
            pieces.append(f"'{part}'")
        if i < len(parts) - 1:
            pieces.append('"\'"')
    return f"concat({', '.join(pieces)})"


def css_string(value: str) -> str:
    """Escape *value* for use inside a quoted CSS attribute-selector string."""
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("'", "\\'")
    )
