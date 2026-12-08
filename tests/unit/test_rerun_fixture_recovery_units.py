"""Regression test: a rerun triggered by a FIXTURE failure must recover cleanly.

``pytest.ini`` sets ``--reruns=1``, so every flaky failure is retried once.  That
retry is only useful if the second attempt actually runs — and for a while it did
not, whenever the thing that failed was a **fixture** rather than the test body:

* ``pytest_rerunfailures._remove_cached_results_from_failed_fixtures`` clears a
  failed fixture's ``cached_result`` so it will be rebuilt on the retry, but up
  to 16.1 it left the fixture's ``_finalizers`` list populated;
* pytest 9 opens ``FixtureDef.execute()`` with ``assert not self._finalizers``.

The retry therefore died with a **bare ``AssertionError`` from pytest's own
internals** — no message, no hint of the original failure, and the real cause
(the thing that made the fixture fail in the first place) never reported.  It was
found in a parallel checkout run where the shared cart fixture lost a race.

Asserted by BEHAVIOUR rather than by version number: a version assertion goes
stale the moment upstream refactors, while this keeps working — and would catch
a future regression in the same area just as well.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import allure
import pytest

# A fixture that fails on the first attempt only, behind a second fixture — the
# nested shape matters, because the assertion tripped while pytest was resolving
# a parent fixture's dependency.
_FLAKY_FIXTURE_MODULE = textwrap.dedent(
    '''
    import pytest

    _attempts = {"n": 0}

    @pytest.fixture
    def inner_resource():
        yield "inner"

    @pytest.fixture
    def outer_resource(inner_resource):
        _attempts["n"] += 1
        if _attempts["n"] == 1:
            raise RuntimeError("simulated flaky fixture failure")
        yield "outer"

    def test_uses_flaky_fixture(outer_resource):
        assert outer_resource == "outer"
    '''
)


@allure.epic("Framework")
@allure.feature("Rerun policy: fixture-level failures")
class TestRerunAfterFixtureFailure:
    @allure.story("The second attempt runs and passes instead of erroring out")
    @pytest.mark.regression
    def test_fixture_failure_reruns_cleanly(self, tmp_path):
        # Run in a throw-away rootdir so this repo's pytest.ini / conftest.py play
        # no part — the behaviour under test belongs to pytest + rerunfailures.
        #
        # The empty ini is what makes that true: ``tmp_path`` lives INSIDE the
        # repo (conftest points PYTEST_DEBUG_TEMPROOT at ``.pytest-tmp``), so
        # without an inifile of its own the subprocess resolves rootdir back to
        # this repo and inherits every flag in our ``addopts``.
        (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
        (tmp_path / "test_flaky_fixture.py").write_text(
            _FLAKY_FIXTURE_MODULE, encoding="utf-8"
        )
        env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
        result = subprocess.run(
            [
                sys.executable, "-m", "pytest", "test_flaky_fixture.py",
                "--reruns=1", "-p", "no:cacheprovider", "-p", "no:allure_pytest",
                "-q",
            ],
            cwd=tmp_path, capture_output=True, text=True, env=env, timeout=120,
        )
        combined = result.stdout + result.stderr
        assert "1 passed" in combined, (
            "a fixture-level failure did not recover on retry:\n" + combined
        )
        assert "1 rerun" in combined, "the retry never happened — is --reruns wired?"
        assert "assert not self._finalizers" not in combined, (
            "pytest-rerunfailures left stale finalizers on the failed fixture; "
            "the retry died inside pytest instead of reporting the real cause. "
            "Needs pytest-rerunfailures >= 16.2 (see pyproject.toml)."
        )
