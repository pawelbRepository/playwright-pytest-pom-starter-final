"""Guard: the POM layer contract, enforced instead of merely described.

INTENTIONAL_DECISIONS.shared.md *Strict POM layer contract — tests assert on
page-object snapshots* states two invariants and hands the reader a pair of
PowerShell greps to check them by hand:

1. **No assertions in page objects / workflows / ``core/``.**  ``pages/``,
   ``workflows/`` and ``core/`` query and orchestrate; deciding whether a value
   is *right* belongs to the test layer.
2. **No locator building and no ``expect()`` in workflows / e2e tests.**  Only
   ``pages/`` + ``core/`` touch the Playwright ``Locator`` API, so the web-first
   wait lives next to the selector it waits on and a test receives an
   already-settled snapshot.

A third invariant is carried by the section's layer TABLE rather than by its
prose — the table's "May call" column is an allowlist:

3. **``pages/`` imports the layer below it, the named leaf helpers and the
   ``test_data/`` parameter types — and never ``workflows/``.**  The reverse
   dependency is what ``workflows/checkout_workflow.py`` cites, in a comment, to
   justify importing a page object at module level instead of lazily.  Nothing
   checked that reason until rule 3 below.

The register's *guard + unit test suite as enforced invariants* section states
the reason this file exists: *"a convention documented in this file but checked
only by a reviewer's eye rots the first time a hurried change slips past
review"*.  The greps were the only enforcement, they are manual and
PowerShell-only, and that same section listed them as already asserted
invariants — they were not.  This closes that gap.

AST, not regex, on purpose: the documented grep for rule 1 is ``^\\s+assert ``,
which cannot tell an assertion from the word "assert" at the start of a wrapped
docstring line, and matches nothing at module level.  Walking the tree gets both
right and needs no indentation heuristic.

Scope follows the register's layer TABLE rather than the greps printed beside
it: the table forbids ``assert`` in ``core/base_page.py`` as well, while the
grep stopped at ``pages/`` + ``workflows/``.  Rule 1 therefore sweeps the whole
``core/`` package (0 assertions there today, so the guard goes in green) — an
``assert`` in BasePage's readiness code is inherited by every page object in the
repo, which is the last place a hurried check should be allowed to land.

Rule 2 covers ``workflows/`` + ``tests/e2e/`` — NOT all of ``tests/``:
``tests/test_versioning.py`` builds locators inside throw-away synthetic page
classes that never touch a browser, which is framework plumbing rather than the
test layer the contract governs.  (``tests/conftest.py`` wraps ``expect`` for
action logging, but through ``getattr``/proxy rather than a call the AST would
flag, so it is out of scope by construction, not by exemption.)

Browser-free: pure AST. Auto-marked ``framework`` by location.
"""
from __future__ import annotations

import ast
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[1]

# Rule 1 — page objects, workflows and core/ never assert.
_ASSERT_FREE_DIRS = ("pages", "workflows", "core")
# Rule 2 — workflows and e2e tests never build a Locator or call expect().
_LOCATOR_FREE_DIRS = ("workflows", "tests/e2e")
# Rule 3 — the layer table's "May call" column, read as an import ALLOWLIST.
# The table grants ``pages/`` the layer below it (``core/``) plus five leaf
# helpers by name — ``parse_money``, ``css_string``, ``xpath_literal``,
# ``is_token_in_text``, ``action_logging.named``, living in four modules — and
# the frozen dataclasses in ``test_data/`` used as parameter TYPES
# (``MockCard`` / ``ShippingAddress``).
# ``test_data.checkout_types`` is therefore in and ``test_data.checkout_data``
# is not: the first holds the TYPES, the second holds VALUES, and a page object
# carrying fixture values has left its layer.
#
# The allowlist encodes the TABLE, not today's usage — ``utils.text_match`` has
# no caller in ``pages/`` right now but the table grants it, so importing it is
# not a breach.
_PAGES_IMPORT_ALLOWLIST = frozenset({
    "core",
    "utils.money",
    "utils.selector_escape",
    "utils.text_match",
    "infrastructure.action_logging",
    "test_data.checkout_types",
})
# Top-level package names that are OURS. An import whose root is not here is a
# third-party or stdlib import and out of this rule's scope.
_INTRA_REPO_ROOTS = (
    "core", "pages", "workflows", "utils", "config", "infrastructure",
    "test_data", "tests",
)

# Put this marker on the offending line for a deliberate, argued exception.
# "The offending line" is the one the guard REPORTS — for a statement spread
# over several lines that is its FIRST line (the ``assert``/``expect(`` itself),
# not the line where a trailing comment would naturally go, and a nested
# ``expect(page.locator(...))`` reports twice.  Single-line on purpose:
# scanning to ``end_lineno`` would let a marker on an unrelated inner line of a
# long statement wave the whole thing through.
# Deliberately the same shape as ``allow-direct-construct`` in
# tests/test_no_direct_page_construction.py.
_ALLOW_MARKER = "allow-layer-breach"


def _python_files(rel_dir: str) -> list[pathlib.Path]:
    root = _REPO / rel_dir
    assert root.is_dir(), (
        f"{rel_dir}/ does not exist — this guard would silently scan nothing and "
        f"pass vacuously. Fix the path in _ASSERT_FREE_DIRS / _LOCATOR_FREE_DIRS, "
        f"or the literal \"pages\" that rule 3 passes."
    )
    return sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def _lines(path: pathlib.Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _allowed(src_lines: list[str], node: ast.AST) -> bool:
    """True if the offending line carries the opt-out marker."""
    idx = getattr(node, "lineno", 0) - 1
    return 0 <= idx < len(src_lines) and _ALLOW_MARKER in src_lines[idx]


def _rel(path: pathlib.Path) -> str:
    return path.relative_to(_REPO).as_posix()


def test_pages_and_workflows_never_assert() -> None:
    """Rule 1: no ``assert`` statement in pages/, workflows/ or core/."""
    offenders: list[str] = []
    scanned = 0
    for rel_dir in _ASSERT_FREE_DIRS:
        for path in _python_files(rel_dir):
            scanned += 1
            src_lines = _lines(path)
            tree = ast.parse("\n".join(src_lines), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Assert) and not _allowed(src_lines, node):
                    offenders.append(f"{_rel(path)}:{node.lineno}: {ast.unparse(node)[:90]}")

    assert scanned > 0, "scanned no files — the guard would pass vacuously"
    assert not offenders, (
        "Page objects, workflows and core/ must not assert — they query and "
        "orchestrate; judging whether a value is correct belongs to the test layer "
        "(INTENTIONAL_DECISIONS.shared.md, 'Strict POM layer contract'). Offenders:\n  "
        + "\n  ".join(offenders)
    )


def _locator_api_breach(node: ast.AST) -> str | None:
    """Name the Playwright Locator-API call this node makes, if any."""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    # ``expect(...)`` — the canonical form, a bare name call.
    if isinstance(func, ast.Name) and func.id == "expect":
        return "expect(...)"
    if isinstance(func, ast.Attribute):
        attr = func.attr
        if attr == "locator":
            return ".locator(...)"
        if attr.startswith("get_by_"):
            return f".{attr}(...)"
        # ``pw.expect(...)`` — the same breach reached through the module rather
        # than the symbol, which is what an ``import playwright.sync_api as pw``
        # produces.  Matched on EQUALITY, never a prefix: the framework's own
        # ``expect_dialog_accept`` / ``expect_navigation`` are unrelated and must
        # not trip it.
        #
        # Not covered, deliberately: ``from playwright.sync_api import expect as
        # ex``.  Catching an alias needs module-level import tracking, and this
        # guard exists to stop a hurried contributor drifting — not to defeat
        # someone routing around it, who could equally call through a variable.
        if attr == "expect":
            return "expect(...) via attribute"
    return None


def test_workflows_and_e2e_tests_never_build_locators() -> None:
    """Rule 2: no ``.locator()`` / ``get_by_*()`` / ``expect()`` in workflows/ or tests/e2e/."""
    offenders: list[str] = []
    scanned = 0
    for rel_dir in _LOCATOR_FREE_DIRS:
        for path in _python_files(rel_dir):
            scanned += 1
            src_lines = _lines(path)
            tree = ast.parse("\n".join(src_lines), filename=str(path))
            for node in ast.walk(tree):
                what = _locator_api_breach(node)
                if what and not _allowed(src_lines, node):
                    offenders.append(f"{_rel(path)}:{node.lineno}: {what}")

    assert scanned > 0, "scanned no files — the guard would pass vacuously"
    assert not offenders, (
        "Only pages/ and core/ may touch the Playwright Locator API. A workflow or "
        "test that builds its own locator moves the web-first wait away from the "
        "selector it waits on, and asserts on live DOM instead of a settled "
        "page-object snapshot (INTENTIONAL_DECISIONS.shared.md, 'Strict POM layer "
        "contract'). Offenders:\n  " + "\n  ".join(offenders)
    )


def _intra_repo_modules(node: ast.AST) -> list[str]:
    """Every OUR-repo module this import node names; empty for stdlib/third-party.

    A relative import inside ``pages/`` (``from .cart_page import CartPage``)
    can only resolve within ``pages`` itself, so it is reported as such rather
    than left unresolved.

    Returns a LIST, not the first hit: ``import pages.cart_page, workflows.x``
    names two modules on one line, and returning early on the first would let
    the pages-to-pages exemption wave the workflow import through.
    """
    if isinstance(node, ast.ImportFrom):
        if node.level:
            return ["pages"]
        if node.module and node.module.split(".")[0] in _INTRA_REPO_ROOTS:
            return [node.module]
        return []
    if isinstance(node, ast.Import):
        return [
            alias.name
            for alias in node.names
            if alias.name.split(".")[0] in _INTRA_REPO_ROOTS
        ]
    return []


def test_pages_import_only_the_layer_table_allowlist() -> None:
    """Rule 3: pages/ imports core/ + the named leaf helpers, and nothing else.

    Catches the reverse dependency — a page object importing a workflow —
    whether it is written at module level or lazily inside a method.  The lazy
    form is the one that needs a guard: it raises no ImportError, and ``pages/``
    already carries deliberate lazy intra-package imports (the navigator idiom
    returning the next page), so one more would look like the others.

    It also protects a comment in the tree.  ``workflows/checkout_workflow.py``
    imports ``CheckoutShippingPage`` at MODULE level and justifies it with "no
    such cycle exists here — ``pages/`` never imports ``workflows/``".  That
    reason was true and unchecked; this makes it checked.
    """
    offenders: list[str] = []
    scanned = 0
    for path in _python_files("pages"):
        scanned += 1
        src_lines = _lines(path)
        tree = ast.parse("\n".join(src_lines), filename=str(path))
        for node in ast.walk(tree):
            for module in _intra_repo_modules(node):
                # A page importing another page IS the navigator idiom the layer
                # table grants ("PageFactory.create for the next page").
                if module == "pages" or module.startswith("pages."):
                    continue
                if any(
                    module == allowed or module.startswith(f"{allowed}.")
                    for allowed in _PAGES_IMPORT_ALLOWLIST
                ):
                    continue
                if _allowed(src_lines, node):
                    continue
                offenders.append(f"{_rel(path)}:{node.lineno}: {module}")

    assert scanned > 0, "scanned no files — the guard would pass vacuously"
    assert not offenders, (
        "pages/ may import core/, the leaf helpers named in the layer table "
        "(utils.money / utils.selector_escape / utils.text_match / "
        "infrastructure.action_logging) and the test_data/ parameter types — "
        "nothing else. A page importing workflows/ inverts the layer model and "
        "invalidates the comment that justifies the module-level import in "
        "workflows/checkout_workflow.py (INTENTIONAL_DECISIONS.shared.md, "
        "'Strict POM layer contract' — the 'May call' column). Offenders:\n  "
        + "\n  ".join(offenders)
    )
