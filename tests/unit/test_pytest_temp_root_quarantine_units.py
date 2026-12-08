"""Browser-free unit tests for the pytest temp-root self-repair.

``_quarantine_unreadable_temp_root`` moves aside a ``pytest-of-<user>``
directory holding an entry this account cannot read, so pytest can recreate a
clean one.  Without it, a single such entry breaks every test taking
``tmp_path`` — for good, because pytest's ``_force_symlink`` swallows the
``unlink`` it could not perform and therefore never heals the root itself.

The condition is unreproducible on demand (it needs a directory created under a
higher-privileged token on Windows), so the failing ``stat`` is faked here.
That is the whole point of pinning it: the real event is rare, arrives with an
unreadable error, and hits ONE developer's checkout at a time.

Two properties matter beyond "it renames something", and neither is visible
from the code at a glance:

1. **It targets pytest's own directory name.** The root is
   ``pytest-of-<get_user()>``, built by pytest, not by us — so the repair has to
   ask pytest for the name rather than assume the current login, and must leave
   a colleague's directory in a shared temp root alone.
2. **It fires only on a proven-unreadable root.** A repair that rotated the
   root on every run is the stopgap RUNNING.md sec 3.9 rules out.
"""
from __future__ import annotations

from pathlib import Path

import allure
import pytest

from tests import conftest
from tests.conftest import _quarantine_unreadable_temp_root

_USER = "someuser"


@pytest.fixture
def temproot(tmp_path, monkeypatch) -> Path:
    """A temp root whose ``pytest-of-<user>`` name is pinned, as pytest builds it."""
    monkeypatch.setattr(conftest, "get_user", lambda: _USER)
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    return tmp_path


def _rootdir(temproot: Path, user: str = _USER) -> Path:
    rootdir = temproot / f"pytest-of-{user}"
    (rootdir / "pytest-3").mkdir(parents=True)
    return rootdir


def _break(monkeypatch, method: str, *names: str) -> None:
    """Make ``Path.<method>`` answer WinError 5 for the named entries only."""
    real = getattr(Path, method)

    def fake(self, *args, **kwargs):
        if self.name in names:
            raise PermissionError(5, "Access is denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, method, fake)


@allure.epic("Framework")
@allure.feature("pytest temp root: wiring")
class TestTempRootWiring:
    """The repair is worthless if pytest is not actually using the root it
    repairs — these pin the wiring, not the repair."""

    @allure.story("PYTEST_DEBUG_TEMPROOT names the effective root the repair ran against")
    @pytest.mark.regression
    def test_env_var_is_the_effective_root(self):
        import os

        assert Path(os.environ["PYTEST_DEBUG_TEMPROOT"]) == conftest._PYTEST_EFFECTIVE_TEMP_ROOT

    @allure.story("Without --basetemp, tmp_path really lives under that root")
    @pytest.mark.regression
    def test_tmp_path_is_under_the_effective_root(self, tmp_path, request):
        if request.config.getoption("basetemp"):
            pytest.skip("--basetemp (set by xdist for its workers) bypasses the root by design")
        assert tmp_path.resolve().is_relative_to(conftest._PYTEST_EFFECTIVE_TEMP_ROOT.resolve())


@allure.epic("Framework")
@allure.feature("pytest temp root: self-repair")
class TestQuarantineLeavesAHealthyRootAlone:
    @allure.story("A readable root is not touched, so the run keeps its numbered dirs")
    @pytest.mark.regression
    def test_healthy_root_is_untouched(self, temproot):
        rootdir = _rootdir(temproot)

        assert _quarantine_unreadable_temp_root(temproot) is None
        assert rootdir.is_dir()
        assert [p.name for p in temproot.iterdir()] == [rootdir.name]

    @allure.story("A first-ever run has no root yet and must not raise")
    @pytest.mark.regression
    def test_absent_root_is_not_an_error(self, temproot):
        assert _quarantine_unreadable_temp_root(temproot) is None
        assert list(temproot.iterdir()) == []

    @allure.story("A numbered dir whose CONTENTS are unreadable does not justify a rename")
    @pytest.mark.regression
    def test_probe_does_not_recurse(self, temproot, monkeypatch):
        # pytest survives this one — its ``scandir`` reads a directory's
        # attributes from the parent's enumeration, and the failed ``rmtree`` in
        # cleanup is swallowed — so the probe must stay one level deep or it
        # moves usable dirs aside for nothing.
        rootdir = _rootdir(temproot)
        (rootdir / "pytest-4").mkdir()
        _break(monkeypatch, "iterdir", "pytest-4")

        assert _quarantine_unreadable_temp_root(temproot) is None
        assert rootdir.is_dir()

    @allure.story("An entry another run deletes while we list it does not justify a rename")
    @pytest.mark.regression
    def test_vanishing_entry_is_not_a_poisoned_root(self, temproot, monkeypatch):
        # Two runs share the root: one renames an old numbered dir to
        # ``garbage-*`` and deletes it while the other lists.  Renaming the root
        # then would move the first run's live dirs away from under it.
        rootdir = _rootdir(temproot)
        (rootdir / "garbage-1234").mkdir()
        real = Path.stat

        def gone(self, *args, **kwargs):
            if self.name == "garbage-1234":
                raise FileNotFoundError(2, "The system cannot find the file specified")
            return real(self, *args, **kwargs)

        monkeypatch.setattr(Path, "stat", gone)

        assert _quarantine_unreadable_temp_root(temproot) is None
        assert rootdir.is_dir()


@allure.epic("Framework")
@allure.feature("pytest temp root: self-repair")
class TestQuarantineMovesAPoisonedRootAside:
    @allure.story("An unstattable entry moves the whole root aside, warning once")
    @pytest.mark.regression
    def test_poisoned_entry_quarantines_the_root(self, temproot, monkeypatch):
        rootdir = _rootdir(temproot)
        (rootdir / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")

        with pytest.warns(UserWarning, match="cannot read"):
            quarantine = _quarantine_unreadable_temp_root(temproot)

        assert quarantine is not None
        assert not rootdir.exists(), "pytest must be free to recreate a clean root"
        assert quarantine.is_dir()
        assert quarantine.name.startswith(f"pytest-of-{_USER}.unreadable-")

    @allure.story("A root that cannot even be listed is quarantined without probing")
    @pytest.mark.regression
    def test_unlistable_root_is_quarantined(self, temproot, monkeypatch):
        rootdir = _rootdir(temproot)
        _break(monkeypatch, "iterdir", rootdir.name)

        with pytest.warns(UserWarning, match="cannot read"):
            quarantine = _quarantine_unreadable_temp_root(temproot)

        assert quarantine is not None
        assert not rootdir.exists()

    @allure.story("The repair does not create the replacement — pytest owns that")
    @pytest.mark.regression
    def test_no_replacement_root_is_created(self, temproot, monkeypatch):
        # Creating it here would hand pytest a root made with the default mode
        # instead of its own 0o700, quietly widening access to every temp file.
        rootdir = _rootdir(temproot)
        (rootdir / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")

        with pytest.warns(UserWarning):
            quarantine = _quarantine_unreadable_temp_root(temproot)

        assert [p.name for p in temproot.iterdir()] == [quarantine.name]


@allure.epic("Framework")
@allure.feature("pytest temp root: self-repair")
class TestQuarantineIsUniversalAcrossAccounts:
    @allure.story("The root name comes from pytest's get_user(), not from a fixed login")
    @pytest.mark.regression
    @pytest.mark.parametrize("user", ["jdoe", "jkowalski", "CONTOSO_svc"])
    def test_any_login_is_repaired(self, tmp_path, monkeypatch, user):
        monkeypatch.setattr(conftest, "get_user", lambda: user)
        monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
        rootdir = _rootdir(tmp_path, user)
        (rootdir / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")

        with pytest.warns(UserWarning):
            quarantine = _quarantine_unreadable_temp_root(tmp_path)

        assert quarantine is not None
        assert quarantine.name.startswith(f"pytest-of-{user}.unreadable-")

    @allure.story("Another account's root in a shared temp root is left alone")
    @pytest.mark.regression
    def test_other_users_root_is_not_touched(self, temproot, monkeypatch):
        # A shared temp root (an exported PYTEST_DEBUG_TEMPROOT, or %TEMP% on a
        # multi-user box) holds one directory per login.  Renaming a colleague's
        # is both useless to us and destructive to them.
        theirs = _rootdir(temproot, "othertester")
        (theirs / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")
        _rootdir(temproot)

        assert _quarantine_unreadable_temp_root(temproot) is None
        assert theirs.is_dir()

    @allure.story("get_user() returning None falls back to pytest's 'unknown'")
    @pytest.mark.regression
    def test_unknown_user_matches_pytest_fallback(self, tmp_path, monkeypatch):
        monkeypatch.setattr(conftest, "get_user", lambda: None)
        monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
        rootdir = _rootdir(tmp_path, "unknown")
        (rootdir / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")

        with pytest.warns(UserWarning):
            quarantine = _quarantine_unreadable_temp_root(tmp_path)

        assert quarantine is not None
        assert quarantine.name.startswith("pytest-of-unknown.unreadable-")


@allure.epic("Framework")
@allure.feature("pytest temp root: self-repair")
class TestQuarantineDoesNoHarmWhenItCannotHelp:
    @allure.story("An xdist WORKER never repairs, or it renames the run out from under itself")
    @pytest.mark.regression
    def test_worker_leaves_the_root_in_place(self, temproot, monkeypatch):
        rootdir = _rootdir(temproot)
        (rootdir / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")
        monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")

        assert _quarantine_unreadable_temp_root(temproot) is None
        assert rootdir.is_dir()

    @allure.story("A failed rename warns with a recovery route instead of raising")
    @pytest.mark.regression
    def test_failed_rename_does_not_abort_the_import(self, temproot, monkeypatch):
        # This runs at conftest IMPORT time: an exception here takes down
        # collection for the whole suite, including the browser-free tests that
        # never touch tmp_path.
        rootdir = _rootdir(temproot)
        (rootdir / "pytest-current").mkdir()
        _break(monkeypatch, "stat", "pytest-current")
        _break(monkeypatch, "rename", rootdir.name)

        with pytest.warns(UserWarning, match="basetemp"):
            assert _quarantine_unreadable_temp_root(temproot) is None
        assert rootdir.is_dir()
