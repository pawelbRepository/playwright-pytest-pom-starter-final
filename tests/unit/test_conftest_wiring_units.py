"""``tests/conftest.py`` really USES the mechanisms it is made of.

The other unit tests call those mechanisms directly, so they stay green when the
one line that plugs a mechanism in is deleted: ten such lines were once removed
together and all 727 framework tests passed.  Each test here runs the real hook
or fixture body from ``conftest`` on small doubles and looks at what it did.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from dataclasses import dataclass, make_dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import allure
import playwright.sync_api
import pytest

from config.env_model import Environment
from config.settings import Settings, current_settings, override_settings, reset_settings
from core.types import AppVersion
from infrastructure import browser_manager
from infrastructure.browser_manager import build_context_args
from tests import conftest

_REPO = Path(__file__).resolve().parents[2]
_VERSION = list(AppVersion)[-1]   # not the default, when there is more than one
_ENVIRONMENT = {
    "APP_URL": "http://sut.example", "APP_VERSION": _VERSION,
    "USER_EMAIL": "customer@example.com", "USER_NAME": "Test Customer",
}


class _Item:
    """What the collection hook reads from a test item."""

    def __init__(self, name: str, *markers: str, fixtures: tuple[str, ...] = ()) -> None:
        self.nodeid = self.name = self.originalname = name
        self.fixturenames = fixtures
        self.markers = dict.fromkeys(markers, True)

    def get_closest_marker(self, name: str):
        return self.markers.get(name)

    def add_marker(self, marker) -> None:
        self.markers[marker.name] = marker


def _collect(monkeypatch, version: str, items: list[_Item], expr: str = "", by_name: bool = False) -> list[str]:
    monkeypatch.setattr(conftest, "load_environment", lambda _env: {"APP_VERSION": version})
    monkeypatch.setattr(conftest, "framework_tests_explicitly_requested", lambda _config: by_name)
    config = SimpleNamespace(
        getoption=lambda name, default=None: {"--env": "any", "-m": expr}.get(name, default),
        hook=MagicMock(),
    )
    conftest.pytest_collection_modifyitems(config, items)
    return [item.name for item in items]


@allure.epic("Framework")
@allure.feature("conftest wiring")
@pytest.mark.regression
class TestCollectionHook:
    @pytest.mark.parametrize("version", AppVersion)
    @pytest.mark.parametrize(
        ("expr", "kept"),
        [
            ("", ["both", "here"]),
            ("not destructive", ["both", "here"]),   # the name "de" is only a part of it
            ("smoke or de", ["both", "here", "other"]),
        ],
    )
    def test_the_other_versions_tests_are_deselected(self, monkeypatch, version, expr, kept):
        monkeypatch.setattr(conftest, "VERSION_MARKERS", {
            "here": frozenset({version}), "de": frozenset(AppVersion) - {version},
        })
        items = [_Item("both"), _Item("here", "here"), _Item("other", "de")]
        assert _collect(monkeypatch, version, items, expr) == kept

    def test_framework_tests_stay_out_unless_asked_for(self, monkeypatch):
        items = [_Item("shop"), _Item("own", "framework")]
        assert _collect(monkeypatch, _VERSION, items) == ["shop"]

    def test_tests_that_need_the_admin_are_marked(self, monkeypatch):
        admin = _Item("panel", fixtures=("page", "require_admin_credentials"))
        customer = _Item("cart", fixtures=("page",))
        _collect(monkeypatch, _VERSION, [admin, customer])
        assert "admin" in admin.markers and "admin" not in customer.markers

    @pytest.mark.parametrize("by_name", [False, True])   # started by name it runs, with the wrong settings
    def test_an_app_test_among_the_framework_tests_is_reported(self, monkeypatch, by_name):
        lost = _Item("cart", "framework", fixtures=("page", "env_config"))
        own = _Item("own", "framework", fixtures=("page",))
        with pytest.warns(UserWarning, match=r"counts as a framework test.*\n  cart$"):
            _collect(monkeypatch, _VERSION, [lost, own], by_name=by_name)


@allure.epic("Framework")
@allure.feature("conftest wiring")
@pytest.mark.regression
class TestSessionGates:
    def test_the_default_output_folder_is_the_one_of_pytest_ini(self):
        """When they differ, traces go to a folder the next run deletes."""
        assert f"--output={conftest._DEFAULT_OUTPUT}" in (_REPO / "pytest.ini").read_text(encoding="utf-8").split()

    def test_a_misspelled_variable_stops_the_run(self):
        # The sweep runs while conftest is being imported, so only a new process
        # can show that it is still called.
        result = subprocess.run(
            [sys.executable, "-c", "import tests.conftest"],
            cwd=_REPO, env={**os.environ, "FW_BROWSEER": "firefox"},
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        assert result.returncode != 0
        assert "FW_BROWSEER" in result.stderr

    def test_the_session_probe_tells_a_failure_from_no_session(self):
        # 1 means "anonymous", and that is also what a traceback would exit with.
        if not (_REPO / "check_session.py").exists():
            pytest.skip("this project has no check_session.py")
        result = subprocess.run(
            [sys.executable, "check_session.py"],
            cwd=_REPO, env={**os.environ, "FW_HEADLESS": "maybe", "PYTHONIOENCODING": "utf-8"},
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if "No module named 'pages" in result.stderr:
            pytest.skip("check_session.py still names the pages of the example: point it at yours")
        assert result.returncode == 4, result.stdout + result.stderr
        assert "headless" in result.stdout, "the printed line does not name the bad setting"

    @staticmethod
    def _env_config(monkeypatch, **config):
        probed: list[str] = []
        monkeypatch.setattr(conftest, "load_environment", lambda _env: dict(_ENVIRONMENT))
        monkeypatch.setattr(conftest, "assert_sut_is_up", probed.append)
        request = SimpleNamespace(config=SimpleNamespace(
            getoption=lambda _name: "any", stash=pytest.Stash(), **config,
        ))
        return lambda: conftest.env_config.__wrapped__(request), probed

    @staticmethod
    def _run(env_config) -> dict[str, str]:
        """Call it; a skip inside would make the calling test skipped, not red."""
        try:
            return env_config()
        except pytest.skip.Exception as exc:
            pytest.fail(f"env_config skipped: {exc}")

    def test_a_missing_customer_password_skips(self, monkeypatch):
        monkeypatch.delenv("TEST_PASSWORD", raising=False)
        env_config, _ = self._env_config(monkeypatch)
        with pytest.raises(pytest.skip.Exception, match="TEST_PASSWORD"):
            env_config()

    @pytest.mark.parametrize(
        ("exported", "in_the_file", "password"),
        [("manager-pw", "", "manager-pw"), ("manager-pw", "old-pw", "manager-pw"),
         (None, "old-pw", "old-pw"), (None, "__SET_VIA_TEST_MANAGER_PASSWORD_ENV_VAR__", "")],
    )
    def test_a_role_added_to_the_model_gets_its_password(self, monkeypatch, exported, in_the_file, password):
        role = make_dataclass("WithManager", [("manager_password", str, "")], bases=(Environment,), frozen=True)
        monkeypatch.setattr(conftest, "Environment", role)
        monkeypatch.setenv("TEST_PASSWORD", "pw")
        monkeypatch.setenv("TEST_USER_PASSWORD", "the customer has TEST_PASSWORD")
        monkeypatch.delenv("TEST_MANAGER_PASSWORD", raising=False)
        if exported:
            monkeypatch.setenv("TEST_MANAGER_PASSWORD", exported)
        env_config, _ = self._env_config(monkeypatch)
        entry = {**_ENVIRONMENT, "MANAGER_PASSWORD": in_the_file}
        monkeypatch.setattr(conftest, "load_environment", lambda _env: entry)
        env = role.from_dict(self._run(env_config))
        assert (env.manager_password, env.user_password) == (password, "pw")

    @pytest.mark.parametrize(
        ("config", "probes"),
        [({}, ["http://sut.example"]), ({"workerinput": {"workerid": "gw0"}}, [])],
        ids=["serial run", "xdist worker"],
    )
    def test_the_app_is_probed_once_and_never_in_a_worker(self, monkeypatch, config, probes):
        monkeypatch.setenv("TEST_PASSWORD", "pw")
        env_config, probed = self._env_config(monkeypatch, **config)
        self._run(env_config)
        assert probed == probes

    @pytest.mark.parametrize(
        ("option", "url"),
        [({"base_url": "http://pr-7.example"}, "http://pr-7.example"),
         ({"base_url": "http://from-the-ini"}, "http://sut.example"),
         ({"base_url": ""}, "http://sut.example"), ({}, "http://sut.example")],
        ids=["given", "from pytest.ini", "empty", "plugin absent"],
    )
    def test_the_base_url_option_replaces_the_address(self, monkeypatch, option, url):
        monkeypatch.setenv("TEST_PASSWORD", "pw")
        env_config, probed = self._env_config(
            monkeypatch, option=SimpleNamespace(**option), getini=lambda _name: "http://from-the-ini",
        )
        assert self._run(env_config)["APP_URL"] == url
        assert probed == [url]

    def test_a_worker_uses_the_address_the_controller_was_given(self, monkeypatch):
        monkeypatch.setenv("TEST_PASSWORD", "pw")
        given = SimpleNamespace(option=SimpleNamespace(base_url="http://pr-7.example"), getini=lambda _name: "")
        node = SimpleNamespace(config=given, workerinput={})
        conftest.pytest_configure_node(node)
        env_config, _ = self._env_config(
            monkeypatch, workerinput=node.workerinput, option=SimpleNamespace(base_url="http://from-dotenv"),
        )
        assert self._run(env_config)["APP_URL"] == "http://pr-7.example"

    def test_a_parallel_run_is_probed_by_the_controller(self, monkeypatch):
        probed: list[str] = []
        monkeypatch.setattr(conftest, "load_environment", lambda _env: dict(_ENVIRONMENT))
        monkeypatch.setattr(conftest, "assert_sut_is_up", probed.append)
        monkeypatch.setattr(conftest, "environment_is_required", lambda _config: True)
        monkeypatch.setattr(conftest, "should_warn_about_unloadable_environment", lambda _c: False)
        # sessionstart resets these two; put the running session's values back.
        monkeypatch.setattr(conftest, "_executed_any", conftest._executed_any)
        monkeypatch.setattr(conftest, "_skip_reasons", conftest._skip_reasons)
        config = SimpleNamespace(
            getoption=lambda _name: "any",
            getini=lambda _name: "",
            option=SimpleNamespace(numprocesses=2, base_url="http://pr-7.example"),
        )
        conftest.pytest_sessionstart(SimpleNamespace(config=config))
        assert probed == ["http://pr-7.example"]


@allure.epic("Framework")
@allure.feature("conftest wiring")
@pytest.mark.regression
class TestFixturesAndHooks:
    def test_the_environment_hides_both_passwords(self):
        env = Environment.from_dict({
            **_ENVIRONMENT, "USER_PASSWORD": "customer-pw",
            "ADMIN_EMAIL": "admin@example.com", "ADMIN_PASSWORD": "admin-pw",
        })
        assert "-pw" not in f"{env!r} {env.user_password} {env.admin_password}"

    def test_the_password_of_an_added_role_is_hidden_too(self):
        @dataclass(frozen=True)
        class WithManager(Environment):
            manager_password: str = ""
            auditor_password: str | None = None

        env = WithManager("http://sut.example", "2.0", "a@b.co", "A", "customer-pw", manager_password="manager-pw")
        assert f"{replace(env).manager_password}" == "****"
        assert replace(env).manager_password == "manager-pw"
        assert env.auditor_password is None

    def test_a_misspelled_environment_key_is_refused(self):
        with pytest.raises(ValueError, match="unknown keys: ADMIN_EMIAL"):
            Environment.from_dict(
                {**_ENVIRONMENT, "USER_PASSWORD": "", "_note": "ok", "ADMIN_EMIAL": "a@b.co"}
            )

    def test_a_refused_address_does_not_show_its_password(self):
        entry = {**_ENVIRONMENT, "USER_PASSWORD": "", "APP_URL": "http://qa:Top#S3CRET@sut.example"}
        with pytest.raises(ValueError, match="must end before any") as refused:
            Environment.from_dict(entry)
        assert "http://qa:****@sut.example" in str(refused.value)

    def test_framework_tests_are_isolated(self, request):
        assert {
            "_framework_tests_ignore_ambient_env",
            "_framework_tests_leave_playwright_pristine",
        } <= set(request.fixturenames)

    def test_expect_is_the_logging_proxy(self):
        if not hasattr(conftest, "_ExpectProxy"):
            pytest.skip("this run was started with FW_LOG_ACTIONS=false")
        assert isinstance(playwright.sync_api.expect, conftest._ExpectProxy)
        plain = [
            name for name, module in sys.modules.items()
            if name.startswith("pages.") and hasattr(module, "expect")
            and module.expect is not playwright.sync_api.expect
        ]
        assert not plain, f"these pages imported expect before conftest wrapped it: {plain}"

    def test_settings_carry_the_version_and_the_assertion_timeout(self, monkeypatch):
        expect, enable_action_logging = MagicMock(), MagicMock()
        monkeypatch.setattr(playwright.sync_api, "expect", expect)
        monkeypatch.setattr("infrastructure.action_logging.enable_action_logging", enable_action_logging)
        monkeypatch.setenv("FW_ASSERTION_TIMEOUT", "12")
        request = SimpleNamespace(config=SimpleNamespace(getoption=lambda _name: None))
        saved = current_settings()
        try:
            active = conftest.settings.__wrapped__(request, {"APP_VERSION": _VERSION.value})
        finally:
            reset_settings()
            if saved is not None:
                override_settings(saved)
        assert active.app_version is _VERSION
        expect.set_options.assert_called_once_with(timeout=12_000.0)
        enable_action_logging.assert_called_once_with()

    def test_the_browser_gets_the_options_of_the_framework(self):
        launch = conftest.browser_type_launch_args.__wrapped__(Settings(browser_channel="msedge"))
        assert launch["channel"] == "msedge"
        assert launch["chromium_sandbox"] is True
        assert set(browser_manager._CHROMIUM_DIALOG_ARGS) <= set(launch["args"])

        unmarked = SimpleNamespace(node=SimpleNamespace(get_closest_marker=lambda _name: None))
        context = conftest.browser_context_args.__wrapped__({}, Settings(), unmarked)
        assert context["ignore_https_errors"] is True

    @pytest.mark.parametrize("headless", [True, False])
    def test_a_device_brings_its_own_screen(self, headless):
        # Playwright refuses a device without a viewport (``no_viewport``).
        phone = {"viewport": {"width": 390, "height": 664}, "is_mobile": True}
        unmarked = SimpleNamespace(node=SimpleNamespace(get_closest_marker=lambda _name: None))
        args = conftest.browser_context_args.__wrapped__(phone, Settings(headless=headless), unmarked)
        assert args["viewport"] == phone["viewport"]
        assert "no_viewport" not in args

    def test_language_and_time_zone_reach_the_context_only_when_set(self):
        names = {"locale", "timezone_id"}
        assert not names & set(build_context_args(Settings()))
        args = build_context_args(Settings(locale="pl-PL", timezone="Europe/Warsaw"))
        assert (args["locale"], args["timezone_id"]) == ("pl-PL", "Europe/Warsaw")

    def test_the_v2_gate_of_the_shop_skips_on_v1(self):
        gate = getattr(pytest.importorskip("tests.e2e.conftest"), "v2_env", None)
        if gate is None:
            pytest.skip("ShopMock example layer not present")
        with pytest.raises(pytest.skip.Exception, match="v2-only"):
            gate.__wrapped__(SimpleNamespace(app_version=AppVersion.V1))

    def test_the_admin_gate_skips(self):
        with pytest.raises(pytest.skip.Exception, match="TEST_ADMIN_PASSWORD"):
            conftest.require_admin_credentials.__wrapped__(
                {"ADMIN_EMAIL": "admin@example.com", "ADMIN_PASSWORD": ""}
            )

    def test_the_page_fixture_sets_the_page_up(self):
        page = MagicMock()
        node = SimpleNamespace(stash=pytest.Stash())
        conftest.page.__wrapped__(
            SimpleNamespace(pages=[page]),
            SimpleNamespace(default_timeout=5, page_load_timeout=30),
            SimpleNamespace(node=node),
        )
        assert {call.args[0] for call in page.on.call_args_list} == {"console", "pageerror"}
        assert node.stash[conftest._page_key] is page
        page.set_default_timeout.assert_called_once_with(5_000)
        page.set_default_navigation_timeout.assert_called_once_with(30_000)

    @pytest.mark.parametrize(
        ("when", "closed", "kinds"),
        [
            ("setup", False, ("screenshot", "html", "console")),
            ("setup", True, ()),                # a retry: the first attempt's page
            ("teardown", True, ("console",)),   # a failed cleanup: its page is gone
        ],
    )
    def test_a_failure_is_photographed_while_its_page_is_open(self, monkeypatch, when, closed, kinds):
        page, attached = MagicMock(spec=playwright.sync_api.Page), []
        page.is_closed.return_value = closed

        def record(kind):
            return lambda pg, name: attached.append((kind, pg))

        monkeypatch.setattr(conftest, "collect_artifact_pages", lambda pg: [pg])
        monkeypatch.setattr(conftest, "attach_screenshot", record("screenshot"))
        monkeypatch.setattr(conftest, "attach_page_source", record("html"))
        monkeypatch.setattr(conftest, "attach_browser_logs", record("console"))
        # ``funcargs`` is empty when a fixture failed: the page comes from the stash.
        funcargs = {} if when == "setup" else {"page": page}
        item = SimpleNamespace(nodeid="tests/e2e/x.py::t", funcargs=funcargs, stash=pytest.Stash())
        item.stash[conftest._page_key] = page
        report = SimpleNamespace(failed=True, when=when, longrepr="boom", longreprtext="boom", sections=[])

        hook = conftest.pytest_runtest_makereport(item, SimpleNamespace(excinfo=None))
        next(hook)
        with pytest.raises(StopIteration):
            hook.send(SimpleNamespace(get_result=lambda: report))

        assert attached == [(kind, page) for kind in kinds]

    @pytest.mark.parametrize(
        ("tracing", "when", "said"),
        [("retain-on-failure", "call", True), ("retain-on-failure", "teardown", False), ("off", "call", False)],
    )
    def test_a_failure_names_the_folder_of_its_trace(self, monkeypatch, caplog, tracing, when, said):
        page = MagicMock(spec=playwright.sync_api.Page)
        monkeypatch.setattr(conftest, "collect_artifact_pages", lambda pg: [])
        item = SimpleNamespace(
            nodeid="tests/e2e/x.py::t", funcargs={}, stash=pytest.Stash(),   # a fixture failed
            config=SimpleNamespace(getoption=lambda _name: tracing),
        )
        page.is_closed.return_value = False
        item.stash[conftest._page_key] = page
        conftest.output_path.__wrapped__("out/x-py-t", SimpleNamespace(node=item))
        report = SimpleNamespace(failed=True, when=when, longrepr="boom", longreprtext="boom", sections=[])
        hook = conftest.pytest_runtest_makereport(item, SimpleNamespace(excinfo=None))
        next(hook)
        with caplog.at_level(logging.INFO), pytest.raises(StopIteration):
            hook.send(SimpleNamespace(get_result=lambda: report))
        assert ("out/x-py-t" in caplog.text) is said

    def test_the_traces_of_a_run_are_deleted_once_only(self):
        """A retry after the session fixtures are gone sets this one up again."""
        deleted = []
        request = SimpleNamespace(config=SimpleNamespace(stash=pytest.Stash()), getfixturevalue=deleted.append)
        for _ in range(2):
            conftest.delete_output_dir.__wrapped__(request)
        assert deleted == ["delete_output_dir"]

    @pytest.mark.parametrize(
        ("node", "given", "folder"),
        [
            ({}, "out/test", "out/test"),
            ({"execution_count": 1}, "out/test", "out/test"),
            ({"execution_count": 2}, "out/test", "out/test-retry1"),
            ({"execution_count": 2}, "out/test-retry1", "out/test-retry1"),  # plugin 0.10+
        ],
    )
    def test_a_retry_keeps_the_first_attempts_trace(self, node, given, folder):
        request = SimpleNamespace(node=SimpleNamespace(stash=pytest.Stash(), **node))
        assert conftest.output_path.__wrapped__(given, request) == folder
