"""``@reader_step`` — a page-object reader's Allure step obeys ``FW_ALLURE_READ_STEPS``.

``FW_ALLURE_READ_STEPS=false`` promises an actions-only report.  The automatic
"Read text [x]" trail honoured it, but the readers' own ``@allure.step("Get …")``
did not, so the report kept a "Get …" step for every value a test read.
``reader_step`` keeps the domain-level title and ties it to the knob; these tests
pin that behaviour (via a recording allure-commons plugin, so no report is
needed) and hold every ``get_*`` in ``pages/`` to the decorator.
"""
from __future__ import annotations

import ast
from pathlib import Path

import allure
import allure_commons
import pytest

from config.settings import Settings, current_settings, override_settings, reset_settings
from infrastructure.action_logging import reader_step

_PAGES = Path(__file__).resolve().parents[2] / "pages"


class _StepRecorder:
    def __init__(self) -> None:
        self.titles: list[str] = []

    @allure_commons.hookimpl
    def start_step(self, uuid, title, params):
        self.titles.append(title)


@pytest.fixture
def recorded_steps():
    recorder = _StepRecorder()
    allure_commons.plugin_manager.register(recorder)
    try:
        yield recorder.titles
    finally:
        allure_commons.plugin_manager.unregister(recorder)


@pytest.fixture
def read_steps():
    """Install a ``Settings`` with the knob set as asked; restore on the way out."""
    saved = current_settings()

    def install(enabled: bool) -> None:
        override_settings(Settings(allure_read_steps=enabled))

    yield install
    reset_settings()
    if saved is not None:
        override_settings(saved)


class _Reader:
    @reader_step("Get the answer")
    def get_answer(self, offset: int = 0) -> int:
        """Docstring survives the decorator."""
        return 42 + offset


@allure.epic("Framework")
@allure.feature("Allure reader steps")
class TestReaderStepFollowsTheKnob:
    @allure.story("Knob on: the reader shows up as its own step")
    @pytest.mark.regression
    def test_step_reported_when_read_steps_on(self, read_steps, recorded_steps):
        read_steps(True)
        assert _Reader().get_answer(1) == 43
        assert recorded_steps == ["Get the answer"]

    @allure.story("Knob off: the reader runs but leaves no step")
    @pytest.mark.regression
    def test_no_step_when_read_steps_off(self, read_steps, recorded_steps):
        read_steps(False)
        assert _Reader().get_answer(1) == 43
        assert recorded_steps == []

    @allure.story("The knob is read per call, not frozen at import")
    @pytest.mark.regression
    def test_knob_read_at_call_time(self, read_steps, recorded_steps):
        reader = _Reader()
        read_steps(False)
        reader.get_answer()
        read_steps(True)
        reader.get_answer()
        assert recorded_steps == ["Get the answer"]

    @allure.story("The decorated reader keeps its name, docstring and marker")
    @pytest.mark.regression
    def test_wrapper_keeps_identity(self):
        method = _Reader.get_answer
        assert method.__name__ == "get_answer"
        assert method.__doc__ == "Docstring survives the decorator."
        assert method._fw_reader_step is True


def _decorator_name(node: ast.expr) -> str:
    """The LAST dotted part — ``al.reader_step`` and ``reader_step`` are one
    decorator, and so are ``allure.step`` and a ``step`` imported from allure."""
    target = node.func if isinstance(node, ast.Call) else node
    return ast.unparse(target).rsplit(".", 1)[-1]


def _offending(fn: ast.FunctionDef) -> bool:
    names = [_decorator_name(d) for d in fn.decorator_list]
    return names.count("reader_step") != 1 or "step" in names


def _page_getters() -> list[tuple[str, ast.FunctionDef]]:
    found = []
    for path in sorted(_PAGES.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
            for item in cls.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("get_"):
                    where = f"{path.relative_to(_PAGES.parent).as_posix()}:{cls.name}.{item.name}"
                    found.append((where, item))
    return found


@allure.epic("Framework")
@allure.feature("Allure reader steps")
class TestPageReadersUseReaderStep:
    @allure.story("Every get_* reader in pages/ is a @reader_step, never a bare @allure.step")
    @pytest.mark.regression
    def test_every_page_getter_uses_reader_step(self):
        getters = _page_getters()
        assert getters, "found no get_* readers under pages/ — has the layout moved?"
        offenders = [where for where, fn in getters if _offending(fn)]
        assert not offenders, (
            "a get_* reader must carry exactly one @reader_step(...) and no "
            "@allure.step — a plain step ignores FW_ALLURE_READ_STEPS:\n  "
            + "\n  ".join(offenders)
        )

    @allure.story("The decorator check sees through import spellings")
    @pytest.mark.regression
    def test_decorator_check_spellings(self):
        def first_fn(source: str) -> ast.FunctionDef:
            return ast.parse(source).body[0]

        assert not _offending(first_fn("@al.reader_step('Get x')\ndef get_x(self): pass\n"))
        assert _offending(first_fn("@step('Get x')\ndef get_x(self): pass\n"))
        assert _offending(first_fn("@allure.step('Get x')\ndef get_x(self): pass\n"))
        assert _offending(first_fn("def get_x(self): pass\n"))
