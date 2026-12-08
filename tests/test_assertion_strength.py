"""Guard: an end-to-end test must be able to fail, and must prove an effect.

A test like

    def test_export_control_present(inv):
        assert inv.export_button.count() > 0

costs a full browser session and defends against nothing — the button can be
detached from its handler and still pass.  Worse are the tautologies:
``assert rows == table.row_count()`` compares two readings of the same object
and **cannot fail**, so it reads as coverage while proving nothing.

A sibling framework derived from this starter learned that the hard way: it
arrived with a third of its tests carrying one assertion, several carrying
none, the shortest asserting only that a widget exists — the convention
("write scenarios, not presence checks") lived only in docs, which is exactly
how the debt got in.  This file is the enforcement.

Scope: ``tests/e2e`` only — the browser product tests.  ``tests/unit`` and the
browser-free meta-tests are framework self-checks with different economics.

Browser-free: pure AST, no collection, no browser.
"""
from __future__ import annotations

import ast
import pathlib

_E2E_DIR = pathlib.Path(__file__).resolve().parents[0] / "e2e"

# ``file::test`` nodeids exempted from the ZERO-assertion rule.  A test may
# legitimately assert nothing of its own when its whole job is to drive a
# workflow whose steps assert internally — rare, and it must say so in a
# comment.  A populated allowlist is a signal, not a hiding place.
_ALLOWLIST: frozenset[str] = frozenset()

# ``<count> OP <constant>`` comparisons that only say "there is at least one".
# ``len(x) > 1`` / ``!= 1`` are NOT here: they state a real expectation (enough
# rows to sort, not exactly one), and flagging them blocked honest tests.
_PRESENCE_FORMS = {(ast.Gt, 0), (ast.GtE, 1), (ast.NotEq, 0)}
# The same forms with the operands swapped: ``0 < x.count()``.
_SWAPPED = {ast.Lt: ast.Gt, ast.LtE: ast.GtE, ast.NotEq: ast.NotEq}


def _test_functions(tree: ast.AST):
    """Every ``test_*`` function, including those nested in classes."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            yield node


def _own_nodes(fn: ast.AST):
    """Every node of *fn*'s body, without the bodies of functions defined in it.

    A cleanup closure handed to ``request.addfinalizer`` runs at teardown: an
    ``assert`` there checks the cleanup, not the scenario, so it must not count
    as the test's own assertion.
    """
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))


def _assertion_count(fn: ast.AST) -> int:
    """``assert`` statements plus ``pytest.raises`` blocks in this function."""
    total = 0
    for node in _own_nodes(fn):
        if isinstance(node, ast.Assert):
            total += 1
        elif isinstance(node, ast.withitem):
            call = node.context_expr
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                if call.func.attr in ("raises", "warns"):
                    total += 1
    return total


def _is_count(node: ast.AST) -> bool:
    """``x.count()`` / ``x.__len__()`` / ``len(x)``."""
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Attribute):
        return node.func.attr in ("count", "__len__")
    return isinstance(node.func, ast.Name) and node.func.id == "len"


def _is_presence_check(node: ast.Assert) -> bool:
    """``assert <count> > 0`` / ``>= 1`` / ``!= 0``, either operand order, or a
    bare ``assert <count>`` — all of them only say "there is at least one"."""
    test = node.test
    if _is_count(test):
        return True
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return False
    left, op, right = test.left, type(test.ops[0]), test.comparators[0]
    if _is_count(right) and op in _SWAPPED:
        left, op, right = right, _SWAPPED[op], left
    return (
        _is_count(left)
        and isinstance(right, ast.Constant)
        and (op, right.value) in _PRESENCE_FORMS
    )


def _presence_assertions(fn: ast.AST) -> list[int]:
    """Lines of a test whose EVERY assertion is a presence check.

    A presence check next to real assertions is a precondition ("the grid has
    rows before I sort it") and stays legal; a test that asserts nothing BUT
    presence is the one that defends against nothing.
    """
    own = list(_own_nodes(fn))
    asserts = [node for node in own if isinstance(node, ast.Assert)]
    raises = any(
        isinstance(node, ast.withitem)
        and isinstance(node.context_expr, ast.Call)
        and isinstance(node.context_expr.func, ast.Attribute)
        and node.context_expr.func.attr in ("raises", "warns")
        for node in own
    )
    if asserts and not raises and all(_is_presence_check(node) for node in asserts):
        return sorted(node.lineno for node in asserts)
    return []


def _same_reading(a: ast.AST, b: ast.AST) -> bool:
    return ast.dump(a) == ast.dump(b)


def _tautologies(fn: ast.AST) -> list[int]:
    """Lines comparing a reading with ITSELF — they cannot fail.

    Two shapes only, both certain: the same expression on both sides
    (``assert x.count() == x.count()``), and a variable compared with the very
    call it was assigned from on the line before, nothing in between
    (``rows = t.row_count()`` / ``assert rows == t.row_count()``).  Two
    DIFFERENT readings of one page object are not a tautology — the cart total
    against the navbar badge is exactly the cross-surface check a good test
    makes — and a value captured BEFORE an action is a baseline, not a copy.
    """
    hits = []

    def compared_sides(node: ast.AST):
        if (
            isinstance(node, ast.Assert)
            and isinstance(node.test, ast.Compare)
            and len(node.test.ops) == 1
            and isinstance(node.test.ops[0], ast.Eq)
        ):
            return node.test.left, node.test.comparators[0]
        return None

    for node in ast.walk(fn):
        sides = compared_sides(node)
        if sides and _same_reading(*sides):
            hits.append(node.lineno)
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        for stmt, nxt in zip(body, body[1:]):
            sides = compared_sides(nxt)
            if not (
                sides
                and isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
            ):
                continue
            name = stmt.targets[0].id
            for this, other in (sides, sides[::-1]):
                if isinstance(this, ast.Name) and this.id == name and _same_reading(other, stmt.value):
                    hits.append(nxt.lineno)
                    break
    return sorted(set(hits))


def _walk_e2e():
    # Anti-vacuity, matching ``tests/test_marker_taxonomy.py``: every assertion
    # below is "no offenders found", which an EMPTY walk satisfies.  If the e2e
    # directory ever moves, this guard would go green while scanning nothing —
    # the worst failure mode a guard has, because it looks like success.
    scanned = sorted(_E2E_DIR.rglob("test_*.py"))
    assert scanned, (
        f"scanned no files under {_E2E_DIR} — the guard would pass vacuously"
    )
    for path in scanned:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:                      # pragma: no cover
            raise AssertionError(f"{path.name} does not parse: {exc}") from exc
        for fn in _test_functions(tree):
            yield path, fn


def test_every_e2e_test_can_fail() -> None:
    """A test with no assertion proves nothing and still costs a browser session."""
    offenders = [
        f"{path.name}::{fn.name} (line {fn.lineno})"
        for path, fn in _walk_e2e()
        if _assertion_count(fn) == 0 and f"{path.name}::{fn.name}" not in _ALLOWLIST
    ]
    assert not offenders, (
        "These e2e tests contain no assertion and cannot fail:\n  "
        + "\n  ".join(offenders)
        + "\n\nAssert the EFFECT the scenario produced — something created, changed, "
        "filtered or ordered, read back from a second surface. See CONTRIBUTING, "
        "'Writing a New Test'."
    )


def test_no_widget_presence_assertions() -> None:
    """``assert x.count() > 0`` passes on a control wired to nothing."""
    offenders = [
        f"{path.name}::{fn.name} (lines {', '.join(map(str, lines))})"
        for path, fn in _walk_e2e()
        if (lines := _presence_assertions(fn))
    ]
    assert not offenders, (
        "These tests assert nothing but that a widget exists:\n  "
        + "\n  ".join(offenders)
        + "\n\nA control detached from its handler passes this. Use it and assert what "
        "happened instead — click the control and check its effect, apply the filter "
        "and compare the value sets."
    )


def test_no_tautological_assertions() -> None:
    """A reading compared with itself cannot disagree."""
    offenders = [
        f"{path.name}::{fn.name} (line {line})"
        for path, fn in _walk_e2e()
        for line in _tautologies(fn)
    ]
    assert not offenders, (
        "These assertions compare a reading with ITSELF and cannot fail:\n  "
        + "\n  ".join(offenders)
        + "\n\nCompare against something INDEPENDENT: a value you supplied, a count "
        "captured before the action, or the same record read from another surface."
    )


# ── The detectors themselves ─────────────────────────────────────────────
# A guard that reports "no offenders" is only worth something if its detector
# can see an offender at all.  These run the detectors on hand-written tests.

def _fn(source: str) -> ast.FunctionDef:
    return ast.parse(source).body[0]


_TAUTOLOGIES = {
    "same call twice": "def test_t(t):\n    assert t.row_count() == t.row_count()\n",
    "copied on the line before": (
        "def test_t(table):\n    rows = table.row_count()\n    assert rows == table.row_count()\n"
    ),
}
_NOT_TAUTOLOGIES = {
    "cart summary vs navbar badge": (
        "def test_t(cart):\n    assert cart.get_item_count() == cart.navbar.get_cart_item_count()\n"
    ),
    "total vs a row subtotal": (
        "def test_t(cart):\n    assert cart.get_total_value() == cart.get_row_subtotal_value('SKU')\n"
    ),
    "baseline captured before an action": (
        "def test_t(cart):\n    before = cart.count()\n    cart.add('SKU')\n"
        "    assert before == cart.count()\n"
    ),
    "two builtins over different objects": "def test_t(a, b):\n    assert len(a) == len(b)\n",
}
_PRESENCE_ONLY = {
    "count > 0": "def test_t(x):\n    assert x.count() > 0\n",
    "0 < count": "def test_t(x):\n    assert 0 < x.count()\n",
    "len >= 1": "def test_t(x):\n    assert len(x) >= 1\n",
    "bare count": "def test_t(x):\n    assert x.count()\n",
}
_NOT_PRESENCE_ONLY = {
    "enough rows to sort": "def test_t(x):\n    assert len(x) > 1\n",
    "not exactly one": "def test_t(x):\n    assert len(x) != 1\n",
    "precondition plus a real check": (
        "def test_t(grid):\n    assert grid.count() > 0\n    assert grid.sorted() == sorted(grid.values())\n"
    ),
    "precondition plus a pytest.raises check": (
        "def test_t(x):\n    assert x.count() > 0\n    with pytest.raises(ValueError):\n"
        "        x.submit('')\n"
    ),
}


def test_tautology_detector_sees_both_shapes() -> None:
    missed = [label for label, src in _TAUTOLOGIES.items() if not _tautologies(_fn(src))]
    assert not missed, f"the tautology detector is blind to: {missed}"


def test_tautology_detector_spares_independent_readings() -> None:
    flagged = [label for label, src in _NOT_TAUTOLOGIES.items() if _tautologies(_fn(src))]
    assert not flagged, f"the tautology detector rejects valid assertions: {flagged}"


def test_presence_detector_sees_every_spelling() -> None:
    missed = [label for label, src in _PRESENCE_ONLY.items() if not _presence_assertions(_fn(src))]
    assert not missed, f"the presence detector is blind to: {missed}"


def test_presence_detector_spares_real_expectations() -> None:
    flagged = [label for label, src in _NOT_PRESENCE_ONLY.items() if _presence_assertions(_fn(src))]
    assert not flagged, f"the presence detector rejects valid assertions: {flagged}"


_FINALIZER_ASSERTS_ONLY = (
    "def test_t(request, x):\n"
    "    def restore():\n"
    "        assert x.restore() == 'ok'\n"
    "    request.addfinalizer(restore)\n"
    "    x.change()\n"
)
_PRESENCE_PLUS_FINALIZER_ASSERT = (
    "def test_t(request, x):\n"
    "    def restore():\n"
    "        assert x.restore() == 'ok'\n"
    "    request.addfinalizer(restore)\n"
    "    assert x.count() > 0\n"
)


def test_an_assert_in_a_cleanup_closure_is_not_the_tests_own() -> None:
    assert _assertion_count(_fn(_FINALIZER_ASSERTS_ONLY)) == 0, (
        "an assert inside a finalizer closure was counted as the test's assertion"
    )
    assert _presence_assertions(_fn(_PRESENCE_PLUS_FINALIZER_ASSERT)) == [5], (
        "a presence-only test passed because its finalizer asserts something else"
    )
