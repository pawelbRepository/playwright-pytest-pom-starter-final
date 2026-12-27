#!/usr/bin/env python3
"""Cursor postToolUse hook: fast, per-file checks on an edited Python file.

Three layers, cheapest first:

1. ``py_compile`` — syntax.
2. ``pyflakes`` — with the repo's INTENTIONAL side-effect imports filtered out,
   so the hook never nudges anyone into deleting ``import pages.versions`` and
   silently disabling ``@version_page`` autodiscovery.
3. AST checks, at edit time, for what would otherwise surface only when
   ``pytest -m framework`` runs: the guards' own detectors (layer contract,
   tests that cannot fail, selectors built in public methods, raw timeout
   literals), loaded from ``tests/test_*.py`` so the hook and the guard can
   never disagree; plus the checks no guard makes — calls into page-object
   methods that exist nowhere, ``Locator`` in a public page-object signature,
   a runtime value interpolated into a quoted selector, an unknown timeout-tier
   attribute, an import of a module that does not exist, a side-effect import
   that was removed, and an ``@allure.testcase`` pointing at a case that does
   not name the test back.

Design rules:

* **Fail open, always.** A hook that blocks an edit is worse than no hook.
* **Report only what THIS edit could have introduced.** Pre-existing debt of the
  hook-only checks lives in ``.cursor/baselines/*.txt``; regenerate with
  ``python .cursor/hooks/baseline.py``.
* No pytest, no network, no imports of the project itself — the guard modules
  it loads import nothing of the project.
"""
from __future__ import annotations

import ast
import datetime
import decimal
import importlib.util
import json
import os
import pathlib
import py_compile
import re
import subprocess
import sys

SOURCE_DIRS = (
    "pages", "core", "config", "workflows", "infrastructure", "utils", "tests",
    "test_data", "mock_app",
)
IMPLEMENTATION_DIRS = ("pages", "workflows", "core", "utils", "infrastructure", "config", "test_data")

# Imports that exist ONLY for their import side effect; pyflakes flags them as
# unused and deleting them silently breaks the framework.
PROTECTED_IMPORTS = {
    "pages.versions": "registers every @version_page override (autodiscovery)",
    "pages": "imports the package so page modules register",
}
# Where each of them must stay.
PROTECTED_IN = {
    "tests/conftest.py": "pages.versions",
    "tests/test_versioning.py": "pages.versions",
    "tests/test_readiness_contract.py": "pages",
    "tests/test_no_direct_page_construction.py": "pages",
    "check_session.py": "pages.versions",
}

# Fixtures of pytest and pytest-playwright: what is called on them is theirs.
NATIVE_FIXTURES = {
    "page", "context", "browser", "playwright", "request", "monkeypatch", "caplog", "capsys", "subtests",
}

# Attributes that are NOT page-object methods: pytest, allure, Playwright, and
# below the types a test handles values with.  The receiver is not looked at, so
# an invented ``catalog.search()`` or ``.sort()`` passes; it fails when it runs.
KNOWN_ATTRS = {
    # allure / pytest
    "epic", "feature", "story", "severity", "attach", "step", "label", "link",
    "testcase", "tag", "title", "description",
    "skip", "raises", "fixture", "mark", "parametrize", "warns", "approx", "xfail",
    "severity_level", "attachment_type", "param", "importorskip", "exit", "fail",
    "addfinalizer", "addoption", "getoption", "getfixturevalue", "get_closest_marker",
    # markers
    "smoke", "regression", "destructive", "parallel_safe", "e2e", "framework",
    "v2", "v1_only", "no_video", "usefixtures", "filterwarnings",
    # playwright surface
    "click", "fill", "press", "check", "uncheck", "goto", "reload", "hover",
    "count", "first", "last", "nth", "all", "is_visible", "is_enabled",
    "is_checked", "is_disabled", "inner_text", "text_content", "input_value",
    "all_inner_texts", "all_text_contents", "get_attribute", "screenshot",
    "evaluate", "wait_for", "wait_for_url", "wait_for_load_state", "scroll_into_view_if_needed",
    "select_option", "set_input_files", "focus", "blur", "clear", "type",
    "bounding_box", "locator", "close", "content", "new_page", "new_context",
    "go_back", "expect_popup", "expect_download", "expect_response",
    # playwright: an API request and its response, a route, a dialog, a download
    "post", "put", "patch", "delete", "head", "fetch", "dispose", "json", "body", "text",
    "abort", "continue_", "fulfill", "accept", "dismiss", "save_as", "path",
    # logging
    "warning", "info", "debug", "error", "exception",
}.union(*map(dir, (
    str, bytes, int, float, list, dict, set, tuple, re.Pattern, re.Match, pathlib.Path,
    datetime.date, datetime.datetime, datetime.timedelta, decimal.Decimal,
)))

# The BasePage timeout tiers (core/base_page.py, __init__).
TIMEOUT_ATTRS = {"_timeout", "_probe_timeout", "_page_load_timeout"}


# ── plumbing ─────────────────────────────────────────────────────────────
def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _project_python() -> str:
    root = _repo_root()
    for candidate in (
        os.path.join(root, ".venv", "Scripts", "python.exe"),
        os.path.join(root, ".venv", "bin", "python"),
    ):
        if os.path.isfile(candidate):
            return candidate
    return sys.executable


def _extract_path(payload: dict) -> str | None:
    tool_input = payload.get("tool_input") or {}
    for key in ("path", "file_path", "target_file", "notebook_path"):
        value = tool_input.get(key)
        if value:
            return value
    return None


def _emit(context: str | None = None) -> None:
    print(json.dumps({"additional_context": context} if context else {}))


def _load_baseline(name: str) -> set[str]:
    path = os.path.join(_repo_root(), ".cursor", "baselines", f"{name}.txt")
    try:
        with open(path, encoding="utf-8") as fh:
            return {line.strip() for line in fh if line.strip() and not line.startswith("#")}
    except OSError:
        return set()


_GUARDS: dict[str, object] = {}


def _guard(name: str):
    """The guard module ``tests/<name>.py``, loaded by path; ``None`` if it cannot be."""
    if name not in _GUARDS:
        path = os.path.join(_repo_root(), "tests", f"{name}.py")
        try:
            spec = importlib.util.spec_from_file_location(f"_hook_{name}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except Exception:
            module = None
        _GUARDS[name] = module
    return _GUARDS[name]


def _iter_py(root: str, dirs: tuple[str, ...]):
    for d in dirs:
        base = os.path.join(root, d)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [x for x in dirnames if x not in ("__pycache__", ".venv")]
            for fn in filenames:
                if fn.endswith(".py"):
                    yield os.path.join(dirpath, fn)


def _defined_names(root: str) -> set[str]:
    """Every function/method/attribute name the implementation layers define, and
    the helpers beside the tests."""
    names: set[str] = set()
    for path in _iter_py(root, (*IMPLEMENTATION_DIRS, "tests/e2e")):
        try:
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, (ast.Attribute, ast.Name)):
                names.add(getattr(node.target, "attr", None) or node.target.id)
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Attribute):
                        names.add(tgt.attr)
    return names


def _root_name(node: ast.AST) -> str:
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        node = getattr(node, "value", None) or getattr(node, "func", None)
        if node is None:
            return ""
    return getattr(node, "id", "")


# ── checks the guards make, at edit time ─────────────────────────────────
def _check_layer_contract(tree: ast.AST, source: str, top: str, rel: str) -> list[str]:
    guard = _guard("test_layer_contract")
    if guard is None:
        return []
    lines = source.splitlines()
    hits = []
    for node in ast.walk(tree):
        if top in guard._ASSERT_FREE_DIRS and isinstance(node, ast.Assert) and not guard._allowed(lines, node):
            hits.append(f"  line {node.lineno}: assert in {top}/ — judging a value belongs to the test")
        if any(rel.startswith(f"{d}/") for d in guard._PAGE_SELECTOR_DIRS):
            what = guard._page_selector_call(node)
            if what and not guard._allowed(lines, node):
                hits.append(f"  line {node.lineno}: {what} — act on a named getter of the page object")
        if any(rel.startswith(f"{d}/") for d in guard._LOCATOR_FREE_DIRS):
            what = guard._locator_api_breach(node)
            if what and not guard._allowed(lines, node):
                hits.append(f"  line {node.lineno}: {what} — add a reader or an action to the page object")
        if any(rel.startswith(f"{d}/") for d in ("pages", *guard._LOCATOR_FREE_DIRS)):
            what = guard._foreign_private(node)
            if what and not guard._allowed(lines, node):
                hits.append(f"  line {node.lineno}: {what} is private — call a public method of that object")
    return hits


def _check_assertion_strength(tree: ast.AST) -> list[str]:
    guard = _guard("test_assertion_strength")
    if guard is None:
        return []
    hits = []
    for fn in guard._test_functions(tree):
        if guard._assertion_count(fn) == 0:
            hits.append(f"  line {fn.lineno}: {fn.name} has NO assertion — it cannot fail. Assert the effect.")
            continue
        for line in guard._presence_assertions(fn):
            hits.append(f"  line {line}: {fn.name} asserts only that a widget is present — use it and assert what happened")
        for line in guard._ineffective(fn):
            hits.append(f"  line {line}: {fn.name} — this assertion can never turn the test red (a constant, a method without its (), or a swallowed failure)")
        for line in guard._tautologies(fn):
            hits.append(f"  line {line}: tautology — both sides are the same reading, so this cannot fail")
    return hits


def _check_public_inline_selector(source: str, rel: str) -> list[str]:
    guard = _guard("test_no_inline_selectors")
    if guard is None:
        return []
    return [
        f"  {hit.split(':', 1)[1]} — declare it as a named @property getter "
        "(or a private _builder(name) when it is parameterised)"
        for hit in guard._offenders(source, rel)
    ]


def _check_raw_timeouts(source: str, rel: str) -> list[str]:
    guard = _guard("test_named_timeout_tiers")
    if guard is None:
        return []
    return [f"  {site} (e.g. self._ms(self._probe_timeout))" for site in guard._sites_in_source(source, rel)]


# ── checks only the hook makes ───────────────────────────────────────────
def _external_import_names(tree: ast.AST) -> set[str]:
    """Names this file binds by importing something from OUTSIDE the project
    (``contextlib``, ``Path``, ``allure``, ``dt`` for ``import datetime as dt``).

    A call on one of them is not a call into a page object, so it can never be
    a ghost.  Imports from the project's own packages stay checked.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in IMPLEMENTATION_DIRS:
                    names.add(a.asname or a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and not node.level:
            if (node.module or "").split(".")[0] not in IMPLEMENTATION_DIRS:
                names.update(a.asname or a.name for a in node.names)
    return names


def _check_ghost_calls(tree: ast.AST, rel: str, defined: set[str], baseline: set[str]) -> list[str]:
    hits: list[str] = []
    seen: set[str] = set()
    external = _external_import_names(tree)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        # The ROOT, not the immediate receiver: ``pytest.mark.smoke(...)`` is
        # rooted in ``pytest`` too.
        if _root_name(node.func.value) in external | NATIVE_FIXTURES:
            continue
        attr = node.func.attr
        if attr.startswith("_") or attr in KNOWN_ATTRS or attr in defined or attr in seen:
            continue
        if f"{rel}:{attr}" in baseline:
            continue
        seen.add(attr)
        hits.append(
            f"  line {node.lineno}: .{attr}(...) is defined NOWHERE in "
            f"{' '.join(d + '/' for d in IMPLEMENTATION_DIRS)} — do not invent a "
            "control; read the application's own markup, its source or the running "
            "page, and add the method to the page object, or report the gap"
        )
    return hits


def _is_locator(ann) -> bool:
    if isinstance(ann, ast.Name):
        return ann.id == "Locator"
    if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
        return "Locator" in ann.value
    if isinstance(ann, ast.Subscript):
        return _is_locator(ann.value) or _is_locator(ann.slice)
    if isinstance(ann, ast.BinOp):
        return _is_locator(ann.left) or _is_locator(ann.right)
    return False


def _check_public_locator_api(tree: ast.AST, rel: str, baseline: set[str]) -> list[str]:
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name.startswith("_"):
            continue
        if any(isinstance(d, ast.Name) and d.id == "property" for d in node.decorator_list):
            continue
        if f"{rel}:{node.name}" in baseline:
            continue
        bad = [a.arg for a in node.args.args if _is_locator(a.annotation)]
        if bad:
            hits.append(
                f"  line {node.lineno}: {node.name}({', '.join(bad)}) takes a Locator — "
                "public methods take domain values (a SKU, a product name), or every "
                "caller is forced to hold locators"
            )
        elif _is_locator(node.returns):
            hits.append(
                f"  line {node.lineno}: {node.name}() returns a Locator — "
                "return a value (list[str] / bool / int) or a page object"
            )
    return hits


def _check_unescaped_selector(tree: ast.AST) -> list[str]:
    """A runtime value interpolated INSIDE a quoted attribute value.

    ``f"[data-sku='{sku}']"`` breaks outright on a value with a quote in it.
    Narrow on purpose: only a bare variable landing between quotes is flagged,
    so a class constant spliced in unquoted stays silent.
    """
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.JoinedStr):
            continue
        parts = node.values
        head = parts[0].value if parts and isinstance(parts[0], ast.Constant) else ""
        # css_string backslash-escapes, which XPath 1.0 does not understand.
        is_xpath = str(head).lstrip().startswith(("xpath=", "//", "./", "(/", "(."))
        fix = (
            "Wrap it: utils.selector_escape.xpath_literal(...) — it returns the "
            "quotes too, so drop the hand-written ones"
            if is_xpath else "Wrap it: utils.selector_escape.css_string(...)"
        )
        for i, part in enumerate(parts):
            if not isinstance(part, ast.FormattedValue) or not isinstance(part.value, ast.Name):
                continue
            before = parts[i - 1] if i else None
            after = parts[i + 1] if i + 1 < len(parts) else None
            opens = isinstance(before, ast.Constant) and str(before.value).rstrip()[-1:] in ("'", '"')
            closes = isinstance(after, ast.Constant) and str(after.value).lstrip()[:1] in ("'", '"')
            if opens or closes:
                hits.append(
                    f"  line {node.lineno}: '{part.value.id}' is interpolated inside a "
                    f"quoted selector value — a quote or backslash in the data breaks it. {fix}"
                )
                break
    return hits


def _check_timeout_attrs(tree: ast.AST) -> list[str]:
    hits: list[str] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and node.attr.endswith("timeout")
                and node.attr.startswith("_")
                and isinstance(node.value, ast.Name) and node.value.id == "self"
                and node.attr not in TIMEOUT_ATTRS):
            hits.append(
                f"  line {node.lineno}: self.{node.attr} is not a BasePage tier — "
                f"use one of {', '.join(sorted(TIMEOUT_ATTRS))}"
            )
    return hits


def _check_dead_imports(tree: ast.AST, root: str) -> list[str]:
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.level:
            continue
        mod = node.module or ""
        if mod.split(".")[0] not in IMPLEMENTATION_DIRS + ("tests",):
            continue
        parts = mod.split(".")
        as_dir = os.path.join(root, *parts)
        if not os.path.isfile(as_dir + ".py") and not os.path.isdir(as_dir):
            hits.append(f"  line {node.lineno}: imports '{mod}', which does not exist")
        elif os.path.isdir(as_dir) and not os.path.isfile(os.path.join(as_dir, "__init__.py")):
            hits.append(f"  line {node.lineno}: '{mod}' is a directory without __init__.py")
    return hits


def _check_protected_imports(tree: ast.AST, rel: str) -> list[str]:
    """A side-effect import that vanished from a file that must keep it."""
    needed = PROTECTED_IN.get(rel)
    if needed is None:
        return []
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    if needed in imported:
        return []
    return [
        f"  'import {needed}' is GONE — it exists only for its side effect "
        f"({PROTECTED_IMPORTS[needed]}). Restore it."
    ]


def _check_testcase_links(tree: ast.AST, rel: str, root: str) -> list[str]:
    """``@allure.testcase("SM-TC-NNN")`` whose case file does not name this test back."""
    # Its own reader, not tests/test_test_case_corpus.py's: that guard imports
    # tests.conftest, which this hook must not.  Same shapes as the guard:
    # class methods and module-level tests, the id positional or as ``url=``.
    if not os.path.isdir(os.path.join(root, "test-cases")):
        return []                   # this project keeps its cases in a tracker
    hits = []
    owners = [(cls.name, cls.body) for cls in ast.walk(tree) if isinstance(cls, ast.ClassDef)]
    owners.append((None, getattr(tree, "body", [])))
    for owner, body in owners:
        for fn in (n for n in body if isinstance(n, ast.FunctionDef)):
            for dec in fn.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr == "testcase"):
                    continue
                first = dec.args[:1] + [k.value for k in dec.keywords if k.arg == "url"]
                if not (first and isinstance(first[0], ast.Constant)):
                    continue
                case_id = str(first[0].value)
                node = f"{rel}::{owner}::{fn.name}" if owner else f"{rel}::{fn.name}"
                path = os.path.join(root, "test-cases", f"{case_id}.md")
                try:
                    with open(path, encoding="utf-8") as fh:
                        text = fh.read()
                except OSError:
                    hits.append(f"  line {dec.lineno}: test-cases/{case_id}.md does not exist")
                    continue
                if not re.search(rf"^\*\*Automated by:\*\* `{re.escape(node)}`$", text, re.M):
                    hits.append(f"  line {dec.lineno}: {case_id}'s **Automated by:** line does not name {node}")
    return hits


# ── pyflakes with protected imports filtered ─────────────────────────────
def _pyflakes(abspath: str, rel: str) -> str:
    try:
        result = subprocess.run(
            [_project_python(), "-m", "pyflakes", abspath],
            capture_output=True, text=True, timeout=15,
        )
    except Exception:
        return ""
    if "No module named pyflakes" in (result.stderr or ""):
        return "pyflakes is not installed in .venv — `pip install -r requirements.txt` (this check is skipped until then)"
    lines = []
    for line in (result.stdout or "").splitlines():
        # Only in the file that must keep it, as the pre-commit script does: a
        # stray unused ``import pages`` anywhere else is an ordinary warning.
        protected = PROTECTED_IN.get(rel)
        if protected and "imported but unused" in line and f"'{protected}'" in line:
            continue  # intentional side-effect import
        if line.strip():
            lines.append(line)
    return "\n".join(lines)


# ── main ─────────────────────────────────────────────────────────────────
def _run_under_project_python(raw: bytes) -> bool:
    """Re-run this hook under ``.venv``'s interpreter; ``True`` if that answered.

    hooks.json starts whatever ``python`` is on PATH, but the syntax and AST
    checks must run under the project's Python (``requires-python`` in
    pyproject.toml): an older one reports newer syntax as a syntax error.
    """
    project = _project_python()
    if os.environ.get("_FW_HOOK_REEXEC") or os.path.normcase(os.path.abspath(project)) == \
            os.path.normcase(os.path.abspath(sys.executable)):
        return False
    try:
        result = subprocess.run(
            [project, os.path.abspath(__file__)], input=raw, capture_output=True,
            timeout=18, env={**os.environ, "_FW_HOOK_REEXEC": "1"},
        )
    except Exception:
        return False
    out = result.stdout.decode("utf-8", "replace").strip()
    if result.returncode != 0 or not out:
        return False
    print(out)
    return True


def main() -> None:
    try:
        raw = sys.stdin.buffer.read()
    except Exception:
        _emit(); return
    if _run_under_project_python(raw):
        return
    try:
        # Cursor sends UTF-8; the console code page (cp1250, cp1252) would
        # garble a non-ASCII path or edited text.
        payload = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        _emit(); return

    path = _extract_path(payload)
    if not path or not path.endswith(".py"):
        _emit(); return

    abspath = os.path.abspath(path)
    if not os.path.isfile(abspath):
        _emit(); return

    root = _repo_root()
    try:
        rel = os.path.relpath(abspath, root)
    except ValueError:
        _emit(); return
    top_level = rel.split(os.sep)[0]
    if top_level not in SOURCE_DIRS and os.sep in rel:
        _emit(); return

    rel_posix = rel.replace("\\", "/")
    problems: list[str] = []

    try:
        py_compile.compile(abspath, doraise=True)
    except py_compile.PyCompileError as exc:
        _emit(f"Syntax error in {rel_posix}:\n{exc.msg}")
        return                      # nothing else can run on a broken file
    except Exception:
        pass

    flakes = _pyflakes(abspath, rel_posix)
    if flakes:
        problems.append(f"pyflakes:\n{flakes}")

    try:
        with open(abspath, encoding="utf-8") as fh:
            source = fh.read()
        tree = ast.parse(source)
    except Exception:
        _emit("\n\n".join(problems) if problems else None)
        return

    def add(title: str, hits: list[str]) -> None:
        if hits:
            problems.append(f"{title}\n" + "\n".join(hits))

    try:
        add("Dead import (module does not exist):", _check_dead_imports(tree, root))
        add("Protected import removed:", _check_protected_imports(tree, rel_posix))
        add("Layer contract (rule: 05-layer-contract):", _check_layer_contract(tree, source, top_level, rel_posix))

        if rel_posix.startswith("tests/e2e/"):
            add("Ghost call — method does not exist (rule: 05-layer-contract):",
                _check_ghost_calls(tree, rel_posix, _defined_names(root), _load_baseline("ghost_calls")))
            add("Weak test — it cannot fail, or proves only presence (rule: tests):",
                _check_assertion_strength(tree))
            add("Test-case link out of step (rule: tests):", _check_testcase_links(tree, rel_posix, root))
        if top_level in ("pages", "workflows", "core", "utils") or rel_posix.startswith("tests/e2e/"):
            add("Raw timeout literal (rule: page-objects):", _check_raw_timeouts(source, rel_posix))
        if top_level in ("pages", "workflows"):
            add("Locator in public API (rule: 05-layer-contract):",
                _check_public_locator_api(tree, rel_posix, _load_baseline("public_locator_api")))
            add("Unknown timeout tier (rule: page-objects):", _check_timeout_attrs(tree))
            add("Unescaped interpolation in a selector (rule: page-objects):", _check_unescaped_selector(tree))
            add("Selector built inside a public method (rule: page-objects):",
                _check_public_inline_selector(source, rel_posix))
    except Exception:
        pass                        # fail open — never block an edit

    if problems:
        _emit(f"Post-edit check on {rel_posix}:\n\n" + "\n\n".join(problems))
    else:
        _emit()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        _emit()                     # fail open — a malformed payload included
