"""BasePage — the page-object base: navigation, readiness, action-log naming,
and the native Playwright toolkit shared by every page.

Locators and actions live on the page objects themselves as native Playwright
``Locator`` getters (``self.page.locator(...)`` / ``self.page.get_by_*``) called
directly (``.click()`` / ``.fill()`` / ``expect(...)``).  This base owns only
what is genuinely cross-cutting:

* **Navigation + readiness** — ``open`` (with HTTP-status guard) /
  ``navigate_to`` / ``navigate_to_and_wait`` (web-first ``wait_for_url``) and the
  ``PATH`` / ``is_page_loaded`` contract, swept at class-definition time.
* **Action-log naming** — every ``@property`` returning a ``Locator`` is
  auto-tagged with its variable name (see ``_tag_locator_properties``), so the
  action / locate trail prints ``[element name]`` with no per-page work.
* **Page-level native helpers** — dialog handling and multi-tab management.

Timeouts are expressed in **seconds** at the public boundary and converted to
Playwright's milliseconds via ``_ms``.  Named tiers (``FW_*``) let page objects
reference ``self._page_load_timeout`` instead of raw ms literals.
"""

from __future__ import annotations

import functools
import logging
import warnings
from typing import TYPE_CHECKING, Self, TypeVar
from urllib.parse import urlparse

import allure
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from config.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

logger = logging.getLogger(__name__)
T = TypeVar("T")


class NavigationHTTPError(RuntimeError):
    """``open()`` reached the SUT but the route answered 4xx/5xx.

    A dedicated subclass so callers can tell an ENVIRONMENT failure (SUT down,
    route removed) from the plain ``RuntimeError`` the framework reserves for
    programmer-contract violations.  Subclasses ``RuntimeError``, so any existing
    broad handler still catches it.
    """


def _tag_locator_properties(cls) -> None:
    """Wrap every ``@property`` of *cls* so that, when its getter returns a
    ``Locator``, the Locator is tagged with the property's name (``_fw_name``).

    That name is what ``infrastructure/action_logging.py`` prints in the action /
    locate trail — so ``self.add_to_cart_button.click()`` logs
    ``Click [add to cart button] …`` with no per-page-object work.  Properties
    returning bool / str / list / a component are returned untouched.  Runs once
    per subclass at class-definition time (via ``__init_subclass__``), so it also
    covers every future page object automatically.  ``functools.wraps`` preserves
    the getter's ``__doc__``/metadata, so property docstrings stay visible.
    """
    from playwright.sync_api import Locator

    for attr_name, attr in list(cls.__dict__.items()):
        if not isinstance(attr, property) or attr.fget is None:
            continue
        label = attr_name.strip("_").replace("_", " ")

        def _wrap(fget, label):
            @functools.wraps(fget)
            def fget_named(self):
                loc = fget(self)
                if isinstance(loc, Locator):
                    try:
                        loc._fw_name = label
                        # RUNTIME class, not the defining one — a v2 override
                        # logs as [V2ProfilePage.last name], telling the reader
                        # which page object actually executed the step.
                        loc._fw_owner = type(self).__name__
                    except Exception:
                        pass
                return loc
            return fget_named

        setattr(cls, attr_name, property(_wrap(attr.fget, label), attr.fset, attr.fdel))


class BasePage:
    """Abstract base for every page object in the framework."""

    # Route marker: a non-empty PATH declares "this is a directly-addressable,
    # navigable page" — it documents the route and opts the class into the
    # readiness sweep below.  Component-style subclasses (navbars, modals) leave
    # it empty and the sweep ignores them.  Any ``navigate_to`` /
    # ``navigate_to_and_wait`` on a PATH-less page raises a loud RuntimeError.
    PATH: str = ""

    # Opt-out flag for the ``__init_subclass__`` is_page_loaded sweep.
    # Set ``True`` on abstract intermediate page classes that legitimately
    # don't override ``is_page_loaded`` (e.g. abstract form-page parents).
    __skip_is_page_loaded_check__: bool = False

    def __init_subclass__(cls, **kwargs) -> None:
        """Sanity sweep: warn if a navigable subclass forgot ``is_page_loaded``.

        Fires once at class-definition (import) time — converts a silent
        URL-only-readiness fallback into a ``UserWarning`` that surfaces in
        pytest's warnings summary (and, under ``-W error``, fails the run), so
        the adopter fixes it up front instead of bisecting a flaky nav.
        Emitted via ``warnings.warn`` rather than ``logger.warning`` because the
        sweep runs during the eager ``import pages.versions`` before any logging
        handler is attached, where a log record would be swallowed.
        """
        super().__init_subclass__(**kwargs)
        # Auto-tag locator properties with their variable name FIRST — before the
        # sweep's early returns, so component-style subclasses (no PATH: navbars,
        # flash) get their locators named too.
        _tag_locator_properties(cls)
        own_path = cls.__dict__.get("PATH")
        if not own_path:
            return  # Component / mixin — not a navigable page.

        def overridden(method_name: str) -> bool:
            # Defined on the class itself or an ancestor below BasePage — the
            # BasePage default/stub does not satisfy the contract.
            for base in cls.__mro__:
                if base is BasePage:
                    return False
                if method_name in base.__dict__:
                    return True
            return False

        if (
            not cls.__dict__.get("__skip_is_page_loaded_check__", False)
            and not overridden("is_page_loaded")
        ):
            warnings.warn(
                f"{cls.__module__}.{cls.__name__} defines PATH={own_path!r} but "
                f"does not override is_page_loaded(), so nothing anchors this "
                f"page's readiness on the DOM. Override is_page_loaded() to anchor "
                f"on a page-unique element, or set "
                f"__skip_is_page_loaded_check__ = True on this class to suppress "
                f"this warning.",
                UserWarning,
                stacklevel=2,
            )

    def __init__(self, page: "Page", timeout: float | None = None) -> None:
        self._page = page
        settings = get_settings()
        self._timeout = timeout if timeout is not None else settings.default_timeout
        # Named tiers (SECONDS) — page objects name a tier instead of a raw ms
        # literal, e.g. ``timeout=self._ms(self._probe_timeout)``. ``probe`` is
        # the short optional-element wait; ``page_load`` bounds navigation.
        self._probe_timeout = settings.probe_timeout
        self._page_load_timeout = settings.page_load_timeout
        # Playwright tracks ms internally — set the page-level default so callers
        # that omit ``timeout=`` inherit ``settings.default_timeout``.
        #
        # This governs ACTIONS on THIS page only. Assertions (``expect(...)``)
        # use the PROCESS-GLOBAL default bound ONCE per session in conftest to
        # ``FW_ASSERTION_TIMEOUT`` (30 s) — deliberately NOT re-bound here: a
        # page object built with an explicit ``timeout=`` would otherwise move
        # the assertion default for every later ``expect(...)`` in the process.
        # An explicit ctor timeout affects actions alone, and a non-standard
        # assertion overrides the global locally:
        # ``expect(x).to_be_visible(timeout=...)``.
        #
        # SCOPE: ``set_default_timeout`` is a property of the PAGE, and every
        # page object built for one test shares that same ``Page``.  So a
        # ``PageFactory.create(CartPage, page, timeout=60)`` holds only until
        # the next construction without ``timeout=`` — a navigator returning
        # the next page resets it to ``FW_DEFAULT_TIMEOUT``.  Pass the timeout
        # per call (``loc.click(timeout=…)``) when it must outlive that.
        self._page.set_default_timeout(self._ms(self._timeout))
        # …and NAVIGATION waits get their own tier.  Without this, Playwright
        # falls back to the action default for ``wait_for_url`` /
        # ``wait_for_load_state`` / ``go_back``, so every bare ``wait_for_url``
        # call across pages/ bounded a full page load by ``default_timeout``
        # (5 s) while the docs promised ``page_load_timeout`` (30 s) — a slow CI
        # runner then failed with "Timeout 5000ms exceeded ... waiting for
        # navigation", which reads as a broken app rather than a thin budget.
        # Setting it here means a call site names the tier by NOT passing one.
        self._page.set_default_navigation_timeout(self._ms(self._page_load_timeout))

    @staticmethod
    def _ms(timeout: float | None) -> float | None:
        """Convert seconds to milliseconds; ``None`` keeps the page default."""
        if timeout is None:
            return None
        return float(timeout) * 1000.0

    @property
    def page_load_timeout_ms(self) -> float:
        """The page-load tier in MILLISECONDS.

        For a caller that must hand an explicit timeout to a native Playwright
        API in ms — so the call site still names the tier (and stays tunable
        via ``FW_PAGE_LOAD_TIMEOUT``) instead of hardcoding a literal.

        **Currently zero call sites in ShopMock.**  Kept as the deliberate
        ms escape hatch for adopters, but note that its emptiness is itself
        evidence the seconds-at-the-boundary convention is not forcing anyone
        into awkward corners: inside the framework, ``self._ms(<tier>)`` at the
        Playwright call has covered every case so far.
        """
        return float(self._page_load_timeout) * 1000.0

    # ── Page handle ──────────────────────────────────────────
    @property
    def page(self) -> "Page":
        """Underlying Playwright ``Page`` (page objects build Locators off this)."""
        return self._page

    @property
    def current_url(self) -> str:
        return self._page.url

    # ── Navigation ───────────────────────────────────────────
    @allure.step("Open url: {url}")
    def open(self, url: str) -> Self:
        logger.info("Open url %s", url)
        response = self._page.goto(
            url,
            wait_until="domcontentloaded",
            timeout=self._ms(self._page_load_timeout),
        )
        # A 4xx/5xx here means the route is gone or erroring.  Without this check
        # goto() treats a 404 body as a successful navigation and the failure
        # surfaces two steps later as a confusing is_page_loaded / locator
        # timeout — raise at the cause instead, naming the status.
        if response is not None and response.status >= 400:
            raise NavigationHTTPError(
                f"Navigation to {url} returned HTTP {response.status}. "
                f"The route is missing or erroring — if the SUT removed this "
                f"feature, update or remove the page object / test that "
                f"navigates here."
            )
        return self

    def navigate_to(self, base_url: str) -> Self:
        """Open ``base_url + self.PATH``.

        URLs are owned by the page definition (``PATH``), not scattered across
        workflows.

        Raises:
            RuntimeError: if the page object did not define ``PATH``.
        """
        if not self.PATH:
            raise RuntimeError(
                f"{type(self).__name__} has no PATH attribute — define "
                f"`PATH = '/your/route'` as a class attribute on the page "
                f"object so navigate_to() knows where to go.  "
                f"See CONTRIBUTING.md."
            )
        url = f"{base_url.rstrip('/')}{self.PATH}"
        return self.open(url)

    def navigate_to_and_wait(self, base_url: str, *, timeout: float | None = None) -> Self:
        """Open ``base_url + PATH`` and confirm the URL settled on ``PATH``.

        ``open()`` uses ``wait_until='domcontentloaded'``, which already follows
        the SUT's server-side 302 chain, so ``page.url`` is normally settled the
        moment ``goto`` returns.  We therefore check the landing path IMMEDIATELY
        and fast-fail with expected-vs-actual, rather than binding a redundant
        ``wait_for_url`` to the 30 s page-load tier that only ever pays off — for
        the full tier — on a mis-landing.  The brief grace below still
        covers a genuinely-pending redirect; ``timeout`` (default: probe tier)
        caps it.
        """
        self.navigate_to(base_url)

        def _norm(path: str) -> str:
            """Trailing-slash-insensitive path, with the root surviving as ``/``.

            Both sides MUST go through this.  Normalising only ``PATH`` left a
            root-mounted page (``PATH = "/"``) permanently unable to land:
            ``expected`` became ``"/"`` while the observed side was
            ``"/".rstrip("/")`` — the empty string — so the predicate was False
            for the one URL that was actually correct, and the run died on the
            probe-tier timeout.  The error message then compared a normalised
            ``expected`` against a RAW ``got`` and read
            ``landed on '/', expected '/'``, which sends the reader looking for
            a redirect bug that does not exist.  No page in this repo mounts at
            the root, so nothing here exercised it — an adopter whose SUT has a
            landing page would have hit it on day one.
            """
            return path.rstrip("/") or "/"

        expected = _norm(self.PATH)

        def _landed(url: str) -> bool:
            return _norm(urlparse(url).path) == expected

        # The action log renders a wait_for_url PREDICATE by its __name__ (a raw
        # function repr would print a memory address and nothing else useful), so
        # name it after what it actually waits for.  The trail then reads
        # ``Wait for URL path == '/cart'`` instead of ``Wait for URL _landed``.
        _landed.__name__ = f"path == {expected!r}"

        if _landed(self._page.url):
            return self  # common case: server-side 302 already resolved by goto
        try:
            self._page.wait_for_url(
                _landed,
                timeout=self._ms(timeout if timeout is not None else self._probe_timeout),
            )
        except PlaywrightTimeoutError as exc:
            # Deliberately the EXACT type.  A broad ``except Exception`` here
            # relabelled every failure as a routing problem: a crashed browser
            # (``TargetClosedError``) surfaced as "Navigation landed on ''",
            # because ``got`` is read from a dead page — sending the reader
            # hunting a redirect bug that does not exist.  Anything that is not
            # a landing timeout now propagates with its own type intact.
            got = _norm(urlparse(self._page.url).path)
            raise RuntimeError(
                f"Navigation landed on {got!r}, expected {expected!r} "
                f"(opened {base_url.rstrip('/')}{self.PATH})."
            ) from exc
        return self

    def is_page_loaded(self) -> bool:
        """Page-readiness anchor.  Override in each navigable page object.

        Default trusts the URL-path match alone (returns ``True``).  Each
        concrete page should override to anchor on a page-unique element
        (e.g. ``return self._title.is_visible()``).
        """
        return True

    @allure.step("Refresh page")
    def refresh(self) -> None:
        logger.info("Refreshing page")
        self._page.reload(wait_until="domcontentloaded")

    def wait_for_page_load(self, timeout: float | None = None) -> None:
        """Wait until the load event fires (``document.readyState == 'complete'``).

        ``timeout`` defaults to the ``page_load`` tier (30 s), not the shorter
        action default — matching the method name / the page-load semantics.
        """
        t = timeout if timeout is not None else self._page_load_timeout
        self._page.wait_for_load_state("load", timeout=self._ms(t))

    def wait_for_network_idle(self, timeout: float | None = None) -> None:
        """Wait until there are no in-flight requests for 500 ms.

        ``timeout`` defaults to the ``page_load`` tier.  Last resort — prefer
        waiting for a concrete UI element via ``expect(...)``.  Playwright's
        ``networkidle`` heuristic trips on long-poll / SSE / WebSocket / HMR
        connections.
        """
        t = timeout if timeout is not None else self._page_load_timeout
        self._page.wait_for_load_state("networkidle", timeout=self._ms(t))

    # ── Dialogs (register the handler BEFORE the triggering action) ──
    @allure.step("Accept next dialog")
    def expect_dialog_accept(
        self,
        action: "Callable[[], T]",
        *,
        prompt_input: str | None = None,
    ) -> tuple[T, str]:
        """Run *action* with a handler that accepts dialogs for its duration.

        Registered with ``page.on`` and removed in a ``finally`` — NOT
        ``page.once``, which would stay armed and swallow the next unrelated
        dialog whenever the action raised none.  Consequence of ``on``: if one
        action raises SEVERAL dialogs they are all accepted, and the returned
        message is the LAST one.

        Returns ``(action_return_value, dialog_message)``.  Playwright requires
        the handler to be registered *before* the action that triggers the
        dialog::

            order_page, msg = self.expect_dialog_accept(
                lambda: self._cancel_button.click(),
            )
        """
        captured: dict[str, str] = {}

        def handler(dialog) -> None:
            captured["message"] = dialog.message
            if prompt_input is not None:
                dialog.accept(prompt_input)
            else:
                dialog.accept()

        # ``on`` + try/finally remove: a bare ``once`` that never fires (the
        # action raised no dialog) stays armed and could swallow the NEXT
        # unrelated dialog. Always tear the handler down.
        self._page.on("dialog", handler)
        try:
            result = action()
        finally:
            self._page.remove_listener("dialog", handler)
        return result, captured.get("message", "")

    @allure.step("Dismiss next dialog")
    def expect_dialog_dismiss(self, action: "Callable[[], T]") -> tuple[T, str]:
        """Run *action* with a handler that dismisses dialogs for its duration.

        Same ``on`` + ``finally`` shape as :meth:`expect_dialog_accept`; with
        several dialogs the returned message is the LAST one.
        """
        captured: dict[str, str] = {}

        def handler(dialog) -> None:
            captured["message"] = dialog.message
            dialog.dismiss()

        self._page.on("dialog", handler)
        try:
            result = action()
        finally:
            self._page.remove_listener("dialog", handler)
        return result, captured.get("message", "")

    # ── Window / tab management ──────────────────────────────
    @property
    def window_count(self) -> int:
        """Number of open pages in the current context."""
        return len(self._page.context.pages)

    def switch_to_window(self, index: int = 0) -> None:
        """Switch to a page within the current context by *index*.

        Index ``0`` is the original page; ``-1`` is the most recently opened.
        Re-points ``self.page`` so subsequent LOCATOR calls act on it.

        Components composed in ``__init__`` (``self.navbar`` / ``self.flash``)
        hold the ORIGINAL ``Page`` and are NOT re-pointed — during the
        interact-on-the-new-window phase they still act on the old one.  Do not
        use them until the window is switched back.
        """
        pages = self._page.context.pages
        if not (-len(pages) <= index < len(pages)):
            raise IndexError(
                f"Window index {index} out of range (open windows: {len(pages)})"
            )
        new_page = pages[index]
        new_page.bring_to_front()
        self._page = new_page
        # Actions + navigations — both defaults are PER-PAGE, so re-pointing at
        # another window must re-apply them or the new page silently falls back
        # to Playwright's own 30 s.  The assertion default is session-global
        # (bound once in conftest to FW_ASSERTION_TIMEOUT) and needs no re-apply.
        self._page.set_default_timeout(self._ms(self._timeout))
        self._page.set_default_navigation_timeout(self._ms(self._page_load_timeout))
        logger.info("Switched to window index %d", index)

    def close_current_window_and_switch(self, switch_to: int = 0) -> None:
        """Close the current page and switch to *switch_to* index.

        ``switch_to`` indexes the windows REMAINING after the close (you cannot
        switch to the page you just closed).  Typical after a link opens a tab::

            self._some_link.click()
            self.switch_to_window(-1)               # new tab
            # ... interact ...
            self.close_current_window_and_switch()  # back to main
        """
        ctx = self._page.context
        # Validate BEFORE closing, the same shape ``switch_to_window`` uses.  The
        # old order closed first and range-checked after, so a bad index destroyed
        # the current page and left ``self._page`` pointing at a closed Page: the
        # test's own teardown and the failure hook's screenshot then BOTH died with
        # TargetClosedError, burying the IndexError that actually explained the
        # failure.  The count to check against is the windows that will REMAIN —
        # that is what ``switch_to`` indexes — so discount the page being closed.
        remaining = sum(1 for _p in ctx.pages if _p is not self._page)
        if not (-remaining <= switch_to < remaining):
            raise IndexError(
                f"Window index {switch_to} out of range "
                f"(open windows after close: {remaining})"
            )
        self._page.close()
        pages = ctx.pages
        self._page = pages[switch_to]
        self._page.bring_to_front()
        self._page.set_default_timeout(self._ms(self._timeout))
        self._page.set_default_navigation_timeout(self._ms(self._page_load_timeout))
