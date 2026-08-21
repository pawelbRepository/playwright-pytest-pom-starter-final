"""Browser-free pins for the two stock predicates on ProductPage.

``is_in_stock`` is a NEGATIVE substring test — "out of stock" not in the label —
and the shipped e2e suite only ever asserts it True.  ``is_add_to_cart_available``
was never asserted at all.  Neither had been shown capable of returning False, so
a predicate that always answered True would have passed every test in the repo.

Driven against a fake page rather than a browser, and through
``PageFactory.create`` for both versions, so the v1/v2 selector pair is pinned at
the same time: an override that stops addressing the markup it is meant to
address shows up here as a raised UnknownSelector rather than as a green run.
"""
from __future__ import annotations

import allure
import pytest

_EXAMPLE_LAYER = "ShopMock example layer not present — nothing here to pin"
pytest.importorskip("pages.product_page", reason=_EXAMPLE_LAYER)

from core.page_factory import PageFactory
from core.types import AppVersion
from pages.product_page import ProductPage

# The markup each version addresses.  Written out as LITERALS rather than read
# from the page objects: a fixture derived from the class under test moves with
# it and cannot fail.
_SELECTORS = {
    AppVersion.V1: {"stock": "#product-stock", "button": ".add-to-cart-btn"},
    AppVersion.V2: {
        "stock": "[data-testid='product-stock']",
        "button": "[data-testid='add-to-cart-btn']",
    },
}


class _UnknownSelector(AssertionError):
    """Raised when the page object asks for markup this fake does not model."""


class _Element:
    def __init__(self, text: str = "", visible: bool = True, enabled: bool = True):
        self._text, self._visible, self._enabled = text, visible, enabled

    def inner_text(self) -> str:
        return self._text

    def is_visible(self) -> bool:
        return self._visible

    def is_enabled(self) -> bool:
        return self._enabled


class _FakePage:
    """Everything the page objects touch, and nothing more.

    An unknown selector RAISES rather than returning a permissive stub.  With a
    permissive stub the predicates answered True/False for markup the page object
    never registered, so a selector mutation left most cases green — the fake was
    absorbing exactly the defect it was built to expose.
    """

    def __init__(self, elements: dict[str, _Element]):
        self._elements = elements

    def locator(self, selector: str) -> _Element:
        try:
            return self._elements[selector]
        except KeyError:
            raise _UnknownSelector(
                f"the page object asked for {selector!r}, which this fake does "
                f"not model. Known: {sorted(self._elements)}"
            ) from None

    # Page objects set both at construction; ProductPage builds three of them
    # (itself plus the navbar and flash components).
    def set_default_timeout(self, _ms: float) -> None:
        pass

    def set_default_navigation_timeout(self, _ms: float) -> None:
        pass


def _product_page(version: AppVersion, *, stock_text: str, button: _Element):
    sel = _SELECTORS[version]
    page = _FakePage({sel["stock"]: _Element(stock_text), sel["button"]: button})
    return PageFactory.create(ProductPage, page, version=version)


@allure.epic("Framework")
@allure.feature("Product stock predicates can answer BOTH ways")
@pytest.mark.parametrize("version", [AppVersion.V1, AppVersion.V2])
class TestStockPredicates:
    @allure.story("A stocked product reads as in stock")
    @pytest.mark.regression
    def test_in_stock_is_true_for_a_count(self, version):
        page = _product_page(version, stock_text="In stock: 10",
                             button=_Element(visible=True, enabled=True))
        assert page.is_in_stock() is True

    @allure.story("An out-of-stock product reads as out of stock")
    @pytest.mark.parametrize("label", ["Out of stock", "OUT OF STOCK", "  out of stock  "])
    @pytest.mark.regression
    def test_in_stock_is_false_when_the_label_says_so(self, version, label):
        # The half nothing exercised.  Case and surrounding whitespace vary
        # because the predicate lowercases and strips, and both of those are
        # deletable without any other test noticing.
        page = _product_page(version, stock_text=label,
                             button=_Element(visible=True, enabled=True))
        assert page.is_in_stock() is False

    @allure.story("A visible, enabled button is available")
    @pytest.mark.regression
    def test_add_to_cart_available(self, version):
        page = _product_page(version, stock_text="In stock: 3",
                             button=_Element(visible=True, enabled=True))
        assert page.is_add_to_cart_available() is True

    @allure.story("Hidden OR disabled makes it unavailable — both terms matter")
    @pytest.mark.parametrize(
        "visible,enabled", [(False, True), (True, False), (False, False)]
    )
    @pytest.mark.regression
    def test_add_to_cart_unavailable(self, version, visible, enabled):
        # Both terms of the `and` are covered separately: with only one of them,
        # dropping the other from the predicate would go unnoticed.
        page = _product_page(version, stock_text="In stock: 3",
                             button=_Element(visible=visible, enabled=enabled))
        assert page.is_add_to_cart_available() is False
