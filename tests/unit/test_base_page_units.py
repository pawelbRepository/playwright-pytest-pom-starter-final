"""Browser-free unit tests of BasePage seams (audit follow-ups)."""
from __future__ import annotations

import warnings
from unittest.mock import MagicMock

import allure
import pytest

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core.base_page import BasePage, NavigationHTTPError
from core.page_factory import PageFactory
from utils import screenshot
from utils.screenshot import attach_page_source
from utils.secret import Secret


@allure.epic("Framework")
@allure.feature("BasePage")
class TestBasePageUnits:
    @allure.story("open() raises NavigationHTTPError on a 4xx/5xx response")
    @pytest.mark.regression
    def test_open_raises_navigation_http_error_on_404(self):
        # Durable form of a check that was previously inline-only.
        page = MagicMock()
        page.goto.return_value.status = 404
        with pytest.raises(NavigationHTTPError):
            BasePage(page).open("http://sut/gone")
        assert issubclass(NavigationHTTPError, RuntimeError)  # backwards compatible


@allure.epic("Framework")
@allure.feature("BasePage")
class TestNavigateToAndWaitCatchesExactly:
    """``navigate_to_and_wait`` must relabel ONLY a landing timeout.

    The wrong-landing message reads ``got`` off the live page, so relabelling an
    unrelated failure (a crashed browser, a closed context) produces
    "Navigation landed on ''" and points the reader at a routing bug that does
    not exist.  Pins the narrowed ``except``.
    """

    @staticmethod
    def _page_landing_elsewhere(raising: Exception):
        page = MagicMock()
        page.url = "http://sut/somewhere-else"
        page.goto.return_value.status = 200
        page.wait_for_url.side_effect = raising
        return page

    @allure.story("A landing timeout becomes the expected-vs-actual RuntimeError")
    @pytest.mark.regression
    def test_timeout_is_relabelled(self):
        class _Page(BasePage):
            # Documented opt-out: this stub exists to exercise the navigation
            # branch, not to model a real page, so the readiness sweep would
            # only add noise.
            __skip_is_page_loaded_check__ = True
            PATH = "/catalog"

            def wait_until_loaded(self):
                return self

        page = self._page_landing_elsewhere(PlaywrightTimeoutError("timeout"))
        with pytest.raises(RuntimeError, match="Navigation landed on") as excinfo:
            _Page(page).navigate_to_and_wait("http://sut")
        assert isinstance(excinfo.value.__cause__, PlaywrightTimeoutError)

    @allure.story("Any other error propagates with its own type")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "error", [RuntimeError("browser crashed"), ValueError("bad predicate")]
    )
    def test_other_errors_propagate_unchanged(self, error):
        class _Page(BasePage):
            # Documented opt-out: this stub exists to exercise the navigation
            # branch, not to model a real page, so the readiness sweep would
            # only add noise.
            __skip_is_page_loaded_check__ = True
            PATH = "/catalog"

            def wait_until_loaded(self):
                return self

        page = self._page_landing_elsewhere(error)
        with pytest.raises(type(error)) as excinfo:
            _Page(page).navigate_to_and_wait("http://sut")
        assert "Navigation landed on" not in str(excinfo.value), (
            "a non-timeout failure must not be disguised as a routing problem"
        )


@allure.epic("Framework")
@allure.feature("BasePage: readiness sweep")
class TestInitSubclassReadinessSweep:
    """The `__init_subclass__` sweep is the framework's loudest adopter guard.

    It is what turns "forgot `is_page_loaded` on a new navigable page" from a
    silent URL-only readiness fallback into a warning at import time.  It had no
    test at all, so every branch — the PATH gate, the inheritance walk, the
    documented opt-out — could be deleted or inverted with the suite still green.

    `warnings.catch_warnings(record=True)` is the whole mechanism: the sweep
    deliberately uses `warnings.warn` rather than `logger.warning`, because it
    runs during the eager `import pages.versions` before any logging handler
    exists.  Asserting on the record therefore also pins that choice.
    """

    # The two halves of the readiness contract are swept independently, so each
    # test supplies the half it is NOT about — otherwise a single missing method
    # would show up as two warnings and the counts below would test nothing.
    _LOADED = staticmethod(lambda self: True)
    _SETTLES = staticmethod(lambda self: self)

    @staticmethod
    def _define(**namespace):
        """Define a BasePage subclass and return the warnings it raised."""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            type("_Probe", (BasePage,), namespace)
        return [w for w in caught if issubclass(w.category, UserWarning)]

    @allure.story("A navigable page without is_page_loaded warns, naming the class")
    @pytest.mark.regression
    def test_navigable_without_override_warns(self):
        caught = self._define(PATH="/thing", wait_until_loaded=self._SETTLES)
        assert len(caught) == 1, f"expected exactly one warning, got {caught}"
        message = str(caught[0].message)
        assert "_Probe" in message, "the warning must name the offending class"
        assert "is_page_loaded" in message and "__skip_is_page_loaded_check__" in message, (
            "the warning must name both the fix and the documented opt-out"
        )

    @allure.story("A navigable page without wait_until_loaded warns, naming the class")
    @pytest.mark.regression
    def test_navigable_without_wait_until_loaded_warns(self):
        caught = self._define(PATH="/thing", is_page_loaded=self._LOADED)
        assert len(caught) == 1, f"expected exactly one warning, got {caught}"
        message = str(caught[0].message)
        assert "_Probe" in message, "the warning must name the offending class"
        assert "wait_until_loaded" in message and "__skip_wait_until_loaded_check__" in message, (
            "the warning must name both the fix and the documented opt-out"
        )
        assert "NotImplementedError" in message, (
            "the warning must say what happens at runtime, not just that a method is missing"
        )

    @allure.story("A page missing both halves gets one warning per half")
    @pytest.mark.regression
    def test_missing_both_warns_twice(self):
        messages = [str(w.message) for w in self._define(PATH="/thing")]
        assert len(messages) == 2, f"expected two warnings, got {messages}"
        assert any("is_page_loaded()" in m for m in messages)
        assert any("wait_until_loaded()" in m for m in messages)

    @allure.story("Overriding both readiness methods satisfies the sweep")
    @pytest.mark.regression
    def test_override_silences_it(self):
        assert self._define(
            PATH="/thing", is_page_loaded=self._LOADED, wait_until_loaded=self._SETTLES,
        ) == []

    @allure.story("An INHERITED override counts — the walk stops at BasePage")
    @pytest.mark.regression
    def test_inherited_override_counts(self):
        # A walk that looked at `cls.__dict__` alone would warn on any subclass
        # that inherits its readiness methods instead of redefining them.  (The
        # shipped v2 overrides do not reach this branch at all — they declare no
        # PATH of their own, so the gate above returns first.  This pins the
        # walk for the case that DOES reach it: a subclass that re-declares PATH.)
        parent = type("_Parent", (BasePage,), {
            "PATH": "/thing", "is_page_loaded": self._LOADED, "wait_until_loaded": self._SETTLES,
        })
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            type("_Child", (parent,), {"PATH": "/thing"})
        assert [w for w in caught if issubclass(w.category, UserWarning)] == []

    @allure.story("A component (no PATH) is not navigable and is never swept")
    @pytest.mark.regression
    def test_component_without_path_is_exempt(self):
        # navbars / flash live here: they are BasePage subclasses with no route.
        assert self._define() == []

    @allure.story("The documented opt-outs suppress their own warning, and only that one")
    @pytest.mark.regression
    def test_documented_opt_out_is_honoured(self):
        assert self._define(
            PATH="/thing", __skip_is_page_loaded_check__=True, wait_until_loaded=self._SETTLES,
        ) == []
        assert self._define(
            PATH="/thing", __skip_wait_until_loaded_check__=True, is_page_loaded=self._LOADED,
        ) == []
        only_one = self._define(PATH="/thing", __skip_is_page_loaded_check__=True)
        assert len(only_one) == 1 and "wait_until_loaded" in str(only_one[0].message), (
            "opting out of one half must not silence the other"
        )

    @allure.story("The opt-out is NOT inherited — each class opts out for itself")
    @pytest.mark.regression
    def test_opt_out_does_not_leak_to_subclasses(self):
        # Read via `cls.__dict__`, not `getattr`, on purpose: an inherited
        # opt-out would silently exempt a whole branch of the page tree from the
        # guard, which is the opposite of a sweep.
        parent = type("_OptedOut", (BasePage,), {
            "PATH": "/thing", "__skip_is_page_loaded_check__": True,
            "__skip_wait_until_loaded_check__": True,
        })
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            type("_Heir", (parent,), {"PATH": "/other"})
        assert len([w for w in caught if issubclass(w.category, UserWarning)]) == 2


@allure.epic("Framework")
@allure.feature("BasePage: readiness wait")
class TestWaitUntilLoaded:
    """``wait_until_loaded`` is the blocking half of readiness.

    The base cannot guess a page's anchor, so its stub must fail LOUDLY at the
    cause rather than return without waiting; and ``navigate_to_and_wait`` must
    hand the destination back THROUGH it on every landing branch, or "the URL is
    right" would again stand in for "the page is rendered".
    """

    @allure.story("The BasePage stub raises NotImplementedError naming the class")
    @pytest.mark.regression
    def test_stub_raises_with_guidance(self):
        class _Component(BasePage):  # no PATH — the sweep stays silent
            pass

        with pytest.raises(NotImplementedError, match=r"_Component.*wait_until_loaded") as excinfo:
            _Component(MagicMock()).wait_until_loaded()
        assert isinstance(excinfo.value, RuntimeError), (
            "NotImplementedError is the framework's programmer-contract signal "
            "only because it IS a RuntimeError"
        )

    @staticmethod
    def _tracking_page_class():
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = "/catalog"
            calls: list[str] = []
            # Returned INSTEAD of self, so a navigate_to_and_wait that called
            # the wait but then returned ``self`` anyway is caught.
            settled = object()

            def wait_until_loaded(self):
                self.calls.append(self._page.url)
                return self.settled

        return _Page

    @allure.story("An immediate landing returns through wait_until_loaded")
    @pytest.mark.regression
    def test_immediate_landing_waits_for_the_page(self):
        cls = self._tracking_page_class()
        page = MagicMock()
        page.url = "http://sut/catalog"
        page.goto.return_value.status = 200

        landed = cls(page).navigate_to_and_wait("http://sut")

        assert cls.calls == ["http://sut/catalog"]
        assert landed is cls.settled, "the page must be handed back BY wait_until_loaded()"

    @allure.story("A landing after a pending redirect also returns through it")
    @pytest.mark.regression
    def test_late_landing_waits_for_the_page(self):
        cls = self._tracking_page_class()
        page = MagicMock()
        page.url = "http://sut/sso/callback"
        page.goto.return_value.status = 200

        def settle(predicate, timeout, wait_until):
            assert wait_until == "commit"   # a slow image or script is no wrong landing
            page.url = "http://sut/catalog"

        page.wait_for_url.side_effect = settle

        landed = cls(page).navigate_to_and_wait("http://sut")

        assert cls.calls == ["http://sut/catalog"], (
            "the readiness wait must run on the page the redirect settled on"
        )
        assert landed is cls.settled, "the page must be handed back BY wait_until_loaded()"

    @allure.story("A mis-landing raises BEFORE any readiness wait")
    @pytest.mark.regression
    def test_mis_landing_never_waits(self):
        cls = self._tracking_page_class()
        page = MagicMock()
        page.url = "http://sut/login"
        page.goto.return_value.status = 200
        page.wait_for_url.side_effect = PlaywrightTimeoutError("timeout")

        with pytest.raises(RuntimeError, match="Navigation landed on"):
            cls(page).navigate_to_and_wait("http://sut")
        assert cls.calls == [], (
            "waiting for the catalog's anchor on /login would replace the routing "
            "message with an unrelated expect() timeout"
        )


class _StubLocator:
    """Stands in for ``playwright.sync_api.Locator`` in the auto-tag tests.

    ``_tag_locator_properties`` imports ``Locator`` INSIDE the function, so
    patching the attribute on ``playwright.sync_api`` is enough to make the
    ``isinstance`` gate accept this — no browser, no real Locator needed.
    """


@allure.epic("Framework")
@allure.feature("BasePage: locator auto-naming")
class TestLocatorAutoTagging:
    """The other half of the ``_fw_name`` / ``_fw_owner`` protocol.

    ``infrastructure/action_logging.py`` READS these two attributes to print
    ``Click [V2ProfilePage.last name] …``; ``tests/unit/test_action_logging_units.py``
    pins the reading half and the explicit ``named()`` helper.  Nothing pinned the
    WRITING half — the ``__init_subclass__`` auto-tag — so the whole action trail
    could silently degrade to bare selectors while both modules' own tests passed.
    """

    @staticmethod
    def _page_class(monkeypatch, **properties):
        monkeypatch.setattr("playwright.sync_api.Locator", _StubLocator)
        return type("_Probe", (BasePage,), {
            "__skip_is_page_loaded_check__": True, **properties,
        })

    @allure.story("A Locator property is tagged with its own name, underscores stripped")
    @pytest.mark.regression
    def test_property_name_becomes_fw_name(self, monkeypatch):
        cls = self._page_class(monkeypatch, _add_to_cart_button=property(lambda self: _StubLocator()))
        loc = cls(MagicMock())._add_to_cart_button
        assert loc._fw_name == "add to cart button", (
            "the log label is derived from the attribute name; without it every "
            "step prints a bare CSS selector"
        )

    @allure.story("_fw_owner is the RUNTIME class, so a v2 override identifies itself")
    @pytest.mark.regression
    def test_fw_owner_is_the_runtime_class(self, monkeypatch):
        base = self._page_class(monkeypatch, _title=property(lambda self: _StubLocator()))
        v2 = type("_V2Probe", (base,), {})
        assert base(MagicMock())._title._fw_owner == "_Probe"
        assert v2(MagicMock())._title._fw_owner == "_V2Probe", (
            "a v2 override must log under its own name — that is how the trail "
            "tells you which page object actually ran the step"
        )

    @allure.story("Non-Locator properties are returned untouched")
    @pytest.mark.regression
    @pytest.mark.parametrize("value", ["a css string", 3, True, None])
    def test_non_locator_properties_pass_through(self, monkeypatch, value):
        # The row-relative ``_..._css`` string templates go through here too.
        cls = self._page_class(monkeypatch, _row_css=property(lambda self: value))
        assert cls(MagicMock())._row_css == value

    @allure.story("The property's docstring survives the wrapping")
    @pytest.mark.regression
    def test_docstring_is_preserved(self, monkeypatch):
        def _getter(self):
            """The submit button."""
            return _StubLocator()

        cls = self._page_class(monkeypatch, _submit=property(_getter))
        assert cls._submit.__doc__ == "The submit button.", (
            "functools.wraps is what keeps property docs visible in the IDE"
        )


@allure.epic("Framework")
@allure.feature("BasePage: root-mounted pages")
class TestNavigateToAndWaitHandlesRootPath:
    """``PATH = "/"`` must be able to land.

    The landing predicate normalised only one side, so ``expected`` was ``"/"``
    while the observed side was ``"/".rstrip("/")`` — the empty string.  For a
    root-mounted page the predicate was therefore False on the one URL that was
    correct: the run burned the probe tier and died with the self-contradictory
    ``landed on '/', expected '/'``.  No page in this repo mounts at the root,
    which is exactly why it survived; an adopter with a landing page hits it
    immediately.
    """

    @staticmethod
    def _page_at(url: str):
        page = MagicMock()
        page.url = url
        page.goto.return_value.status = 200
        return page

    @allure.story("A root-mounted page lands on / without waiting")
    @pytest.mark.regression
    @pytest.mark.parametrize("url", ["http://sut/", "http://sut"])
    def test_root_path_lands(self, url):
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = "/"

            def wait_until_loaded(self):
                return self

        page = self._page_at(url)
        _Page(page).navigate_to_and_wait("http://sut")
        # The URL was already correct, so the predicate must have short-circuited
        # before binding a wait.  ``assert_not_called`` raises on its own — no
        # ``assert`` keyword, and no trailing message tuple.
        page.wait_for_url.assert_not_called()

    @allure.story("A root-mounted page still detects a real mis-landing")
    @pytest.mark.regression
    def test_root_path_still_reports_mis_landing(self):
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = "/"

            def wait_until_loaded(self):
                return self

        page = self._page_at("http://sut/login")
        page.wait_for_url.side_effect = PlaywrightTimeoutError("timeout")
        with pytest.raises(RuntimeError) as excinfo:
            _Page(page).navigate_to_and_wait("http://sut")
        assert "'/login'" in str(excinfo.value) and "'/'" in str(excinfo.value), (
            f"message must contrast the two paths, got: {excinfo.value}"
        )

    @allure.story("A PATH declared WITH a trailing slash still lands")
    @pytest.mark.regression
    @pytest.mark.parametrize("url", ["http://sut/admin", "http://sut/admin/"])
    def test_trailing_slash_in_PATH_lands(self, url):
        # `AdminDashboardPage.PATH = "/admin/"` ships with a trailing slash, so
        # the EXPECTED side of the comparison must be normalised too.  The first
        # attempt to verify this mutated the normalising of PATH to
        # `self.PATH.rstrip("/")`, which only removes the `or "/"` half — the
        # root-path tests below caught that and the trailing-slash half stayed
        # unpinned.  `expected = self.PATH` (no normalisation at all) survived
        # the entire 371-test suite.  This is the case that kills it.
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = "/admin/"

            def wait_until_loaded(self):
                return self

        page = self._page_at(url)
        _Page(page).navigate_to_and_wait("http://sut")
        page.wait_for_url.assert_not_called()

    @allure.story("The mis-landing message reports both sides normalised")
    @pytest.mark.regression
    def test_message_contrasts_normalised_paths(self):
        # Before both sides were normalised the message could read
        # "landed on '/', expected '/'" — self-contradictory, and it sent the
        # reader after a redirect bug that did not exist.  Pinning the message
        # keeps `got` on the same footing as `expected`.
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = "/catalog"

            def wait_until_loaded(self):
                return self

        page = self._page_at("http://sut/login/")
        page.wait_for_url.side_effect = PlaywrightTimeoutError("timeout")
        with pytest.raises(RuntimeError) as excinfo:
            _Page(page).navigate_to_and_wait("http://sut")
        msg = str(excinfo.value)
        assert "'/login'" in msg, f"trailing slash leaked into the message: {msg}"
        assert "'/catalog'" in msg

    @allure.story("A trailing slash on the observed URL is not a mis-landing")
    @pytest.mark.regression
    def test_trailing_slash_is_normalised_both_sides(self):
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = "/catalog"

            def wait_until_loaded(self):
                return self

        page = self._page_at("http://sut/catalog/")
        _Page(page).navigate_to_and_wait("http://sut")
        page.wait_for_url.assert_not_called()


@allure.epic("Framework")
@allure.feature("BasePage: an address with a path or a hash route")
class TestNavigateToAndWaitOutsideTheRoot:
    """``APP_URL`` may carry a path (``https://host/app``) and ``PATH`` a ``#/route``.

    The browser's path was compared with ``PATH`` alone, so neither could ever land.
    """

    @staticmethod
    def _open(app_url: str, path: str, landed_on: str) -> MagicMock:
        class _Page(BasePage):
            __skip_is_page_loaded_check__ = True
            PATH = path

            def wait_until_loaded(self):
                return self

        page = MagicMock()
        page.url = landed_on
        page.goto.return_value.status = 200
        page.wait_for_url.side_effect = PlaywrightTimeoutError("timeout")
        _Page(page).navigate_to_and_wait(app_url)
        return page

    @allure.story("The right page lands at once")
    @pytest.mark.regression
    @pytest.mark.parametrize(("app_url", "path", "landed_on"), [
        ("http://sut/app", "/tasks", "http://sut/app/tasks"),
        ("http://sut/app/", "/tasks", "http://sut/app/tasks/?page=1"),
        ("http://sut/app", "/", "http://sut/app/"),
        ("http://sut", "/tasks?tab=open", "http://sut/tasks?tab=open"),
        ("http://sut/app", "/#/tasks", "http://sut/app/#/tasks?page=1"),
        ("http://sut", "/zg\u0142oszenia", "http://sut/zg%C5%82oszenia"),
        ("http://sut", "/#/zg\u0142oszenia", "http://sut/#/zg%C5%82oszenia/"),
    ])
    def test_lands(self, app_url, path, landed_on):
        self._open(app_url, path, landed_on).wait_for_url.assert_not_called()

    @allure.story("A redirect is still noticed, and named")
    @pytest.mark.regression
    @pytest.mark.parametrize(("app_url", "path", "landed_on", "message"), [
        ("http://sut/app", "/tasks", "http://sut/app/login", "landed on '/app/login', expected '/app/tasks'"),
        ("http://sut/app", "/tasks", "http://sut/tasks", "landed on '/tasks', expected '/app/tasks'"),
        ("http://sut", "/#/tasks", "http://sut/#/login", "landed on '/#/login', expected '/#/tasks'"),
    ])
    def test_mis_landing(self, app_url, path, landed_on, message):
        with pytest.raises(RuntimeError, match=message):
            self._open(app_url, path, landed_on)


@allure.epic("Framework")
@allure.feature("BasePage: window handling")
class TestCloseCurrentWindowAndSwitch:
    """A bad ``switch_to`` must be REPORTED, not buried under the wreckage.

    The range check runs before ``self._page.close()`` on purpose.  With the old
    close-then-check order a wrong index destroyed the current page first and
    left ``self._page`` pointing at a closed Page, so the failure hook's
    screenshot and the test's own teardown both died with TargetClosedError and
    the IndexError that actually explained the failure never reached the report.

    Ordering is invisible to every other test here — reverting to close-first
    leaves the whole browser-free suite green — so the load-bearing assertion is
    not the exception type but ``close`` never having run.
    """

    @staticmethod
    def _two_windows():
        """Two pages sharing one context, with a close that really drops one.

        A no-op ``close`` would let the wrong-order implementation pass: the
        page would still be in ``context.pages`` afterwards, so the index would
        resolve and nothing would look broken.
        """
        first, second = MagicMock(), MagicMock()
        context = MagicMock()
        context.pages = [first, second]
        first.context = context
        second.context = context
        first.close.side_effect = lambda: context.pages.remove(first)
        return first, second

    @allure.story("The happy path closes this window and adopts the survivor")
    @pytest.mark.regression
    def test_closes_and_adopts_the_remaining_window(self):
        first, second = self._two_windows()
        base = BasePage(first)

        base.close_current_window_and_switch()

        first.close.assert_called_once()
        assert base.page is second, (
            "the surviving window was not adopted — subsequent steps would run "
            "against the page that was just closed"
        )
        second.bring_to_front.assert_called_once()

    @allure.story("An out-of-range index raises BEFORE anything is closed")
    @pytest.mark.regression
    @pytest.mark.parametrize("switch_to", [1, 5, -2])
    def test_bad_index_raises_without_closing(self, switch_to):
        # ``switch_to`` indexes the windows REMAINING after the close, and with
        # two open exactly one remains — so only 0 and -1 are addressable.  1 is
        # the natural off-by-one (indexing the list as it looks right now), 5 is
        # nonsense, -2 walks off the other end.
        first, second = self._two_windows()
        base = BasePage(first)

        with pytest.raises(IndexError, match="out of range"):
            base.close_current_window_and_switch(switch_to)

        # ``assert_not_called`` raises on its own — no ``assert`` keyword, and
        # no trailing message tuple.  This is the whole fix: the window is still
        # open, so the screenshot hook and teardown still have a live Page and
        # the IndexError above is what the reader sees.
        first.close.assert_not_called()
        assert base.page is first, "self._page must still point at the live window"


@allure.epic("Framework")
@allure.feature("BasePage: helpers no example page has to use")
class TestNativeHelpers:
    """Once the example pages are gone, nothing else runs these."""

    @staticmethod
    def _page_with_a_dialog(dialog):
        """A page on which ``page.show()`` opens *dialog* for whoever listens."""
        page, handlers = MagicMock(), []
        page.on.side_effect = lambda _event, handler: handlers.append(handler)
        page.remove_listener.side_effect = lambda _event, handler: handlers.remove(handler)
        page.show.side_effect = lambda: [handler(dialog) for handler in handlers] and "done"
        return page, handlers

    @pytest.mark.regression
    @pytest.mark.parametrize(("helper", "kwargs", "called", "with_args"), [
        ("expect_dialog_accept", {}, "accept", ()),
        ("expect_dialog_accept", {"prompt_input": "yes"}, "accept", ("yes",)),
        ("expect_dialog_dismiss", {}, "dismiss", ()),
    ])
    def test_a_dialog_is_answered_and_read(self, helper, kwargs, called, with_args):
        dialog = MagicMock(message="Delete it?")
        page, handlers = self._page_with_a_dialog(dialog)

        assert getattr(BasePage(page), helper)(page.show, **kwargs) == ("done", "Delete it?")

        getattr(dialog, called).assert_called_once_with(*with_args)
        getattr(dialog, {"accept": "dismiss", "dismiss": "accept"}[called]).assert_not_called()
        assert handlers == [], "the handler would answer the next dialog too"

    @pytest.mark.regression
    @pytest.mark.parametrize("helper", ["expect_dialog_accept", "expect_dialog_dismiss"])
    def test_a_failed_action_leaves_no_dialog_handler(self, helper):
        page, handlers = self._page_with_a_dialog(MagicMock())
        with pytest.raises(ZeroDivisionError):
            getattr(BasePage(page), helper)(lambda: 1 / 0)
        assert handlers == []

    @pytest.mark.regression
    def test_refresh_reloads(self):
        page = MagicMock()
        BasePage(page).refresh()
        page.reload.assert_called_once_with(wait_until="domcontentloaded")

    @pytest.mark.regression
    @pytest.mark.parametrize(("helper", "state"), [
        ("wait_for_page_load", "load"), ("wait_for_network_idle", "networkidle"),
    ])
    def test_a_page_wait_names_its_state_and_its_tier(self, helper, state):
        page = MagicMock()
        base = BasePage(page)
        getattr(base, helper)()
        page.wait_for_load_state.assert_called_once_with(state, timeout=base.page_load_timeout_ms)

    @pytest.mark.regression
    def test_windows_are_counted_and_a_missing_one_is_reported(self):
        page = MagicMock()
        page.context.pages = [page, MagicMock()]
        base = BasePage(page)
        assert base.window_count == 2
        with pytest.raises(IndexError, match="open windows: 2"):
            base.switch_to_window(2)

    @pytest.mark.regression
    def test_navigate_to_without_a_path_says_so(self):
        page = MagicMock()
        with pytest.raises(RuntimeError, match="has no PATH"):
            BasePage(page).navigate_to("http://sut")
        page.goto.assert_not_called()

    @pytest.mark.regression
    def test_the_factory_hands_everything_to_the_page(self):
        class _Page(BasePage):
            def __init__(self, page, timeout=None, *, row=None):
                super().__init__(page, timeout)
                self.row = row

        built = PageFactory.create(_Page, MagicMock(), timeout=7, row=3)
        assert (built._timeout, built.row) == (7, 3)
        with pytest.raises(TypeError, match="AppVersion"):
            PageFactory.create(_Page, MagicMock(), version="v2")


@allure.epic("Framework")
@allure.feature("Failure artifacts")
class TestCollectArtifactPages:
    @allure.story("collect_artifact_pages returns every open page across contexts")
    @pytest.mark.regression
    def test_collects_all_open_pages_across_contexts(self):
        # The hook must see the approver's page (2nd context), not only
        # the first funcarg page (the logged-out owner).
        from utils.screenshot import collect_artifact_pages
        owner, approver, closed = MagicMock(), MagicMock(), MagicMock()
        owner.is_closed.return_value = False
        approver.is_closed.return_value = False
        closed.is_closed.return_value = True
        ctx1, ctx2 = MagicMock(), MagicMock()
        ctx1.pages = [owner, closed]
        ctx2.pages = [approver]
        owner.context.browser.contexts = [ctx1, ctx2]
        assert collect_artifact_pages(owner) == [owner, approver]

    @allure.story("collect_artifact_pages degrades to the given page on any error")
    @pytest.mark.regression
    def test_degrades_to_single_page_on_error(self):
        from utils.screenshot import collect_artifact_pages
        broken = MagicMock()
        type(broken).context = property(lambda self: (_ for _ in ()).throw(RuntimeError))
        assert collect_artifact_pages(broken) == [broken]


@allure.epic("Framework")
@allure.feature("Failure artifacts")
class TestSecretsInTheArtifacts:
    @allure.story("The attached page source and console do not hold a typed password")
    @pytest.mark.regression
    def test_attachments_hide_a_secret(self, monkeypatch):
        attached = []
        monkeypatch.setattr(screenshot.allure, "attach", lambda body, **_kwargs: attached.append(body))
        Secret('p&"ss1')
        page = MagicMock()
        page.content.return_value = '<input type="password" value="p&amp;&quot;ss1">'
        monkeypatch.setitem(screenshot._CONSOLE_BUFFERS, page, ["[ERROR] GET /login?password=p%26%22ss1"])

        screenshot.attach_page_source(page)
        screenshot.attach_browser_logs(page)

        assert attached == ['<input type="password" value="****">', "[ERROR] GET /login?password=****"]


@allure.epic("Framework")
@allure.feature("Failure artifacts")
class TestPageSourceOfAFrozenPage:
    @allure.story("A page that no longer answers is not asked for its HTML")
    @pytest.mark.regression
    def test_content_is_not_requested(self):
        # ``page.content()`` has no timeout: on a frozen page it would hold up the
        # whole run, from inside the failure hook.
        page = MagicMock()
        page.wait_for_selector.side_effect = TimeoutError("Timeout 5000ms exceeded.")

        attach_page_source(page)  # must not raise either

        page.content.assert_not_called()
