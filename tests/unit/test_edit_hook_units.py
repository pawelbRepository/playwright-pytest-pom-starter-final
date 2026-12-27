"""The post-edit hook still reports what it claims to.

It fails open: a renamed detector in a guard, or a typo here, silences the hook
without a word.  So run its real ``main()`` on files that break every rule.
"""
from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO = Path(__file__).resolve().parents[2]
_HOOK = _REPO / ".cursor/hooks/check_python_edit.py"
if not _HOOK.exists():
    pytest.skip("no .cursor/ in this repository — nothing here to pin", allow_module_level=True)
_GUARDS = ("test_layer_contract", "test_assertion_strength", "test_no_inline_selectors", "test_named_timeout_tiers")

_BAD_PAGE = """
import pages.no_such_module
from pages.no_such_module import Thing
class BadPage:
    def rows(self) -> "Locator":
        assert self.ready
        self.page.click("#go")
        return self.page.locator(f"[data-sku='{sku}']")
    def wait(self):
        self._rows.wait_for(timeout=5000)
        self._rows.wait_for(timeout=self._ms(self._slow_timeout))
"""
_BAD_TEST = """
import allure
class TestBad:
    @allure.testcase("SM-TC-999")
    def test_nothing(self, page):
        page.locator("#x").click()
    def test_presence(self, cart):
        assert cart.rows.count() > 0
    def test_constant(self, cart):
        cart.levitate()
        cart._rows.first
        assert True
    def test_same(self, cart):
        assert cart.total() == cart.total()
"""
# What an ordinary test calls besides page objects: values, dates, files, the network.
_ORDINARY_TEST = """
import datetime as dt
import re
from decimal import Decimal
class Helper:
    def pick(self, page): return page
class TestOrdinary:
    def test_values(self, page, context, env, cart, tmp_path, monkeypatch, caplog):
        monkeypatch.setenv("TZ", "UTC")
        caplog.set_level("INFO")
        page.route("**/api/*", lambda route: route.abort())
        with page.expect_response("**/api/orders") as info:
            page.go_back()
        response = context.request.post(f"{env.app_url}/api/orders", data={})
        order = response.json()
        assert info.value.text() != ""
        response.dispose()
        day = dt.datetime.fromisoformat(order["date"])
        assert day.astimezone().weekday() < 5
        name = order["name"].removeprefix("No. ").title()
        assert re.compile("x").search(name).span() == (0, 1)
        dialog = Helper().pick(page)
        dialog.accept()
        total = Decimal(order["total"])
        assert total.normalize() == 5
        assert (tmp_path / "a.csv").with_suffix(".txt").read_text().rfind("x") == 2
"""


@pytest.fixture
def hook(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("_edit_hook", _HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in _GUARDS:
        assert module._guard(name) is not None, f"the hook cannot load tests/{name}.py"
    # The guards above are cached from the real repo; the edited file is not in it.
    monkeypatch.setattr(module, "_repo_root", lambda: str(tmp_path))
    monkeypatch.setattr(module, "_pyflakes", lambda *_a: "")
    monkeypatch.setenv("_FW_HOOK_REEXEC", "1")
    (tmp_path / "test-cases").mkdir()
    return module


def _report(hook, monkeypatch, capsys, path: Path, source: str) -> str:
    path.parent.mkdir(parents=True)
    path.write_text(source, encoding="utf-8")
    payload = json.dumps({"tool_input": {"file_path": str(path)}}).encode()
    monkeypatch.setattr(hook.sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
    hook.main()
    return json.loads(capsys.readouterr().out).get("additional_context", "")


@pytest.mark.parametrize(("where", "source", "expected"), [
    ("pages/bad_page.py", _BAD_PAGE, [
        "Dead import", "assert in pages/", "page.click(<selector>)", "Raw timeout literal",
        "Locator in public API", "Unknown timeout tier", "Unescaped interpolation",
        "Selector built inside a public method",
    ]),
    ("tests/e2e/test_bad.py", _BAD_TEST, [
        ".locator(...)", "cart._rows is private", "Ghost call", "NO assertion",
        "only that a widget is present",
        "can never turn the test red", "tautology", "SM-TC-999.md does not exist",
    ]),
], ids=["page object", "e2e test"])
def test_the_hook_reports_every_rule(hook, monkeypatch, capsys, tmp_path, where, source, expected) -> None:
    report = _report(hook, monkeypatch, capsys, tmp_path / where, source)
    missing = [text for text in expected if text not in report]
    assert not missing, f"the hook no longer reports {missing}:\n{report}"


def test_the_hook_is_silent_on_a_good_file(hook, monkeypatch, capsys, tmp_path) -> None:
    good = "class GoodPage:\n    @property\n    def _go(self):\n        return self.page.locator('#go')\n"
    assert _report(hook, monkeypatch, capsys, tmp_path / "pages/good_page.py", good) == ""


def test_the_hook_takes_no_ordinary_call_for_an_invented_one(hook, monkeypatch, capsys, tmp_path) -> None:
    assert _report(hook, monkeypatch, capsys, tmp_path / "tests/e2e/test_ok.py", _ORDINARY_TEST) == ""


def test_a_case_in_a_tracker_is_not_looked_for_here(hook, monkeypatch, capsys, tmp_path) -> None:
    (tmp_path / "test-cases").rmdir()
    source = '@allure.testcase("https://tracker.example.com/C12")\ndef test_a(env):\n    assert env.app_url != ""\n'
    assert _report(hook, monkeypatch, capsys, tmp_path / "tests/e2e/test_ok.py", source) == ""


def test_invented_calls_are_looked_for_only_in_e2e_tests(hook, monkeypatch, capsys, tmp_path) -> None:
    source = "def test_a(double):\n    assert double.levitate() == 1\n"
    assert _report(hook, monkeypatch, capsys, tmp_path / "tests/unit/test_double.py", source) == ""


def test_a_malformed_payload_blocks_nothing(hook, monkeypatch, capsys) -> None:
    monkeypatch.setattr(hook.sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"not json")))
    hook.main()
    assert json.loads(capsys.readouterr().out) == {}
