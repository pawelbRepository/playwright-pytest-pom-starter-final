"""Seeded categories from ``mock_app/v2/seed.py`` + ``unique_slug`` helper.

Categories are a v2-only feature.  Tests reference seeded slugs by
symbolic constant; tests that create new categories use ``unique_slug``
to avoid collisions across runs.

Symmetric with ``test_data/products.py`` (SKU constants + ``unique_sku``).
"""
from __future__ import annotations

import time

# Slugs seeded by ``mock_app/v2/seed.py`` — tests assert against these
# instead of hardcoded literals so the mock can re-key them in one place.
# Extend with additional seeded slugs (travel, lifestyle, stationery…)
# when a test actually needs them.
CATEGORY_ELECTRONICS = "electronics"
CATEGORY_OFFICE = "office"


def unique_slug(prefix: str = "test-cat") -> str:
    """Return a category slug guaranteed to be unique across test runs.

    The mock app's category model has a UNIQUE constraint on ``slug``,
    so admin-CRUD tests that create + delete need a fresh slug each run.
    The millisecond timestamp suffix is sufficient under ``pytest -n auto``
    (the parallel_safe phase — IND: destructive / parallel_safe markers): each create/edit/delete test
    uses a distinct ``prefix`` and pytest-xdist assigns a given test
    function to a single worker, so two workers never generate the same
    slug concurrently.  Mirror ``test_data/users.py::unique_email`` (which
    appends a uuid fragment) only if a future test were to share a prefix
    across concurrently-running functions.
    """
    return f"{prefix}-{int(time.time() * 1000)}"
