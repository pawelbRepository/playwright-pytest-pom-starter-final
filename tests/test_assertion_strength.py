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
import functools
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[1]
_E2E_DIR = _REPO / "tests" / "e2e"

# ``file::test`` nodeids exempted from the ZERO-assertion rule.  A test may
# legitimately assert nothing of its own when its whole job is to drive a
# workflow whose steps assert internally — rare, and it must say so in a
# comment.  A populated allowlist is a signal, not a hiding place.
_ALLOWLIST: frozenset[str] = frozenset()

# ``<count> OP <constant>`` comparisons that only say "there is at least one".
# ``len(x) > 1`` / ``!= 1`` are NOT here: they state a real expectation (enough
# rows to sort, not exactly one), and flagging them blocked honest tests.
_PRESENCE_FORMS = {(ast.Gt, 0), (ast.GtE, 1), (ast.NotEq, 0)}
# Calls that only say "it is there", by the names page objects give them.
_PRESENCE_CALLS = {"is_visible", "is_page_loaded", "is_present", "has_any", "has_success", "has_danger"}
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
    return sum(isinstance(node, ast.Assert) or _expects_an_exception(node) for node in _own_nodes(fn))


def _expects_an_exception(node: ast.AST) -> bool:
    """``with pytest.raises(...)`` / ``warns(...)``, also imported by name."""
    return (
        isinstance(node, ast.withitem)
        and isinstance(node.context_expr, ast.Call)
        and _called_name(node.context_expr) in ("raises", "warns")
    )


def _called_name(call: ast.Call) -> str:
    """``f`` of ``f()`` and of ``x.y.f()``."""
    return getattr(call.func, "attr", None) or getattr(call.func, "id", "")


def _is_count(node: ast.AST) -> bool:
    """``len(x)``, or a call named after a count: ``x.count()``, ``x.get_row_count()``.
    Not ``x.has_row_count(3)``: that one answers yes or no."""
    words = _called_name(node).split("_") if isinstance(node, ast.Call) else [""]
    return bool({"count", "len"} & set(words)) and words[0] not in ("has", "is", "wait")


def _is_presence_check(test: ast.expr) -> bool:
    """``<count> > 0`` / ``>= 1`` / ``!= 0``, either operand order, a bare
    ``<count>``, or several of them joined — they only say "there is at least one"."""
    if isinstance(test, ast.BoolOp):
        return all(_is_presence_check(value) for value in test.values)
    if isinstance(test, ast.Compare) and ast.unparse(test).endswith((" is True", " == True")):
        test = test.left
    if _is_count(test):
        return True
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr in _PRESENCE_CALLS:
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
    raises = any(_expects_an_exception(node) for node in own)
    if asserts and not raises and all(_is_presence_check(node.test) for node in asserts):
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


def _catches_assertions(*types: ast.AST) -> bool:
    names = {n.id for node in types for n in ast.walk(node) if isinstance(n, ast.Name)}
    return bool(names & {"AssertionError", "Exception", "BaseException"})


def _swallows_assertions(node: ast.AST) -> bool:
    """A ``try`` or a ``with suppress(...)`` that a failed ``assert`` does not leave."""
    if isinstance(node, ast.Try):
        return any(
            (handler.type is None or _catches_assertions(handler.type))
            and not any(
                isinstance(n, ast.Raise) or ast.unparse(n) in ("pytest.fail", "fail")
                for stmt in handler.body for n in ast.walk(stmt)
            )
            for handler in node.handlers
        )
    return isinstance(node, ast.With) and any(
        isinstance(item.context_expr, ast.Call)
        and ast.unparse(item.context_expr.func).split(".")[-1] == "suppress"
        and _catches_assertions(*item.context_expr.args)
        for item in node.items
    )


def _always_true(test: ast.expr) -> bool:
    """A constant, a tuple, ``<anything> or True``, a count compared ``>= 0``."""
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        return any(isinstance(value, ast.Constant) and value.value for value in test.values)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        sides = {ast.GtE: (test.left, test.comparators[0]), ast.LtE: (test.comparators[0], test.left)}
        count, zero = sides.get(type(test.ops[0]), (None, None))
        return _is_count(count) and ast.unparse(zero) == "0"
    if isinstance(test, ast.Constant):
        return bool(test.value)     # ``assert False, "why"`` fails, as it should
    return isinstance(test, ast.JoinedStr) or (isinstance(test, ast.Tuple) and bool(test.elts))


@functools.cache
def _method_names() -> frozenset[str]:
    """Names that are a method somewhere in the framework, and nowhere a property or a field."""
    methods, values = set(_PRESENCE_CALLS), set()
    for top in ("pages", "workflows", "core", "utils", "infrastructure", "config", "test_data", "tests/e2e"):
        for path in (_REPO / top).rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError:     # half edited, when the editor hook asks
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
                    values.add(node.attr)                       # self.navbar = ...
                for item in node.body if isinstance(node, ast.ClassDef) else ():
                    if isinstance(item, ast.FunctionDef):
                        is_property = any("property" in ast.unparse(dec) for dec in item.decorator_list)
                        (values if is_property else methods).add(item.name)
                    elif isinstance(item, (ast.Assign, ast.AnnAssign)):
                        targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                        values |= {ast.unparse(target) for target in targets}
    return frozenset(methods - values)


def _uncalled_method(test: ast.expr) -> bool:
    """``cart.is_empty`` with its ``()`` forgotten: a method object, always true.

    Alone, joined with ``and`` / ``or``, or compared with ``!=`` / ``is not``.
    ``not cart.is_empty`` and ``cart.get_total == 5`` fail at once, so they need no guard.
    """
    if isinstance(test, ast.BoolOp):
        return any(_uncalled_method(value) for value in test.values)
    if isinstance(test, ast.Compare) and isinstance(test.ops[0], (ast.NotEq, ast.IsNot)):
        return _uncalled_method(test.left) or _uncalled_method(test.comparators[0])
    return isinstance(test, ast.Attribute) and test.attr in _method_names()


def _ineffective(fn: ast.AST) -> list[int]:
    """Lines where an assertion cannot fail, or its failure cannot get out:
    ``assert True``, ``assert (value, "message")``, ``assert x.count() >= 0``,
    ``assert x.is_visible`` without ``()``, and an ``assert`` whose
    ``AssertionError`` is caught and dropped."""
    hits: set[int] = set()
    for node in _own_nodes(fn):
        if isinstance(node, ast.Assert) and (_always_true(node.test) or _uncalled_method(node.test)):
            hits.add(node.lineno)
        if _swallows_assertions(node):
            hits |= {n.lineno for stmt in node.body for n in ast.walk(stmt) if isinstance(n, ast.Assert)}
    return sorted(hits)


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
        "'Writing a New Test'. (If the assertions are in a shared helper, list the "
        "test in _ALLOWLIST.)"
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


def test_no_assertion_is_ineffective() -> None:
    offenders = [
        f"{path.name}::{fn.name} (line {line})"
        for path, fn in _walk_e2e()
        for line in _ineffective(fn)
    ]
    assert not offenders, (
        "These assertions can never turn the test red - always true (a constant, a "
        "tuple, a count >= 0, a method without its ()), or their failure is swallowed by an except / "
        "suppress:\n  " + "\n  ".join(offenders)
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
    "is_visible()": "def test_t(x):\n    assert x.is_visible()\n",
    "is_visible() is True": "def test_t(x):\n    assert x.is_visible() is True\n",
    "a named count": "def test_t(x):\n    assert x.get_row_count() > 0\n",
    "two at once": "def test_t(x):\n    assert x.is_visible() and x.count() > 0\n",
    "a page and any flash": "def test_t(x):\n    assert x.is_page_loaded()\n    assert x.flash.has_any()\n",
}
_NOT_PRESENCE_ONLY = {
    "enough rows to sort": "def test_t(x):\n    assert len(x) > 1\n",
    "not exactly one": "def test_t(x):\n    assert len(x) != 1\n",
    "a visible page and a value": "def test_t(x):\n    assert x.is_visible() and x.total() == 2\n",
    "a discount": "def test_t(x):\n    assert x.get_discount() > 0\n",
    "an exception, by name": "def test_t(x):\n    assert x.count()\n    with raises(ValueError):\n        x.go()\n",
    "an exact count, asked": "def test_t(x):\n    assert x.has_row_count(3)\n",
    "precondition plus a real check": (
        "def test_t(grid):\n    assert grid.count() > 0\n    assert grid.sorted() == sorted(grid.values())\n"
    ),
    "precondition plus a pytest.raises check": (
        "def test_t(x):\n    assert x.count() > 0\n    with pytest.raises(ValueError):\n"
        "        x.submit('')\n"
    ),
}


def test_ineffective_detector() -> None:
    source = (
        "def test_t(x):\n"
        "    assert True\n"
        "    assert (x == 1, 'msg')\n"
        "    try:\n        assert x\n    except AssertionError:\n        pass\n"
        "    with contextlib.suppress(Exception):\n        assert x\n"
        "    try:\n        assert x == 2\n    finally:\n        x.close()\n"
        "    with pytest.raises(ValueError):\n        x.submit()\n"
        "    with contextlib.suppress(Exception):\n        x.tidy_up()\n"
        "    assert x.get_item_count() >= 0\n"
        "    assert x == 1 or True\n"
        "    assert len(x) >= 0\n"
        "    assert 0 <= x.count()\n"
        "    if x.is_gone():\n        assert False, 'must not get here'\n"
    )
    assert _ineffective(_fn(source)) == [2, 3, 5, 9, 18, 19, 20, 21]


def test_a_method_without_its_parentheses_is_ineffective() -> None:
    # Real names: a method and a property of BasePage; ``is_visible`` is Playwright's.
    source = (
        "def test_t(x):\n"
        "    assert x.is_page_loaded\n"
        "    assert x.is_page_loaded, 'not loaded'\n"
        "    assert x == 1 and x.is_page_loaded\n"
        "    assert x.is_page_loaded is not None\n"
        "    assert x.is_page_loaded()\n"
        "    assert not x.is_page_loaded\n"
        "    assert x.current_url\n"
        "    assert x.current_url != ''\n"
        "    assert all(map(x.is_page_loaded, rows))\n"
        "    assert row.sku and response.ok\n"
        "    assert x.is_visible\n"
        "    assert x.is_page_loaded != 1\n"
    )
    assert _ineffective(_fn(source)) == [2, 3, 4, 5, 12, 13]


def test_a_name_that_is_also_a_field_is_not_a_method(monkeypatch, tmp_path) -> None:
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "a.py").write_text(
        "class Page:\n    def is_active(self): ...\n    def is_open(self): ...\n", encoding="utf-8",
    )
    (tmp_path / "tests" / "e2e").mkdir(parents=True)
    (tmp_path / "tests" / "e2e" / "api.py").write_text("class User:\n    is_active: bool\n", encoding="utf-8")
    (tmp_path / "pages" / "b.py").write_text("def half edited", encoding="utf-8")
    monkeypatch.setattr("tests.test_assertion_strength._REPO", tmp_path)
    names = _method_names.__wrapped__()
    assert "is_open" in names and "is_active" not in names


def test_an_exception_expected_by_an_imported_name_is_an_assertion() -> None:
    assert _assertion_count(_fn("def test_t(x):\n    with raises(ValueError):\n        x.go()\n")) == 1


def test_ineffective_detector_spares_assertions_that_can_fail() -> None:
    source = (
        "def test_t(x):\n"
        "    assert x.balance() >= 0\n    assert x.count() >= 2\n    assert x or y\n"
        "    assert cart.get_discount() >= 0\n    assert account.get_balance() >= 0\n"
        "    with allure.step('Warning is suppressed'):\n        assert x\n"
        "    with suppress(TimeoutError):\n        assert x\n"
        "    try:\n        assert x\n    except ValueError as exc:\n        log(exc)\n"
        "    try:\n        assert x\n    except Exception:\n        x.dump()\n        raise\n"
        "    try:\n        assert x\n    except Exception:\n        pytest.fail('no x')\n"
        "    try:\n        assert x\n    except Exception:\n        fail('no x')\n"
    )
    assert _ineffective(_fn(source)) == []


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
