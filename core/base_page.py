"""BasePage — the page-object base: navigation, readiness, action-log naming,
and the native Playwright toolkit shared by every page.

Locators and actions live on the page objects themselves as native Playwright
``Locator`` getters (``self.page.locator(...)`` / ``self.page.get_by_*``) called
directly (``.click()`` / ``.fill()`` / ``expect(...)``).  This base owns only
what is genuinely cross-cutting:

* **Navigation + readiness** — ``open`` (with HTTP-status guard) /
  ``navigate_to`` / ``navigate_to_and_wait`` (web-first ``wait_for_url``) and the
  ``PATH`` / ``is_page_loaded`` / ``wait_until_loaded`` contract, swept at
  class-definition time.
* **Action-log naming** — every ``@property`` returning a ``Locator`` is
  auto-tagged with its variable name (see ``_tag_locator_properties``), so the
  action / locate trail prints ``[element name]`` with no per-page work.
* **Page-level native helpers** — a click that loads a document
  (``_click_and_load``), dialog handling, multi-tab management, and
  reading a file the SUT hands over (``_download_via`` / ``keep_downloaded_*``).

Timeouts are expressed in **seconds** at the public boundary and converted to
Playwright's milliseconds via ``_ms``.  Named tiers (``FW_*``) let page objects
reference ``self._page_load_timeout`` instead of raw ms literals.
"""

from __future__ import annotations

import base64
import codecs
import functools
import logging
import urllib.request
import warnings
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Self, TypeVar
from urllib.parse import unquote, urlparse

import allure
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from config.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator, Page

logger = logging.getLogger(__name__)
T = TypeVar("T")

# Path(__file__) = <repo>/core/base_page.py  →  parents[1] = <repo>.  Same
# derivation tests/conftest.py uses: a relative FW_DOWNLOAD_DIR must land in
# the repo whatever directory pytest was started from.
_REPO_ROOT = Path(__file__).resolve().parents[1]

# A blob: URL exists only inside the tab, so the page reads it — and answers in
# base64: a JSON array of byte numbers costs up to four characters per byte over
# the driver, which turns a few-MB export into tens of MB of JSON.
_READ_BLOB_AS_BASE64 = """async (url) => {
    const bytes = new Uint8Array(await (await fetch(url)).arrayBuffer());
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    }
    return btoa(binary);
}"""


class NavigationHTTPError(RuntimeError):
    """``open()`` reached the SUT but the route answered 4xx/5xx, or a click
    loaded a page that answered 5xx.

    A dedicated subclass so callers can tell an ENVIRONMENT failure (SUT down,
    route removed) from the plain ``RuntimeError`` the framework reserves for
    programmer-contract violations.  Subclasses ``RuntimeError``, so any existing
    broad handler still catches it.
    """


def page_address(url: str, path: str) -> str:
    """What names a page in *url*: its path, and its ``#/route`` when *path* (a ``PATH``) has one.

    Parameters, percent-encoding and a trailing slash do not count; the root
    stays ``/``.  Compare two addresses only when BOTH went through this.
    """
    parts = urlparse(url)
    address = unquote(parts.path).rstrip("/") or "/"
    if "#" in path:
        address += "#" + unquote(parts.fragment).split("?")[0].rstrip("/")
    return address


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

    # Opt-out flag for the ``__init_subclass__`` wait_until_loaded WARNING only.
    # Meant for a PATH-marked stub outside ``pages/`` (a test double that is
    # never navigated to): ``navigate_to_and_wait`` still calls the method and
    # the BasePage stub still raises, and ``tests/test_readiness_contract.py``
    # still requires the method of every PATH page in ``pages/`` — no flag
    # exempts a real page from that.
    __skip_wait_until_loaded_check__: bool = False

    def __init_subclass__(cls, **kwargs) -> None:
        """Sanity sweep: warn if a navigable subclass forgot ``is_page_loaded``
        or ``wait_until_loaded``.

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

        if (
            not cls.__dict__.get("__skip_wait_until_loaded_check__", False)
            and not overridden("wait_until_loaded")
        ):
            warnings.warn(
                f"{cls.__module__}.{cls.__name__} defines PATH={own_path!r} but "
                f"does not override wait_until_loaded(), so navigating here "
                f"raises NotImplementedError at runtime. Override "
                f"wait_until_loaded() to block on a page-unique element, or set "
                f"__skip_wait_until_loaded_check__ = True on this class to "
                f"suppress this warning.",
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
        # Where :meth:`keep_downloaded_text` / ``_bytes`` file what the SUT hands
        # us, and whether :meth:`_download_via` may read the browser's own copy.
        self._download_dir = settings.downloads_dir(_REPO_ROOT)
        self._accept_downloads = settings.accept_downloads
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
        """Open ``base_url + PATH``, confirm the URL settled on ``PATH``, then
        block on the page's own ``wait_until_loaded()``.

        ``open()`` uses ``wait_until='domcontentloaded'``, which already follows
        the SUT's server-side 302 chain, so ``page.url`` is normally settled the
        moment ``goto`` returns.  We therefore check the landing path IMMEDIATELY
        and fast-fail with expected-vs-actual, rather than binding a redundant
        ``wait_for_url`` to the 30 s page-load tier that only ever pays off — for
        the full tier — on a mis-landing.  The brief grace below still
        covers a genuinely-pending redirect; ``timeout`` (default: probe tier)
        caps it.  The right URL is not a rendered page (a client-rendered SUT
        paints the anchor later), hence the readiness wait on top.
        """
        self.navigate_to(base_url)

        # Both sides carry the path of APP_URL (``https://host/app``), if it has one.
        expected = page_address(f"{base_url.rstrip('/')}{self.PATH}", self.PATH)

        def _landed(url: str) -> bool:
            return page_address(url, self.PATH) == expected

        # The action log renders a wait_for_url PREDICATE by its __name__ (a raw
        # function repr would print a memory address and nothing else useful), so
        # name it after what it actually waits for.  The trail then reads
        # ``Wait for URL path == '/cart'`` instead of ``Wait for URL _landed``.
        _landed.__name__ = f"path == {expected!r}"

        if _landed(self._page.url):
            # Common case: the server-side 302 already resolved inside goto.
            return self.wait_until_loaded()
        try:
            self._page.wait_for_url(
                _landed,
                wait_until="commit",    # only the address: a slow script is no wrong landing
                timeout=self._ms(timeout if timeout is not None else self._probe_timeout),
            )
        except PlaywrightTimeoutError as exc:
            # Deliberately the EXACT type.  A broad ``except Exception`` here
            # relabelled every failure as a routing problem: a crashed browser
            # (``TargetClosedError``) surfaced as "Navigation landed on ''",
            # because ``got`` is read from a dead page — sending the reader
            # hunting a redirect bug that does not exist.  Anything that is not
            # a landing timeout now propagates with its own type intact.
            got = page_address(self._page.url, self.PATH)
            raise RuntimeError(
                f"Navigation landed on {got!r}, expected {expected!r} "
                f"(opened {base_url.rstrip('/')}{self.PATH})."
            ) from exc
        return self.wait_until_loaded()

    def is_page_loaded(self) -> bool:
        """Page-readiness SNAPSHOT.  Override in each navigable page object.

        Default trusts the URL-path match alone (returns ``True``).  Each
        concrete page should override to anchor on a page-unique element
        (e.g. ``return self._title.is_visible()``).  It answers "is it rendered
        right now?" without waiting — use it after something already waited
        (``wait_until_loaded``), never as the wait itself.
        """
        return True

    def wait_until_loaded(self) -> Self:
        """Blocking readiness wait.  Override in every page object a test can
        land on — with or without a ``PATH``.

        ``navigate_to_and_wait`` and every action that navigates to a page
        return the destination through this, so the contract is
        declared on the base.  There is no safe generic wait (each page anchors
        on its own page-unique element — the same one ``is_page_loaded`` reads),
        so the base raises instead of silently not waiting: a
        ``NotImplementedError`` (which IS a ``RuntimeError``, the framework's
        programmer-contract signal) at the cause, with guidance.
        """
        raise NotImplementedError(
            f"{type(self).__module__}.{type(self).__name__} does not override "
            f"wait_until_loaded(). Every navigation destination must block on "
            f"a page-unique element and return self, e.g. "
            f"``expect(self._title).to_be_visible(); return self``."
        )

    def _click_and_load(self, locator: "Locator") -> None:
        """Click *locator* and wait until the document it loads is complete.

        Use it for every click that follows a link or submits a form, also one
        that comes back to the same URL (delete a row, save, filter).  A plain
        ``click()`` is not enough there:

        * it returns when the new document STARTS to arrive, so the next read can
          meet a half-drawn page and report a row that is still coming as absent;
        * it waits for the server's answer inside the ACTION tier (5 s), so a
          slower page fails as ``Locator.click: Timeout 5000ms`` although the
          click itself worked.

        Here the click keeps the action tier and the document gets the navigation
        tier (``FW_PAGE_LOAD_TIMEOUT``).  ``domcontentloaded`` as in :meth:`open`:
        the whole server-rendered page is there, and a slow image does not count.

        A click that changes the page WITHOUT loading a document (a menu, a radio
        button, an app that updates itself with ``fetch``) stays a native
        ``locator.click()`` followed by an ``expect`` on the element that changes.
        A link of a client-side router (the address changes, no document loads)
        may use this helper.  A link that opens a new tab needs
        ``page.expect_popup()``, a download :meth:`_download_via`.
        """
        clicked = False
        try:
            with self._page.expect_navigation(wait_until="domcontentloaded") as navigation:
                # The option only turns off the click's own, action-tier wait for
                # the navigation: the line above waits for it instead.
                locator.click(no_wait_after=True)
                clicked = True
        except PlaywrightTimeoutError as exc:
            if clicked:
                exc.add_note(
                    "The click worked, but no new document finished loading.  "
                    "Either the server is slow, or the browser refused to send the "
                    "form (a required field is empty, a value is outside its "
                    "min / max), or a confirm dialog was dismissed, or this click "
                    "loads no document at all — then use locator.click() and wait "
                    "for the element that changes."
                )
            raise
        # Only 5xx: a test of a refusal may well click its way to a 403 or 404.
        response = navigation.value
        if response is not None and response.status >= 500:
            raise NavigationHTTPError(
                f"The click loaded {response.url}, which returned HTTP "
                f"{response.status}: the application failed, not the element."
            )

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

    # ── Files the SUT hands us ───────────────────────────────
    def _download_via(self, trigger: "Callable[[], object]") -> tuple[str, bytes]:
        """Run *trigger* (the click that starts a download) and return the file
        as ``(suggested_filename, content)``.

        Click with ``no_wait_after=True``: a plain click waits for the server's answer
        inside the action tier (5 s), so a slow export fails as a click timeout.  An export
        the server answers with an error page fails here, waiting for the ``download``.

        ``FW_ACCEPT_DOWNLOADS`` is off by default (see ``Settings``), so the
        browser cancels the download; the ``download`` event still fires and
        still carries the URL, and the content is read from there instead: a
        ``data:`` URL is decoded here, a ``blob:`` URL — which only exists in
        the tab — is read by the page, and an http(s) URL is fetched again
        over the context's own ``request`` (same cookies as the page, so an
        authenticated export works).  That last one is a GET replay: an export
        the SUT produces only for a POST, or a one-time link the browser's own
        request already used up, cannot be read that way.  That is what
        ``FW_ACCEPT_DOWNLOADS=true`` is for — with it on, the browser's own
        copy is read instead.

        Private and callable-taking on purpose: a page object wraps it in a
        public method that returns DATA (rows, text), never a ``Download``.
        """
        with self._page.expect_download(timeout=self._ms(self._page_load_timeout)) as info:
            trigger()
        download = info.value
        name, url = download.suggested_filename, download.url
        if self._accept_downloads:
            return name, Path(download.path()).read_bytes()
        if url.startswith("data:"):
            with urllib.request.urlopen(url) as response:  # data: handler, no network
                return name, response.read()
        if url.startswith("blob:"):
            try:
                encoded = self._page.evaluate(_READ_BLOB_AS_BASE64, url)
            except Exception as exc:
                raise RuntimeError(
                    f"Download {name!r} is no longer readable from the page ({url}): "
                    f"an app that revokes its blob: URL right after the click leaves "
                    f"nothing to fetch.  Set FW_ACCEPT_DOWNLOADS=true to read the "
                    f"browser's own copy instead."
                ) from exc
            return name, base64.b64decode(encoded)
        response = self._page.context.request.get(url, timeout=self._ms(self._page_load_timeout))
        try:
            if not response.ok:
                raise RuntimeError(
                    f"Download {name!r} could not be fetched: HTTP {response.status} for {url}"
                )
            return name, response.body()
        finally:
            response.dispose()

    def keep_downloaded_text(self, file_name: str, text: str) -> str:
        """Save *text* as *file_name* under ``FW_DOWNLOAD_DIR``; return the path.

        The copy a HUMAN can open afterwards, in ``downloads/<env>/`` — per
        environment, not per run: the next run of the same environment
        replaces a file of the same name.  Takes the TEXT a caller already
        holds rather than a ``Download``: writing through ``Download.save_as``
        is the browser disk write that ``accept_downloads`` exists to avoid,
        and a ``Download`` is a Playwright handle no public page-object method
        may accept anyway.

        Exactly one UTF-8 BOM, so a saved CSV opens in Excel like a
        hand-downloaded one (a BOM the text already carries is not doubled),
        and line endings exactly as given.  Saving goes through
        :meth:`keep_downloaded_bytes`, so it shares its never-fail rule.
        """
        return self.keep_downloaded_bytes(
            file_name, codecs.BOM_UTF8 + text.lstrip("\ufeff").encode("utf-8"),
        )

    def keep_downloaded_bytes(self, file_name: str, data: bytes) -> str:
        """Save *data* as *file_name* under ``FW_DOWNLOAD_DIR``; return the path.

        The binary twin of :meth:`keep_downloaded_text`, for a format (XLSX,
        PDF, …) whose bytes a ``str`` round trip would corrupt.

        A copy for a human must never fail the test.  Windows locks a file
        that is open in Excel, so last run's ``orders.csv`` left open would
        make this write raise: on ``OSError`` the copy goes to a unique name
        beside it instead, and if even that fails the test goes on with a
        warning and ``""``.  Returns ``str``, not ``Path``, so a caller can log
        or attach it without the framework promising a filesystem type.
        """
        target = self._download_dir / file_name
        stamp = f"{datetime.now():%Y%m%d-%H%M%S-%f}"
        unique = target.with_name(f"{target.stem}_{stamp}{target.suffix}")
        for candidate in (target, unique):
            try:
                candidate.parent.mkdir(parents=True, exist_ok=True)
                candidate.write_bytes(data)
            except OSError as exc:
                logger.warning("Could not save downloaded %s to %s: %s", file_name, candidate, exc)
                continue
            logger.info("Saved downloaded %s to %s", file_name, candidate)
            return str(candidate)
        return ""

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
        switch to the page you just closed).  For a tab opened by a link a page
        object of its own is simpler (README, *Dialogs & multi-tab*).  With one
        object for both tabs (``expect_popup`` waits until the tab exists; without
        it ``-1`` is still the old one)::

            with self.page.expect_popup(timeout=self._ms(self._page_load_timeout)):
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
