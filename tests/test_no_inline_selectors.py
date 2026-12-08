"""Guard: a public page-object method never writes a selector itself.

Every element is a named ``@property`` returning a ``Locator``, and a selector
that depends on a value lives in a private builder (``_row_for(name)``).  A
public behaviour method only USES them.  Three things depend on that, none of
which a reviewer notices going wrong:

* a ``@version_page`` override replaces GETTERS — a selector buried in a method
  body forces the override to copy the whole method, logic and all;
* ``BasePage`` auto-names every getter's Locator in the action log
  (``Click [CartPage.checkout button]``); an inline one logs as a bare selector;
* one selector written in two method bodies drifts the first time only one of
  them is fixed.

The starter met this rule at zero offenders when the guard was added.  A
sibling framework derived from it did not have the guard, and its count of
such methods grew from 37 to 95 in two months, unnoticed — hence no baseline
here: the guard holds zero.

A genuine exception carries ``allow-inline-selector`` on the line of the call,
with the reason beside it.

Browser-free: pure AST. Auto-marked ``framework`` by location.
"""
from __future__ import annotations

import ast
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[1]
_SCANNED_DIRS = ("pages", "workflows")
_ALLOW_MARKER = "allow-inline-selector"
_SELECTOR_CALLS = frozenset({
    "locator", "frame_locator", "get_by_role", "get_by_text", "get_by_label",
    "get_by_placeholder", "get_by_test_id", "get_by_title", "get_by_alt_text",
})


def _is_property(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for d in fn.decorator_list:
        if isinstance(d, ast.Name) and d.id in ("property", "cached_property"):
            return True
        if isinstance(d, ast.Attribute) and d.attr in ("setter", "cached_property"):
            return True
    return False


def _is_selector_text(node: ast.AST) -> bool:
    """A selector WRITTEN here: a string literal, an f-string, or one built
    from a literal by ``+`` / ``%`` / ``"...".format(...)``."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return _is_selector_text(node.left) or _is_selector_text(node.right)
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
        and _is_selector_text(node.func.value)
    )


def _is_selector_call(node: ast.AST) -> bool:
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in _SELECTOR_CALLS):
        return False
    first = node.args[0] if node.args else next(
        (kw.value for kw in node.keywords if kw.arg == "selector"), None
    )
    return first is not None and _is_selector_text(first)


def _offenders(source: str, rel: str) -> list[str]:
    lines = source.splitlines()
    found: list[str] = []
    for cls in ast.walk(ast.parse(source)):
        if not isinstance(cls, ast.ClassDef):
            continue
        for fn in cls.body:
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            # ``__init__`` is scanned too: a Locator stored there is a selector
            # no override can replace without copying the constructor.
            if (fn.name.startswith("_") and fn.name != "__init__") or _is_property(fn):
                continue
            for node in ast.walk(fn):
                if _is_selector_call(node) and _ALLOW_MARKER not in lines[node.lineno - 1]:
                    found.append(f"{rel}:{node.lineno}  {cls.name}.{fn.name}()  {ast.unparse(node)}")
    return found


def test_public_page_object_methods_build_no_selectors() -> None:
    offenders: list[str] = []
    scanned = 0
    for rel_dir in _SCANNED_DIRS:
        root = _REPO / rel_dir
        assert root.is_dir(), f"{rel_dir}/ does not exist — this guard would pass vacuously"
        for path in sorted(root.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            scanned += 1
            rel = path.relative_to(_REPO).as_posix()
            offenders.extend(_offenders(path.read_text(encoding="utf-8"), rel))
    assert scanned, "no page-object module was scanned"
    assert not offenders, (
        "A public page-object method builds a selector inline. Move it into a "
        "named private @property returning a Locator, or a private builder "
        "_name(self, ...) -> Locator when it depends on a value, and call that "
        "(CONTRIBUTING, 'Locator Conventions'). A deliberate exception carries "
        f"'{_ALLOW_MARKER}' on the line of the call, with the reason beside it:\n  "
        + "\n  ".join(offenders)
    )


def test_the_guard_catches_what_it_claims_to() -> None:
    """The detector itself, on a synthetic class — so a refactor of it cannot
    leave the real scan above passing on nothing."""
    source = (
        "class P:\n"
        "    @property\n"
        "    def _ok_getter(self):\n"
        "        return self.page.locator('#a')\n"
        "    def _ok_builder(self, name):\n"
        "        return self.page.locator(f'[x={name}]')\n"
        "    def uses_getter(self):\n"
        "        return self._ok_getter.count()\n"
        "    def literal(self):\n"
        "        return self.page.locator('#b').count()\n"
        "    def role_query(self, name):\n"
        "        return self.page.get_by_role('button', name=name)\n"
        "    def fstring(self, name):\n"
        "        return self.page.locator(f'[x={name}]').count()\n"
        "    def concatenated(self, sku):\n"
        "        return self.page.locator('#row-' + sku).count()\n"
        "    def formatted(self, sku):\n"
        "        return self.page.locator('#row-{}'.format(sku)).count()\n"
        "    def keyword(self):\n"
        "        return self.page.locator(selector='#d').count()\n"
        "    def __init__(self, page):\n"
        "        self.button = page.locator('#e')\n"
        "    def from_a_variable(self, built):\n"
        "        return self.page.locator(built).count()\n"
        "    def waived(self):\n"
        f"        return self.page.locator('#c')  # {_ALLOW_MARKER}: reason\n"
    )
    found = _offenders(source, "synthetic.py")
    assert [f.split()[1] for f in found] == [
        "P.literal()", "P.role_query()", "P.fstring()", "P.concatenated()",
        "P.formatted()", "P.keyword()", "P.__init__()",
    ], found
