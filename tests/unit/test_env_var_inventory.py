"""Browser-free guard: no UNDOCUMENTED raw ``os.environ`` read exists.

Configuration in this framework arrives through the ``Settings`` model, and it
is mechanically protected: an unknown ``FW_*`` key trips the sweep
(``test_env_sweep_units.py``) and a mistyped constructor kwarg trips
``extra="forbid"``.  Neither protects the third flank — code that reaches past
the model and reads ``os.environ`` directly.  Such a variable has no type, no
default, no typo check and no row in any table; it just silently changes what
a run does.

Today there are exactly FOUR, and every one is a deliberate exception:

* ``TEST_PASSWORD`` / ``TEST_ADMIN_PASSWORD`` — runtime credentials, kept OUT of
  ``Settings`` on purpose so a secret never becomes a model field that could be
  rendered in a repr, an Allure parameter or a validation error.
* ``PYTEST_XDIST_WORKER`` — set by pytest-xdist itself, not by us; there is no
  model that could own it.
* ``PYTEST_DEBUG_TEMPROOT`` — pytest's own temp-root variable, which
  ``tests/conftest.py`` defaults to ``.pytest-tmp/`` with ``setdefault`` — a
  READ as much as a write, since an exported value wins (RUNNING.md sec 3.9).

So this guard is a ledger with four entries and two failure directions: a NEW
raw read that nobody documented, and a documented one that no longer exists.
Both are one-line fixes at the moment they appear and archaeology six months
later.  It sees every spelling of a read — ``os.environ.get / setdefault / pop``,
``os.environ[...]``, ``os.getenv``, a membership test ``"X" in os.environ``, and
the same calls on a bare ``environ`` / ``getenv`` imported from ``os`` — in the
framework packages and in the standalone scripts at the repo root.  Its one
blind spot is deliberate: only a quoted literal name is found, so
``os.environ.get(name)`` through a variable goes unseen.  conftest reads
``TEST_<ROLE>_PASSWORD`` that way, for the roles a project adds.
"""
from __future__ import annotations

import re
from pathlib import Path

import allure
import pytest

_REPO = Path(__file__).resolve().parents[2]
_SWEPT_DIRS = ("core", "config", "infrastructure", "pages", "workflows", "tests", "utils", "test_data")
#: The Markdown files that together document the environment surface.
_DOC_FILES = ("README.md", "CONTRIBUTING.md", "RUNNING.md", "INTENTIONAL_DECISIONS.shared.md")

#: Raw env reads that are documented and deliberate.  Kept BY HAND — that is the
#: point: extending this set is the moment you are forced to write the doc row.
_DOCUMENTED = frozenset({
    "TEST_PASSWORD", "TEST_ADMIN_PASSWORD", "PYTEST_XDIST_WORKER", "PYTEST_DEBUG_TEMPROOT",
})

_NAME = r"[\"']([A-Za-z0-9_]+)[\"']"
# (os.)environ.get/setdefault/pop("X") · (os.)environ["X"] · (os.)getenv("X") ·
# "X" in (os.)environ
_READ_RES = (
    re.compile(r"\benviron\.(?:get|setdefault|pop)\s*\(\s*" + _NAME),
    re.compile(r"\benviron\[\s*" + _NAME),
    re.compile(r"\bgetenv\s*\(\s*" + _NAME),
    re.compile(_NAME + r"\s+(?:not\s+)?in\s+(?:os\.)?environ\b"),
)


def _names_read(text: str) -> list[str]:
    return [name for pattern in _READ_RES for name in pattern.findall(text)]


def _swept_files() -> list[Path]:
    files = [p for d in _SWEPT_DIRS for p in (_REPO / d).rglob("*.py")]
    return files + sorted(_REPO.glob("*.py"))   # check_session.py and friends


def _raw_env_reads() -> dict[str, list[str]]:
    """Variable name -> the files that read it raw, for the ``FW_``-less names
    only (the prefixed family has its own sweep)."""
    found: dict[str, list[str]] = {}
    self_path = Path(__file__).resolve()
    for path in _swept_files():
        if "__pycache__" in path.parts or path.resolve() == self_path:
            continue  # this file's own regex/prose is not a read
        text = path.read_text(encoding="utf-8", errors="replace")
        for name in _names_read(text):
            if name.upper().startswith("FW_"):
                continue
            found.setdefault(name, []).append(path.relative_to(_REPO).as_posix())
    return found


@allure.epic("Framework")
@allure.feature("Environment-variable surface")
class TestRawEnvReadInventory:
    @allure.story("No raw env read exists that the ledger does not know about")
    @pytest.mark.regression
    def test_no_undocumented_raw_read(self):
        found = _raw_env_reads()
        undocumented = {k: v for k, v in found.items() if k not in _DOCUMENTED}
        assert not undocumented, (
            "New raw environment read(s) — each bypasses the typo sweep, the "
            "type validation and the documented surface:\n  "
            + "\n  ".join(f"{k} in {', '.join(v)}" for k, v in sorted(undocumented.items()))
            + "\nEither route the value through Settings (preferred, it gets a "
            "type and a sweep), or document it in one of "
            f"{list(_DOC_FILES)} and add it to _DOCUMENTED here."
        )

    @allure.story("No ledger entry outlives the code that read it")
    @pytest.mark.regression
    def test_no_stale_ledger_entry(self):
        # The other direction matters just as much: a documented variable nobody
        # reads is a knob people keep setting and wondering why nothing changes.
        # A unit test reading it (to set it up or to check it) does not keep it
        # alive — only the framework's own code does.
        read_by_framework = {
            name for name, files in _raw_env_reads().items()
            if any(not f.startswith("tests/unit/") for f in files)
        }
        stale = sorted(_DOCUMENTED - read_by_framework)
        assert not stale, (
            f"{stale} is documented as a raw environment read but nothing reads "
            "it any more — drop the documentation row and the _DOCUMENTED entry."
        )

    @allure.story("The detector sees every spelling of a raw read")
    @pytest.mark.regression
    def test_detector_sees_every_spelling(self):
        source = (
            'a = os.environ.get("A1")\n'
            'b = os.environ["B1"]\n'
            'c = os.getenv("C1")\n'
            'd = os.environ.setdefault("D1", "x")\n'
            'e = os.environ.pop("E1", None)\n'
            'if "F1" in os.environ: pass\n'
            'if "G1" not in environ: pass\n'
            'h = environ.get("H1")\n'
            'i = getenv("I1")\n'
            'monkeypatch.setenv("NOT_A_READ", "1")\n'
        )
        assert sorted(_names_read(source)) == ["A1", "B1", "C1", "D1", "E1", "F1", "G1", "H1", "I1"]

    @allure.story("The standalone scripts at the repo root are swept too")
    @pytest.mark.regression
    def test_root_scripts_are_swept(self):
        if not (_REPO / "check_session.py").exists():
            pytest.skip("this project has no check_session.py")
        assert (_REPO / "check_session.py") in _swept_files()

    @allure.story("The sweep actually found something")
    @pytest.mark.regression
    def test_sweep_is_not_vacuous(self):
        # A refactor that moved every swept package would make both tests above
        # pass on an empty set, which is the shape of a guard gone quiet.
        assert _raw_env_reads(), (
            "the raw-read sweep found nothing at all — _SWEPT_DIRS has drifted "
            "away from the source tree"
        )


@allure.epic("Framework")
@allure.feature("Environment-variable surface")
class TestDocumentationNamesEveryException:
    @allure.story("Every raw variable is named somewhere in the docs")
    @pytest.mark.regression
    @pytest.mark.parametrize("variable", sorted(_DOCUMENTED))
    def test_variable_is_documented(self, variable):
        hits = [
            name for name in _DOC_FILES
            if (_REPO / name).is_file() and variable in (_REPO / name).read_text(encoding="utf-8")
        ]
        assert hits, (
            f"{variable} is read straight from the environment but is not "
            f"mentioned in any of {list(_DOC_FILES)} — an undocumented raw read "
            "is a knob only its author knows exists."
        )
