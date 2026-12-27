"""Seed products from mock_app/v1/seed.py and v2/seed.py.

The mock seeds the same 20 SKUs in both versions (v2 additionally
assigns categories).  Tests reference SKUs symbolically here so the
seed file can be edited without breaking every test.

A timestamp-based ``unique_sku`` helper is provided for tests that
create new products in the admin panel — using a fixed string would
collide between runs.
"""
from __future__ import annotations

import time

# Stable seed SKUs used by current tests.  Mock seeds 20 SKUs (SKU-001
# through SKU-020); add only those that some test imports — keep this
# SUT-scoped layer lean to the current test surface (YAGNI; no
# speculative SKUs).
SKU_WIRELESS_MOUSE = "SKU-001"
SKU_MECHANICAL_KEYBOARD = "SKU-002"
SKU_MONITOR_27 = "SKU-003"
SKU_HEADPHONES = "SKU-005"
SKU_COFFEE_MUG = "SKU-008"
SKU_NOTEBOOK_A5 = "SKU-009"

# Human-readable names as they appear in the catalog UI.  Pulled from
# ``mock_app/v{1,2}/seed.py`` — tests that need to assert against the
# display name (product detail title, admin row name) import from here
# instead of hardcoding a string.  Update on both sides if seed changes.
PRODUCT_NAMES: dict[str, str] = {
    SKU_WIRELESS_MOUSE: "Wireless Mouse",
    SKU_MECHANICAL_KEYBOARD: "Mechanical Keyboard",
    SKU_MONITOR_27: '27" Monitor',
    SKU_HEADPHONES: "Noise-Cancelling Headphones",
    SKU_COFFEE_MUG: "Coffee Mug",
    SKU_NOTEBOOK_A5: "Notebook A5",
}


def unique_sku(prefix: str = "SKU-TEST") -> str:
    """Return a SKU guaranteed to be unique across test runs."""
    return f"{prefix}-{int(time.time() * 1000)}"
