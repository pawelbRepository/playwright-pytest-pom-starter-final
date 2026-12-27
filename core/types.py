"""Shared type definitions for the entire framework.

Enums live here so every layer imports them without circular
dependencies.  Locators are native Playwright ``Locator``s declared as
getters on each page object — there is no ``By`` / ``DescribedLocator`` /
``resolve`` translation layer.
"""

from __future__ import annotations

from enum import StrEnum


class AppVersion(StrEnum):
    """Supported application versions targeting the ShopMock SUT.

    V1 is the baseline (semantic IDs, single-page checkout, flat catalog).
    V2 adds ``data-testid`` markers, multi-step checkout, categories,
    coupons, reviews, wishlist, admin order transitions, and the user-block
    toggle.  Both versions live side-by-side under ``mock_app/`` on
    ports 5001/5002.
    """

    V1 = "1.0"
    V2 = "2.0"


# Versions a test with this marker runs on; on any other it is deselected.
# Register the marker in pytest.ini too.  Empty for an application with one version.
VERSION_MARKERS: dict[str, frozenset[AppVersion]] = {
    "v1_only": frozenset({AppVersion.V1}),
    "v2": frozenset({AppVersion.V2}),
}


class Browser(StrEnum):
    """Supported Playwright browser engines.

    Playwright bundles three engines: Chromium (covers Chrome/Edge),
    Firefox, and WebKit (Safari).  ``playwright install`` downloads
    matching binaries — pinning a value here selects which one the
    test session launches.
    """

    CHROMIUM = "chromium"
    FIREFOX = "firefox"
    WEBKIT = "webkit"
