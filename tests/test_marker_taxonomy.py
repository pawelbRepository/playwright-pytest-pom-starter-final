"""Guard: every end-to-end test carries at least one run marker.

A RUN marker selects a suite to run — today ``smoke`` (quick entry / critical
path) and ``regression`` (the full pass).  A test that carries none of them is
in no suite: every ``-m`` selection silently skips it.  Any one of them is
enough, and a test may carry several (it then runs in each of those passes).

The other markers do not count, because they say HOW a test runs rather than
WHETHER a suite picks it up: ``destructive`` / ``parallel_safe`` (parallelism),
``v2`` / ``v1_only`` (version filter), and ``e2e`` / ``framework``, which the
conftest adds by location to every test anyway.  Nothing enforced this before:
the convention lived only in docs, so a new test could forget the marker and
still go green.  This test is the enforcement.

The same file also guards the Allure **severity** taxonomy — one
``@allure.severity`` per e2e test — for the same reason: it is a convention
CONTRIBUTING.md states and nothing checked.

Scope: only ``tests/e2e`` (the browser product tests).  The browser-free
meta-tests (this file, the construction guard, versioning, timeout tiers) and
``tests/unit`` are framework self-checks, not product coverage, so the taxonomy
does not apply to them.

Browser-free: pure AST, no collection, no browser.  Mirrors pytest's own marker
resolution — module ``pytestmark`` + enclosing ``class`` decorators + function
decorators all contribute.
"""
from __future__ import annotations

import ast
import pathlib

_E2E_DIR = pathlib.Path(__file__).resolve().parents[0] / "e2e"
_REPO = pathlib.Path(__file__).resolve().parents[1]
# The run markers — the ones a ``-m`` selection picks a suite by.  A newly
# registered marker that selects a pass belongs here; an axis / context marker
# (``destructive``, ``v2``, ...) does not.
_TAXONOMY = {"smoke", "regression"}
# Opt-out for a deliberate exception (none today): add the ``file::test`` nodeid.
# Kept empty on purpose — a populated allowlist is a signal, not a hiding place.
_ALLOWLIST: frozenset[str] = frozenset()


def _marks_from_decorator(dec: ast.expr) -> set[str]:
    """Marker names in a single ``@pytest.mark.<name>`` / ``...(<name>)(...)`` decorator."""
    node = dec.func if isinstance(dec, ast.Call) else dec
    # pytest.mark.smoke -> Attribute(attr='smoke', value=Attribute(attr='mark', ...))
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "mark"
    ):
        return {node.attr}
    return set()


def _marks_from_pytestmark(value: ast.expr) -> set[str]:
    """Marker names in a module-level ``pytestmark = ...`` (scalar or list/tuple)."""
    items = value.elts if isinstance(value, (ast.List, ast.Tuple)) else [value]
    out: set[str] = set()
    for item in items:
        node = item.func if isinstance(item, ast.Call) else item
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "mark"
        ):
            out.add(node.attr)
    return out


def _scanned_e2e_files() -> list[pathlib.Path]:
    """Every e2e module the taxonomy guards read — non-empty, or they are blind.

    Both checks below are shaped "assert no offenders", which an EMPTY scan
    satisfies: the guard would report green while looking at nothing, the worst
    failure mode a guard has because it is indistinguishable from success.
    ``rglob``, not ``glob``: a suite that grows a ``tests/e2e/<area>/``
    subdirectory would otherwise drop out of this check alone — silently, since
    an unscanned file cannot produce an offender.  Same net as
    ``tests/test_assertion_strength.py``.
    """
    scanned = sorted(_E2E_DIR.rglob("test_*.py"))
    assert scanned, (
        f"scanned no files under {_E2E_DIR} — the taxonomy guards would pass "
        f"vacuously"
    )
    return scanned


def _violations() -> list[str]:
    """``file:line  test_name  {effective taxonomy markers}`` for every offender."""
    offenders: list[str] = []
    for path in _scanned_e2e_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_marks: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets
            ):
                module_marks |= _marks_from_pytestmark(node.value)

        def visit(body: list[ast.stmt], inherited: set[str]) -> None:
            for node in body:
                if isinstance(node, ast.ClassDef):
                    class_marks = set().union(
                        *(_marks_from_decorator(d) for d in node.decorator_list), set()
                    )
                    visit(node.body, inherited | class_marks)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                    fn_marks = set().union(
                        *(_marks_from_decorator(d) for d in node.decorator_list), set()
                    )
                    taxonomy = (inherited | fn_marks) & _TAXONOMY
                    nodeid = f"{path.relative_to(_REPO).as_posix()}::{node.name}"
                    if len(taxonomy) == 0 and nodeid not in _ALLOWLIST:
                        offenders.append(
                            f"{path.relative_to(_REPO).as_posix()}:{node.lineno}  "
                            f"{node.name}  taxonomy={sorted(taxonomy) or '<none>'}"
                        )

        visit(tree.body, module_marks)
    return offenders


def test_every_e2e_test_has_at_least_one_run_marker() -> None:
    offenders = _violations()
    assert not offenders, (
        "Every tests/e2e test must carry at least ONE run marker "
        f"{sorted(_TAXONOMY)}, or no -m selection ever runs it (several are "
        "fine). destructive / parallel_safe / v2 do not count — they say how a "
        "test runs, not which suite picks it up. Add the missing marker; "
        "smoke = quick entry / critical path, regression = the rest. "
        "Offenders:\n  " + "\n  ".join(offenders)
    )


# Opt-out for a deliberate exception (none today): add the ``file::test`` nodeid.
# Kept empty on purpose — a populated allowlist is a signal, not a hiding place.
_SEVERITY_ALLOWLIST: frozenset[str] = frozenset()


def _is_severity(dec: ast.expr) -> bool:
    """True for an ``@allure.severity(...)`` decorator."""
    node = dec.func if isinstance(dec, ast.Call) else dec
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "severity"
        and isinstance(node.value, ast.Name)
        and node.value.id == "allure"
    )


def _severity_violations() -> list[str]:
    """``file:line  test_name  @allure.severity xN`` for every offender."""
    offenders: list[str] = []
    for path in _scanned_e2e_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))

        def visit(body: list[ast.stmt]) -> None:
            for node in body:
                if isinstance(node, ast.ClassDef):
                    visit(node.body)
                elif (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test_")
                ):
                    count = sum(1 for d in node.decorator_list if _is_severity(d))
                    nodeid = f"{path.relative_to(_REPO).as_posix()}::{node.name}"
                    if count != 1 and nodeid not in _SEVERITY_ALLOWLIST:
                        offenders.append(
                            f"{path.relative_to(_REPO).as_posix()}:{node.lineno}  "
                            f"{node.name}  @allure.severity x{count}"
                        )

        visit(tree.body)
    return offenders


def test_every_e2e_test_declares_exactly_one_severity() -> None:
    """Guard: the Allure severity rule, which lived only in CONTRIBUTING.md.

    WHICH level a test carries is a judgement call (CONTRIBUTING.md, "Writing a
    New Test": severity is the blast radius of a FAILURE, not the polarity of
    the test) and no guard can check it.  Carrying one AT ALL is mechanical, and
    that half is what rots: a test that forgets the decorator sinks to Allure's
    default rank in the report and is triaged last, silently.

    Counted on the test FUNCTION on purpose — the convention is per-method, so a
    severity moved up to the enclosing class reads as 0 here and is reported.
    """
    offenders = _severity_violations()
    assert not offenders, (
        "Every tests/e2e test must carry exactly ONE @allure.severity, so a red "
        "report can be worked in blast-radius order. See CONTRIBUTING.md, "
        "'Writing a New Test', for which level to pick. Offenders:\n  "
        + "\n  ".join(offenders)
    )


def _registered_markers() -> set[str]:
    """Marker names declared in pytest.ini's ``markers =`` block."""
    names: set[str] = set()
    in_block = False
    for raw in (_REPO / "pytest.ini").read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("markers"):
            in_block = True
            continue
        if in_block:
            if line and not line.startswith((" ", "\t")):
                break  # next top-level key ends the block
            entry = line.strip()
            if entry:
                names.add(entry.split(":", 1)[0].strip())
    return names


def test_every_programmatically_added_marker_is_registered() -> None:
    """Pins the contract: any ``pytest.mark.<name>`` conftest attaches via
    ``add_marker`` MUST be declared in pytest.ini — with ``--strict-markers`` an
    unregistered one INTERNALERRORs the whole collection the moment its gate
    admits the files (that is how tests/unit went dark after commit 304a3fa)."""
    tree = ast.parse((_REPO / "tests" / "conftest.py").read_text(encoding="utf-8"))
    added: set[str] = set()
    for node in ast.walk(tree):
        # item.add_marker(pytest.mark.<name>)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_marker"
            and node.args
        ):
            arg = node.args[0]
            if (
                isinstance(arg, ast.Attribute)
                and isinstance(arg.value, ast.Attribute)
                and arg.value.attr == "mark"
            ):
                added.add(arg.attr)
    assert added, "expected conftest to auto-apply at least the e2e/unit markers"
    missing = added - _registered_markers()
    assert not missing, (
        f"conftest add_marker() attaches {sorted(missing)} but pytest.ini's "
        "markers block does not declare them — under --strict-markers this "
        "INTERNALERRORs collection for every file the marker's gate admits. "
        "Register the marker in pytest.ini."
    )
