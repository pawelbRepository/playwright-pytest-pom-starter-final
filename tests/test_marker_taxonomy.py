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
import functools
import pathlib
import re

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
                    for stmt in node.body:
                        if isinstance(stmt, ast.Assign) and ast.unparse(stmt.targets[0]) == "pytestmark":
                            class_marks |= _marks_from_pytestmark(stmt.value)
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


# pytest-playwright's own fixtures; conftest's are added when they lead to one.
_BROWSER_FIXTURES = frozenset({
    "page", "context", "browser", "new_context", "browser_type", "launch_browser", "playwright",
})


def _fixtures_in(tree: ast.AST) -> dict[str, set[str]]:
    """``{fixture name: names of the arguments it takes}``."""
    return {
        fn.name: {arg.arg for arg in fn.args.args}
        for fn in ast.walk(tree)
        if isinstance(fn, ast.FunctionDef)
        and any(ast.unparse(dec).startswith("pytest.fixture") for dec in fn.decorator_list)
    }


def _browser_tests(source: str, shared: dict[str, set[str]], builtin: frozenset[str] = _BROWSER_FIXTURES) -> list[str]:
    tree = ast.parse(source)
    local = _fixtures_in(tree)
    fixtures = {**shared, **local}
    browser = set(builtin) - set(local)   # a local `page` double is not a browser
    while more := {n for n, args in fixtures.items() if args & browser} - browser - set(_BROWSER_FIXTURES):
        browser |= more
    return [
        fn.name for fn in ast.walk(tree)
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith("test_")
        and {arg.arg for arg in (*fn.args.args, *fn.args.kwonlyargs)} & browser
    ]


def _misplaced_browser_tests(tests: pathlib.Path) -> list[str]:
    """``file::test`` for every browser test outside ``tests/e2e``.

    A folder of its own (``tests/api/``) may use ``playwright``: that is how an API
    test gets its request context, with no browser."""
    @functools.cache
    def fixtures_of(folder: pathlib.Path) -> dict[str, set[str]]:
        conftest = folder / "conftest.py"
        return _fixtures_in(ast.parse(conftest.read_text(encoding="utf-8"))) if conftest.is_file() else {}

    def visible_from(path: pathlib.Path) -> dict[str, set[str]]:
        # The nearest conftest.py wins, as in pytest.  Before all of them the sign-in
        # fixtures of tests/e2e: outside that folder they do not even exist.
        above = [folder for folder in reversed(path.parents) if folder == tests or tests in folder.parents]
        return {name: args for folder in (tests / "e2e", *above) for name, args in fixtures_of(folder).items()}

    return [
        f"{path.relative_to(tests.parent).as_posix()}::{name}"
        for path in sorted(tests.rglob("test_*.py"))
        if tests / "e2e" not in path.parents
        for name in _browser_tests(
            path.read_text(encoding="utf-8"), visible_from(path),
            _BROWSER_FIXTURES if path.parent in (tests, tests / "unit") else _BROWSER_FIXTURES - {"playwright"},
        )
    ]


def test_browser_tests_live_under_tests_e2e() -> None:
    """Elsewhere the guards do not read them, and a file directly in ``tests/``
    or in ``tests/unit`` counts as a framework test: a plain ``pytest`` skips it."""
    offenders = _misplaced_browser_tests(_REPO / "tests")
    assert not offenders, (
        "Browser tests belong under tests/e2e/ (subfolders are fine, each with an "
        "__init__.py: without it two files of one name stop the collection):\n  "
        + "\n  ".join(offenders)
    )


def test_the_browser_test_detector() -> None:
    shared = {"signed_in": {"page", "env"}, "env": set()}
    assert _browser_tests(
        "def test_a(page): ...\nclass TestX:\n    def test_b(self, signed_in): ...\ndef test_c(env): ...\n", shared,
    ) == ["test_a", "test_b"]
    assert _browser_tests("@pytest.fixture\ndef page(): ...\ndef test_d(page): ...\n", shared) == []
    api = "def test_e(playwright): ...\ndef test_f(page): ...\n"
    assert _browser_tests(api, shared) == ["test_e", "test_f"]
    assert _browser_tests(api, shared, _BROWSER_FIXTURES - {"playwright"}) == ["test_f"]


def test_the_nearest_conftest_decides_what_a_fixture_is(tmp_path) -> None:
    for name, source in {
        "conftest.py": "@pytest.fixture\ndef env(): ...\n@pytest.fixture\ndef task(page): ...\n",
        "e2e/conftest.py": "@pytest.fixture\ndef task(context): ...\n@pytest.fixture\ndef signed_in(page): ...\n",
        "e2e/test_ok.py": "def test_a(page): ...\n",
        "api/conftest.py": "@pytest.fixture\ndef task(playwright, env): ...\n",
        "api/orders/test_tasks.py": "def test_b(task): ...\n",
        "test_lost.py": "def test_c(signed_in): ...\n",
    }.items():
        (tmp_path / "tests" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "tests" / name).write_text(source, encoding="utf-8")
    assert _misplaced_browser_tests(tmp_path / "tests") == ["tests/test_lost.py::test_c"]


def _never_collected(sources: dict[str, str]) -> list[str]:
    """Tests that pytest leaves out without a word, in ``{file name: source}``.
    Not seen: a class with a wrong name that only inherits its tests."""
    trees = {name: ast.parse(source) for name, source in sources.items()}
    # A class that another one inherits from hands its tests on to it.
    parents = {
        ast.unparse(base).split(".")[-1]
        for tree in trees.values() for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
        for base in node.bases
    }

    def functions(body: list[ast.stmt], pattern: str) -> list[ast.stmt]:
        return [
            node for node in body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and re.match(pattern, node.name)
            and not any("fixture" in ast.unparse(dec) for dec in node.decorator_list)
        ]

    def is_unittest(node: ast.ClassDef) -> bool:    # any class name, any test* method
        return any(ast.unparse(base).endswith("TestCase") for base in node.bases)

    lost = []
    for name, tree in trees.items():
        classes = [
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name not in parents and functions(node.body, "test_")
        ]
        if not pathlib.PurePath(name).match("test_*.py"):
            if classes or functions(tree.body, "test_"):
                lost.append(f"{name}: the file name does not start with test_")
            continue
        lost += [
            f"{name}:{node.lineno}: the class name {node.name} does not start with Test"
            for node in classes if not node.name.startswith("Test") and not is_unittest(node)
        ]
        lost += [
            f"{name}:{node.lineno}: the name {node.name} does not start with test_"
            for owner in (tree, *(n for n in tree.body if isinstance(n, ast.ClassDef) and not is_unittest(n)))
            for node in functions(owner.body, "test[A-Z]")
        ]
    return lost


def test_pytest_collects_every_test() -> None:
    """A test in ``cart_test.py`` or in ``class CartTest`` never runs, and nothing says so."""
    lost = _never_collected({
        path.relative_to(_REPO).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((_REPO / "tests").rglob("*.py"))
        if path.name != "demo_seeded_defects.py"    # runs only when named, on purpose
    })
    assert not lost, (
        "pytest never runs the tests in these places (python_files, python_classes and "
        "python_functions in pytest.ini). Rename:\n  " + "\n  ".join(lost)
    )


def test_the_never_collected_detector() -> None:
    lost = _never_collected({
        "tests/e2e/cart_test.py": "def test_a(page): ...\n",
        "tests/e2e/checkout.py": "class TestCheckout:\n    def test_b(self): ...\n",
        "tests/e2e/test_cart.py": "class CartTest:\n    def test_c(self): ...\n",
        "tests/e2e/test_login.py": "class TestLogin:\n    def testLogin(self): ...\n",
        "tests/unit/old_test.py": "class Old(unittest.TestCase):\n    def test_d(self): ...\n",
    })
    assert [line.split(":")[0].split("/")[-1] for line in lost] == [
        "cart_test.py", "checkout.py", "test_cart.py", "test_login.py", "old_test.py",
    ], lost
    assert _never_collected({
        "tests/e2e/conftest.py": "@pytest.fixture\ndef test_user(): ...\n",
        "tests/e2e/helpers.py": "class Row:\n    def total(self): ...\nclass MenuRules:\n    def test_m(self): ...\n",
        "tests/e2e/test_ok.py": (
            "def test_a(page): ...\nclass TestCart:\n    def test_b(self): ...\n"
            "class Row:\n    def total(self): ...\n"
            "class CartRules:\n    def test_c(self): ...\n"
            "class OldTests(unittest.TestCase):\n    def test_d(self): ...\n    def testLogin(self): ...\n"
            "def testdata(): ...\n"
        ),
        "tests/e2e/test_v2.py": "class TestV2Cart(CartRules, helpers.MenuRules): ...\n",
    }) == []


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
