"""Guard: the manual test cases in ``test-cases/`` and the e2e tests agree.

A case names the test that automates it on its **Automated by:** line, and the
test names the case back with ``@allure.testcase("SM-TC-NNN")`` — the link the
Allure report turns into a click through to the case file (the ``tms`` link
pattern ``tests/conftest.py`` hands allure-pytest).  Both halves are hand-written, so they drift
the day a test is renamed or a case renumbered, and nothing fails: the report
just shows a dead link, or none.  This file is what fails.

It also holds the header of every case to the shape ``test-cases/README.md``
and ``.cursor/skills/test-cases-from-story/tc-format.md`` define, because the
``test-cases-from-story`` skill calibrates on these files and the header is
parsed mechanically.  What a header claims about its test is checked against
the test's markers: **Suite** is one of its run markers, **Mutates** is its
``destructive`` / ``parallel_safe`` axis (``read-only`` = neither), and
**Version** matches its ``v2`` / ``v1_only`` filter.

Browser-free: markdown parsing plus AST, no collection.
"""
from __future__ import annotations

import ast
import pathlib
import re
from types import SimpleNamespace

from tests import conftest

_REPO = pathlib.Path(__file__).resolve().parents[1]
_CASES_DIR = _REPO / "test-cases"
_E2E_DIR = _REPO / "tests" / "e2e"

_HEADER_KEYS = ("Story", "Automated by", "Version", "Suite", "Priority", "Mutates")
_ALLOWED = {
    "Version": {"v1", "v2", "v1, v2"},
    "Suite": {"smoke", "regression"},
    "Priority": {"Critical", "High", "Medium", "Low"},
    "Mutates": {"destructive", "parallel_safe", "read-only"},
}
_TITLE_RE = re.compile(r"^# (SM-TC-\d{3}) - [^-]+? - \S.*$")
_STORY_RE = re.compile(r"^\[(SM-US-\d{2})\]\((stories/SM-US-\d{2}-[a-z0-9-]+\.md)\) — (AC\d+(?:, AC\d+)*)$")
_NODE_RE = re.compile(r"^`(tests/e2e/[\w/]+\.py)::(\w+)::(test_\w+)`$")
_NOT_AUTOMATED = "not automated — "
_TABLE_HEADER = "| Step | Action | Expected Result |"


# ── reading a case ───────────────────────────────────────────────────────────
def _parse_case(text: str) -> tuple[str, dict[str, str], list[list[str]]]:
    """``(case id, header fields, step rows)``; raises ``ValueError`` on a bad shape."""
    lines = text.splitlines()
    title = _TITLE_RE.match(lines[0]) if lines else None
    if not title:
        raise ValueError(f"title {lines[0] if lines else '<empty>'!r} is not '# SM-TC-NNN - Feature - Aspect'")
    fields: dict[str, str] = {}
    expected_line = 2
    for key in _HEADER_KEYS:
        prefix = f"**{key}:** "
        if len(lines) <= expected_line or not lines[expected_line].startswith(prefix):
            raise ValueError(f"line {expected_line + 1} should start with {prefix!r}")
        if lines[expected_line - 1] != "":
            raise ValueError(f"no blank line before {prefix!r}")
        fields[key] = lines[expected_line][len(prefix):].strip()
        expected_line += 2
    for key, allowed in _ALLOWED.items():
        if fields[key] not in allowed:
            raise ValueError(f"{key} {fields[key]!r} is not one of {sorted(allowed)}")
    table = lines[expected_line:]
    if table[:2] != [_TABLE_HEADER, "|------|--------|-----------------|"]:
        raise ValueError(f"the steps table must start right after the header with {_TABLE_HEADER!r}")
    rows = [
        [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        for line in table[2:] if line.strip()
    ]
    if any(len(row) != 3 for row in rows):
        raise ValueError("every step row needs exactly Step | Action | Expected Result")
    if [row[0] for row in rows] != [str(n) for n in range(1, len(rows) + 1)]:
        raise ValueError("steps must be numbered 1, 2, 3, … without gaps")
    if len(rows) < 2 or not rows[0][1].startswith("**Preconditions:**") or rows[0][2]:
        raise ValueError("step 1 must be the preconditions, with an empty Expected Result")
    for row in rows:
        stray = set(re.findall(r"<(?!br>)[^>]*>", row[1] + row[2]))
        if stray:
            raise ValueError(f"step {row[0]} carries {sorted(stray)} — only <br> survives a tracker grid")
        if re.search(r"\*\*[^*]+\.\*\*", row[2]):
            raise ValueError(f"step {row[0]} puts a message in bold — messages go in double quotes")
    return title.group(1), fields, rows


def _cases() -> dict[str, tuple[pathlib.Path, dict[str, str]]]:
    cases: dict[str, tuple[pathlib.Path, dict[str, str]]] = {}
    for path in sorted(_CASES_DIR.glob("SM-TC-*.md")):
        case_id, fields, _rows = _parse_case(path.read_text(encoding="utf-8"))
        cases[case_id] = (path, fields)
    assert cases, f"found no SM-TC-*.md under {_CASES_DIR} — every check below would pass vacuously"
    return cases


# ── reading the tests ────────────────────────────────────────────────────────
def _mark_name(dec: ast.expr) -> str | None:
    node = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) and node.value.attr == "mark":
        return node.attr
    return None


def _testcase_ids(dec: ast.expr) -> list[str]:
    """The ids of an ``@allure.testcase("…")`` decorator, else ``[]``."""
    if (
        isinstance(dec, ast.Call)
        and isinstance(dec.func, ast.Attribute)
        and dec.func.attr == "testcase"
        and isinstance(dec.func.value, ast.Name)
        and dec.func.value.id == "allure"
    ):
        first = dec.args[:1] + [k.value for k in dec.keywords if k.arg == "url"]
        return [a.value for a in first[:1] if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    return []


def _tests_in(source: str, rel: str) -> dict[str, tuple[set[str], list[str]]]:
    """``{"file::Class::test": (effective markers, @allure.testcase ids)}``."""
    tree = ast.parse(source)
    module_marks: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets):
            items = node.value.elts if isinstance(node.value, (ast.List, ast.Tuple)) else [node.value]
            module_marks |= {m for m in map(_mark_name, items) if m}
    found: dict[str, tuple[set[str], list[str]]] = {}
    # Module-level tests too: an ``@allure.testcase`` on one must not slip past
    # the cross-check.  Their ``file::test`` id cannot match a case's
    # ``file::Class::test`` line, so a link from one is reported, never trusted.
    for fn in (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")):
        marks = module_marks | {m for m in map(_mark_name, fn.decorator_list) if m}
        found[f"{rel}::{fn.name}"] = (marks, [i for d in fn.decorator_list for i in _testcase_ids(d)])
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        class_marks = {m for m in map(_mark_name, cls.decorator_list) if m}
        for fn in (n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")):
            marks = module_marks | class_marks | {m for m in map(_mark_name, fn.decorator_list) if m}
            ids = [i for d in fn.decorator_list for i in _testcase_ids(d)]
            found[f"{rel}::{cls.name}::{fn.name}"] = (marks, ids)
    return found


def _e2e_tests() -> dict[str, tuple[set[str], list[str]]]:
    tests: dict[str, tuple[set[str], list[str]]] = {}
    for path in sorted(_E2E_DIR.rglob("test_*.py")):
        tests |= _tests_in(path.read_text(encoding="utf-8"), path.relative_to(_REPO).as_posix())
    assert tests, f"found no test classes under {_E2E_DIR}"
    return tests


def _version_of(marks: set[str]) -> str:
    if "v2" in marks:
        return "v2"
    return "v1" if "v1_only" in marks else "v1, v2"


def _mutates_of(marks: set[str]) -> str:
    if "destructive" in marks:
        return "destructive"
    return "parallel_safe" if "parallel_safe" in marks else "read-only"


# ── the guards ───────────────────────────────────────────────────────────────
def test_every_case_header_has_the_house_shape() -> None:
    problems = []
    for path in sorted(_CASES_DIR.glob("SM-TC-*.md")):
        try:
            case_id, _fields, _rows = _parse_case(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            problems.append(f"{path.name}: {exc}")
            continue
        if path.stem != case_id:
            problems.append(f"{path.name}: the title says {case_id}")
    assert not problems, "Case files off the format in test-cases/README.md:\n  " + "\n  ".join(problems)


def test_every_story_line_names_criteria_its_story_has() -> None:
    problems = []
    for case_id, (path, fields) in _cases().items():
        match = _STORY_RE.match(fields["Story"])
        if not match:
            problems.append(f"{case_id}: Story {fields['Story']!r} is not '[SM-US-NN](stories/…md) — AC1, AC3'")
            continue
        story = _CASES_DIR / match.group(2)
        if not story.is_file():
            problems.append(f"{case_id}: {match.group(2)} does not exist")
            continue
        criteria = set(re.findall(r"\*\*(AC\d+)\*\*", story.read_text(encoding="utf-8")))
        missing = set(match.group(3).split(", ")) - criteria
        if missing:
            problems.append(f"{case_id}: {story.name} has no {sorted(missing)}")
    assert not problems, "\n  ".join(["Story lines that point at nothing:", *problems])


def test_cases_and_tests_name_each_other() -> None:
    """``Automated by:`` and ``@allure.testcase`` — both, pointing at each other, or neither."""
    tests = _e2e_tests()
    problems = []
    automated: dict[str, str] = {}
    for case_id, (_path, fields) in _cases().items():
        line = fields["Automated by"]
        if line.startswith(_NOT_AUTOMATED) and len(line) > len(_NOT_AUTOMATED):
            continue
        match = _NODE_RE.match(line)
        if not match:
            problems.append(f"{case_id}: Automated by {line!r} is neither a `node id` nor 'not automated — <reason>'")
            continue
        node = "::".join(match.groups())
        if node not in tests:
            problems.append(f"{case_id}: {node} does not exist")
        elif node in automated.values():
            problems.append(f"{case_id}: {node} already automates another case — one test per case")
        automated[case_id] = node
    for node, (_marks, ids) in tests.items():
        if len(ids) > 1:
            problems.append(f"{node}: @allure.testcase x{len(ids)} — a test automates at most one case")
        for case_id in ids:
            if automated.get(case_id) != node:
                problems.append(f"{node}: @allure.testcase({case_id!r}), but {case_id} is automated by {automated.get(case_id, 'nothing')}")
    for case_id, node in automated.items():
        if node in tests and case_id not in tests[node][1]:
            problems.append(f"{node}: automates {case_id} but lacks @allure.testcase({case_id!r})")
    assert not problems, "Case <-> test links that disagree:\n  " + "\n  ".join(problems)


def test_case_headers_match_their_tests_markers() -> None:
    tests = _e2e_tests()
    problems = []
    for case_id, (_path, fields) in _cases().items():
        match = _NODE_RE.match(fields["Automated by"])
        if not match or "::".join(match.groups()) not in tests:
            continue
        marks = tests["::".join(match.groups())][0]
        if fields["Suite"] not in marks:
            problems.append(f"{case_id}: Suite {fields['Suite']} is not a run marker of its test {sorted(marks & set(_ALLOWED['Suite']))}")
        if fields["Mutates"] != _mutates_of(marks):
            problems.append(f"{case_id}: Mutates {fields['Mutates']}, its test is {_mutates_of(marks)}")
        if fields["Version"] != _version_of(marks):
            problems.append(f"{case_id}: Version {fields['Version']}, its test runs on {_version_of(marks)}")
    assert not problems, "Case headers that contradict the test that automates them:\n  " + "\n  ".join(problems)


def test_the_readme_index_lists_every_case_as_it_is() -> None:
    index = {
        m.group(1): (m.group(2), m.group(3), m.group(4))
        for m in re.finditer(
            r"^\| \[(SM-TC-\d{3})\]\(SM-TC-\d{3}\.md\) \| (.+?) \| (SM-US-\d{2}) \| (yes|no) \|$",
            (_CASES_DIR / "README.md").read_text(encoding="utf-8"),
            re.M,
        )
    }
    problems = []
    for case_id, (path, fields) in _cases().items():
        title = path.read_text(encoding="utf-8").splitlines()[0].split(" - ", 1)[1]
        story = _STORY_RE.match(fields["Story"])
        expected = (
            title,
            story.group(1) if story else fields["Story"],
            "no" if fields["Automated by"].startswith(_NOT_AUTOMATED) else "yes",
        )
        if index.pop(case_id, None) != expected:
            problems.append(f"{case_id}: the index row should read {expected}")
    problems += [f"{case_id}: listed in the index, but no {case_id}.md" for case_id in index]
    assert not problems, "test-cases/README.md index out of date:\n  " + "\n  ".join(problems)


def test_the_report_links_a_case_id_to_its_file() -> None:
    """conftest gives allure-pytest the ``tms`` pattern; the pattern ends in this
    folder's file name; a pattern from the command line wins; no plugin, no-op."""
    option = SimpleNamespace(allure_link_pattern=[])
    conftest._add_test_case_link_pattern(option)
    url = dict(option.allure_link_pattern)["tms"].format("SM-TC-001")
    assert url.endswith("/test-cases/SM-TC-001.md") and (_CASES_DIR / "SM-TC-001.md").is_file()

    own = SimpleNamespace(allure_link_pattern=[["tms", "https://tracker/{}"]])
    conftest._add_test_case_link_pattern(own)
    assert own.allure_link_pattern == [["tms", "https://tracker/{}"]]

    conftest._add_test_case_link_pattern(SimpleNamespace())


# ── the readers, on hand-written input ───────────────────────────────────────
_GOOD_CASE = """# SM-TC-999 - Coupons - Deactivated Code

**Story:** [SM-US-02](stories/SM-US-02-cart-coupons.md) — AC4

**Automated by:** not automated — no test yet

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. A cart. | |
| 2 | Click **Apply**. | The message "Coupon 'X' is no longer valid." is displayed. |
"""


def test_the_case_reader_on_hand_written_cases() -> None:
    case_id, fields, rows = _parse_case(_GOOD_CASE)
    assert (case_id, fields["Mutates"], len(rows)) == ("SM-TC-999", "destructive", 2)
    broken = {
        "a missing blank line": _GOOD_CASE.replace("AC4\n\n", "AC4\n"),
        "an unknown Suite": _GOOD_CASE.replace("**Suite:** regression", "**Suite:** nightly"),
        "a bold message": _GOOD_CASE.replace('"Coupon \'X\' is no longer valid."', "**No longer valid.**"),
        "a placeholder": _GOOD_CASE.replace("Click **Apply**.", "Enter <code> and click **Apply**."),
        "a gap in the steps": _GOOD_CASE.replace("| 2 | Click", "| 3 | Click"),
        "an expected result on step 1": _GOOD_CASE.replace("1. A cart. | |", "1. A cart. | Done. |"),
    }
    for shape, text in broken.items():
        try:
            _parse_case(text)
        except ValueError:
            continue
        raise AssertionError(f"the case reader accepted {shape}")


def test_the_test_reader_on_hand_written_source() -> None:
    source = (
        "import allure, pytest\n"
        "pytestmark = [pytest.mark.regression]\n"
        "@pytest.mark.v2\n"
        "class TestX:\n"
        "    @allure.testcase('SM-TC-001')\n"
        "    @pytest.mark.destructive\n"
        "    def test_a(self): ...\n"
        "    def test_b(self): ...\n"
        "@allure.testcase('SM-TC-002')\n"
        "def test_c(): ...\n"
        "@allure.testcase(url='SM-TC-003', name='by keyword')\n"
        "def test_d(): ...\n"
    )
    found = _tests_in(source, "tests/e2e/test_x.py")
    marks, ids = found["tests/e2e/test_x.py::TestX::test_a"]
    assert (marks, ids) == ({"regression", "v2", "destructive"}, ["SM-TC-001"])
    assert found["tests/e2e/test_x.py::TestX::test_b"] == ({"regression", "v2"}, [])
    assert found["tests/e2e/test_x.py::test_c"] == ({"regression"}, ["SM-TC-002"])
    assert found["tests/e2e/test_x.py::test_d"] == ({"regression"}, ["SM-TC-003"])
    assert (_version_of(marks), _mutates_of(marks)) == ("v2", "destructive")
    assert (_version_of(set()), _mutates_of({"parallel_safe"})) == ("v1, v2", "parallel_safe")
