"""The framework's own tests are opt-in, and immune to the caller's env.

Two rules live here, both about keeping the browser-free suite from interfering
with an e2e run:

1. **Opt-in selection.**  ``pytest -m "not destructive" -n 2`` is a question
   about the SUT; the framework's unit tests and architecture guards answered a
   different one and inflated its count by 170.  They are deselected unless the
   command line asks for them.
2. **Environment isolation.**  ``Settings()`` reads ``FW_*`` by design, so a
   bare ``Settings()`` inside a unit test silently asserts against whatever the
   developer last exported.  A shell carrying ``FW_USE_BROWSER_PROFILE=true``
   from an SSO experiment turned an unrelated default assertion red.
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import allure
import pytest

from config.settings import Settings
from tests.conftest import framework_tests_explicitly_requested


# The repo root, derived from THIS file rather than from the cwd — see _config().
_REPO_ROOT = Path(__file__).resolve().parents[2]

# pathlib's own switch: ``\\`` separates path components on Windows and is an
# ordinary filename character everywhere else, so the correct answer for a
# backslash argument DIFFERS by platform.  Both answers are pinned below.
_ON_WINDOWS = os.name == "nt"


def _config(
    marker: str = "",
    keyword: str = "",
    argv: tuple[str, ...] = (),
    invocation_dir: Path = _REPO_ROOT,
    pyargs: bool = False,
):
    """A stand-in exposing only what the predicate reads.

    ``invocation_params.dir`` is supplied and is the REPO ROOT.  Omitting it made
    the predicate fall back to ``Path.cwd()``, so the repo-relative literals these
    tests pass as ``argv`` only resolved when pytest was launched from the repo
    root — measured, ``cd tests && pytest unit/`` turned 10 tests red across this
    module and ``test_sut_preflight_units.py``, whose double had the same gap.
    The production code reads the invocation dir precisely so that opting in
    works from any cwd and from the IDE; a double pinned to cwd cannot test that.

    ``invocation_dir`` is overridable for the same reason.  With the default,
    the invocation dir and the process cwd are the SAME directory, so no case
    using it can tell which of the two the predicate actually read — the
    property is only observable once they DIFFER.
    """
    options = {"-m": marker, "-k": keyword, "pyargs": pyargs}
    cfg = SimpleNamespace(
        getoption=lambda name: options.get(name, ""),
        invocation_params=SimpleNamespace(dir=invocation_dir, args=argv),
    )
    # The predicate reads pytest's RESOLVED selection (``config.args``), not raw
    # argv.  For the plain path arguments these cases pass, the two coincide, so
    # no case in this module can tell the two apart.  The case where they DIVERGE
    # — an ``--ignore``d path, which appears in argv but not in the selection — is
    # pinned once, for this predicate and for ``selection_is_browser_free``, in
    # ``test_sut_preflight_units.py::TestSpaceSeparatedOptionValues``.
    cfg.args = list(argv)
    return cfg


@allure.epic("Framework")
@allure.feature("--pyargs hands the predicate MODULE names, not paths")
class TestPyargsModuleNames:
    """Under ``--pyargs`` the entries of ``config.args`` are dotted module names.

    pytest converts them in ``Session.perform_collect``, which is long after
    these predicates answer, so before this the opt-in resolved ``tests.unit`` as
    a literal path, matched nothing, and deselected every framework test:
    measured, ``pytest --pyargs tests.unit`` collected 418 and ran 0, exit 5 —
    and with a bogus ``--env`` it exited 4 telling the user to run the
    browser-free suite they were already running.
    """

    @allure.story("A dotted module name for the unit package opts in")
    @pytest.mark.parametrize("dotted", ["tests.unit", "tests.test_versioning"])
    @pytest.mark.regression
    def test_dotted_module_names_opt_in(self, dotted):
        assert framework_tests_explicitly_requested(
            _config(argv=(dotted,), pyargs=True)
        ) is True

    @allure.story("A nodeid tail rides along untouched")
    @pytest.mark.regression
    def test_nodeid_tail_survives(self):
        # Asserted on ``_selected_paths`` itself, NOT through the predicate.
        # Through the predicate this cannot fail: every caller splits on "::"
        # before resolving, so dropping the tail still answers True and the test
        # would pass for the wrong reason — measured, that mutation survived.
        # ``_selected_paths`` is a general helper whose contract is "the paths
        # pytest resolved", so a mangled nodeid would be wrong for any future
        # consumer even though today's two happen not to look.
        from tests import conftest

        cfg = _config(argv=("tests.unit.test_env_sweep_units::TestX::test_y",),
                      pyargs=True)
        (resolved,) = conftest._selected_paths(cfg)
        assert resolved.endswith("::TestX::test_y"), resolved
        assert resolved.replace("\\", "/").split("::")[0].endswith(
            "tests/unit/test_env_sweep_units.py"
        ), resolved

    @allure.story("A dotted name OUTSIDE the framework tests does not opt in")
    @pytest.mark.parametrize("dotted", ["tests.e2e", "tests"])
    @pytest.mark.regression
    def test_other_packages_do_not_opt_in(self, dotted):
        # The control: without it, a rewrite that resolved every dotted name to
        # something under tests/unit would satisfy the positive cases above.
        assert framework_tests_explicitly_requested(
            _config(argv=(dotted,), pyargs=True)
        ) is False

    @allure.story("An unimportable name is handed back unchanged, not guessed at")
    @pytest.mark.regression
    def test_unimportable_name_is_conservative(self):
        assert framework_tests_explicitly_requested(
            _config(argv=("tests.nonexistent",), pyargs=True)
        ) is False

    @allure.story("WITHOUT the flag, a dotted name is still just a path")
    @pytest.mark.regression
    def test_without_the_flag_nothing_changes(self):
        # The gate on the flag is load-bearing: pytest itself does not resolve
        # dotted names without --pyargs, and neither may this.
        assert framework_tests_explicitly_requested(
            _config(argv=("tests.unit",))
        ) is False


@allure.epic("Framework")
@allure.feature("A guard file is a MODULE, not any test_-prefixed name")
class TestGuardFileNeedsAPyModule:
    """The same rule, pinned at the OTHER call site.

    Not a duplicate of the class of the same name in
    ``test_sut_preflight_units.py``: that one drives
    ``selection_is_browser_free``.  The rule has one definition now
    (``_is_browser_free_path``) but two readers, and a pin on only one of them
    would let a refactor re-inline it into the other and lose it there.
    """

    @allure.story("`tests/test_*.py` opts in")
    @pytest.mark.regression
    def test_a_guard_module_opts_in(self):
        # The control: without it, a predicate answering False for everything
        # would satisfy the negative cases below.
        assert framework_tests_explicitly_requested(
            _config(argv=("tests/test_versioning.py",))
        ) is True

    @allure.story("A test_-prefixed name that is not a .py module does not")
    @pytest.mark.parametrize(
        "name",
        [
            "tests/test_data",         # a DIRECTORY that happens to be test_-prefixed
            "tests/test_orders.json",  # a data file, .json not .py
            "tests/conftest.py",       # a .py module directly under tests/ WITHOUT the prefix
        ],
    )
    @pytest.mark.regression
    def test_a_non_module_does_not_opt_in(self, name):
        assert framework_tests_explicitly_requested(_config(argv=(name,))) is False


@allure.epic("Framework")
@allure.feature("Framework tests resolve paths against the INVOCATION dir")
class TestPathsResolveAgainstTheInvocationDir:
    """The predicate must read ``invocation_params.dir``, not ``Path.cwd()``.

    Every other case in this module supplies an invocation dir equal to the repo
    root, which is also where the suite normally runs — so cwd and invocation dir
    coincide and a ``Path.cwd()`` implementation passes all of them.  These three
    force the two apart, which is the only way the difference is observable.
    """

    @allure.story("`cd tests && pytest unit` opts in")
    @pytest.mark.regression
    def test_path_relative_to_the_invocation_dir_counts(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        cfg = _config(argv=("unit",), invocation_dir=_REPO_ROOT / "tests")
        assert framework_tests_explicitly_requested(cfg) is True

    @allure.story("A repo-relative path survives a foreign cwd (the IDE case)")
    @pytest.mark.regression
    def test_repo_relative_path_survives_a_foreign_cwd(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        assert framework_tests_explicitly_requested(_config(argv=("tests/unit",))) is True

    @allure.story("The same spelling under a DIFFERENT invocation dir does not")
    @pytest.mark.regression
    def test_same_spelling_under_a_foreign_invocation_dir_does_not_count(
        self, monkeypatch, tmp_path
    ):
        # chdir to the repo root deliberately: a cwd-reading implementation would
        # resolve "tests/unit" against it and answer True, so this case is red for
        # that implementation no matter where the suite itself was started.
        monkeypatch.chdir(_REPO_ROOT)
        cfg = _config(argv=("tests/unit",), invocation_dir=tmp_path)
        assert framework_tests_explicitly_requested(cfg) is False


@allure.epic("Framework")
@allure.feature("Framework tests are opt-in")
class TestOptInDetection:
    @allure.story("A plain e2e-shaped run does NOT ask for them")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "marker,argv",
        [
            ("", ()),                                   # bare `pytest`
            ("not destructive", ()),                    # phase 2
            ("smoke", ()),
            ("destructive", ()),
            ("", ("tests/e2e",)),
            ("", ("tests",)),                           # the parent dir is not enough
            ("", ("tests/e2e/test_checkout.py",)),
        ],
    )
    def test_not_requested(self, marker, argv):
        assert framework_tests_explicitly_requested(_config(marker, argv=argv)) is False

    @allure.story("A marker expression naming `framework` asks for them")
    @pytest.mark.regression
    @pytest.mark.parametrize("marker", ["framework", "framework or smoke", "not framework"])
    def test_marker_expression_counts(self, marker):
        # "not framework" counts as explicit too: pytest's own -m already excludes
        # them, so treating it as a request changes nothing — and it keeps the
        # predicate a simple, predictable substring rule rather than a parser.
        assert framework_tests_explicitly_requested(_config(marker)) is True

    @allure.story("Pointing at the unit folder or a guard file asks for them")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "arg",
        [
            "tests/unit",
            "tests/unit/",
            "tests/unit/test_env_sweep_units.py",
            "tests/unit/test_env_sweep_units.py::TestAssertKnownEnvVars::test_known_var_passes",
            "tests/test_versioning.py",
            "tests/test_marker_taxonomy.py::test_every_programmatically_added_marker_is_registered",
        ],
    )
    def test_path_argument_counts(self, arg):
        assert framework_tests_explicitly_requested(_config(argv=(arg,))) is True

    @allure.story("Windows backslash paths are recognised too")
    @pytest.mark.regression
    @pytest.mark.skipif(not _ON_WINDOWS, reason="`\\` separates components only on Windows")
    @pytest.mark.parametrize("arg", [r"tests\unit", r"tests\unit\test_env_sweep_units.py"])
    def test_backslash_paths_on_windows(self, arg):
        # The launcher and the IDE both hand pytest native separators, and
        # ``WindowsPath(r"tests\unit").parts`` is ``("tests", "unit")`` — so the
        # predicate needs no normalisation of its own here.
        assert framework_tests_explicitly_requested(_config(argv=(arg,))) is True

    @allure.story("On POSIX the same string is one odd FILENAME, not a path")
    @pytest.mark.regression
    @pytest.mark.skipif(_ON_WINDOWS, reason="on Windows this string IS a path")
    def test_backslash_is_a_plain_filename_on_posix(self):
        # Not a gap — the correct answer. ``PosixPath(r"tests\unit")`` is a single
        # component, so it is not tests/unit and must not opt in.  This case exists
        # to make the naive "fix" for the platform split visible: adding
        # ``arg.replace("\\", "/")`` to the predicate is invisible on Windows and
        # turns this red on POSIX, which is where it would actually be wrong.
        assert framework_tests_explicitly_requested(_config(argv=(r"tests\unit",))) is False

    @allure.story("A -k filter is a FILTER, not a switch — it does not opt in")
    @pytest.mark.regression
    @pytest.mark.parametrize("keyword", ["timeout", "test_worker_reads_workercount"])
    def test_keyword_filter_does_not_count(self, keyword):
        # A name search is normally aimed at the e2e suite; letting it widen the
        # selection back to the whole framework suite would defeat the opt-in.
        assert framework_tests_explicitly_requested(_config(keyword=keyword)) is False

    @allure.story("…but -k combines with the marker, or with the folder")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "marker,argv",
        [("framework", ()), ("", ("tests/unit",))],
    )
    def test_keyword_plus_explicit_opt_in(self, marker, argv):
        cfg = _config(marker, keyword="timeout", argv=argv)
        assert framework_tests_explicitly_requested(cfg) is True


@allure.epic("Framework")
@allure.feature("Framework tests are isolated from the ambient environment")
class TestAmbientEnvIsolation:
    @allure.story("No FW_* variable from the caller's shell is visible")
    @pytest.mark.regression
    def test_no_fw_vars_leak_in(self):
        # This test IS the assertion: the autouse fixture in tests/conftest.py
        # strips FW_* for every framework-marked test, so anything left here
        # means the isolation stopped working.
        leaked = sorted(n for n in os.environ if n.startswith("FW_"))
        assert leaked == [], f"ambient FW_* leaked into a framework test: {leaked}"

    @allure.story("Defaults really are defaults, whatever the shell exported")
    @pytest.mark.regression
    def test_settings_defaults_are_pristine(self):
        cfg = Settings()
        assert cfg.use_browser_profile is False
        assert cfg.use_storage_state is False
        assert cfg.use_client_cert is False
        assert cfg.browser_channel == "chrome"

    @allure.story("A test can still set an env var for itself")
    @pytest.mark.regression
    def test_monkeypatch_still_works(self, monkeypatch):
        monkeypatch.setenv("FW_USE_BROWSER_PROFILE", "true")
        assert Settings().use_browser_profile is True
