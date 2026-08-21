"""v1 page overrides — empty by design.

v1 IS the baseline: base page-object classes under ``pages/`` already
use v1-friendly semantic selectors.  No ``@version_page`` overrides
needed for v1 — the registry stays empty for V1 and PageFactory falls
back to the base classes.

(v2 overrides live in the sibling ``pages/versions/v2/`` package
and add data-testid selectors + the v2-specific extensions.)
"""
