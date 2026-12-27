"""Guard: every page can be WAITED on, and every navigation waits.

``BasePage.wait_until_loaded`` raises ``NotImplementedError`` by design — there
is no generic anchor to wait for — and the ``__init_subclass__`` sweep only
WARNS at import time.  A warning scrolls past; this module turns the contract
into failures, from four sides:

* every ``PATH``-marked page class in ``pages/`` — base and ``@version_page``
  override alike — reaches a ``wait_until_loaded`` below ``BasePage``, so no
  ``navigate_to_and_wait`` lands on the raising stub.  There is no opt-out:
  ``__skip_wait_until_loaded_check__`` silences the import-time warning for a
  stub OUTSIDE ``pages/``, never this check;
* every page defining both readiness methods waits on the SAME element its
  ``is_page_loaded`` reads, so the blocking half and the snapshot half cannot
  drift apart;
* an action that waits for a destination's URL (``wait_for_url(f"**{x.PATH}")``)
  never hands ``x`` back bare — it returns ``x.wait_until_loaded()``.  The right
  URL is not a rendered page on a client-rendered SUT.  The three post-submit
  methods that must return their destination even when the redirect never
  comes are listed by name below;
* no page syncs on ANOTHER page object's private element
  (``expect(detail._number)``): the destination's own ``wait_until_loaded()``
  is the one place that knows its anchor;
* a click that loads a document goes through ``BasePage._click_and_load``: a
  native ``.click()`` followed by a wait for a URL or for the page title is
  reported.

Browser-free: import + AST.  Every detector carries a self-test on hand-written
code at the bottom, so a refactor cannot leave a check passing on nothing.
"""
from __future__ import annotations

import ast
import importlib
import inspect
import pathlib
import pkgutil
import textwrap

import pages  # imported for the side effect: anchors the package path
from core.base_page import BasePage

_REPO = pathlib.Path(__file__).resolve().parents[1]

# ``Class.method`` that wait for a destination's URL on the probe tier and hand
# the destination back EVEN WHEN it never arrives (a rejected sign-in re-renders
# the form with a flash), so the caller can read the URL or the flash.  On the
# success path they return through ``wait_until_loaded()`` like everything else.
_RETURNS_DESTINATION_ON_TIMEOUT = frozenset({
    "LoginPage.sign_in", "AdminLoginPage.sign_in", "RegisterPage.submit",
})


def _page_classes() -> list[type[BasePage]]:
    found: dict[str, type[BasePage]] = {}
    for mod in pkgutil.walk_packages(pages.__path__, prefix="pages."):
        module = importlib.import_module(mod.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, BasePage) and cls is not BasePage and cls.__module__.startswith("pages."):
                found[f"{cls.__module__}.{cls.__qualname__}"] = cls
    return [found[name] for name in sorted(found)]


def _navigable_page_classes() -> list[type[BasePage]]:
    return [cls for cls in _page_classes() if cls.PATH]


def _defined_below_base(cls: type, method_name: str) -> type | None:
    """The class in *cls*'s MRO (below BasePage) that defines *method_name*."""
    for base in cls.__mro__:
        if base is BasePage:
            return None
        if method_name in base.__dict__:
            return base
    return None


def _anchor_in(tree: ast.AST, call_shape: str) -> str | None:
    """The ``self._x`` a readiness method anchors on, or None for another shape.

    ``call_shape`` is ``"is_visible"`` for ``return self._x.is_visible()`` and
    ``"expect"`` for ``expect(self._x).to_be_visible()``.
    """
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if call_shape == "is_visible" and node.func.attr == "is_visible":
            target = node.func.value
        elif (
            call_shape == "expect"
            and node.func.attr == "to_be_visible"
            and isinstance(node.func.value, ast.Call)
            and getattr(node.func.value.func, "id", None) == "expect"
            and node.func.value.args
        ):
            target = node.func.value.args[0]
        else:
            continue
        if (
            isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Name)
            and target.value.id == "self"
        ):
            return target.attr
    return None


def _anchor_of(func, call_shape: str) -> str | None:
    return _anchor_in(ast.parse(textwrap.dedent(inspect.getsource(func))), call_shape)


def _waited_destinations(call: ast.Call) -> set[str]:
    """``x`` for every ``{x.PATH}`` in the URL a ``wait_for_url`` waits for."""
    if not (isinstance(call.func, ast.Attribute) and call.func.attr == "wait_for_url"):
        return set()
    url = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == "url"), None)
    if not isinstance(url, ast.JoinedStr):
        return set()
    return {
        part.value.value.id
        for part in url.values
        if isinstance(part, ast.FormattedValue)
        and isinstance(part.value, ast.Attribute)
        and part.value.attr == "PATH"
        and isinstance(part.value.value, ast.Name)
    }


def _is_factory_call(node: ast.AST | None, components: set[str]) -> bool:
    """``PageFactory.create(SomePage, …)``; a component is not a destination."""
    return (
        isinstance(node, ast.Call) and ast.unparse(node.func) == "PageFactory.create"
        and not (node.args and ast.unparse(node.args[0]) in components)
    )


def _bare_destination_returns(
    tree: ast.AST, exceptions: frozenset[str] = _RETURNS_DESTINATION_ON_TIMEOUT,
) -> list[tuple[int, str]]:
    """``(line, "Class.method: return x")`` for every destination handed back
    without ``wait_until_loaded()``: ``return PageFactory.create(…)``, and
    ``return x`` where ``x`` came from the factory or the method waited for
    ``x.PATH`` — anywhere in the method, not only on the next line."""
    hits = []
    components = {
        alias.asname or alias.name for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("pages.components")
        for alias in node.names
    }
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        for fn in (n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            qualified = f"{cls.name}.{fn.name}"
            destinations = set().union(*(
                _waited_destinations(n) for n in ast.walk(fn) if isinstance(n, ast.Call)
            ))
            for node in ast.walk(fn):
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and _is_factory_call(node.value, components):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    destinations |= {t.id for t in targets if isinstance(t, ast.Name)}
            # ``x.wait_until_loaded()`` or ``x = x.wait_until_loaded()`` as a statement
            # of its own: ``return x`` is fine then.
            destinations -= {
                node.value.func.value.id for node in ast.walk(fn)
                if isinstance(node, (ast.Expr, ast.Assign)) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute)
                and node.value.func.attr == "wait_until_loaded"
                and isinstance(node.value.func.value, ast.Name)
            }
            # The listed methods may return bare ONLY from the timeout handler;
            # their success path is held to the rule like every other method.
            excused = {
                id(node)
                for handler in ast.walk(fn) if isinstance(handler, ast.ExceptHandler)
                for node in ast.walk(handler)
            } if qualified in exceptions else set()
            for node in ast.walk(fn):
                if (
                    isinstance(node, ast.Return)
                    and isinstance(node.value, ast.Name)
                    and node.value.id in destinations
                    and id(node) not in excused
                ):
                    hits.append((node.lineno, f"{qualified}: return {node.value.id}"))
                elif isinstance(node, ast.Return) and _is_factory_call(node.value, components):
                    hits.append((node.lineno, f"{qualified}: return PageFactory.create(…)"))
    return hits


def _foreign_private_syncs(tree: ast.AST) -> list[tuple[int, str]]:
    """``expect(<not self>._x)`` — a page reaching into another page object."""
    hits = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", None) == "expect"
            and node.args
            and isinstance(node.args[0], ast.Attribute)
            and isinstance(node.args[0].value, ast.Name)
            and node.args[0].value.id != "self"
            and node.args[0].attr.startswith("_")
        ):
            hits.append((node.lineno, ast.unparse(node)))
    return hits


def _native_loading_clicks(tree: ast.AST) -> list[tuple[int, str]]:
    """A native ``.click()`` whose NEXT wait is a URL or ``self._title``.

    Both say that the click loaded a page.  A menu or a radio button is followed
    by a wait on the element that changed, or by nothing, and is not reported.
    Neither is a click with a wait of its own: inside ``with ….expect_popup()``
    (or another ``expect_…``) or handed to ``_download_via``.
    """
    hits = []
    waited_for = {
        id(inner)
        for outer in ast.walk(tree)
        if (isinstance(outer, ast.With) and any(".expect_" in ast.unparse(i.context_expr) for i in outer.items))
        or (isinstance(outer, ast.Call) and getattr(outer.func, "attr", None) == "_download_via")
        for inner in ast.walk(outer)
    }
    for fn in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
        calls = sorted(
            (n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)),
            key=lambda call: (call.end_lineno, call.end_col_offset),
        )
        click = None
        for call in calls:
            name = call.func.attr
            if name in ("click", "_click_and_load"):
                click = call if name == "click" and id(call) not in waited_for else None
            elif click is not None and (
                name == "wait_for_url"
                or (name == "to_be_visible" and "self._title" in ast.unparse(call.func.value))
            ):
                hits.append((click.lineno, f"{fn.name}: {ast.unparse(click)}"))
                click = None
    return hits


def _scan_pages(detector) -> tuple[list[str], int]:
    offenders, scanned = [], 0
    for path in sorted((_REPO / "pages").rglob("*.py")):
        scanned += 1
        for lineno, what in detector(ast.parse(path.read_text(encoding="utf-8"))):
            offenders.append(f"{path.relative_to(_REPO).as_posix()}:{lineno}: {what}")
    return offenders, scanned


# ── The contract on the real pages ───────────────────────────────────────

def test_the_sweep_found_the_navigable_pages() -> None:
    """A sweep that finds nothing passes everything below — fail that instead."""
    names = {cls.__name__ for cls in _navigable_page_classes()}
    assert {"CatalogPage", "LoginPage", "CartPage"} <= names, (
        f"the PATH-page sweep found only {sorted(names)} — has pages/ moved?"
    )


def test_every_navigable_page_defines_wait_until_loaded() -> None:
    offenders = [
        f"{cls.__module__}.{cls.__name__} (PATH={cls.PATH!r})"
        for cls in _navigable_page_classes()
        if _defined_below_base(cls, "wait_until_loaded") is None
    ]
    assert not offenders, (
        "These pages declare a PATH but fall through to BasePage.wait_until_loaded, "
        "which raises NotImplementedError — navigate_to_and_wait and every action "
        "that lands on them would crash:\n  " + "\n  ".join(offenders)
        + "\n\nAdd `def wait_until_loaded(self): expect(<anchor>).to_be_visible(); "
        "return self` beside is_page_loaded()."
    )


def test_wait_until_loaded_anchors_on_the_is_page_loaded_element() -> None:
    drift, unreadable, compared = [], [], 0
    for cls in _page_classes():
        snapshot_owner = _defined_below_base(cls, "is_page_loaded")
        wait_owner = _defined_below_base(cls, "wait_until_loaded")
        if snapshot_owner is None or wait_owner is None:
            continue  # the PATH half is the test above; a component has neither
        snapshot = _anchor_of(snapshot_owner.__dict__["is_page_loaded"], "is_visible")
        waited = _anchor_of(wait_owner.__dict__["wait_until_loaded"], "expect")
        if snapshot is None or waited is None:
            unreadable.append(cls.__name__)
        elif snapshot != waited:
            drift.append(
                f"{cls.__name__}: is_page_loaded reads self.{snapshot}, "
                f"wait_until_loaded waits on self.{waited}"
            )
        else:
            compared += 1
    assert compared, "compared no page at all — the anchor reader is broken"
    assert not unreadable, (
        f"These pages use a readiness shape this check cannot read: {unreadable}. "
        "Use `return self._x.is_visible()` / `expect(self._x).to_be_visible()`, "
        "or extend _anchor_in — a page skipped here is a page nothing checks."
    )
    assert not drift, (
        "The two readiness halves anchor on different elements, so a test can "
        "wait for one and then assert on the other:\n  " + "\n  ".join(drift)
    )


def test_navigation_actions_return_through_wait_until_loaded() -> None:
    offenders, scanned = _scan_pages(_bare_destination_returns)
    assert scanned, "scanned no file in pages/ — the check is looking at nothing"
    assert not offenders, (
        "These actions wait for the destination's URL and hand the page back "
        "without waiting for it to RENDER.  Return `<page>.wait_until_loaded()` "
        "instead:\n  " + "\n  ".join(offenders)
    )


def test_clicks_that_load_a_page_wait_for_it() -> None:
    offenders, _ = _scan_pages(_native_loading_clicks)
    assert not offenders, (
        "These clicks load a page, so use `self._click_and_load(<locator>)`.  A "
        "native click() gives the server only the 5 s action limit, and the page "
        "title was already visible before the click.  If the click loads no document "
        "and leaves the address alone, keep click() and wait for the element that "
        "changes instead:\n  " + "\n  ".join(offenders)
    )


def test_no_page_syncs_on_another_pages_private_element() -> None:
    offenders, _ = _scan_pages(_foreign_private_syncs)
    assert not offenders, (
        "These page objects wait on ANOTHER page object's private element.  The "
        "destination owns its anchor: return `<page>.wait_until_loaded()` instead "
        "(a PATH-less page implements it too):\n  " + "\n  ".join(offenders)
    )


def test_the_listed_exceptions_still_exist() -> None:
    """A stale entry in the exception list would exempt a method nobody has."""
    defined = {
        f"{cls.__name__}.{name}"
        for cls in _page_classes()
        for name in cls.__dict__
    }
    stale = sorted(_RETURNS_DESTINATION_ON_TIMEOUT - defined)
    assert not stale, f"_RETURNS_DESTINATION_ON_TIMEOUT names methods that do not exist: {stale}"


# ── The detectors themselves ─────────────────────────────────────────────

def test_anchor_reader_on_hand_written_methods() -> None:
    snapshot = ast.parse("def is_page_loaded(self):\n    return self._title.is_visible()\n")
    wait = ast.parse("def wait_until_loaded(self):\n    expect(self._title).to_be_visible()\n    return self\n")
    custom = ast.parse("def is_page_loaded(self):\n    return self._title.count() > 0\n")
    assert _anchor_in(snapshot, "is_visible") == "_title"
    assert _anchor_in(wait, "expect") == "_title"
    assert _anchor_in(custom, "is_visible") is None


def test_bare_return_detector_on_hand_written_methods() -> None:
    source = (
        "from pages.components.customer_navbar import CustomerNavbar\n"
        "class P:\n"
        "    def next_line(self):\n"
        "        self.page.wait_for_url(f'**{cart.PATH}')\n"
        "        return cart\n"
        "    def further_down(self):\n"
        "        self.page.wait_for_url(f'**{cart.PATH}')\n"
        "        log('landed')\n"
        "        return cart\n"
        "    def inside_try(self):\n"
        "        try:\n"
        "            self.page.wait_for_url(url=f'**{cart.PATH}')\n"
        "        except TimeoutError:\n"
        "            return cart\n"
        "        return cart.wait_until_loaded()\n"
        "    def correct(self):\n"
        "        self.page.wait_for_url(f'**{cart.PATH}')\n"
        "        return cart.wait_until_loaded()\n"
        "    def straight_from_the_factory(self):\n"
        "        self._link.click()\n"
        "        return PageFactory.create(CartPage, self.page)\n"
        "    def by_a_variable(self):\n"
        "        cart = PageFactory.create(CartPage, self.page)\n"
        "        return cart\n"
        "    def annotated(self):\n"
        "        cart: CartPage = PageFactory.create(CartPage, self.page)\n"
        "        return cart\n"
        "    def a_component(self):\n"
        "        return PageFactory.create(CustomerNavbar, self.page)\n"
        "    def waited_in_an_assignment(self):\n"
        "        cart = PageFactory.create(CartPage, self.page)\n"
        "        cart = cart.wait_until_loaded()\n"
        "        return cart\n"
        "    def waited_in_a_statement(self):\n"
        "        cart = PageFactory.create(CartPage, self.page)\n"
        "        cart.wait_until_loaded()\n"
        "        return cart\n"
        "class LoginPage:\n"
        "    def sign_in(self):\n"
        "        try:\n"
        "            self.page.wait_for_url(f'**{catalog.PATH}')\n"
        "        except TimeoutError:\n"
        "            return catalog\n"
        "        return catalog.wait_until_loaded()\n"
        "class RegisterPage:\n"
        "    def submit(self):\n"
        "        try:\n"
        "            self.page.wait_for_url(f'**{catalog.PATH}')\n"
        "        except TimeoutError:\n"
        "            pass\n"
        "        return catalog\n"
    )
    # Its own exception list, so the check survives an application whose pages
    # (and entries in _RETURNS_DESTINATION_ON_TIMEOUT) have other names.
    exceptions = frozenset({"LoginPage.sign_in", "RegisterPage.submit"})
    found = sorted(what for _, what in _bare_destination_returns(ast.parse(source), exceptions))
    assert found == [
        "P.annotated: return cart", "P.by_a_variable: return cart",
        "P.further_down: return cart", "P.inside_try: return cart",
        "P.next_line: return cart", "P.straight_from_the_factory: return PageFactory.create(…)",
        "RegisterPage.submit: return catalog",
    ], found


def test_foreign_private_sync_detector_on_hand_written_methods() -> None:
    source = (
        "def f(self, detail):\n"
        "    expect(detail._number).to_be_visible()\n"
        "    expect(self._title).to_be_visible()\n"
        "    expect(detail.number).to_be_visible()\n"
    )
    assert [what for _, what in _foreign_private_syncs(ast.parse(source))] == ["expect(detail._number)"]


def test_native_loading_click_detector_on_hand_written_methods() -> None:
    source = (
        "def to_cart(self):\n"
        "    self._cart_link.click()\n"
        "    cart = PageFactory.create(CartPage, self.page)\n"
        "    self.page.wait_for_url(f'**{cart.PATH}')\n"
        "def delete(self):\n"
        "    self._delete.click()\n"
        "    expect(self._title).to_be_visible()\n"
        "def correct(self):\n"
        "    self._click_and_load(self._delete)\n"
        "    expect(self._title).to_be_visible()\n"
        "def open_menu(self):\n"
        "    self._toggle.click()\n"
        "    expect(self._logout_button).to_be_visible()\n"
        "def open_terms_in_a_new_tab(self):\n"
        "    with self.page.expect_popup():\n"
        "        self._terms_link.click()\n"
        "    self.switch_to_window(-1)\n"
        "    self.page.wait_for_url('**/terms')\n"
        "def export(self):\n"
        "    content = self._download_via(lambda: self._export.click())\n"
        "    expect(self._title).to_be_visible()\n"
    )
    assert _native_loading_clicks(ast.parse(source)) == [
        (2, "to_cart: self._cart_link.click()"), (6, "delete: self._delete.click()"),
    ]
