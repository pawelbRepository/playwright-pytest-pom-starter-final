"""Guard: production code must build page objects through ``PageFactory.create``.

Option A of the version story is "route every construction through the factory so a
registered ``@version_page`` override for the active app version is resolved". That
only holds if nobody quietly writes ``XPage(self.page)`` again — this test is the
enforcement. It scans ``pages/``, ``workflows/`` **and ``tests/``** (see
``_SCANNED_DIRS``) and fails on any DIRECT construction of a *factory-compatible*
``BasePage`` subclass with a page handle as the first arg.

``tests/`` is in scope on purpose and is the half most easily forgotten: a fixture
in ``conftest.py`` that hands a test ``CatalogPage(page)`` instead of
``PageFactory.create(CatalogPage, page)`` silently pins the run to the v1 class,
so every ``--env=shopmock_v2`` test using that fixture would exercise v1 page
objects against v2 markup. The class list is still discovered from ``pages/`` +
``workflows/`` only — that is where page objects are DEFINED; ``tests/`` is
scanned for CONSTRUCTIONS of them.

"Factory-compatible" = ``__init__(self, page, <optional-only>...)`` — so classes that
take extra REQUIRED constructor args (e.g. ``SomeComponent(page, root_selector)``) cannot
go through ``PageFactory.create`` and are correctly NOT demanded here.

Browser-free: pure AST + import. Runs in every session.
"""
from __future__ import annotations

import ast
import inspect
import pathlib

import pages  # imported for the side effect: anchors the package path
from core.base_page import BasePage

_REPO = pathlib.Path(__file__).resolve().parents[1]
_SCANNED_DIRS = ("pages", "workflows", "tests")
# Opt-out for a deliberate direct construction (e.g. a unit test that wants the
# base class regardless of app_version): put this marker on the offending line.
_ALLOW_MARKER = "allow-direct-construct"
# Modules allowed to fail import in a browser-free session (none today). Any other
# import failure must fail the guard loudly: a silently skipped module drops all
# its classes from ``page_names``, shrinking the guard's scope with no signal.
_IMPORT_FAILURE_ALLOWLIST: frozenset[str] = frozenset()


def _factory_compatible_page_names() -> tuple[set[str], list[str]]:
    """Names of every BasePage subclass that PageFactory.create could build —
    i.e. whose __init__ is ``(self, page, <all-optional>...)`` — plus the list
    of modules that failed to import (empty on a healthy tree)."""
    import importlib
    import pkgutil

    names: set[str] = set()
    import_failures: list[str] = []
    for pkg_name in ("pages", "workflows"):
        pkg = importlib.import_module(pkg_name)
        for mod in pkgutil.walk_packages(pkg.__path__, prefix=f"{pkg_name}."):
            try:
                module = importlib.import_module(mod.name)
            except Exception as exc:
                if mod.name not in _IMPORT_FAILURE_ALLOWLIST:
                    import_failures.append(f"{mod.name}: {type(exc).__name__}: {exc}")
                continue
            for _, cls in inspect.getmembers(module, inspect.isclass):
                if not issubclass(cls, BasePage) or cls is BasePage:
                    continue
                try:
                    params = list(inspect.signature(cls.__init__).parameters.values())[1:]
                except (TypeError, ValueError):
                    continue
                if not params or params[0].name != "page":
                    continue
                extra_required = any(
                    p.default is inspect.Parameter.empty
                    and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                    for p in params[1:]
                )
                if not extra_required:
                    names.add(cls.__name__)
    return names, import_failures


def _is_page_handle(node: ast.expr) -> bool:
    """First arg looks like a page: ``self.page`` / ``self._page`` / ``page``."""
    if isinstance(node, ast.Attribute):
        return node.attr in ("page", "_page")
    return isinstance(node, ast.Name) and node.id == "page"


def _offenders(path: pathlib.Path, page_names: set[str]) -> list[str]:
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    tree = ast.parse(src)
    out: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        # Bare name (XPage(...)) OR qualified (pages.x.XPage(...)) — the qualified
        # form previously slipped through, only ast.Name funcs were examined.
        # Class names are CamelCase, so a trailing attribute that
        # matches page_names is a construction, not a method call.
        if isinstance(node.func, ast.Name):
            called = node.func.id
        elif isinstance(node.func, ast.Attribute):
            called = node.func.attr
        else:
            continue
        if called not in page_names:
            continue
        # Positional handle (XPage(self.page)) OR keyword-only (XPage(page=self.page))
        # — the keyword form previously slipped through the guard.
        positional_hit = bool(node.args) and _is_page_handle(node.args[0])
        keyword_hit = any(
            kw.arg == "page" and _is_page_handle(kw.value) for kw in node.keywords
        )
        if not (positional_hit or keyword_hit):
            continue
        line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
        if _ALLOW_MARKER in line:
            continue  # deliberate — opted out
        out.append(f"{path.relative_to(_REPO).as_posix()}:{node.lineno}  {called}(...)")
    return out


def test_pages_built_only_through_factory():
    page_names, import_failures = _factory_compatible_page_names()
    assert not import_failures, (
        "page/workflow module(s) failed to import — their classes silently drop out "
        "of the guard's scope, so direct constructions of them would pass unnoticed. "
        "Fix the import (or allowlist it in _IMPORT_FAILURE_ALLOWLIST with a why):\n  "
        + "\n  ".join(sorted(import_failures))
    )
    assert page_names, (
        "collected no page classes from pages/ or workflows/.\n"
        "  If you have written page objects, the walk/import step is broken — that "
        "is what this assertion is for.\n"
        "  If you have NOT yet (a fresh adoption: ShopMock's pages deleted, yours "
        "not written), this guard has nothing to police and the browser-free suite "
        "requires at least one importable BasePage subclass under pages/. Write "
        "your first page object; see CONTRIBUTING Section 11."
    )

    hits: list[str] = []
    scanned = 0
    for d in _SCANNED_DIRS:
        root = _REPO / d
        # ``page_names`` being non-empty proves the IMPORT half of this guard is
        # alive; it says nothing about the SCAN half.  ``rglob`` on a missing
        # directory yields nothing and raises nothing, so a renamed ``tests/``
        # would shrink the scanned surface with no signal at all.  (A renamed
        # ``pages/`` or ``workflows/`` is louder — the import half reaches those
        # two through ``importlib`` and dies there first — but this assertion is
        # what makes the quiet case impossible too.)
        assert root.is_dir(), (
            f"{d}/ does not exist — this guard would silently scan nothing there "
            f"and pass vacuously. Fix the path in _SCANNED_DIRS."
        )
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            scanned += 1
            hits.extend(_offenders(path, page_names))

    assert scanned > 0, "scanned no files — the guard would pass vacuously"
    assert not hits, (
        "Direct page construction bypasses PageFactory (a registered v2 override would "
        "NOT activate here). Route through PageFactory.create(XPage, self.page):\n  "
        + "\n  ".join(sorted(hits))
    )
