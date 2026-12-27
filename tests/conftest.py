"""pytest configuration of the framework (Playwright).  The sign-in fixtures of the
application under test are in ``tests/e2e/conftest.py``.

Provides:
* eager import of ``pages.versions`` so @version_page decorators register
  before any test calls PageFactory
* CLI flag ``--env`` (the browser/headed/video knobs come from
  pytest-playwright: ``--browser``, ``--headed``, ``--video``, ``--tracing``)
* Allure + HTML + log wiring — grouped under ``reports/run_<timestamp>_<env>/`` by
  default, or flat ``reports/<artefact>_<timestamp>`` with
  ``FW_REPORT_PER_RUN_DIR=false``
* ``page`` (from pytest-playwright), ``env`` and ``settings``
* override of ``browser_type_launch_args`` / ``browser_context_args``
  so the Settings-driven launch + context configuration kicks in
* injection of ``TEST_PASSWORD`` and (when env declares admin)
  ``TEST_ADMIN_PASSWORD`` from environment variables
* failure hook attaching screenshot + page HTML + console and failed requests

Run with::

    pytest tests/ --env=shopmock_v1 --browser chromium --headed
"""
from __future__ import annotations

import json
import copy
import logging
import os
import re
import shutil
import ssl
import time
import urllib.error
import urllib.request
import warnings
from collections.abc import Generator
from dataclasses import fields
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from _pytest.main import search_pypath
from _pytest.runner import CallInfo
from _pytest.tmpdir import get_user
from dotenv import load_dotenv
from playwright.sync_api import Page as _PlaywrightPage
from pytest import Item

from config.env_model import Environment
from config.settings import (
    Settings,
    assert_known_env_vars,
    current_settings,
    get_settings,
    override_settings,
    reset_settings,
)
from core.types import VERSION_MARKERS, AppVersion, Browser
from infrastructure.action_logging import enable_secret_hiding, hide_in_exception, hide_in_report
from infrastructure.browser_manager import (
    build_context_args,
    build_launch_args,
    silence_profile_prompts,
)
from utils.screenshot import (
    attach_allure_environment,
    attach_browser_logs,
    attach_page_source,
    attach_screenshot,
    collect_artifact_pages,
    setup_console_logging,
)
from utils.secret import hide_secrets

# ── .env → os.environ ────────────────────────────────────────────────────
# Load the repo-root ``.env`` into the PROCESS environment, before anything
# reads configuration.  Order is the whole trick:
#
#   .env ──load_dotenv──▶ os.environ ──env_prefix filter──▶ Settings
#
# Going through ``os.environ`` means pydantic reads the file through its normal
# ENV source, which honours ``env_prefix="FW_"`` — so a non-prefixed key in the
# file (``TEST_PASSWORD``) never reaches the model and cannot trip
# ``extra="forbid"``.  Binding the file to the model instead (``env_file=`` in
# SettingsConfigDict) does NOT filter by prefix: it hands every key to the model
# and forces ``extra="ignore"``, which is how the strictness gets lost.
#
# The same ordering is what makes ``TEST_PASSWORD`` work from the file at all —
# the credential gate reads ``os.environ``, not the Settings model.
#
# Resolved against the REPO ROOT, never the CWD: pytest can be started from
# anywhere, and a CWD-relative lookup would silently find no file and run on
# defaults.  ``override=False`` (the default) keeps a real exported variable
# winning over the file, so CI secrets are never shadowed by a stray local copy.
# Path(__file__) = <repo>/tests/conftest.py  →  parents[1] = <repo>
_REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_env_file(path: Path) -> None:
    # ``-sig``: Windows PowerShell and Notepad may start the file with a BOM, and in
    # plain UTF-8 it becomes part of the FIRST variable's name, which is then lost.
    load_dotenv(path, encoding="utf-8-sig")


_load_env_file(_REPO_ROOT / ".env")

# ── pytest temp root — repo-local, never %TEMP% ──────────────────────────
# Same failure shape as the UTF-8 report write further down: every test passes
# and the run still exits 1, because ``pytest_sessionfinish`` raises.  Here the
# raiser is ``tmp_path``'s numbered-directory cleanup, which resolves every
# symlink in ``<temproot>/pytest-of-<user>/``.  On a Windows account without the
# create-symlink privilege (no Developer Mode, no elevation) the
# ``pytest-current`` link that pytest keeps there can be left pointing at the
# wrong target by an earlier privileged run, and this account can then neither
# read it, replace it nor delete it — ``rmdir``, ``icacls`` and ``fsutil`` all
# answer WinError 5.  Every later run resolves it and dies with
# ``PermissionError`` at the finish line: pytest tolerates a symlink it failed
# to CREATE, not a poisoned one it found.
#
# A temp root inside the repo means that cleanup only ever walks a directory
# this account created.  An explicitly exported PYTEST_DEBUG_TEMPROOT keeps
# winning (``--basetemp`` bypasses both); the mkdir is ours because pytest only
# creates its own ``pytest-of-<user>`` INSIDE the root.
_PYTEST_TEMP_ROOT = _REPO_ROOT / ".pytest-tmp"
# An EMPTY value counts as unset, as pytest itself treats it (it would fall back
# to %TEMP% while ``Path("")`` here meant the current directory).  The value
# read back is the EFFECTIVE root — ours, or the one already exported — so the
# repair below runs against the directory pytest will actually use.
if not os.environ.get("PYTEST_DEBUG_TEMPROOT"):
    os.environ["PYTEST_DEBUG_TEMPROOT"] = str(_PYTEST_TEMP_ROOT)
_PYTEST_EFFECTIVE_TEMP_ROOT = Path(os.environ["PYTEST_DEBUG_TEMPROOT"])
if _PYTEST_EFFECTIVE_TEMP_ROOT == _PYTEST_TEMP_ROOT:
    _PYTEST_TEMP_ROOT.mkdir(exist_ok=True)


def _quarantine_unreadable_temp_root(temproot: Path) -> Path | None:
    """Move aside a ``pytest-of-<user>`` this account can no longer read.

    Returns the quarantine path when one was created, else ``None``.

    A repo-local temp root bounds the blast radius of the note above but does
    not remove the failure, because the poisoning does not come from WHERE the
    root lives — it comes from WHO created an entry inside it.  pytest makes
    every directory there with ``mkdir(mode=0o700)``, which on Windows writes an
    explicit DACL granting SYSTEM, Administrators and OWNER RIGHTS and nothing
    else: access depends entirely on being the owner.  So one run under a
    higher-privileged token (an elevated IDE, or endpoint protection acting as
    SYSTEM) leaves an entry a standard account can neither read, replace nor
    delete.

    pytest cannot recover by itself and says nothing useful while failing:
    ``_force_symlink`` swallows the ``unlink`` it could not perform, so a
    poisoned ``pytest-current`` survives every later run, and
    ``cleanup_dead_symlinks`` then calls ``resolve().exists()`` on it with no
    guard.  The ownership check that WOULD name the problem ("The temporary
    directory … is not owned by the current user") sits behind
    ``if uid is not None`` and is therefore dead on Windows.  What a human sees
    instead is ``PermissionError [WinError 5]`` at the end of the session, from
    that cleanup in ``tmp_path``'s ``pytest_sessionfinish``, after every test
    already passed.

    Renaming the PARENT is the one repair a standard account can still perform:
    it rewrites an entry in a directory we own and never opens the children,
    which is exactly why deleting them fails and this succeeds.  pytest then
    recreates a clean root on the next call.

    This is not a temp-root rotation (RUNNING.md sec 3.9 explains why that is a
    stopgap): it fires only on a root already proven unreadable, never once per
    run.
    """
    # Repair once, on the controller.  A worker importing this while the
    # controller already holds paths under the root would rename them away
    # mid-run — and any breakage severe enough to matter was already visible
    # to the controller, which imports first.
    if os.environ.get("PYTEST_XDIST_WORKER"):
        return None

    rootdir = temproot / f"pytest-of-{get_user() or 'unknown'}"
    try:
        entries: list[Path] | None = list(rootdir.iterdir())
    except FileNotFoundError:
        return None
    except OSError:
        entries = None  # unreadable wholesale — no probing needed
    if entries is not None:
        # ``stat`` follows a symlink the way ``cleanup_dead_symlinks``'
        # ``resolve().exists()`` does, so a ``PermissionError`` (WinError 5)
        # marks exactly the entry that breaks the end-of-session cleanup — and
        # ``stat`` stays quiet about an unreadable numbered dir, which that
        # cleanup only skips.  Every other error is one the cleanup survives:
        # an entry another run's cleanup deleted while we listed, a dangling
        # ``pytest-current`` link it removes itself, a link loop or an unready
        # drive ``resolve().exists()`` swallows.  Renaming the root on those
        # would only move a concurrent run's dirs away mid-run.
        for entry in entries:
            try:
                entry.stat()
            except PermissionError:
                break
            except OSError:
                continue
        else:
            return None

    quarantine = rootdir.with_name(
        f"{rootdir.name}.unreadable-{datetime.now():%Y-%m-%d_%H-%M-%S}"
    )
    try:
        rootdir.rename(quarantine)
    except OSError as exc:
        warnings.warn(
            f"{rootdir} holds an entry this account cannot read, and moving it "
            f"aside failed ({exc}).  `tmp_path` setup or pytest's end-of-session "
            f"cleanup will fail with WinError 5.  Ask an administrator to delete "
            f"{temproot}, or run once with `pytest --basetemp=<writable path>`.  "
            f"See RUNNING.md sec 3.9.",
            stacklevel=2,
        )
        return None
    warnings.warn(
        f"{rootdir} held an entry this account cannot read (created under a "
        f"different, higher-privileged token) and was moved to {quarantine.name}; "
        f"pytest will recreate a clean one.  The quarantined copy cannot be "
        f"deleted without administrator rights.  See RUNNING.md sec 3.9.",
        stacklevel=2,
    )
    return quarantine


_quarantine_unreadable_temp_root(_PYTEST_EFFECTIVE_TEMP_ROOT)

# ── Env-var typo sweep ───────────────────────────────────────────────────
# Fail fast on a mistyped FW_* var BEFORE the Settings singleton is built on
# defaults below — pydantic's env source silently drops unknown prefixed keys,
# so without this sweep FW_BROWSEER=chromium would be ignored with CI green.
# Runs AFTER load_dotenv, so it now covers typos made in ``.env`` too.
assert_known_env_vars()

# ── Secrets and tokens out of logs and reports ───────────────────────────
# Unconditional.  The report of pytest has its gate in ``_ReportGate``.
enable_secret_hiding()

# ── Assertion logging (expect proxy) ─────────────────────────────────────
# Wrap ``expect`` so an ``expect(locator)…`` assertion logs the located element
# into the action trail (Selenium-grade "what did the test check") and, under
# ``FW_ALLURE_ASSERT_STEPS``, into the Allure report — gated on the
# same FW_LOG_ACTIONS switch as the action log. MUST run BEFORE ``import
# pages.versions`` below, because page modules do ``from playwright.sync_api
# import expect`` by name at import time — patch the module attribute first so
# they bind the proxy, not the original. ``get_settings()`` builds the singleton
# from env on first call (safe at import); ``log_actions`` is not CLI-driven, so
# the later CLI-aware ``settings`` fixture cannot disagree.
if get_settings().log_actions:
    import playwright.sync_api as _pw
    from infrastructure.action_logging import (
        AssertionsProxy as _FwAssertionsProxy,
        _allure_label as _fw_allure_label,
        _label as _fw_label,
    )

    class _ExpectProxy:
        """Wraps ``expect`` so each MATCHER lands in the trail and in the report,
        while delegating EVERY other attribute (notably ``set_options``, called
        once per session in the ``settings`` fixture since SM-NEW-34) to the
        original — so it is a transparent drop-in.

        It hands the assertion object to
        :class:`infrastructure.action_logging.AssertionsProxy` rather than
        logging here, because ``expect(locator)`` is not yet an assertion: it
        only BUILDS one.  Logging at construction could name the element but
        never what was expected of it, never whether it held, and it filed a line
        even when no matcher was called at all.  See that class.

        A ``Page`` is labelled ``page``.  ``expect(api_response)`` passes through
        untouched: ``_label`` reads a Locator's private selector, and on anything
        else it would warn that Playwright's internals moved.

        ``allure_assert_steps`` is read per call rather than captured once: the
        CLI-aware ``settings`` fixture may rebuild the singleton after this
        module is imported, and the report should follow the run's actual
        configuration.
        """

        def __init__(self, orig):
            self._orig = orig

        def __call__(self, actual, *args, **kwargs):
            assertions = self._orig(actual, *args, **kwargs)
            if isinstance(actual, _pw.Locator):
                return _FwAssertionsProxy(
                    assertions,
                    _fw_label(actual),
                    _fw_allure_label(actual),
                    get_settings().allure_assert_steps,
                )
            if isinstance(actual, _pw.Page):
                return _FwAssertionsProxy(
                    assertions, "page", "page", get_settings().allure_assert_steps
                )
            return assertions

        def __getattr__(self, name):
            return getattr(self._orig, name)

    _pw.expect = _ExpectProxy(_pw.expect)

# Eager import — guarantees @version_page decorators run before any test
# calls PageFactory.  Without this, the registry would be empty until the
# first import of a page module that happens to pull pages.versions in.
import pages.versions  # imported for the side effect: registers the v2 overrides

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext

_allure_dir_key = pytest.StashKey[str]()
_env_config_key = pytest.StashKey[dict]()
_exit_reason_key = pytest.StashKey[str]()
# Where @allure.testcase("SM-TC-NNN") links to.  Points at main: a case added on
# a branch links once the branch is merged.
_TEST_CASE_LINK_PATTERN = (
    "https://github.com/pwc-pl-adv-development/playwright-python-pom-starter"
    "/blob/main/test-cases/{}.md"
)


def _add_test_case_link_pattern(option) -> None:
    """Give allure-pytest the ``tms`` link pattern, unless the command line did.

    Not in pytest.ini's ``addopts``: there the option is unknown to any run with
    allure-pytest disabled (``-p no:allure_pytest``), and that run dies on
    argument parsing.  allure-pytest reads the list when a test records its
    links, so appending at configure time is in time.
    """
    patterns = getattr(option, "allure_link_pattern", None)
    if patterns is not None and "tms" not in dict(patterns):
        patterns.append(["tms", _TEST_CASE_LINK_PATTERN])

logger = logging.getLogger(__name__)


# ── UTF-8 report write — robustness on non-UTF-8 Windows locales ──────────
# pytest-html (pinned 3.2.0) saves the report via ``Path.write_text(content)``
# with NO explicit encoding, so it uses the OS-preferred encoding.  On a
# Windows whose ANSI code page is not UTF-8 (e.g. Polish ``cp1250``) any
# Unicode the report contains (→, —, ≥, accented letters from test names /
# Allure step labels / docstrings) raises ``UnicodeEncodeError`` at
# ``pytest_sessionfinish`` — *after* every test already ran — so an otherwise
# green run dies at the finish line and the HTML + result artifacts are lost.
# We mirror pytest-html's ``_save_report`` but pin UTF-8, making the suite
# locale-independent (no contributor has to remember ``set PYTHONUTF8=1``).
# See INTENTIONAL_DECISIONS.shared.md (UTF-8 report write on non-UTF-8 Windows locales).
def _patch_pytest_html_utf8() -> None:
    try:
        from pytest_html.html_report import HTMLReport
    except Exception:  # plugin absent / internal layout changed — skip silently
        return

    def _save_report_utf8(self, report_content: str) -> None:
        dir_name = self.logfile.parent
        assets_dir = dir_name / "assets"
        dir_name.mkdir(parents=True, exist_ok=True)
        if not self.self_contained:
            assets_dir.mkdir(parents=True, exist_ok=True)
        self.logfile.write_text(report_content, encoding="utf-8")
        if not self.self_contained:
            (assets_dir / "style.css").write_text(self.style_css, encoding="utf-8")

    HTMLReport._save_report = _save_report_utf8


_patch_pytest_html_utf8()


# ── Report isolation — pytest-html must rewrite its OWN copies ───────────────
# The plugin keeps every report it is handed and, at sessionfinish, rewrites the
# LAST one per nodeid into a synthetic "call" row: ``_post_process_reports`` sets
# ``when = "call"`` and a duration summed over setup+call+teardown.  That object
# is the TEARDOWN report, which pytest's terminal reporter still holds in
# ``terminalreporter.stats`` — and ``--durations`` walks stats, so every test is
# listed twice, the phantom row carrying whole-test time under the ``call`` label.
#
# Measured: with the plugin loaded, a run reports duplicate nodeids in
# ``--durations``; with ``-p no:html`` it reports none.  Hand the plugin clones —
# it only ever reads back what it stored here, so nothing downstream of it
# changes, and the report itself is unaffected.
#
# Shallow copy is enough, and the reason is specific: ``_post_process_reports``
# only REBINDS attributes on the object (``outcome`` / ``when`` / ``nodeid`` /
# ``longrepr`` / ``extra`` / ``duration``).  The shared ``sections`` /
# ``user_properties`` objects are read, never mutated in place.
#
# Same shape as the UTF-8 patch above, same plugin, same pinned version, and the
# same trigger to revisit: when pytest-html moves off 3.2.0, re-check whether
# either patch is still needed and drop them together.
def _patch_pytest_html_report_isolation() -> None:
    try:
        from pytest_html.html_report import HTMLReport
    except Exception:  # plugin absent / internal layout changed — skip silently
        return

    def _logreport_clone(self, report) -> None:
        self.reports[report.nodeid].append(copy.copy(report))

    HTMLReport.pytest_runtest_logreport = _logreport_clone


_patch_pytest_html_report_isolation()


# ── Human-readable durations in the HTML report ──────────────────────────────
# pytest-html's own Duration column is raw seconds, two decimals
# (``result.py::TestResult._format_time``) — a test that took 21 minutes reads
# "1279.43", not anything a reader places at a glance next to a smoke test's
# "4.71" without doing arithmetic.
def _format_duration_human(seconds: float) -> str:
    """``12.34s`` under a minute; ``1min 05s`` under an hour; ``1h 02min 03s``
    at or above — how a reader scans a stopwatch, not a raw float.

    Seconds keep two decimals only in the sub-minute branch, where the extra
    precision still means something; a multi-minute or multi-hour run rounds
    to the nearest whole second instead — nobody reads hundredths on a
    20-minute test, and a raw float there is exactly the "requires
    arithmetic" problem this replaces.
    """
    # round(seconds, 2) < 60, not seconds < 60: 59.999 is "under a minute" by
    # the raw float, but formatting IT with two decimals rounds up to the
    # nonsensical "60.00s" — checking the ALREADY-ROUNDED value routes that
    # case into the minute branch instead, which correctly reads "1min 00s".
    if round(seconds, 2) < 60:
        return f"{seconds:.2f}s"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes:02d}min {secs:02d}s"
    return f"{minutes}min {secs:02d}s"


# Genuinely supported seam this time — unlike the two monkeypatches above, these
# are the plugin's own documented extension points, so they are plain hookimpls.
# ``optionalhook=True`` is what keeps them harmless when pytest-html is NOT
# loaded (``-p no:html``, or the plugin uninstalled): the package may still be
# importable, but its hookspecs are never registered, and a conftest hookimpl
# for an unknown hook is otherwise a collection-time PluginValidationError.
# ``py.xml`` is imported inside the bodies, which only run when the plugin fires.
@pytest.hookimpl(optionalhook=True)
def pytest_html_results_table_row(report, cells) -> None:
    """Overwrite the Duration cell (index 2 of ``[result, name, duration,
    links]`` — ``result.py::TestResult.__init__`` builds exactly that
    list, in that order, right before firing this hook) with
    :func:`_format_duration_human`'s reading of the same
    ``report.duration`` the plugin's own formatter would otherwise use.

    Mutates ``cells`` in place and returns nothing — the hook's return
    value is discarded; talking back to it by editing the list it handed
    over is the documented contract, not a workaround.
    """
    from py.xml import html as html_

    duration = getattr(report, "duration", None)
    if duration is None:
        return
    cells[2] = html_.td(_format_duration_human(duration), class_="col-duration")


@pytest.hookimpl(optionalhook=True)
def pytest_html_results_summary(prefix, summary, postfix) -> None:
    """Rewrite the page-level "N tests ran in X seconds." line (element 0
    of ``summary`` — ``html_report.py::_generate_report`` builds exactly
    that ``html.p`` first, before firing this hook) through the same
    :func:`_format_duration_human` the per-row Duration column already
    uses — a 3756-second suite total should not still force a reader to
    do the division the row-level fix above already spared them.

    This hookspec's own signature carries no session/timing object to
    read the total from directly (``prefix, summary, postfix`` only), so
    the existing figure is parsed back out of the ``html.p`` node's own
    rendered text instead of re-derived — that node IS a list (``py.xml``
    ``Tag`` subclasses ``list``) holding one string child, and ``str()``
    on it renders the same ``<p>...</p>`` the report would otherwise
    serialise unchanged. A text shape this hook does not recognise (a
    future pytest-html rewording it) leaves ``summary`` untouched rather
    than guessing.
    """
    from py.xml import html as html_

    if not summary:
        return
    match = re.search(
        r"^<p>(\d+) tests? ran in ([\d.]+) seconds\.\s*</p>$",
        str(summary[0]),
    )
    if not match:
        return
    numtests, raw_seconds = match.group(1), float(match.group(2))
    summary[0] = html_.p(
        f"{numtests} tests ran in {_format_duration_human(raw_seconds)}. "
    )


_LOG_OVERRIDES = {
    "playwright": logging.WARNING,
    "urllib3": logging.WARNING,
    "faker": logging.WARNING,
    "asyncio": logging.WARNING,
}

for name, level in _LOG_OVERRIDES.items():
    logging.getLogger(name).setLevel(level)


# ── Helpers ──────────────────────────────────────────────────


def load_environment(env: str, config_name: str = "environments.json") -> dict[str, str]:
    """Load environment-specific config from JSON."""
    config_path = _REPO_ROOT / "config" / config_name
    if not config_path.exists():
        raise FileNotFoundError(
            f"Config file not found: {config_path}\n"
            "Copy config/environments.example.json → config/environments.json "
            "and fill in your environment-specific values."
        )

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            all_envs = json.load(f)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Malformed JSON in {config_path}: {exc.msg} "
            f"at line {exc.lineno} column {exc.colno}"
        ) from exc

    if env not in all_envs:
        available = ", ".join(all_envs.keys())
        raise KeyError(f"Unknown environment '{env}'. Available: {available}")

    logger.info("Loaded environment config: %s", env)
    return all_envs[env]


def _given_base_url(config) -> str | None:
    """The address given with ``--base-url`` or with an exported ``PYTEST_BASE_URL``.

    Not the ``base_url`` line of pytest.ini, which pytest-base-url puts into the same
    option: a default for every run must not win over the ``--env`` somebody chose.
    An xdist worker takes the controller's answer (``pytest_configure_node``): its own
    can differ, because ``.env`` is in its environment from the start.
    """
    worker_input = getattr(config, "workerinput", None)
    if worker_input is not None:
        return worker_input.get("base_url")
    given = getattr(getattr(config, "option", None), "base_url", None)
    return given if given and given != config.getini("base_url") else None


def _selected_environment(config) -> dict[str, str]:
    """The ``--env`` entry, at the address of ``--base-url`` when one was given."""
    entry = load_environment(config.getoption("--env"))
    base_url = _given_base_url(config)
    return {**entry, "APP_URL": base_url} if base_url else entry


def _find_page_in_funcargs(funcargs: dict) -> _PlaywrightPage | None:
    """Locate a Playwright Page in pytest funcargs.

    Direct hit: the test takes the ``page`` fixture (or any fixture that
    returns a ``Page``).  Indirect hit: the test takes one of our
    composite fixtures (``logged_in_catalog`` returns ``CatalogPage``,
    ``admin_at_dashboard`` returns ``AdminDashboardPage``) — each
    BasePage subclass exposes ``.page`` so we can drill through.
    """
    for value in funcargs.values():
        if isinstance(value, _PlaywrightPage):
            return value
    for value in funcargs.values():
        page_attr = getattr(value, "page", None)
        if isinstance(page_attr, _PlaywrightPage):
            return page_attr
    return None


# The page a test got from the ``page`` fixture, and the folder of its trace.  When a
# sign-in fixture fails, the hook does not find them in ``funcargs``, and the report would
# have no screenshot.
_page_key = pytest.StashKey[_PlaywrightPage]()
_output_path_key = pytest.StashKey[str]()


# ── CLI options ──────────────────────────────────────────────


def pytest_addoption(parser) -> None:
    parser.addoption(
        "--env", default="shopmock_v1",
        help="Environment (shopmock_v1, shopmock_v2)",
    )
    # ``--browser``, ``--headed``, ``--video``, ``--tracing``,
    # ``--screenshot``, ``--slowmo`` all come from pytest-playwright —
    # do not re-register them here.


# ── Destructive-marker heuristic (IND: Destructive-marker name heuristic) ──
#
# Sister check to the v1/v2 deselection below.  Per IND (destructive / parallel_safe markers) every test
# mutating shared seeded state must carry @pytest.mark.destructive, or
# the two-phase parallel CI workflow will run it in the -n auto phase
# and race other workers on the same SQLite rows.
_DESTRUCTIVE_VERBS = (
    # Entries are STEMS: ``_DESTRUCTIVE_VERBS_RE`` appends the regular English
    # inflections (-s/-es/-d/-ed/-ing) itself.  Listing the stem alone is what
    # keeps the tuple honest: a suite named in the imperative
    # ("test_create_product") and one named as a narrative ("…_creates_a_second
    # _product", "test_placing_an_order_…") are both common, and a literal list
    # only ever matches the spellings somebody thought of.  "unblock" is
    # carried pre-emptively (no test name uses it today).
    # Extend on adopter SUTs with their own mutation verbs.
    "create", "edit", "update", "delete",
    "register", "toggle", "block", "unblock", "transition",
    "cancel", "apply", "remove", "submit", "change", "complete",
    "place", "survive", "add", "checkout",
    "clear", "buy", "save", "upload", "enable", "disable",
)


def _inflections(stem: str) -> set[str]:
    """*stem* plus the regular English forms a test name is written in.

    "create" has to cover "creates" (third person), "created" (past) and
    "creating" (gerund), because all three appear in real names and a literal
    list only ever contains the ones somebody thought of.  The three spelling
    rules below are the ones that actually bite: silent-e drop (create ->
    creating), y -> ies (apply -> applies) and final-consonant doubling (submit
    -> submitting, cancel -> cancelling).  Over-generation is harmless — a form
    nobody writes simply never matches.
    """
    forms = {stem, stem + "s", stem + "es", stem + "ed", stem + "ing"}
    if stem.endswith("e"):
        forms |= {stem + "d", stem[:-1] + "ing", stem[:-1] + "ed"}
    if stem.endswith("y"):
        forms |= {stem[:-1] + "ies", stem[:-1] + "ied"}
    vowels = "aeiou"
    if (
        len(stem) >= 3
        and stem[-1] not in vowels + "wxy"
        and stem[-2] in vowels
        and stem[-3] not in vowels
    ):
        forms |= {stem + stem[-1] + "ing", stem + stem[-1] + "ed"}
    return forms


_DESTRUCTIVE_VERBS_RE = re.compile(
    r"(?:^|_)(?:"
    + "|".join(sorted({form for stem in _DESTRUCTIVE_VERBS for form in _inflections(stem)}))
    + r")(?:_|$)"
)
# ABSOLUTE exclusion: the test drives the app into its refusal by design, so
# nothing is mutated no matter which verbs surround it.
_DESTRUCTIVE_EXCLUSIONS = ("expecting_failure",)
# REFUSAL exclusions: "…_cannot_…" / "…_blocked_from_…" say that what FOLLOWS
# them never happens, so only the verbs BEFORE the first one still count —
# ``test_admin_blocks_user_then_user_cannot_log_in`` blocks a shared seeded
# user for real, while ``test_customer_blocked_from_every_admin_route`` names no
# action of its own.
_DESTRUCTIVE_REFUSAL_EXCLUSIONS = ("cannot", "blocked_from")
# OUTCOME exclusions: "…_rejects_…" / "…_is_rejected" describes the fate of the
# action named BEFORE it, so it only cancels the verbs that precede it.  A verb
# AFTER one is a second, SUCCESSFUL action — a name shaped like
# ``…_invalid_coupon_is_rejected_then_a_valid_one_applies`` drives the app into
# its own refusal AND then changes the cart for real, so it is @destructive.
_DESTRUCTIVE_OUTCOME_EXCLUSIONS = ("rejects", "rejected")


def _looks_destructive(test_name: str) -> bool:
    """Heuristic: does the test name suggest mutation of shared state?"""
    if any(tok in test_name for tok in _DESTRUCTIVE_EXCLUSIONS):
        return False
    heads = [test_name.index(tok) for tok in _DESTRUCTIVE_REFUSAL_EXCLUSIONS if tok in test_name]
    if heads:
        test_name = test_name[:min(heads)]
    if not _DESTRUCTIVE_VERBS_RE.search(test_name):
        return False
    tails = [
        test_name.rindex(tok) + len(tok)
        for tok in _DESTRUCTIVE_OUTCOME_EXCLUSIONS
        if tok in test_name
    ]
    if not tails:
        return True
    # Only what comes after the LAST rejection can be a follow-up mutation.
    return bool(_DESTRUCTIVE_VERBS_RE.search(test_name[max(tails):]))


def _needs_destructive_marker(item) -> bool:
    """Should *item* be reported as missing ``@pytest.mark.destructive``?

    The name heuristic is only half the question.  The warning exists to catch a
    test that would RACE ON SHARED SUT STATE under ``-n``, so it only means
    anything for a test that reaches a SUT at all.

    ``framework`` tests are browser-free by construction (the marker is applied
    by location, to ``tests/unit/`` and the architecture guards) — they never
    open a page, so they cannot mutate seeded data no matter what their name
    says.  Flagging them produced pure false positives on names like
    ``test_session_override_survives`` or ``test_prefixed_keys_apply``, and the
    only ways to silence one were to rename a perfectly good test or to attach
    ``parallel_safe``, a marker whose meaning ("mutates unique entities only")
    is simply untrue of a test that mutates nothing.
    """
    if item.get_closest_marker("framework"):
        return False
    if item.get_closest_marker("destructive"):
        return False
    if item.get_closest_marker("parallel_safe"):
        return False
    if item.get_closest_marker("read_only"):
        return False
    # ``originalname``, not ``name``: pytest-playwright parametrizes every e2e
    # test by browser, so ``name`` is ``test_order_is_cancelled[chromium]`` and
    # a verb at the very end would never meet the regex's trailing ``(?:_|$)``.
    return _looks_destructive(getattr(item, "originalname", None) or item.name)


_GUARD_NODEID_RE = re.compile(r"tests/test_[^/]+\.py::")


def _pyargs_arg_to_path(arg: str) -> str:
    """One ``--pyargs`` argument, rewritten from a dotted module name to a path.

    Only the part before ``::`` names a module; the nodeid tail rides along
    untouched, because every caller splits on ``::`` itself.  ``search_pypath``
    returns None for anything it cannot import — a typo, or a plain path, which
    ``--pyargs`` still accepts — and the argument is then handed back exactly as
    it came, leaving both predicates on the conservative branch they take today.
    """
    module, sep, tail = arg.partition("::")
    try:
        found = search_pypath(module)
    except Exception:  # broad on purpose — a broken import must not break selection
        return arg
    return arg if found is None else f"{found}{sep}{tail}"


def _selected_paths(config) -> list[str]:
    """The test paths pytest RESOLVED for this run.

    Deliberately ``config.args`` and NOT ``config.invocation_params.args``.  The
    latter is raw argv, where the value of a space-separated option is an
    indistinguishable bare token — and hand-parsing it got this wrong in BOTH
    directions, each time in a way the joined form (``-n2``, ``--ignore=…``) hid:

    * ``pytest -n 2 tests/unit`` — "2" was counted as a foreign path, so a purely
      browser-free selection demanded an environment and probed the SUT.
    * ``pytest --ignore tests/unit`` — the IGNORED path was counted as a selected
      one, so a command line that selects the WHOLE e2e suite was judged
      browser-free and skipped both controller gates entirely.  That direction is
      the dangerous one, and no amount of heuristic about "does this token look
      like a path" can tell selection from exclusion.

    pytest has already done this parsing, and its answer includes the
    ``testpaths`` default for a bare ``pytest`` (``['tests']``).  Asking it is the
    same move ``_markup_enabled`` makes for colour: the library already resolved
    the question, so do not resolve it again and differently.

    ONE exception, and it is not a heuristic.  Under ``--pyargs`` the entries are
    dotted MODULE names, and pytest does not turn them into paths until
    ``Session.perform_collect`` — long after this runs.  Both consumers then
    resolve ``tests.unit`` as a literal path, match nothing, and conclude the
    framework tests were not requested: measured, ``pytest --pyargs tests.unit``
    deselected all of them and exited 5, and with ``--env=nonexistent`` it exited
    4 telling the user to go run the browser-free suite they were already running.
    ``search_pypath`` is the same call ``resolve_collection_argument`` makes
    moments later, so this answer cannot diverge from the selection pytest
    actually performs.
    """
    args = [str(a) for a in getattr(config, "args", None) or ()]
    # ``getoption``, not ``config.option.pyargs``: the doubles in the unit tests
    # expose ``getoption`` and no ``.option``, and an attribute read would turn
    # every one of them into an AttributeError.
    if not config.getoption("pyargs"):
        return args
    return [_pyargs_arg_to_path(a) for a in args]


def _is_browser_free_path(resolved: Path) -> bool:
    """Does this RESOLVED path select only browser-free tests?

    ONE definition, read by both ``framework_tests_explicitly_requested`` (does
    the command line ASK for the framework tests?) and
    ``selection_is_browser_free`` (can it select ONLY them?).  Those two
    questions differ in their quantifier and in how they treat markers, but not
    in what counts as a browser-free path — and while each carried its own copy
    of this expression, either copy could lose a condition without a single test
    noticing.

    The ``.py`` check is load-bearing.  Without it any ``test_``-prefixed NAME
    directly under ``tests/`` — a directory such as ``tests/test_data``, a JSON
    fixture — counts as a guard module, and in ``selection_is_browser_free``
    that answer switches off BOTH controller gates for whatever the name
    actually holds.
    """
    unit_dir = _REPO_ROOT / "tests" / "unit"
    guard_dir = _REPO_ROOT / "tests"
    if resolved == unit_dir or unit_dir in resolved.parents:
        return True
    return (
        resolved.parent == guard_dir
        and resolved.name.startswith("test_")
        and resolved.suffix == ".py"
    )


def framework_tests_explicitly_requested(config) -> bool:
    """Did the command line ASK for the browser-free framework tests?

    They answer a different question from the e2e suite — "is the framework
    itself sound" rather than "is the SUT sound" — and they are fast, so they
    were tagging along on every run and inflating its counts.  They are opt-in
    now, and this is what counts as opting in:

    * a marker expression that mentions ``framework`` (``-m framework``,
      ``-m "framework or smoke"``);
    * a path argument inside ``tests/unit/`` or naming a ``tests/test_*.py``
      guard, including a full nodeid.

    ``-k`` deliberately does **not** count.  It is a filter, not a switch: a
    name search is normally aimed at the e2e suite, and letting it silently
    widen the selection back to the framework tests defeats the opt-in.  To
    search their names too, say so — ``pytest -k timeout -m framework`` — or
    point at the folder: ``pytest tests/unit -k timeout``.

    Deliberately NOT achieved by trimming ``testpaths`` to ``tests/e2e``: that
    would make ``pytest -m framework`` collect nothing, which is the one command
    that must keep working.
    """
    if "framework" in (config.getoption("-m") or ""):
        return True

    invocation_dir = Path(getattr(config.invocation_params, "dir", Path.cwd()))
    for raw in _selected_paths(config):
        arg = str(raw)
        if arg.startswith("-"):
            continue
        # Resolve against the INVOCATION directory rather than string-matching a
        # "tests/unit" prefix: the same file is `tests/test_versioning.py` from
        # the repo root and `test_versioning.py` after `cd tests`, and the IDE
        # passes an absolute path.  A prefix check answered "no" to two of those
        # three, and the run then reported a baffling "no tests ran".
        target = Path(arg.split("::", 1)[0])
        try:
            resolved = (invocation_dir / target).resolve()
        except (OSError, ValueError):  # pragma: no cover — malformed path
            continue
        if _is_browser_free_path(resolved):
            return True
    return False


def pytest_collection_modifyitems(config, items) -> None:
    """Deselect version-incompatible tests + warn on missing destructive marker."""
    env_name = config.getoption("--env")
    # Version comes from the environment entry's APP_VERSION field — an EXACT
    # comparison, not a substring probe of the env NAME (``"v1" in env_name``
    # silently misfires on names like
    # ``dev1`` / ``v10_staging``).  An unknown env name deselects nothing here.
    #
    # The failure is DELIBERATELY dropped here — this hook only needs a version
    # to decide deselection, and it is the wrong place to report anything (see
    # the NOTE further down: it runs before -k/-m deselection, and inside the
    # WORKERS under xdist).  Reporting belongs to ``pytest_sessionstart``, which
    # runs on the controller before anything is scheduled and calls
    # ``load_environment`` itself, turning the same failure into one
    # ``pytest.UsageError``.  Dropping it costs nothing: an unloadable
    # environment never reaches deselection anyway, because the session has
    # already ended by then.
    try:
        app_version = str(load_environment(env_name).get("APP_VERSION", ""))
    except Exception:
        app_version = ""
    unwanted_markers: set[str] = set()
    if app_version in list(AppVersion):
        # A marker named in ``-m`` was asked for, whatever the version.  Whole
        # names: ``-m "not destructive"`` does not name a marker called ``de``.
        named = set(re.findall(r"\w+", config.getoption("-m") or ""))
        unwanted_markers = {
            marker for marker, versions in VERSION_MARKERS.items()
            if app_version not in versions and marker not in named
        }
    else:
        # A value was PRESENT but matches no enum member — a typo in
        # environments.json (``"2"`` / ``"v2"`` / a stray space).
        # ``Environment.app_version`` is a bare ``str``, so ``from_dict`` accepts
        # any non-empty value and deselection fails OPEN — the v2 tests stay
        # selected.  They do NOT then skip quietly: the ``settings`` fixture
        # feeds the same raw string into ``Settings(app_version=...)``, whose
        # field is typed ``AppVersion``, so pydantic rejects it and every test
        # reaching that fixture ERRORS at setup.  This warning is the DIAGNOSIS
        # that arrives first, at collection, naming the typo before the cascade
        # of setup errors makes it look like a framework bug.
        # (An EMPTY value is not this hook's to report, and the error no longer
        # comes from where this comment used to say it did.  For any run that
        # actually executes tests, ``pytest_sessionstart`` has already ended the
        # session over it — an unloadable file through its ``load_environment``
        # try/except, a loaded entry with a blank APP_VERSION through the
        # ``Environment.from_dict`` shape check — both as ``pytest.UsageError``,
        # before collection.  What still reaches here with an empty value is a
        # run ``environment_is_required`` exempts: a listing, a browser-free
        # selection such as ``-m framework``, or an xdist worker.  None of those
        # wants the message, so stay quiet.)
        #
        # Gated controller-or-gw0 because this hook runs in the WORKERS under
        # xdist, so an ungated warn() emits once per worker for one typo.  What
        # that buys is the warnings TALLY: measured on the sibling emission,
        # ungated ``-n 4`` reports "4 warnings" where gated reports "1 warning",
        # while the payload block itself is printed once either way because
        # pytest groups identical warnings.  It buys nothing in the log files —
        # ``warnings.warn`` never routes through ``logging``, so this text
        # reaches no log file on any worker.  (An earlier version of this comment
        # claimed it did.)
        if app_version and getattr(config, "workerinput", {}).get("workerid") in (None, "gw0"):
            warnings.warn(
                f"APP_VERSION={app_version!r} in environments.json[{env_name!r}] "
                f"matches no AppVersion member "
                f"({', '.join(v.value for v in AppVersion)}) — version "
                f"deselection is OFF, so version-specific tests stay selected. "
                f"They will not run either: the session-scoped ``settings`` "
                f"fixture feeds this same value into Settings(app_version=...), "
                f"whose field is typed, so pydantic rejects it and every test "
                f"that reaches that fixture ERRORS at setup. Fix the value here "
                f"and the run recovers.",
                UserWarning,
                # stacklevel=1: raised from a COLLECTION hook, so there is no
                # user frame above us — a higher level blames pluggy and makes a
                # framework warning look like a library fault.
                stacklevel=1,
            )

    want_framework = framework_tests_explicitly_requested(config)

    deselected = []
    kept = []
    framework_skipped = 0
    misplaced = []
    missing_destructive = []
    for item in items:
        # Auto-apply markers by location so ``-m e2e`` / ``-m framework`` select
        # the right group without every test file having to remember the marker.
        if item.nodeid.startswith("tests/e2e/"):
            item.add_marker(pytest.mark.e2e)
        # ``framework`` = every browser-free test that verifies the FRAMEWORK
        # rather than the SUT: the unit suite AND every ``tests/test_*.py``
        # guard that lives directly under tests/.  Named as a pattern rather
        # than a list on purpose — the list went stale the first time a new
        # guard landed, while the regex below had been picking it up all along.
        # The guards carry no taxonomy marker of their own, so before this they
        # were selected by NO marker expression at all — ``-m framework`` looked
        # complete while silently skipping every architectural invariant.
        if item.nodeid.startswith("tests/unit/") or _GUARD_NODEID_RE.match(item.nodeid):
            item.add_marker(pytest.mark.framework)
        if "require_admin_credentials" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.admin)
        # Opt-in: a plain ``pytest`` (or any e2e-shaped selection) is about the
        # SUT, so the framework's own tests stay out of it unless asked for.
        # They are DESELECTED rather than skipped, so they never show up as
        # green in a report that did not actually exercise them.
        is_framework = item.get_closest_marker("framework")
        # Every browser fixture, and ``env``, leads to ``env_config``.
        if is_framework and "env_config" in getattr(item, "fixturenames", ()):
            misplaced.append(item.nodeid)
        if not want_framework and is_framework:
            deselected.append(item)
            framework_skipped += 1
            continue
        if any(item.get_closest_marker(marker) for marker in unwanted_markers):
            deselected.append(item)
            continue
        kept.append(item)
        if _needs_destructive_marker(item):
            missing_destructive.append(item.nodeid)

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = kept

    # NOTE: an environment that failed to load is deliberately NOT reported from
    # this hook — the ``except Exception`` above drops it on purpose.  Two
    # measured reasons.  This hook runs BEFORE pytest's own ``-k`` / ``-m``
    # deselection, so ``kept`` still holds the e2e tests even for
    # ``pytest -m framework`` (the same trap documented on
    # ``pytest_collection_finish`` below), and raising here would break the
    # browser-free suite's promise to run without any config at all.  And under
    # xdist this hook runs in the WORKERS, where raising ends the process
    # mid-collection and the controller dies with INTERNALERROR.  The check
    # lives on the controller in ``pytest_sessionstart`` instead.

    # Controller-or-gw0, not "not a worker": under xdist the CONTROLLER never
    # reaches this hook at all, so gating on its absence would silence this
    # entirely under -n.
    #
    # Be honest about the ceiling, though: this is a LOGGER call, and a worker's
    # log output never reaches the console.  Measured — serial run: the line
    # appears once on the console; `-n 2` real run: zero times on the console,
    # once in reports/run_*/test_gw0.log.  So under xdist the gate buys a single
    # copy in the worker log, not console visibility.  `--collect-only` is the
    # exception: it prints on the controller, so the line does show.  If console
    # visibility under -n is ever wanted, this has to become a warning, not a
    # log record.
    if framework_skipped and getattr(config, "workerinput", {}).get("workerid") in (None, "gw0"):
        # Say it out loud: a count that silently shrinks is how a suite ends up
        # "passing" without having run what somebody assumed it ran.  With ``-k``
        # the message earns its keep — a name search that matches only framework
        # tests otherwise reports a bare "no tests ran" with no hint why.
        hint = (
            "add `-m framework` to search their names too"
            if config.getoption("-k")
            else "run them with `pytest -m framework`, or point at tests/unit/"
        )
        logger.info(
            "%d framework test(s) not selected — they are opt-in; %s.",
            framework_skipped, hint,
        )

    if misplaced and getattr(config, "workerinput", {}).get("workerid") in (None, "gw0"):
        warnings.warn(
            "These tests use the application, but a file directly in tests/ or in "
            "tests/unit/ counts as a framework test: a plain pytest does NOT run it, and "
            "started by name it ignores FW_* and the version of --env.  Move them to "
            "tests/e2e/.\n  " + "\n  ".join(misplaced),
            UserWarning,
            stacklevel=1,  # a collection hook: no user frame above us
        )

    # Controller-or-gw0, matching the two sibling emissions in this same hook —
    # the APP_VERSION warning and the framework-opt-in log, both ABOVE this one.
    # This hook runs in the WORKERS under xdist, so every worker emits.
    #
    # Be accurate about what the gate buys, because an earlier version of this
    # comment was not: it claimed `-n 4` printed the payload four times.  It does
    # not.  pytest's warnings summary groups by (message, category, location), so
    # four identical warnings collapse to ONE printed block listing four nodeids
    # — measured directly.  What the gate actually prevents is duplication in the
    # channels that do NOT deduplicate: the per-worker log files, and any
    # consumer parsing them.  Worth keeping for that, and worth not overselling.
    if missing_destructive and getattr(config, "workerinput", {}).get("workerid") in (None, "gw0"):
        warnings.warn(
            "These tests have names suggesting destructive intent but lack "
            "@pytest.mark.destructive — under `pytest -n auto` they would "
            "race on shared seeded state.  Add the marker, or "
            "@pytest.mark.read_only if the test changes nothing.  See INTENTIONAL_DECISIONS.shared.md "
            "(Destructive-marker name heuristic).\n  "
            + "\n  ".join(missing_destructive),
            UserWarning,
            # stacklevel=1: this fires from a pytest COLLECTION hook, so there is
            # no user frame above us — stacklevel=2 would blame pluggy and make
            # the warning look like a library fault, which also breaks filtering
            # it by source module.
            stacklevel=1,
        )


def parallel_worker_count(config) -> int:
    """How many workers this run has, as seen from EITHER process.

    ``config.option.numprocesses`` only holds ``-n`` on the CONTROLLER: xdist
    strips the flag from the workers' argv so they cannot recursively spawn
    their own pools, leaving ``numprocesses is None`` inside a worker.  A guard
    that asks only that question is therefore blind in exactly the process that
    runs the tests — which is how the naive-parallel guard below came to be
    silent.  Inside a worker the count lives in ``workerinput["workercount"]``.
    """
    worker_input = getattr(config, "workerinput", None)
    if worker_input:
        return int(worker_input.get("workercount") or 0)
    return int(getattr(config.option, "numprocesses", None) or 0)


def _naive_parallel_racers(config, items) -> list[str]:
    """Nodeids that will race if this selection is run under a bare ``-n``.

    Empty unless the run is actually parallel.  Split out from the hook so the
    condition is unit-testable without spawning an xdist session — the previous
    inline version had no test and was silently dead (see
    ``pytest_collection_finish``).
    """
    if parallel_worker_count(config) < 2:
        return []
    return [
        it.nodeid for it in items
        if it.get_closest_marker("destructive")
        and not it.get_closest_marker("parallel_safe")
    ]


def pytest_collection_finish(session) -> None:
    """Naive-parallel guard: a bare ``-n`` runs @destructive tests IN PARALLEL,
    where they race on the shared seeded SQLite state — the failures then look
    like flaky asserts with no hint of the cause (empirically: 2 of 3 checkout
    tests need a rerun under ``-k checkout -n 3``, both because another worker
    emptied the shared customer's cart mid-flow).

    Deliberately NOT in ``pytest_collection_modifyitems``, where this check used
    to live and was wrong in both directions:

    * **Silent when it mattered.**  It ran controller-only
      (``not hasattr(config, "workerinput")``), but under xdist the CONTROLLER
      never runs ``modifyitems`` — the workers collect (verified with a probe
      plugin: only ``gw0``/``gw1`` reach the collection hooks).  So a real ``-n``
      run printed nothing, and the warning appeared only under
      ``--collect-only``, where xdist does not distribute and the controller
      collects itself.  Reaching the worker is necessary but not sufficient:
      see ``parallel_worker_count`` for the second half of the trap.
    * **Crying wolf when it did fire.**  ``modifyitems`` runs BEFORE pytest's own
      ``-k`` / ``-m`` deselection, so it counted the whole suite: ``-m "not
      destructive" -n auto`` — the recommended phase-2 command, which runs zero
      destructive tests — was warned about all the same, with the full 22.

    ``pytest_collection_finish`` runs after every ``modifyitems`` (so
    ``session.items`` is the FINAL selection) and runs in the workers (so a real
    parallel run reaches it).  The gate is controller-or-``gw0`` rather than
    "not a worker", so the message is emitted exactly once either way.
    """
    config = session.config
    worker_id = getattr(config, "workerinput", {}).get("workerid")
    if worker_id not in (None, "gw0"):
        return
    racing = _naive_parallel_racers(config, session.items)
    if racing:
        warnings.warn(
            f"{len(racing)} @destructive test(s) selected under "
            f"`-n {parallel_worker_count(config)}` - they mutate shared SUT state and "
            "WILL race under xdist (failures look like flaky asserts). Use the "
            "two-phase run (RUNNING.md sec 3.5): `pytest -m destructive` (serial) "
            'THEN `pytest -m "not destructive" -n auto`.',
            UserWarning,
            # stacklevel=1: this fires from a pytest COLLECTION hook / a module-level
            # sweep, so there is no user frame above us — stacklevel=2 would blame
            # pluggy (or importlib) and make the warning look like a library fault,
            # which also breaks filtering it by source module.
            stacklevel=1,
        )


# pytest.ini's own ``--output``: the one value that means "nobody chose a folder".
_DEFAULT_OUTPUT = "reports/playwright"
_output_ready_key = pytest.StashKey[bool]()


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config) -> None:
    config.pluginmanager.register(_ReportGate())

    # Seed pytest-playwright's ``--browser`` from Settings when the CLI is silent,
    # so FW_BROWSER actually decides the engine (otherwise pytest-playwright keeps
    # its own chromium default while Settings.browser says firefox — a dead
    # switch). An explicit ``--browser`` is left untouched and wins.
    if not config.option.browser:
        config.option.browser = [str(get_settings().browser)]

    # Under pytest-xdist, pytest_configure runs in the controller AND in every
    # worker.  Each would otherwise compute its own second-granularity timestamp,
    # so the controller (HTML report) and the workers (the actual allure
    # *-result.json) would land in DIFFERENT run_<ts>_<env>/ folders and scatter.
    # Compute the timestamp ONCE on the controller and hand it to workers via
    # workerinput (see pytest_configure_node below).
    worker_input = getattr(config, "workerinput", None)
    if worker_input and worker_input.get("report_run_ts"):
        timestamp = worker_input["report_run_ts"]
    else:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    config._fw_report_run_ts = timestamp  # consumed by pytest_configure_node
    # FW_REPORT_PER_RUN_DIR (default ON): group every artefact of this run under a
    # single reports/run_<ts>_<env>/ folder; =false keeps flat reports/<artefact>_<ts>.
    per_run = get_settings().report_per_run_dir
    reports_dir = _REPO_ROOT / "reports"
    if per_run:
        # The environment as a SUFFIX (``run_<ts>_shopmock_v2``), not a parent
        # folder, so the ``reports/run_*`` glob CI and the docs use still
        # matches.  Read from the option directly: this hook runs long before
        # the ``settings`` fixture that puts the same name on Settings.
        # ``or ""`` because a unit-test double answers None for an option it
        # was not given.
        env_name = config.getoption("--env") or ""
        run_dir = f"run_{timestamp}_{env_name}" if env_name else f"run_{timestamp}"
        reports_dir = reports_dir / run_dir
    # Skip the mkdir for invocations that cannot produce an artefact.  The
    # timestamp is still computed and still shipped to workers above, so nothing
    # downstream changes shape — only the empty directory stops appearing.
    #
    # ``no_artefacts`` is computed ONCE and reused for the log handler below: the
    # first version of this skipped only the mkdir, and the FileHandler a few
    # lines down then opened ``run_<ts>_<env>/test.log`` inside a directory that no
    # longer existed — ``pytest tests/e2e --collect-only`` died with an
    # INTERNALERROR FileNotFoundError.  Two decisions from one condition.
    no_artefacts = produces_no_report(config.option)
    if not no_artefacts:
        reports_dir.mkdir(parents=True, exist_ok=True)

    # ``%(module)s.%(funcName)s:%(lineno)d`` = the CALL SITE.  The action-log
    # wrappers log on behalf of their caller and pass ``stacklevel=2``, so for the
    # trail these fields name the page-object / workflow / test method that ran the
    # step rather than the wrapper.  The logger NAME is deliberately NOT rendered —
    # the call site already identifies the source, so a leading ``core.actions:`` /
    # ``core.page_factory:`` was redundant noise.  Kept byte-identical to
    # ``log_format`` in pytest.ini (console) so file and console trails read the same.
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(module)s.%(funcName)s:%(lineno)d: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Per-worker log file under -n so the workers don't contend on one file;
    # the controller keeps the plain name.
    worker_id = worker_input.get("workerid") if worker_input else None
    log_name = "test.log" if per_run else f"test_{timestamp}.log"
    if worker_id:
        log_name = log_name.replace(".log", f"_{worker_id}.log")
    log_file = reports_dir / log_name
    # A listing writes no trail worth keeping — it runs no test body — and there
    # is no directory to write it into.  Console logging is untouched; only the
    # file sink is skipped.
    file_handler = (
        None if no_artefacts
        else logging.FileHandler(str(log_file), encoding="utf-8")
    )
    if file_handler is not None:
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logging.getLogger().addHandler(file_handler)
    logging.getLogger().setLevel(logging.DEBUG)
    # Remembered so pytest_unconfigure can detach + close it:
    # without that, an in-process rerun (PyCharm "rerun failed", VS Code) adds a
    # SECOND handler to the root logger and every log line is written twice.
    config._fw_file_handler = file_handler

    # Allure
    try:
        alluredir = config.getoption("--alluredir")
    except ValueError:
        logger.warning("allure not installed — Allure report will not be generated")
        alluredir = None
    if not alluredir and no_artefacts:
        # A listing has no results to store.  Leaving allure_report_dir unset
        # means allure-pytest writes nothing, which is the honest outcome: an
        # Allure run folder holding zero results is indistinguishable from a run
        # whose results were lost.
        alluredir = None
    elif not alluredir:
        allure_dir = reports_dir / ("allure" if per_run else f"allure_{timestamp}")
        allure_dir.mkdir(parents=True, exist_ok=True)
        alluredir = str(allure_dir)
        # allure-pytest stores --alluredir under dest 'allure_report_dir' and
        # reads THAT in its own pytest_configure to register the file logger.
        # Setting 'config.option.alluredir' (the flag spelling) leaves the
        # real attribute None → no results written, only our env.properties.
        # Set the correct dest, via @tryfirst so it lands BEFORE allure runs.
        config.option.allure_report_dir = alluredir
    config.stash[_allure_dir_key] = alluredir
    _add_test_case_link_pattern(config.option)

    # HTML
    try:
        html_path = config.getoption("--html")
    except ValueError:
        logger.warning("pytest-html not installed — HTML report will not be generated")
    else:
        # One file, assets inlined.  Set here, not as ``--self-contained-html``
        # in pytest.ini: a plugin's option in addopts is unknown to every run
        # that disables the plugin (``-p no:html``), and that run dies on
        # argument parsing.  pytest-html reads it in its own pytest_configure,
        # which runs after this one.
        config.option.self_contained_html = True
        if not html_path and not no_artefacts:
            config.option.htmlpath = str(
                reports_dir / ("report.html" if per_run else f"report_{timestamp}.html")
            )
        # ...and for a listing, leave htmlpath unset.  pytest.ini sets no --html
        # default, so nothing is written and the run folder is never recreated
        # behind the mkdir skip above.  A report of a collection that ran no test
        # said only "0 tests"; it was noise that also defeated the whole point.

    # Trace / video (pytest-playwright ``--output``).  Redirect into the run
    # folder only when grouping; otherwise leave the pytest.ini default
    # (``reports/playwright``) untouched so flat-mode behaviour is unchanged.
    # Any other value was asked for on the command line and is kept.  (An xdist worker
    # gets the controller's.)
    run_output = str(reports_dir / "playwright")
    if per_run and getattr(config.option, "output", None) in (_DEFAULT_OUTPUT, run_output):
        config.option.output = run_output
        config.stash[_output_ready_key] = True      # new with this run: nothing to delete


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node) -> None:
    """pytest-xdist: hand each worker the controller's run timestamp so every
    process writes into the SAME ``reports/run_<ts>_<env>/`` (and the same
    ``allure_<ts>/`` in flat mode).  Without this each worker computes its own
    second-granularity timestamp and the allure results scatter into a separate
    folder from the controller's HTML report."""
    ts = getattr(node.config, "_fw_report_run_ts", None)
    if ts:
        node.workerinput["report_run_ts"] = ts
    node.workerinput["base_url"] = _given_base_url(node.config)


# ── Verbose status words, coloured only when pytest itself would ─────────

GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"

_STATUS = {
    "passed": ("passed", ".", "PASSED", GREEN),
    "failed": ("failed", "F", "FAILED", RED),
    "skipped": ("skipped", "s", "SKIPPED", YELLOW),
}


def _markup_enabled(config) -> bool:
    """Would pytest itself emit colour right now?

    Deliberately asks pytest instead of deciding for ourselves.  Its terminal
    writer already resolved `--color=yes/no/auto` AND, under ``auto``, whether
    the stream is a TTY — so this follows a redirect to a file or a CI log the
    same way the rest of the output does.  Hardcoding the escapes (as this hook
    first did) wrote them into `pytest > out.txt` and into `reports/` even with
    ``--color=no``, where they are invisible noise rather than colour, and they
    also skew pytest's column arithmetic because it measures width in bytes.
    """
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    return bool(getattr(getattr(reporter, "_tw", None), "hasmarkup", False))


def pytest_report_teststatus(report, config) -> tuple[str, str, str] | None:
    """Spell the outcome out (``PASSED``) instead of pytest's terse ``.``."""
    # An xfail / xpass is pytest's to name: as SKIPPED it would look like a test
    # that did not run.
    if report.when != "call" or hasattr(report, "wasxfail"):
        return None
    entry = _STATUS.get(
        "passed" if report.passed else "failed" if report.failed
        else "skipped" if report.skipped else ""
    )
    if entry is None:
        return None
    category, letter, word, colour = entry
    if _markup_enabled(config):
        word = f"{colour}{word}{RESET}"
    return category, letter, word


# ── Framework-test isolation ─────────────────────────────────


@pytest.fixture(autouse=True)
def _framework_tests_leave_playwright_pristine(request):
    """Snapshot the process-global Playwright classes, then put them back exactly.

    ``infrastructure.action_logging.enable_action_logging`` rebinds methods on
    the imported ``Locator`` / ``Keyboard`` / ``Page`` CLASSES and has no
    inverse.  That is right for production — one install per session, then the
    process exits — but browser-free framework tests reach it too: some call it
    directly, and others run the real ``settings`` fixture body, which calls it
    as a side effect.  Measured with ``FW_LOG_ACTIONS=false`` exported: a
    browser-free run still ended with ``Locator.click`` wrapped and ``_PATCHED``
    True, so the knob did not mean what it says for the rest of the session.

    Restoring ``_PATCHED`` alongside the classes is load-bearing, not tidiness:
    classes put back with the flag left True would make the session's own
    ``enable_action_logging()`` short-circuit — NO trail at all, which is worse
    than the leak this undoes.

    Restore, do not assert.  The tests that install are entitled to: it is what
    they are about.  What must not survive them is the mutation.

    E2E tests are untouched — for them the session-wide install IS the thing
    under test.
    """
    if request.node.get_closest_marker("framework") is None:
        yield
        return

    from playwright.sync_api import Keyboard, Locator, Page

    import infrastructure.action_logging as action_logging

    before = [(t, dict(vars(t))) for t in (Locator, Keyboard, Page)]
    was_patched = action_logging._PATCHED
    try:
        yield
    finally:
        action_logging._PATCHED = was_patched
        for owner, snapshot in before:
            # Attributes ADDED inside the window go too: the contract is "put the
            # class dict back", not "rebind the names enable_action_logging
            # happens to know".  A wrapper added upstream is undone for free, so
            # there is no second copy of the patch set to keep in sync.
            for name in [n for n in vars(owner) if n not in snapshot]:
                delattr(owner, name)
            for name, value in snapshot.items():
                if vars(owner).get(name) is not value:
                    setattr(owner, name, value)



@pytest.fixture(autouse=True)
def _framework_tests_ignore_ambient_env(request, monkeypatch):
    """Hide the caller's exported ``FW_*`` variables from framework tests.

    ``Settings()`` reads the environment by design — that is the whole point of
    the ``FW_*`` channel.  It also means a bare ``Settings()`` inside a UNIT test
    is not testing a default at all: it is testing whatever the developer last
    exported in that terminal.  Found the hard way — a shell with
    ``FW_USE_BROWSER_PROFILE=true`` left over from an SSO experiment turned
    ``assert cfg.use_browser_profile is False`` red, in a test that had nothing
    to do with the change being made.

    A test that wants an env var still sets it with ``monkeypatch.setenv``; this
    only removes what leaked in from outside.  E2E tests are untouched — for them
    the ambient configuration IS the thing under test.
    """
    if request.node.get_closest_marker("framework") is None:
        yield
        return
    for name in [n for n in os.environ if n.startswith("FW_")]:
        monkeypatch.delenv(name, raising=False)
    # The module-level singleton may already hold a contaminated instance.
    # SNAPSHOT it first: the ``settings`` fixture is session-scoped and will
    # NOT run again, so a bare reset() on the way out would DISCARD the
    # session override (app_version from environments.json, --browser,
    # --slowmo) rather than restore it, leaving every later consumer —
    # including pytest_sessionfinish — on bare defaults.
    saved = current_settings()
    reset_settings()
    yield
    reset_settings()
    if saved is not None:
        override_settings(saved)


# ── Session fixtures ─────────────────────────────────────────


def assert_sut_is_up(app_url: str, timeout: float | None = None) -> None:
    """Fail the session with one readable line when the SUT is not answering.

    Without this, a run against a stopped app dies one test at a time on
    ``net::ERR_CONNECTION_REFUSED`` — dozens of red tests that read like a
    framework fault rather than "the app is not up".

    **Any HTTP response counts as up**, including 401/403/404: a corporate SUT
    may well refuse an unauthenticated ``GET /``, and that still proves a server
    is listening.  Only a transport-level failure (refused, DNS, timeout) means
    down — which is exactly the condition that would produce the cascade above.

    **TLS posture mirrors the browser.**  ``urlopen`` verifies the certificate
    chain by default, but the browser context does not (``FW_IGNORE_HTTPS_ERRORS``
    defaults to True — see INTENTIONAL_DECISIONS.shared.md (FW_IGNORE_HTTPS_ERRORS —
    TLS-error tolerance in the context options and the SUT probe), whose rationale is that test targets
    routinely sit behind self-signed / internal-CA certificates).  Without this
    the two disagree: a staging SUT the browser would happily load answers the
    probe with ``SSLCertVerificationError``, which lands in the transport branch
    below and kills the whole session with "SUT is not answering" — while the
    server is up.  Flipping ``FW_IGNORE_HTTPS_ERRORS=false`` tightens BOTH.

    **Patience mirrors the browser too**: the limit is the page-load tier, so an
    app that needs 5 s for its first answer is up.  A refused connection fails at
    once whatever the limit.

    **A server that ends the TLS handshake is up.**  One that wants a client
    certificate does exactly that to this probe, which has none, while the
    browser presents the certificate and gets in.  A tunnel whose application is
    down looks the same from here, so the warning names both.
    """
    if timeout is None:
        timeout = get_settings().page_load_timeout
    context: ssl.SSLContext | None = None
    if get_settings().ignore_https_errors:      # for http:// too: it may redirect to https://
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    try:
        # urllib would take the login of https://user:password@host for a part of the host.
        address = re.sub(r"//[^/]*@", "//", app_url)
        urllib.request.urlopen(address, timeout=timeout, context=context).close()
    except urllib.error.HTTPError:
        return  # the server answered; the status code is not our business
    except Exception as exc:  # URLError, timeout, malformed URL…
        cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        # Windows reports the same refusal as a reset connection.  Not covered: a
        # server certificate we reject, and plain HTTP behind an https:// URL.
        if (
            app_url.lower().startswith("https://")
            and isinstance(cause, (ssl.SSLError, ConnectionResetError, ConnectionAbortedError))
            and not isinstance(cause, ssl.SSLCertVerificationError)
            and getattr(cause, "reason", None) != "WRONG_VERSION_NUMBER"
        ):
            logger.warning(
                "SUT %s accepted the connection but ended the TLS handshake (%s) — it "
                "wants a client certificate, or it is a tunnel whose application is "
                "down. Continuing.", app_url, cause,
            )
            return
        pytest.exit(
            f"SUT is not answering on {hide_secrets(app_url)} ({type(exc).__name__}: {exc}).\n"
            "  Start your SUT first, then re-run.\n"
            "  (Using the bundled demo app?  python mock_app/run_all.py — an\n"
            "   adopter who removed mock_app/ starts their own service instead.)\n"
            "  (or point --env at a different environment)",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )


def preflight_runs_on_controller(config) -> bool:
    """Should the CONTROLLER probe the SUT before distributing work?

    ``assert_sut_is_up`` ends the session with ``pytest.exit``, and that call is
    only safe where pytest owns the process.  Inside an xdist WORKER it kills
    the process while an item is still marked running; the controller then dies
    on xdist's ``assert not crashitem`` with **exit 3 and 39 lines of
    INTERNALERROR**, and the pre-flight's one readable line is never printed —
    the precise cascade the check exists to prevent, in the two-phase run shape
    RUNNING.md recommends for CI.

    So under ``-n`` the probe is hoisted to the controller, before any worker
    starts.  Serial runs keep the fixture-time probe (nothing to hoist, and the
    fixture reaches the ``-m framework``-aware path for free).
    """
    if not getattr(config.option, "numprocesses", None):
        return False  # genuinely serial — env_config's fixture-time probe covers it
    # Every OTHER exemption this gate needs — an xdist worker, a listing-only run,
    # a browser-free selection — is one ``environment_is_required`` has already
    # decided, and for the same underlying reason: a run that does not need
    # config/environments.json does not need the SUT either.  DERIVED rather than
    # re-listed, because the copy that used to live here drifted: it omitted
    # ``--setup-plan``, so ``pytest --setup-plan -n 4`` answered True here while
    # ``environment_is_required`` answered False.  Nothing actually probed —
    # ``pytest_sessionstart`` returns on the environment gate first — so the wrong
    # answer was inert, but a gate that is right only because of what runs before
    # it is one refactor away from being wrong.
    return environment_is_required(config)


def produces_no_report(option) -> bool:
    """Will this invocation finish without writing a single artefact?

    ``--collect-only``, ``--setup-plan``, ``--fixtures``, ``--fixtures-per-test``,
    ``--markers`` and ``--help`` all print and return: no test body runs, so no HTML
    report, no Allure result and no screenshot is ever produced.  Creating
    ``reports/run_<ts>_<env>/`` for them left an empty directory behind on every
    invocation.

    ``--setup-only`` is deliberately EXCLUDED even though it also never reaches
    the call phase, because it really does execute fixture setup — it has a
    ``test.log`` worth keeping, and suppressing its folder would also redirect
    pytest-playwright's session-scoped ``delete_output_dir`` at ``reports/``
    itself rather than at this run's subfolder.

    Measured before this: 1976 run directories, 943.8 MB, 1254 of them created
    in one day of ordinary work, and the directory is in .gitignore so none of
    it ever showed up in ``git status``.

    Nothing is deleted here, now or ever.  Existing runs are evidence — some
    hold traces and videos that cannot be reproduced — and this framework does
    not garbage-collect the user's evidence.  ``RUNNING.md`` documents the
    cleanup command for when they want it gone.
    """
    return bool(
        getattr(option, "collectonly", False)
        or getattr(option, "setupplan", False)
        or getattr(option, "showfixtures", False)
        or getattr(option, "show_fixtures_per_test", False)
        or getattr(option, "markers", False)
        or getattr(option, "help", False)
    )


def should_warn_about_unloadable_environment(config) -> bool:
    """Should session start NOTE that ``--env`` is broken, without failing?

    Exactly the runs that were let through *because they only produce a
    listing*: ``--collect-only``, ``--setup-plan``, ``--fixtures`` and
    ``--fixtures-per-test``.  They print something useful without an
    environment, so they must not fail — but staying silent taught the reader
    that ``--env=typo`` was fine, and the next real run stopped at session
    start.

    DERIVED from ``environment_is_required`` rather than re-listing the flags.
    An earlier version of this did re-list them, and got ``--setup-only``
    wrong in a way that mattered: ``--setup-only`` RUNS fixture setup, so it
    genuinely needs the environment and genuinely exits 4 — while the notice
    told it "This listing is still valid".  ``environment_is_required`` already
    draws that line, and writes down why; two copies of one rule is how the
    line moves in only one of them.

    The two subtractions are what is left once the listing flags are removed
    from that predicate's False cases: a worker (the controller already
    answered) and a browser-free selection (no environment is expected there,
    so "yours is broken" would be noise on every ``pytest -m framework``).
    """
    # Order matters for cost, not for truth: the worker check is a plain
    # ``hasattr``, while the other two resolve paths.  It also keeps the hook
    # from doing selection work inside every xdist worker on every run.
    return (
        not hasattr(config, "workerinput")
        and not selection_is_browser_free(config)
        and not environment_is_required(config)
    )


def environment_is_required(config) -> bool:
    """Will this run need ``config/environments.json`` to be loadable?

    Answered from the COMMAND LINE, not from the collected items: this runs at
    session start, and the item-level answer is only available after pytest's
    own ``-k`` / ``-m`` deselection, in a hook that xdist runs inside the
    workers — where raising is not safe.

    False for a browser-free selection, because ``pytest -m framework`` is
    documented as needing no app, no credentials and no config: it must keep
    working on a fresh clone that has not created ``environments.json`` yet.
    False for ``--collect-only``, which requests a listing, not a run.
    """
    if hasattr(config, "workerinput"):
        return False  # a worker — the controller already answered
    if getattr(config.option, "collectonly", False):
        return False
    # --fixtures / --fixtures-per-test have the same shape as --collect-only:
    # pytest collects, PRINTS the fixture graph and returns, without ever
    # running a fixture.  Measured: with a bogus --env they exited 4 and printed
    # no listing at all, while --collect-only and --setup-plan on the same
    # selection exited 0.  A listing must not require a working environment.
    if getattr(config.option, "showfixtures", False) or getattr(
        config.option, "show_fixtures_per_test", False
    ):
        return False
    # ``--setup-plan`` is exempted; ``--setup-only`` is NOT.  The flags look
    # interchangeable — and `--setup-plan` does set `option.setuponly` — but they
    # differ on the one thing this gate cares about: `--setup-only` RUNS fixture
    # setup (which is exactly where ``env_config`` needs the environment), while
    # `--setup-plan` only PRINTS the plan and executes nothing.  Exempting both
    # was measured to reproduce the very cascade this gate abolishes; exempting
    # neither made `--setup-plan` demand a working environment to print a listing
    # it can produce without one.  So the check is on `setupplan` alone.
    #
    # ``_is_vacuous_run`` exempts BOTH, for a different and also correct reason:
    # neither ever produces a call-phase report, so without the exemption a
    # successful listing would exit 4.
    if getattr(config.option, "setupplan", False):
        return False
    return not selection_is_browser_free(config)


def selection_is_browser_free(config) -> bool:
    """Can this command line be PROVEN to select no browser test?

    Deliberately not ``framework_tests_explicitly_requested``: that answers
    "are the framework tests INCLUDED", which is a different question and a
    substring test.  Reusing it inverted every fail-fast for ordinary command
    lines — measured, ``-m "not framework"`` (which selects ONLY e2e tests)
    disabled both the SUT pre-flight and the environment gate, and
    ``pytest tests/unit tests/e2e/...`` did the same.

    So this one is conservative: it defaults to *False* — assume a browser is
    needed — and says True only when the command line leaves no room for an e2e
    test.  Being wrong in that direction merely restores the old, slower
    diagnostics; being wrong the other way re-opens the crash these gates exist
    to prevent.
    """
    # A marker expression whose only identifier is ``framework``, un-negated.
    # The set equality carries the "un-negated" part on its own: ``not`` is
    # itself an identifier the regex captures, so ``-m "not framework"`` yields
    # ``{"not", "framework"}`` and fails the comparison.  (A separate
    # ``"not" not in idents`` guard used to follow this and could never be
    # False on that branch — dead by construction, and misleading because it
    # implied the equality did not already cover negation.)
    expr = (config.getoption("-m") or "").strip()
    if expr:
        idents = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expr))
        if idents == {"framework"}:
            return True
        # NOTE: no early ``return False`` here — fall through to the path check.
        # A marker expression can only ever REMOVE items from what the paths
        # selected; it cannot ADD a path.  So if every selected path is
        # browser-free, the selection still is, whatever the marker says.
        # Returning False here instead meant that adding ANY marker to a
        # browser-free selection re-armed both controller gates: measured,
        # ``pytest -m regression tests/unit/... --env=nonexistent`` exited 4 while
        # the same command without ``-m`` passed 10 tests, and under ``-n`` it
        # aborted with "SUT is not answering" for a run that opens no browser.
        # ``-m "not destructive"`` — the documented phase-2 marker — was hit too.
        #
        # The cases that must still be False reach it through the paths: a bare
        # ``-m smoke`` has no path argument, so ``config.args`` is the testpaths
        # default (``['tests']``) and the check below answers False correctly.

    # Otherwise: every positional path must resolve inside the browser-free set,
    # and there must be at least one (a bare ``pytest`` selects everything).
    #
    # ``_selected_paths`` is pytest's own resolved selection, so an option's
    # value can no longer be mistaken for a path in either direction — see its
    # docstring for the two bugs that came of hand-parsing argv here.
    invocation_dir = Path(getattr(config.invocation_params, "dir", Path.cwd()))

    paths = _selected_paths(config)
    if not paths:
        return False  # nothing resolved — assume a browser is needed

    for raw in paths:
        target = Path(str(raw).split("::", 1)[0])
        try:
            resolved = (invocation_dir / target).resolve()
        except (OSError, ValueError):  # pragma: no cover — malformed path
            return False
        if not _is_browser_free_path(resolved):
            return False
    return True


def pytest_sessionstart(session) -> None:
    """Controller-side gates: environment loadable, then the SUT pre-flight.

    Both run here rather than in a fixture or a collection hook because this is
    the only place that is (a) on the CONTROLLER under xdist and (b) before any
    test is scheduled — the two properties a fail-fast needs to end the session
    cleanly instead of taking a worker down with it.
    """
    global _executed_any, _skip_reasons
    # Reset BEFORE any early return — an in-process rerun (PyCharm "rerun
    # failed", VS Code) reuses the module, and a stale True from the previous
    # session would disarm the vacuous-run guard exactly once.
    _executed_any = False
    _skip_reasons = []

    config = session.config

    # ``--collect-only`` is exempt from the hard gate — a listing needs no SUT
    # and no config — but a broken environment still deserves one line: no
    # fixture ever runs, so nothing downstream would ever mention it, and the
    # listing looks entirely healthy.
    if (
        should_warn_about_unloadable_environment(config)
    ):
        try:
            load_environment(config.getoption("--env"))
        except Exception as exc:
            logger.warning(
                "--env=%r could not be loaded (%s: %s). This listing is still "
                "valid, but a real run would stop at session start.",
                config.getoption("--env"), type(exc).__name__, exc,
            )

    if not environment_is_required(config):
        return

    try:
        env = _selected_environment(config)
    except Exception as exc:
        # Say it ONCE.  Every browser test requests ``env_config``, which
        # re-raises this same error at fixture setup — once per test, doubled by
        # ``--reruns=1``: ``--env=nonexistent`` over five tests measured as
        # "5 errors, 5 rerun", ten tracebacks for one typo.  That is the
        # per-test cascade the SUT pre-flight topic exists to abolish, arriving through a different
        # door, and it is fully diagnosable before a single test is scheduled.
        raise pytest.UsageError(
            f"--env={config.getoption('--env')!r}: "
            f"{type(exc).__name__}: {exc}\n"
            f"  Every browser test needs this environment and would fail with "
            f"the same error at fixture setup.\n"
            f"  Fix the name or config/environments.json, or run the "
            f"browser-free suite:  pytest -m framework"
        ) from exc

    # Same door, one step deeper.  ``load_environment`` only proves the entry
    # EXISTS and that the file parses; it says nothing about the entry's SHAPE.
    # ``Environment.from_dict`` — which requires APP_URL / APP_VERSION /
    # USER_EMAIL / USER_NAME / USER_PASSWORD, non-empty, with an http(s) URL and
    # a well-formed login — used to run first in the session-scoped ``env``
    # fixture, i.e. AFTER this gate, after the SUT probe and after the browser
    # launched.  pytest caches a session fixture's exception and re-raises it
    # once per test, doubled by ``--reruns=1``: measured, one missing USER_NAME
    # over six tests gave "6 errors, 6 rerun" and exit 1 — the very cascade the
    # block above abolishes for the unloadable case, arriving one step later.
    #
    # Validating here makes it one UsageError and exit 4.  USER_PASSWORD is
    # injected later by ``env_config`` from TEST_PASSWORD, so it is defaulted
    # rather than demanded of the raw JSON (``from_dict`` requires the key to be
    # present but permits it to be empty).  A real value in the entry wins over
    # the default either way — the spread is about supplying the key at all,
    # not about precedence.
    try:
        Environment.from_dict({"USER_PASSWORD": "", **env})
    except Exception as exc:
        raise pytest.UsageError(
            f"--env={config.getoption('--env')!r} is present in "
            f"config/environments.json but its entry is not usable: "
            f"{type(exc).__name__}: {exc}\n"
            f"  Every browser test builds this Environment and would fail with "
            f"the same error at fixture setup.\n"
            f"  Fix the entry in config/environments.json (compare against "
            f"config/environments.example.json) or the --base-url that replaces "
            f"its APP_URL, or run the browser-free "
            f"suite:  pytest -m framework"
        ) from exc

    if preflight_runs_on_controller(config) and env.get("APP_URL"):
        assert_sut_is_up(env["APP_URL"])


@pytest.fixture(scope="session")
def env_config(request) -> dict[str, str]:
    """Load environments.json[env] + inject TEST_PASSWORD / TEST_ADMIN_PASSWORD.

    Also the session's pre-flight: only browser tests request this fixture, so
    the SUT reachability check below runs for exactly the tests that need a SUT
    and never for ``-m framework``.
    """
    config = _selected_environment(request.config)
    # NEVER probe from inside an xdist worker.  ``assert_sut_is_up`` ends the
    # session with ``pytest.exit``, which is only safe where pytest owns the
    # process: in a worker it kills that process mid-item and the controller dies
    # on ``assert not crashitem`` — exit 3 and a wall of INTERNALERROR instead of
    # the documented exit 4.  ``pytest_sessionstart`` has already probed on the
    # controller for a distributed run, so this is not a lost check; and a SUT
    # that dies mid-run now fails the tests honestly rather than corrupting the
    # session.  Making the rule STRUCTURAL matters: gating it on the command line
    # alone left the crash reachable whenever those heuristics were wrong.
    if config.get("APP_URL") and not hasattr(request.config, "workerinput"):
        assert_sut_is_up(config["APP_URL"])

    # Sanitize BOTH password sentinels from environments.json unconditionally, so
    # a placeholder never survives into a live (masked) Secret.  When the relevant
    # TEST_*_PASSWORD env var is unset the value becomes '' (renders as empty, not
    # a misleading '****'), never the raw ``__SET_VIA_..._ENV_VAR__`` sentinel.
    config["USER_PASSWORD"] = os.environ.get("TEST_PASSWORD", "")
    if config.get("ADMIN_EMAIL"):
        config["ADMIN_PASSWORD"] = os.environ.get("TEST_ADMIN_PASSWORD", "")
    # A role you added: TEST_MANAGER_PASSWORD fills manager_password.  Without it a
    # password kept in environments.json stays, a sentinel does not.
    for key in (field.name.upper() for field in fields(Environment)):
        if key.endswith("_PASSWORD") and key not in ("USER_PASSWORD", "ADMIN_PASSWORD"):
            kept = config.get(key) or ""
            config[key] = os.environ.get(f"TEST_{key}", "" if kept.startswith("__SET_VIA_") else kept)

    # FW_REQUIRE_AUTHENTICATION_DATA=false → SUT needs no login (SSO / anonymous);
    # skip the credential gate entirely.  Default True keeps the ShopMock contract:
    # TEST_PASSWORD must be exported.  The TEST_ADMIN_PASSWORD requirement is
    # enforced LAZILY (see ``require_admin_credentials``) so a customer-only run is
    # not blanket-skipped just because the env declares an ADMIN_EMAIL.
    if get_settings().require_authentication_data and not config["USER_PASSWORD"]:
        pytest.skip(
            "TEST_PASSWORD environment variable is not set. "
            "Export it before running e2e tests, or set "
            "FW_REQUIRE_AUTHENTICATION_DATA=false for a login-less SUT:\n"
            "  PowerShell:  $env:TEST_PASSWORD = '<customer_password>'\n"
            "  bash:        export TEST_PASSWORD=<customer_password>"
        )

    request.config.stash[_env_config_key] = config
    return config


# How every skip for a missing password starts, also in a fixture for a role a
# project adds (TEST_MANAGER_PASSWORD).  ``pytest_sessionfinish`` looks for it: a
# run that lost tests this way must not exit 0.
_MISSING_PASSWORD = re.compile(r"(TEST_(?:\w+_)?PASSWORD) environment variable is not set")


@pytest.fixture(scope="function")
def require_admin_credentials(env_config) -> None:
    """Skip lazily when admin creds are missing — only for tests that need them.

    Both environments always declare an ADMIN_EMAIL, but a customer-only run
    should not be blanket-skipped on a missing TEST_ADMIN_PASSWORD.  The
    admin-entry fixtures depend on this, so ONLY admin tests skip when the admin
    password is absent (F8 — the requirement is per-test-need, not per-session).

    Every test that reaches this fixture is marked ``admin`` at collection, so
    ``-m "not admin"`` is the customer-only run.  Without it the skipped tests
    end the session with exit code 4 (``_missing_passwords``).
    """
    # Gate the MISSING-ADMIN_EMAIL case here too, not just the missing password.
    # Without it an environment that declares no admin role falls through to
    # ``AuthWorkflow.login_as_admin``, which raises once per admin test — a
    # per-test cascade (doubled by ``--reruns=1``) for what is one environment
    # fact.  Same shape as the password branch below, so a customer-only run
    # stays supported and only admin tests skip.
    if get_settings().require_authentication_data and not env_config.get("ADMIN_EMAIL"):
        pytest.skip(
            "this environment declares no ADMIN_EMAIL — admin tests need an "
            "admin account. Add one to config/environments.json, or select "
            "only customer tests."
        )
    if (
        get_settings().require_authentication_data
        and env_config.get("ADMIN_EMAIL")
        and not env_config.get("ADMIN_PASSWORD")
    ):
        pytest.skip(
            "TEST_ADMIN_PASSWORD environment variable is not set — required for admin tests. "
            "Export it, or select only customer tests with -m \"not admin\":\n"
            "  PowerShell:  $env:TEST_ADMIN_PASSWORD = '<admin_password>'\n"
            "  bash:        export TEST_ADMIN_PASSWORD=<admin_password>"
        )


@pytest.fixture(scope="session")
def env(env_config) -> Environment:
    """Typed environment config with IDE autocomplete."""
    return Environment.from_dict(env_config)


@pytest.fixture(scope="session")
def settings(request, env_config) -> Settings:
    """Build the Settings singleton, picking up the active pytest-playwright knobs.

    pytest-playwright exposes ``--browser`` as a repeatable option (list
    of chromium/firefox/webkit) and ``--headed`` as a boolean flag.  We
    mirror those into ``Settings`` so the failure hook + browser_manager
    builders read consistent values.
    """
    overrides: dict = {}
    if "APP_VERSION" in env_config:
        overrides["app_version"] = env_config["APP_VERSION"]

    # Carry the SELECTED environment into Settings, so the directories a run
    # owns — profile, downloads, reports — can name it and two environments can
    # run at once.  ``or ""`` because the doubles in tests/unit answer None for
    # an option they were not given, and ``env_name`` is a ``str`` field.
    overrides["env_name"] = request.config.getoption("--env") or ""

    browser_cli = request.config.getoption("--browser") or []
    if browser_cli:
        # First listed browser wins — matches pytest-playwright behaviour
        # for the ``browser_name`` fixture in single-browser runs.
        overrides["browser"] = Browser(browser_cli[0])

    # Only override headless when --headed was actually passed.  --headed is
    # a pytest-playwright store_true flag whose bare default (False) is the
    # ABSENCE of a CLI signal, not an explicit request for headless — so an
    # unconditional override would clobber FW_HEADLESS.  Guarding it mirrors
    # the --browser branch above and honours the dual-channel precedence
    # (CLI > env > default; IND: Dual-channel config).
    if request.config.getoption("--headed"):
        overrides["headless"] = False

    # Mirror pytest-playwright's --slowmo too.  We fully REPLACE
    # browser_type_launch_args below, so pytest-playwright's own --slowmo
    # never reaches launch — feed it through Settings.slow_mo_ms instead so
    # ``pytest --slowmo 400`` actually slows actions (build_launch_args maps
    # slow_mo_ms → the launch slow_mo).
    slowmo_cli = request.config.getoption("--slowmo")
    if slowmo_cli:
        overrides["slow_mo_ms"] = slowmo_cli

    # …and --browser-channel, the third and last option the replaced fixture
    # owns upstream.  It was the one left unmirrored, which was survivable while
    # FW_BROWSER_CHANNEL defaulted to "" — a dropped ``--browser-channel=msedge``
    # visibly gave bundled Chromium.  With the default now ``chrome`` a dropped
    # flag silently runs Google Chrome and reports green, which is precisely the
    # failure the branded-channel default exists to make impossible: nobody can
    # tell from the report which browser actually ran.
    channel_cli = request.config.getoption("--browser-channel")
    if channel_cli:
        overrides["browser_channel"] = channel_cli

    override_settings(Settings(**overrides))
    active = get_settings()
    if active.log_actions:
        # Selenium-style action trail (FW_LOG_ACTIONS) — patches the native
        # Locator methods once per session.  ON by default, and worth leaving on
        # even under -n: each worker writes its OWN log file, so the cost is
        # VOLUME rather than interleaving, and the volume DIVIDES across workers
        # instead of multiplying.  Measured at ~600 action lines / ~71 KB per
        # worker at -n 4 on the 68-test v2 suite, against 1.9 MB of Allure
        # results the same run writes anyway.  The read trail — the expensive half — already
        # auto-suppresses itself on workers.  See .env.example for the figures.
        from infrastructure.action_logging import enable_action_logging

        enable_action_logging()
    # Bind the PROCESS-GLOBAL assertion default ONCE per session:
    # ``expect(...)`` waits ``FW_ASSERTION_TIMEOUT`` (30 s)
    # unless the assertion passes its own ``timeout=``.  BasePage constructors
    # no longer touch this global, so a page object built with an explicit
    # ``timeout=`` affects its ACTIONS only — construction order can no longer
    # retune assertions process-wide.
    from playwright.sync_api import expect as _expect

    _expect.set_options(timeout=active.assertion_timeout * 1000.0)
    return active


# ── pytest-playwright fixture overrides ──────────────────────


@pytest.fixture(scope="session")
def browser_type_launch_args(settings: Settings) -> dict:
    """Replace pytest-playwright's default launch args with Settings-driven ones."""
    return build_launch_args(settings)


@pytest.fixture(scope="function")
def browser_context_args(browser_context_args: dict, settings: Settings, request) -> dict:
    """Layer Settings-driven context args on top of pytest-playwright defaults."""
    args = {**browser_context_args, **build_context_args(settings)}
    # Only ``--device`` puts a viewport into the plugin's dict: the page then gets
    # the phone's screen, headless and headed, instead of our window.
    if "viewport" in browser_context_args:
        args["viewport"] = browser_context_args["viewport"]
        args.pop("no_viewport", None)
    # ``@pytest.mark.no_video``: record nothing for this test, whatever
    # ``--video`` says.  pytest-playwright turns recording on by putting
    # ``record_video_dir`` into THIS dict, and both context paths read it (the
    # plugin's ``new_context`` and the persistent ``launch_persistent_context``),
    # so dropping it here covers both.  A recording is encoded when its page
    # closes, and the frames of a page that sat unchanged for minutes are
    # filled in then — a long test with nothing to watch pays that at teardown.
    if request.node.get_closest_marker("no_video"):
        args.pop("record_video_dir", None)
        args.pop("record_video_size", None)
    return args


@pytest.fixture(scope="session", autouse=True)
def delete_output_dir(request) -> None:
    """Empty the folder of traces at the start, not in the middle of a run.

    The retry of a last test that failed in its teardown finds the session fixtures gone.
    They are set up anew, and pytest-playwright's version deleted the traces of the whole
    run, with ``-n`` also those of the other workers.
    """
    stash = request.config.stash
    if not stash.get(_output_ready_key, False):
        stash[_output_ready_key] = True
        request.getfixturevalue("delete_output_dir")


@pytest.fixture
def output_path(output_path: str, request) -> str:
    """Give each retry its own trace / video folder.

    pytest-playwright 0.9 names the folder after the test alone, so the retry
    (``--reruns=1``) overwrote the recording of the first attempt, the one that
    shows what went wrong.  From 0.10 the plugin adds this very suffix itself;
    delete the override after that upgrade.  ``execution_count`` comes from
    pytest-rerunfailures.
    """
    suffix = f"-retry{getattr(request.node, 'execution_count', 1) - 1}"
    if suffix != "-retry0" and not output_path.endswith(suffix):
        output_path += suffix
    request.node.stash[_output_path_key] = output_path
    return output_path


def _reset_chromium_session_files(profile: Path) -> None:
    """Stop Chrome restoring the previous run's tabs from a persistent profile.

    The open-tab list lives in the session-restore files, so DELETE them: there
    is then nothing to reopen.  Authentication lives in *other* files
    (``Default/Cookies``, ``Default/Network``, Local Storage) and is untouched —
    that is the whole point of the profile.  Belt two: mark the profile as
    having exited cleanly and pin startup to the New Tab Page, which suppresses
    the "Restore pages?" bubble that would otherwise sit over the UI.

    Chrome keeps these files either directly in the profile directory or under
    ``Default/``, depending on version and how the profile was created, so both
    are swept.  Every step is best-effort: a missing file or a profile written
    by a different engine must never fail the run.
    """
    for base in (profile / "Default", profile):
        for name in ("Current Session", "Current Tabs", "Last Session", "Last Tabs"):
            try:
                (base / name).unlink()
            except OSError:
                pass
        if (base / "Sessions").is_dir():
            shutil.rmtree(base / "Sessions", ignore_errors=True)
        prefs_path = base / "Preferences"
        if prefs_path.is_file():
            try:
                prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
                prefs.setdefault("profile", {}).update(
                    {"exit_type": "Normal", "exited_cleanly": True}
                )
                prefs.setdefault("session", {})["restore_on_startup"] = 5  # New Tab Page
                prefs_path.write_text(json.dumps(prefs), encoding="utf-8")
            except Exception as exc:
                # Still best-effort — the width is deliberate (IND: "Exception
                # width: diagnostics swallow, page and workflow code does not")
                # — but no longer SILENT.  The file
                # exists (checked one line above), so a failure here means the
                # restore-suppression did not take and the "Restore pages?"
                # bubble may sit over the UI eating clicks.  Its sibling
                # ``silence_profile_prompts`` logs each branch; this one did not.
                logger.warning(
                    "Could not pin startup in %s (%s: %s) — Chrome may offer to "
                    "restore the previous session, and the bubble can swallow "
                    "clicks.", prefs_path, type(exc).__name__, exc,
                )


def _prepare_persistent_context(ctx, artifacts_recorder, video_option: str = "off"):
    """Arm artefact recording, then leave the context with exactly one page.

    pytest-playwright wires trace / video / native-screenshot recording inside its
    own ``new_context()``, which a persistent context never passes through.
    Rather than re-implement the policy (``--tracing`` / ``--video`` /
    ``--screenshot``, the retain-on-failure decision, the per-test artefact
    folder), the plugin's OWN recorder is driven by hand — so this path produces
    the same artefacts, in the same place, under the same flags.  Its
    ``did_finish_test`` runs in the recorder fixture's own teardown, so the
    keep-or-delete decision needs nothing from us.

    ``on_did_create_browser_context`` runs FIRST, before anything is done to the
    context: it starts the trace, so every action the test takes is recorded.

    The test then DRIVES THE PAGE THE BROWSER ALREADY HAS rather than opening one
    of its own.  ``launch_persistent_context`` always brings up a blank tab, and a
    profile may restore more; adding a page on top of them made a headed run flash
    a second tab and close the first, which is visible on every start and confusing
    to watch.  Recording survives the switch: ``record_video_dir`` is a CONTEXT
    option, so the browser's own first tab is filmed like any other, and tracing is
    per-context and covers pages that predate ``tracing.start``.  What is lost is
    the ``newPage`` entry in the trace — an event, not evidence.  A blank tab is
    preferred over a restored one so the trace does not open on some URL from a
    previous session; the remaining tabs are closed, so the test still sees exactly
    one and it is the one being recorded.

    Returns ``(recorded, discard)``: every page whose video belongs to this test,
    and the video files of the restored tabs, which do not.
    """
    artifacts_recorder.on_did_create_browser_context(ctx)

    existing = list(ctx.pages)
    kept = next((pg for pg in existing if pg.url in ("", "about:blank")), None)
    if kept is None:
        # Either the profile restored only real tabs, or — theoretically — the
        # launch produced none at all; both leave us needing one we can drive.
        kept = existing[0] if existing else ctx.new_page()

    # The tabs we are about to close record a stub video of their own, so resolve
    # those paths first and hand them back to be deleted — nothing else ever would.
    doomed = [pg for pg in existing if pg is not kept]
    discard = [p for p in (_resolve_video_path(pg, video_option) for pg in doomed) if p]

    recorded = [kept]
    # Anything the TEST opens later (a target=_blank link, the window/tab
    # helpers) is a page whose recording belongs to this test just as much as
    # the first one's.  Tracking them here is what lets every video be saved,
    # instead of only ctx.pages[0]'s.
    # A lambda, not ``recorded.append``: Playwright tags its handlers with an
    # attribute, and a builtin method has no ``__dict__`` to take one.
    ctx.on("page", lambda pg: recorded.append(pg))

    for extra in doomed:
        extra.close()
    return recorded, discard


def _resolve_video_path(page, video_option: str) -> "Path | None":
    """The file Playwright will write this page's video to, or ``None``.

    Resolved BEFORE the context closes, because that is the only moment it can
    be: ``launch_persistent_context`` has no separate ``Browser``, so closing the
    context ends the browser PROCESS — and the video is only finalised then,
    leaving ``Video.save_as`` no connection to fetch it over.  It raises
    ``TargetClosedError``, which pytest-playwright swallows in its "silent catch
    empty videos" branch, so the artefact used to vanish without a word.

    Knowing the path up front also removes the guesswork about WHICH ``.webm``
    is ours: a restored profile tab records a stub of its own.
    """
    if video_option not in ("on", "retain-on-failure"):
        return None
    try:
        if page.video:
            return Path(page.video.path())
    except Exception:
        logger.warning("Could not resolve the video path", exc_info=True)
        return None
    # Asked for a video and the context is not recording one: the single outcome
    # this whole path exists to prevent, so it must never be silent.
    logger.warning(
        "--video=%s was requested but this persistent context is not recording "
        "(no record_video_dir reached launch_persistent_context).", video_option,
    )
    return None


def _discard_videos(paths) -> None:
    """Delete recordings that belong to nobody (the restored profile tabs).

    Best-effort by design: this runs in teardown, and a leftover stub in the
    plugin's session temp dir is harmless — that directory is removed wholesale
    when the session ends.  Failing a green test over it would not be.
    """
    for p in paths:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            logger.debug("Could not delete the restored-tab video %s", p, exc_info=True)


def _save_persistent_videos(paths, video_option: str, output_path: str, node) -> None:
    """Save every page's recording, named the way pytest-playwright names them.

    One page yields ``video.webm``; several yield ``video-1.webm`` … so a report
    reads identically whether or not the profile was in use.  A test that never
    opens a second tab — which is every test in this suite today — takes the
    single-file branch and is indistinguishable from the ephemeral path.
    """
    kept = [p for p in paths if p is not None]
    if not kept:
        return
    for index, src in enumerate(kept):
        name = "video.webm" if len(kept) == 1 else f"video-{index + 1}.webm"
        _save_persistent_video(src, video_option, output_path, node, name=name)


def _save_persistent_video(
    src: "Path", video_option: str, output_path: str, node, name: str = "video.webm"
) -> None:
    """Copy a persistent context's finished video into the artefact folder.

    Mirrors pytest-playwright's policy rather than inventing one: ``on`` always
    keeps, ``retain-on-failure`` keeps only for a failed test.  The outcome comes
    from the ``rep_call`` attribute the plugin's own ``makereport`` hook sets, and
    defaults to "failed" when it is missing — an error that prevented teardown
    should not silently discard the recording of it.

    Destination name matches the plugin's (``video.webm`` beside ``trace.zip``),
    so a report reads the same whether or not the profile was in use.
    """
    failed = node.rep_call.failed if hasattr(node, "rep_call") else True
    if not (video_option == "on" or (video_option == "retain-on-failure" and failed)):
        # Same reasoning as the copy below: this runs in teardown, so a
        # filesystem hiccup while DISCARDING a recording must not redden a
        # green test.  The file lives in the plugin's session temp dir, which
        # is removed wholesale at the end anyway.
        try:
            src.unlink(missing_ok=True)
        except OSError:
            logger.debug("Could not delete the discarded video %s", src, exc_info=True)
        return
    # Playwright finalises the file during context close, which has just
    # returned; if it is somehow not there, say so rather than failing the test
    # in teardown over a diagnostic artefact.
    if not src.exists():
        logger.warning("Video was expected at %s but is not there", src)
        return
    dest = Path(output_path) / name
    # Raising here would skip the discarded-video cleanup and the teardown
    # timing line that follow it, and turn a green test red over a diagnostic
    # copy.  A full disk, a read-only reports/ mount or a Windows MAX_PATH
    # overrun are all realistic on CI, and none of them is the test's fault.
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        src.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not save the video to %s", dest, exc_info=True)
        return
    logger.info("Video saved to %s", dest)


@pytest.fixture(scope="function")
def context(
    new_context,
    browser_type,
    browser_type_launch_args: dict,
    browser_context_args: dict,
    settings: Settings,
    _artifacts_recorder,
    output_path: str,
    request,
) -> Generator["BrowserContext", None, None]:
    """The test's browser context — ephemeral by default, persistent on request.

    With ``FW_USE_BROWSER_PROFILE=false`` (the default) this simply yields
    pytest-playwright's own context, so video, tracing and teardown behave
    exactly as that plugin intends.

    With the gate on, the context is instead created by
    ``launch_persistent_context(FW_USER_DATA_DIR)``: the browser keeps a real
    on-disk profile, so an interactive login (SSO, a client-certificate prompt,
    MFA) **survives between runs** — sign in once, later runs start
    authenticated.  This is what makes Playwright behave like a Selenium rig
    driving the machine's own browser.

    ``storage_state`` is deliberately stripped from the args:
    ``launch_persistent_context`` does not accept one (the profile carries its
    own session), and re-injecting a captured session would in any case put an
    older, possibly expired one over the profile's live credentials.

    ``client_certificates`` is **kept** — ``launch_persistent_context`` does
    accept it, so a profile and a client certificate compose: the profile
    supplies the session, the certificate answers an mTLS challenge.
    """
    profile = settings.profile_dir(_REPO_ROOT, os.environ.get("PYTEST_XDIST_WORKER", ""))
    if profile is None:
        yield new_context()
        return

    # launch_persistent_context takes LAUNCH and CONTEXT options in one call,
    # unlike launch() + new_context().
    args = {**browser_type_launch_args, **browser_context_args}
    # pytest-playwright's ``new_context``, which this path does not use, is what
    # applies the ``browser_context_args`` marker.
    if marker := request.node.get_closest_marker("browser_context_args"):
        args.update(marker.kwargs)
    args.pop("default_browser_type", None)  # from --device; not accepted here
    if args.pop("storage_state", None) is not None:
        logger.warning(
            "FW_USE_STORAGE_STATE is ignored while FW_USE_BROWSER_PROFILE is on — "
            "the persistent profile carries its own session, and "
            "launch_persistent_context accepts no storage_state. Turn the profile "
            "off to replay a captured session."
        )

    profile.mkdir(parents=True, exist_ok=True)
    if settings.browser == Browser.CHROMIUM:
        _reset_chromium_session_files(profile)
        # Stored preferences beat the launch flags in a persistent profile, so
        # the "Save password? / Save card?" bubbles come back unless the profile
        # itself says no.  They cover the bottom of the page and eat clicks.
        # The download folder rides along: a download Playwright intercepts goes
        # to ``downloads_path`` anyway, but one Chrome handles itself would
        # otherwise land in the machine's Downloads folder.
        silence_profile_prompts(profile, settings.downloads_dir(_REPO_ROOT))

    # ``no_video`` already dropped ``record_video_dir`` in ``browser_context_args``;
    # "off" here keeps the video-path helpers from warning that a requested
    # recording is missing.  Computed BEFORE the launch, so nothing but the
    # guarded call below sits between the launch and its ``try``.
    video_option = (
        "off" if request.node.get_closest_marker("no_video")
        else request.config.getoption("--video")
    )

    logger.info("Persistent browser profile: %s", profile)
    ctx = browser_type.launch_persistent_context(str(profile), **args)

    # Everything between the launch and the ``try`` below must not leak the
    # context: the profile directory is per-worker and REUSED by every later test
    # in that worker, so one escaped exception here would hold the lockfile and
    # fail every subsequent launch with "profile is already in use".
    try:
        recorded, discard = _prepare_persistent_context(
            ctx, _artifacts_recorder, video_option
        )
    except BaseException:
        ctx.close()
        raise

    try:
        yield ctx
    finally:
        # Each step is independently failure-tolerant, and ``ctx.close()`` sits in
        # a nested ``finally``: the recorder's first act is ``tracing.stop()``,
        # which RAISES when the context is already gone (a browser crash, an OOM
        # kill in a container, a test that closed it itself).  Letting that escape
        # skipped the close entirely — measured: leaked process, held profile
        # lock, no artefacts, and a teardown ERROR pointing at conftest.py, so the
        # report blamed the framework instead of the SUT.  A second close on an
        # already-closed context is a no-op, so this ordering costs nothing.
        # Resolve every page's video path while the context is still alive —
        # after the close there is no connection left to ask. ``recorded`` holds
        # the browser's own first tab, kept for the test, plus anything the TEST
        # opened, so a multi-tab flow keeps all of its recordings instead of only
        # the first.
        video_srcs = [_resolve_video_path(pg, video_option) for pg in recorded]
        teardown_marks = [("start", time.monotonic())]

        try:
            _artifacts_recorder.on_will_close_browser_context(ctx)
        except Exception:
            logger.warning(
                "Trace / native screenshot could not be captured — the browser "
                "context was already gone at teardown.", exc_info=True,
            )
        finally:
            teardown_marks.append(("trace", time.monotonic()))
            try:
                # Mandatory: without it the profile's lockfile outlives the run
                # and the next launch fails with "profile is already in use".
                # ``BrowserContext.close`` swallows target-closed errors but
                # re-raises a transport or driver failure, and the video copy
                # below must not be lost to that — the recording is often the
                # only evidence of what went wrong.
                #
                # Tabs first, and only AFTER the recorder above has taken its
                # screenshot and stopped the trace on the live page: with an app
                # still loaded, closing the context took ~31 s on a remote SUT,
                # against under a second with the tab closed beforehand.
                # ``page.close()`` does not run ``beforeunload`` by default, so no
                # "leave this page?" dialog can block it.
                for open_page in ctx.pages:
                    try:
                        open_page.close()
                    except Exception:
                        logger.debug("A tab was already gone at teardown", exc_info=True)
                teardown_marks.append(("tabs", time.monotonic()))
                ctx.close()
                teardown_marks.append(("context", time.monotonic()))
            except Exception:
                # Marked here too, or the whole failed close is charged to the
                # "video" step below — the slow phase this line exists to name.
                teardown_marks.append(("close failed", time.monotonic()))
                logger.warning(
                    "Could not close the persistent context — the profile lock "
                    "may survive this run.", exc_info=True,
                )
            finally:
                _save_persistent_videos(
                    video_srcs, video_option, output_path, request.node
                )
                _discard_videos(discard)
                teardown_marks.append(("video", time.monotonic()))
                # One line per test, so a slow teardown names its own phase in
                # test.log instead of reading as silence before the next launch.
                logger.info("Context teardown: %s", ", ".join(
                    f"{name} {at - before:.1f}s"
                    for (_, before), (name, at) in zip(teardown_marks, teardown_marks[1:])
                ))


@pytest.fixture(scope="function")
def page(context, settings: Settings, request) -> _PlaywrightPage:
    """The test's page, with our console-log buffer attached.

    Sourced from the ``context`` fixture above rather than pytest-playwright's
    own ``page``.  On the persistent-profile path that hands the test the single
    tab ``_prepare_persistent_context`` left standing — the browser's own first
    page, kept rather than replaced so a headed run shows one tab from the start,
    and the one in the list whose videos ``_save_persistent_videos`` later writes
    by hand (the recorder's own ``video.save_as`` cannot: closing a persistent
    context ends the browser process, which is why ``_resolve_video_path``
    resolves the path first).  Any tabs the profile restored are CLOSED there;
    taking pytest-playwright's own ``page`` would add a second tab and drive one
    you are not watching.

    Playwright keeps only a page's last 200 console messages, so the listener is
    registered once per test here; the failure hook later writes the buffered
    messages into the Allure attachment.
    """
    pg = context.pages[0] if context.pages else context.new_page()
    request.node.stash[_page_key] = pg
    setup_console_logging(pg)
    # pytest-playwright defaults the action timeout to 30 s; align it
    # with ``settings.default_timeout`` so every page-object call gets
    # the framework's contract (5 s by default).  The NAVIGATION default is a
    # separate knob in Playwright and gets its own tier, so a bare
    # ``wait_for_url`` / ``goto`` is bounded by ``page_load_timeout`` rather
    # than by the much tighter action budget.  BasePage re-applies both per page
    # object; setting them here covers a test that touches ``page`` directly.
    pg.set_default_timeout(settings.default_timeout * 1000)
    pg.set_default_navigation_timeout(settings.page_load_timeout * 1000)
    return pg


# ── Hooks ────────────────────────────────────────────────────

# Cap on one logged assertion explanation: a comparison of two 300-row lists
# would otherwise put a page of repr into test.log for a PASS.
_ASSERT_LOG_LIMIT = 2000
_WHERE_LINE = re.compile(r"\+\s+(where|and)\s")


def pytest_assertion_pass(item: Item, lineno: int, orig: str, expl: str) -> None:
    """Write every PASSING ``assert`` to the log with the values it compared.

    A failing assertion already reaches the report; a passing one leaves no
    trace, so a green run could not show WHAT was compared — the values a later
    failure is diffed against. Needs ``enable_assertion_pass_hook`` in
    pytest.ini (and fires only in assert-rewritten modules: tests, conftests).

    Only the first line of *expl* (the compared values) and its ``+  where``
    lines are kept.  The rest is ``pytest_assertrepr_compare`` output written
    for a FAILURE, and pytest hands it over on a pass too: a passing
    ``'zz' not in 'abc def'`` arrives with "'zz' is contained here: abc def",
    which logged as a statement of fact is simply false, and every passing
    ``==`` on a collection drags its "Full diff" along.

    Browser-free ``framework`` tests are skipped: their asserts compare the
    framework's own output (often a whole ``caplog.text``), not values read
    from the SUT, so logging them only floods the console of ``-m framework``.
    """
    if item.get_closest_marker("framework"):
        return
    cfg = get_settings()
    if cfg.mask_personal_data or not cfg.log_locate_values:
        # The compared values were read from the page, and an assert does not say
        # which of them is a name or an address: withhold them all.
        logger.info("ASSERT OK %s (line %d): %s  =>  <values withheld>", item.nodeid, lineno, orig)
        return
    lines = expl.splitlines()
    # ``+  where …`` / ``+  and …`` only: a "Full diff" (-vv) marks its lines
    # with ``+`` too, and ``+     40.0,`` would read as an explanation.
    kept = lines[:1] + [line for line in lines[1:] if _WHERE_LINE.match(line.lstrip())]
    # Only each line's indentation goes: whitespace INSIDE a line is part of the
    # compared values, and collapsing it would log 'a  b' as 'a b'.
    detail = " ".join(line.strip() for line in kept)
    if len(detail) > _ASSERT_LOG_LIMIT:
        detail = detail[:_ASSERT_LOG_LIMIT] + " …"
    logger.info("ASSERT OK %s (line %d): %s  =>  %s", item.nodeid, lineno, orig, detail)


class _ReportGate:
    """Takes secrets out of every report of pytest before anybody reads it."""

    # The innermost wrapper, so Allure copies clean text.  Not a part of the hook below:
    # that one has to come after pytest's own, which turns a failure into an xfail.
    @pytest.hookimpl(hookwrapper=True, trylast=True)
    def pytest_runtest_makereport(self, call: CallInfo) -> Generator[None, None, None]:
        hide_in_exception(call.excinfo and call.excinfo.value)
        outcome = yield
        hide_in_report(outcome.get_result())

    # The report of a subtest is made later.  First, because xdist sends it from here.
    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_logreport(self, report) -> None:
        hide_in_report(report)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: Item, call: CallInfo) -> Generator[None, None, None]:
    """Attach screenshot + page HTML + console log to Allure on failure.

    Rerun-aware: pytest-rerunfailures (see IND: ``--reruns=1`` policy) retries
    flaky tests, and each retry that fails reaches this hook again with the
    SAME ``item.nodeid``.  Without the attempt number in the attachment
    suffix, Allure would overwrite the first attempt's screenshot with the
    last attempt's — losing the (often more informative) initial diagnostic
    state.
    """
    outcome = yield
    report = outcome.get_result()

    # report.when is exhaustively one of setup/call/teardown here, so the old
    # `report.when not in (...)` clause could never be True (and would suppress
    # artifacts if pytest ever added a phase). Reduced to the real gate.
    if not report.failed:
        return

    # The failure in test.log too, not only in the report: the phase and the
    # attempt number (pytest-rerunfailures' ``execution_count``) say which of a
    # retried test's runs this is, right beside the action trail that led to it.
    logger.error(
        "FAILED %s (%s, attempt %d):\n%s",
        item.nodeid, report.when, getattr(item, "execution_count", 1), report.longreprtext,
    )

    if not get_settings().screenshot_on_failure:
        return

    pw_page = _find_page_in_funcargs(item.funcargs)
    if pw_page is None:
        pw_page = item.stash.get(_page_key, None)
        # A retry reuses the item: a closed page here is the FIRST attempt's.
        if pw_page is None or pw_page.is_closed():
            return

    test_name = item.nodeid.replace("::", "_").replace("/", "_")
    attempt = getattr(item, "execution_count", 1)
    suffix = f"{report.when.upper()}_attempt{attempt}_{test_name}"
    # ALL open pages of the context (not just the funcarg page) — a flow that
    # opened a second tab still gets each surface captured.  best-effort:
    # degrades to the single page we were given, never breaks the failure hook.
    for i, pg in enumerate(collect_artifact_pages(pw_page)):
        tag = f"{suffix}_ctx{i}" if i else suffix
        if pg.is_closed():  # a failed cleanup is reported when its page is gone
            logger.info("No screenshot or page source for %s: the page is closed", tag)
        else:
            attach_screenshot(pg, name=f"FAIL_{tag}")
            attach_page_source(pg, name=f"SOURCE_{tag}")
        attach_browser_logs(pg, name=f"CONSOLE_{tag}")
    folder = item.stash.get(_output_path_key, None)
    # pytest-playwright keeps no trace of a test that failed only in its teardown.
    if folder and report.when != "teardown" and item.config.getoption("--tracing") != "off":
        logger.info("The trace will be in %s", folder)  # written when the test ends
    logger.info(
        "Failure artifacts attached for %s (%s, attempt %d)",
        item.nodeid, report.when, attempt,
    )


def _is_xdist_controller(config) -> bool:
    """True only in the xdist CONTROLLER during a DISTRIBUTED run.

    Workers carry ``workerinput``; the controller does not.  A distributed run
    resolved ``-n`` / ``numprocesses`` to at least one worker.  A plain
    single-process run (no ``-n``, or ``-n0``) is NOT a controller.
    """
    if hasattr(config, "workerinput"):
        return False  # this is a worker
    return bool(config.getoption("numprocesses", None))


# Set by ``pytest_runtest_logreport`` as soon as any test body runs; reset per
# session in ``pytest_sessionstart``.  Module-level rather than stashed because
# ``pytest_runtest_logreport`` receives no ``config``.
_executed_any = False

# Every DISTINCT ``pytest.skip(...)`` message seen this session (setup-phase
# skips only — see ``pytest_runtest_logreport``): a run that skips hundreds of
# tests for the same reason stores it once.  Read ONLY by the vacuous-run branch
# of ``pytest_sessionfinish`` below, which prints the first ``_SKIP_REASONS_CAP``
# and counts the rest.
_skip_reasons: list[str] = []
_SKIP_REASONS_CAP = 8


def _skip_reason_text(report) -> str:
    """The human-readable message a ``pytest.skip("...")`` call passed in,
    stripped of pytest's own "Skipped: " prefix — '' when the report carries
    no parseable reason (a skip raised some other way).

    ``xfail(run=False)`` also reaches here as a setup-phase "skip", but its
    ``longrepr`` is the full exception repr — a multi-line traceback — so it is
    named by its ``wasxfail`` text instead of being stringified."""
    wasxfail = getattr(report, "wasxfail", None)
    if wasxfail is not None:
        return f"xfail(run=False): {wasxfail}".strip().removesuffix(":")
    longrepr = getattr(report, "longrepr", None)
    if isinstance(longrepr, tuple) and len(longrepr) == 3:
        reason = str(longrepr[2])
    elif isinstance(longrepr, str):
        reason = longrepr
    else:
        return ""
    if reason.startswith("Skipped: "):
        reason = reason[len("Skipped: "):]
    return reason.strip()


def pytest_runtest_logreport(report) -> None:
    """Record that at least one test reached its BODY, and collect WHY the
    ones that did not were skipped.

    The ``call`` phase exists only for tests that survived setup, so a test
    skipped at a fixture never produces one.  Under xdist the workers' reports
    are forwarded to the CONTROLLER, which is where the exit status is decided,
    so the same counters serve both run shapes.

    The skip-reason capture exists so a fully-skipped run's own
    ``pytest_sessionfinish`` error names the precondition that actually fired
    (``TEST_ADMIN_PASSWORD is not set``, a v2-only test on a v1 environment …)
    instead of always guessing ``TEST_PASSWORD`` — a run skipped for an
    unrelated reason used to print that same guess and send the reader after
    the wrong variable.
    """
    global _executed_any
    if report.when == "call":
        _executed_any = True
    if report.when == "setup" and getattr(report, "skipped", False):
        reason = _skip_reason_text(report)
        if reason and reason not in _skip_reasons:
            _skip_reasons.append(reason)


def _is_vacuous_run(session, exitstatus) -> bool:
    """Did this run collect tests, execute none, and still report success?

    The trap this closes: with ``TEST_PASSWORD`` unset the ``env_config`` gate
    skips every e2e test, and pytest exits **0** — a CI job whose secret was
    renamed or scoped away from a fork reports a GREEN BUILD having executed
    nothing.  The framework already refuses that shape twice elsewhere (the SUT
    pre-flight exits 4 rather than cascading; the framework tests are DESELECTED
    rather than skipped, precisely so they cannot show green unexecuted), and
    this is the third door.

    Deliberately NOT narrowed to the credential gate: any selection that
    collects tests and runs none is telling you the run did not do what you
    asked, whatever the reason (a forced ``-m v2 --env=shopmock_v1``, where the
    ``v2_env`` gate skips every item, lands here too).

    Not vacuous: a run that already failed (nothing to escalate),
    ``--collect-only`` (nothing is meant to execute), an empty selection — pytest
    owns that outcome with its own ``NO_TESTS_COLLECTED`` (exit 5) —
    ``--setup-only`` / ``--setup-plan``, which walk the fixture graph and
    deliberately never reach the call phase, and ``--fixtures`` /
    ``--fixtures-per-test``, which only print it.  The worker check below is a
    role gate rather than an exemption.  The list is deliberately not counted in
    prose: it has been wrong twice.
    """
    option = session.config.option
    return (
        exitstatus == pytest.ExitCode.OK
        and session.testscollected > 0
        and not _executed_any
        and not option.collectonly
        # --setup-plan / --setup-only list the fixture graph and deliberately
        # skip the call phase, so no report ever carries when == "call".
        # Without this they would exit 4 on a perfectly successful listing —
        # measured, and they are the standard tool for debugging fixtures.
        # (--setup-plan implies setuponly, so one check covers both.)
        and not getattr(option, "setuponly", False)
        # --fixtures / --fixtures-per-test collect and then only print the
        # fixture graph.  Measured: without this the guard logged its loud
        # "collected but NONE executed - exiting 4" on a perfectly good listing,
        # and the message was wrong about its own effect as well, because
        # pytest's fixture-listing path returns 0 and discards session.exitstatus.
        and not getattr(option, "showfixtures", False)
        and not getattr(option, "show_fixtures_per_test", False)
        # Only the controller decides the session's exit code; a worker running
        # its own sessionfinish must not.
        and not hasattr(session.config, "workerinput")
    )


def _missing_passwords(session, exitstatus) -> list[str]:
    """The password variables whose absence cost this green run some tests.

    Exit 0 would call it complete: one renamed CI secret, and every test of that
    account is gone while an API or framework test keeps the run green.  Leaving
    tests out on purpose is a matter of selection (``-m "not admin"``), not of a
    missing variable.
    """
    if (
        exitstatus != pytest.ExitCode.OK
        # Only the controller decides the session's exit code.
        or hasattr(session.config, "workerinput")
        # --setup-only lists fixtures; it was never going to run the tests.
        or getattr(session.config.option, "setuponly", False)
    ):
        return []
    found = (_MISSING_PASSWORD.search(reason) for reason in _skip_reasons)
    return sorted({match[1] for match in found if match})


def pytest_sessionfinish(session, exitstatus) -> None:
    """Write Allure environment + reset Settings singleton.

    ``reset_settings()`` must run regardless of IO outcome — without
    ``try/finally`` an exception in ``attach_allure_environment`` would
    leak Settings overrides into a subsequent in-process pytest
    invocation (PyCharm "rerun failed", VS Code in-editor runs).
    """
    env_config = session.config.stash.get(_env_config_key, None)
    allure_dir = session.config.stash.get(_allure_dir_key, None)
    try:
        # Under xdist the controller runs no tests, so its session-scoped fixtures
        # never populate the stash (env_config is None) and its Settings singleton
        # stays the import-time default.  It shares the workers' timestamped allure
        # dir and finishes LAST — writing here would clobber the workers' correct
        # environment.properties with degraded values (no URL/Version, default
        # browser/timeout).  Let the workers own the write; the controller only
        # resets Settings.
        #
        # ``and allure_dir`` on BOTH writes.  ``pytest_configure`` stashes None
        # for a listing run (``--collect-only`` / ``--setup-plan`` / ``--fixtures``)
        # precisely so nothing is written — but ``attach_allure_environment``
        # falls back to ``settings.allure_results_dir`` when handed None, which
        # turned "write nothing" back into "mkdir + write a DEGRADED
        # environment.properties" (no URL, no Version, import-time-default
        # browser/timeout).  Every listing therefore recreated the very folder
        # ``produces_no_report`` exists to suppress.  The sibling copy below was
        # already guarded; the guard belongs on both.
        if not _is_xdist_controller(session.config) and allure_dir:
            attach_allure_environment(get_settings(), env_config, allure_dir)
            categories_src = _REPO_ROOT / "config" / "categories.json"
            if categories_src.exists():
                shutil.copy(categories_src, Path(allure_dir) / "categories.json")
    except OSError as exc:
        # These two writes are REPORTING GARNISH — Allure metadata, not results.
        # Unguarded they were the only IO in the hook that could raise, and the
        # blast radius was out of all proportion: a full disk or a read-only
        # reports/ turned an all-green session into exit 1 with no test summary
        # at all, and — because the raise escapes before the block below — it
        # also skipped the vacuous-run check, so the one guard that converts
        # "collected but executed nothing" into exit 4 was silently disarmed by
        # an unrelated disk error.
        #
        # Narrow on purpose: OSError covers disk-full / permission / missing-dir,
        # while a TypeError out of attach_allure_environment is OUR bug and must
        # still surface.  Warning, not error: the run itself was fine.
        logger.warning(
            "Could not write Allure metadata to %s (%s: %s). The run is "
            "unaffected — results are already written; only environment.properties "
            "/ categories.json are missing from the report.",
            allure_dir, type(exc).__name__, exc,
        )
    finally:
        reset_settings()

    # USAGE_ERROR, not TESTS_FAILED: nothing failed — the run was misconfigured
    # (missing secret, incoherent selection).  Same code the SUT pre-flight
    # uses, so CI reads 4 as "you started this wrong" and 1 as "the SUT broke".
    code = pytest.ExitCode.USAGE_ERROR
    reason = ""
    if _is_vacuous_run(session, exitstatus):
        # ``_skip_reasons`` names the ACTUAL gate(s) that fired this run —
        # every distinct ``pytest.skip("...")`` message seen, not a guess.
        # Falls back to the historical "usual cause" line only when nothing
        # was captured (e.g. every skip was raised without a message).
        if _skip_reasons:
            # Capped when PRINTED, not when collected, so the overflow can be
            # counted rather than silently dropped.
            reasons = "\n  - ".join(_skip_reasons[:_SKIP_REASONS_CAP])
            hidden = len(_skip_reasons) - _SKIP_REASONS_CAP
            more = f"\n  … and {hidden} more distinct reason(s)" if hidden > 0 else ""
            cause_line = f"Skip reason(s) reported this run:\n  - {reasons}{more}"
        else:
            cause_line = (
                "Usual cause: TEST_PASSWORD is not set (or was renamed / scoped "
                "away from a fork on CI); see RUNNING.md section 1.4."
            )
        reason = (
            f"{session.testscollected} test(s) were collected but NONE executed — every one was "
            f"skipped. Exiting {code:d} (USAGE_ERROR) instead of 0, so this cannot pass for a green "
            f"build. {cause_line}"
        )
    elif missing := _missing_passwords(session, exitstatus):
        reason = (
            f"Selected tests were SKIPPED because {' and '.join(missing)} is not set. The rest "
            f"passed, but exiting {code:d} (USAGE_ERROR) instead of 0, so this cannot pass for a "
            "complete green run. Export the password, or leave those tests out on "
            'purpose: -m "not admin", or -m "not e2e" for a run without a browser. '
            "If they need no password: FW_REQUIRE_AUTHENTICATION_DATA=false."
        )
    if reason:
        session.exitstatus = code
        session.config.stash[_exit_reason_key] = reason
        logger.error(reason)


def pytest_terminal_summary(terminalreporter, config) -> None:
    """Say why a green run ended with exit code 4 when no live log shows it."""
    reason = config.stash.get(_exit_reason_key, None)
    live_log = config.pluginmanager.has_plugin("logging-plugin") and config.getini("log_cli")
    if reason and not live_log:
        terminalreporter.write_line(reason, red=True)


def pytest_unconfigure(config) -> None:
    """Detach + close the per-run log FileHandler added in pytest_configure.

    Symmetric to pytest_configure: an in-process rerun would
    otherwise leave the previous run's handler attached to the root logger, so
    each subsequent run duplicates every log line (and leaks an open file).
    """
    handler = getattr(config, "_fw_file_handler", None)
    if handler is not None:
        logging.getLogger().removeHandler(handler)
        handler.close()
        config._fw_file_handler = None
