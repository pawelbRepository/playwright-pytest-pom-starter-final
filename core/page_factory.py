"""PageFactory — resolve the correct page class for the active app version.

Usage::

    product_page = PageFactory.create(ProductPage, page)
    # Returns V2ProductPage when FW_APP_VERSION == "2.0", else ProductPage

The factory inspects ``Settings.app_version`` and looks up a
version-specific subclass registered via ``@version_page``.  If none
exists for the current version, the base class is used directly.
"""

from __future__ import annotations

import logging
import warnings
from typing import TYPE_CHECKING, TypeVar

from config.settings import get_settings
from core.base_page import BasePage
from core.types import AppVersion

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BasePage)

# Global registry: {(AbstractPageClass, AppVersion): ConcretePageClass}
_REGISTRY: dict[tuple[type[BasePage], AppVersion], type[BasePage]] = {}


def version_page(base: type[BasePage], version: AppVersion) -> Callable[[type[T]], type[T]]:
    """Class decorator — register a page for a specific version.

    Example::

        @version_page(ProductPage, AppVersion.V2)
        class V2ProductPage(ProductPage):
            ...
    """
    # Validate at decoration time — catches passing something that is not a
    # page class as ``base`` (e.g. the version enum itself,
    # ``@version_page(AppVersion.V2, AppVersion.V2)``) immediately, rather than
    # producing a confusing failure later in PageFactory.create.
    if not isinstance(base, type) or not issubclass(base, BasePage):
        raise TypeError(
            f"@version_page: 'base' must be a subclass of BasePage, "
            f"got {base!r}"
        )
    # Mirror of PageFactory.create's check: enforce that the
    # registry key type is an ``AppVersion``, not a bare string.  Because
    # ``AppVersion`` is a StrEnum a value-matching ``"2.0"`` WOULD resolve via
    # equality — but ``"v2"`` / ``"2"`` would not; the guard keeps keys typed and
    # fails fast at decoration rather than letting a mistyped version through.
    if not isinstance(version, AppVersion):
        raise TypeError(
            f"@version_page: 'version' must be an AppVersion member, "
            f"got {version!r}"
        )

    def decorator(cls: type[T]) -> type[T]:
        if not issubclass(cls, base):
            raise TypeError(
                f"@version_page: {cls.__name__} must subclass {base.__name__} "
                f"(got MRO: {[c.__name__ for c in cls.__mro__]})"
            )
        key = (base, version)
        if key in _REGISTRY:
            # warnings.warn (not logger.warning): @version_page runs at
            # import time before any logging handler is attached, so a log
            # record would be swallowed.  A duplicate registration is a real
            # bug (two overrides claiming the same base+version) that must
            # surface in pytest's warnings summary.
            warnings.warn(
                f"Overwriting PageFactory registration for {base.__name__} / "
                f"{version} — {_REGISTRY[key].__name__} is being replaced by "
                f"{cls.__name__}. Two @version_page overrides claim the same "
                f"(base, version); one will be unreachable.",
                UserWarning,
                stacklevel=2,
            )
        _REGISTRY[key] = cls
        logger.debug(
            "Registered %s -> %s (%s)",
            base.__name__,
            cls.__name__,
            version,
        )
        return cls

    return decorator


class PageFactory:
    """Create page objects respecting the configured app version."""

    @staticmethod
    def create(
        page_cls: type[T],
        page: "Page",
        *,
        version: AppVersion | None = None,
        timeout: float | None = None,
        **ctor_kwargs,
    ) -> T:
        """Return a version-specific instance of *page_cls*.

        Falls back to *page_cls* itself if no override is registered.
        If *version* is not provided, reads from Settings.

        Keyword-only ``version`` and ``timeout`` prevent silent typos
        (a positional 3rd arg would otherwise be interpreted as version).
        Symmetric with ``version_page()`` validation: rejects a non-``AppVersion``
        argument at the call site (type hygiene).  A StrEnum ``"2.0"`` would in fact
        resolve the V2 override via equality; it is non-matching strings like
        ``"v2"`` / ``"2"`` that would silently fall back to the base class.

        Extra keyword args (``**ctor_kwargs``) are forwarded verbatim to the
        page constructor — for a page parameterised beyond ``(page, timeout)``.
        No shipped ShopMock page needs extra ctor kwargs today; this is retained
        for forward-compatibility.  Without it the "route every construction
        through the factory" rule (enforced by
        tests/test_no_direct_page_construction.py) would make such a page
        UNCONSTRUCTIBLE: create() raised TypeError on any extra kwarg.
        """
        if version is not None and not isinstance(version, AppVersion):
            raise TypeError(
                f"version must be AppVersion or None, got {type(version).__name__}"
            )
        ver = version or get_settings().app_version
        key = (page_cls, ver)
        resolved_cls = _REGISTRY.get(key, page_cls)
        logger.info(
            "PageFactory:   %s (version=%s) -> %s",
            page_cls.__name__,
            ver,
            resolved_cls.__name__,
        )
        return resolved_cls(page, timeout=timeout, **ctor_kwargs)  # type: ignore[return-value]
