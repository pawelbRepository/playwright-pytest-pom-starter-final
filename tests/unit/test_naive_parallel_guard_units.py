"""Browser-free unit tests for the naive-parallel guard.

The guard warns when ``@destructive`` tests are selected under ``-n``, because
they mutate the one seeded customer / product set and race across workers — the
failures then read as flaky asserts with no hint of the cause.

It is pinned here because it previously had **no test at all** and was wrong in
both directions for months: silent in real parallel runs (the only place it
matters) and crying wolf about the whole suite whenever it did fire.  Both bugs
were invisible precisely because nothing asserted the behaviour.

Two traps are encoded below; each one alone is enough to make the guard useless:

1. ``config.option.numprocesses`` is ``None`` **inside a worker** — xdist strips
   ``-n`` from the workers' argv so they cannot spawn their own pools.  The count
   is in ``workerinput["workercount"]``.
2. The selection must be read AFTER pytest's own ``-k`` / ``-m`` deselection,
   which is why the guard lives in ``pytest_collection_finish`` and not in
   ``pytest_collection_modifyitems``.
"""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import allure
import pytest

from tests import conftest
from tests.conftest import _naive_parallel_racers, parallel_worker_count


class _FakeItem:
    """Minimal stand-in for a pytest Item: only markers are consulted."""

    def __init__(self, nodeid: str, *markers: str) -> None:
        self.nodeid = nodeid
        self._markers = set(markers)

    def get_closest_marker(self, name: str):
        return object() if name in self._markers else None


def _config(numprocesses=None, workerinput=None):
    cfg = SimpleNamespace(option=SimpleNamespace(numprocesses=numprocesses))
    if workerinput is not None:
        cfg.workerinput = workerinput
    return cfg


@allure.epic("Framework")
@allure.feature("Naive-parallel guard: worker count")
class TestParallelWorkerCount:
    @allure.story("Serial run: no -n anywhere")
    @pytest.mark.regression
    def test_serial_is_zero(self):
        assert parallel_worker_count(_config()) == 0

    @allure.story("Controller sees -n on its own option")
    @pytest.mark.regression
    @pytest.mark.parametrize("n", [2, 3, 16])
    def test_controller_reads_numprocesses(self, n):
        assert parallel_worker_count(_config(numprocesses=n)) == n

    @allure.story("A WORKER has numprocesses=None and must read workercount")
    @pytest.mark.regression
    def test_worker_reads_workercount(self):
        # This is the exact shape xdist hands a worker: -n has been stripped from
        # argv, so a guard asking option.numprocesses is blind in the very process
        # that runs the tests.
        cfg = _config(numprocesses=None, workerinput={"workerid": "gw0", "workercount": 3})
        assert parallel_worker_count(cfg) == 3

    @allure.story("Missing / malformed workercount degrades to 0, never raises")
    @pytest.mark.regression
    @pytest.mark.parametrize("wi", [{"workerid": "gw0"}, {"workerid": "gw0", "workercount": None}])
    def test_worker_without_count_is_zero(self, wi):
        assert parallel_worker_count(_config(workerinput=wi)) == 0


@allure.epic("Framework")
@allure.feature("Naive-parallel guard: racing selection")
class TestNaiveParallelRacers:
    @allure.story("Serial run never warns, however destructive the selection")
    @pytest.mark.regression
    def test_serial_never_races(self):
        items = [_FakeItem("t::a", "destructive"), _FakeItem("t::b", "destructive")]
        assert _naive_parallel_racers(_config(), items) == []

    @allure.story("-n 1 is not parallel — one worker cannot race itself")
    @pytest.mark.regression
    def test_single_worker_never_races(self):
        items = [_FakeItem("t::a", "destructive")]
        assert _naive_parallel_racers(_config(numprocesses=1), items) == []

    @allure.story("Destructive tests under -n are reported")
    @pytest.mark.regression
    def test_destructive_under_parallel_races(self):
        items = [_FakeItem("t::a", "destructive"), _FakeItem("t::b")]
        assert _naive_parallel_racers(_config(numprocesses=2), items) == ["t::a"]

    @allure.story("parallel_safe opts a destructive test out")
    @pytest.mark.regression
    def test_parallel_safe_opts_out(self):
        items = [_FakeItem("t::a", "destructive", "parallel_safe")]
        assert _naive_parallel_racers(_config(numprocesses=2), items) == []

    @allure.story("A `not destructive` phase-2 selection is silent")
    @pytest.mark.regression
    def test_phase_two_selection_is_silent(self):
        # The recommended parallel command must never warn — a guard that fires on
        # the very command it recommends is noise, and noise gets filtered out.
        items = [_FakeItem("t::a"), _FakeItem("t::b")]
        assert _naive_parallel_racers(_config(numprocesses=8), items) == []

    @allure.story("The count comes from the FINAL selection, not the whole suite")
    @pytest.mark.regression
    def test_counts_only_the_given_items(self):
        # pytest_collection_finish is handed session.items, i.e. post -k/-m
        # deselection.  Reading the pre-deselection list is what made the old
        # guard report all 22 destructive tests for a 4-test `-k checkout` run.
        selection = [_FakeItem(f"t::{i}", "destructive") for i in range(4)]
        assert len(_naive_parallel_racers(_config(numprocesses=3), selection)) == 4

    @allure.story("A worker reaches the same verdict as the controller")
    @pytest.mark.regression
    def test_worker_and_controller_agree(self):
        items = [_FakeItem("t::a", "destructive")]
        controller = _naive_parallel_racers(_config(numprocesses=2), items)
        worker = _naive_parallel_racers(
            _config(workerinput={"workerid": "gw0", "workercount": 2}), items
        )
        assert controller == worker == ["t::a"]


@allure.epic("Framework")
@allure.feature("Naive-parallel guard: where and how often it speaks")
class TestGuardEmission:
    """The pure predicate above can be perfectly correct while the guard stays
    useless, because WHICH hook calls it decides whether it runs at all."""

    @staticmethod
    def _calls_in(fn: ast.FunctionDef) -> set[str]:
        return {
            n.func.id for n in ast.walk(fn)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        }

    @allure.story("The guard hangs off collection_finish, never off modifyitems")
    @pytest.mark.regression
    def test_hook_placement(self):
        # modifyitems runs BEFORE -k/-m deselection and, under xdist, never on the
        # controller.  Both properties are invisible to a unit call, so the wiring
        # is asserted structurally instead.
        tree = ast.parse(Path(conftest.__file__).read_text(encoding="utf-8"))
        fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        assert "pytest_collection_finish" in fns, "the guard's hook disappeared"
        assert "_naive_parallel_racers" in self._calls_in(fns["pytest_collection_finish"])
        assert "_naive_parallel_racers" not in self._calls_in(
            fns["pytest_collection_modifyitems"]
        ), "guard moved back to the hook where it was silent under xdist"

    @allure.story("gw0 speaks for the pool — the message is not repeated N times")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "worker_input,expected",
        [
            (None, True),                                         # serial / collect-only
            ({"workerid": "gw0", "workercount": 3}, True),         # the elected speaker
            ({"workerid": "gw1", "workercount": 3}, False),        # stays quiet
            ({"workerid": "gw2", "workercount": 3}, False),
        ],
    )
    def test_only_one_process_warns(self, worker_input, expected, recwarn):
        cfg = _config(
            numprocesses=3 if worker_input is None else None, workerinput=worker_input
        )
        session = SimpleNamespace(config=cfg, items=[_FakeItem("t::a", "destructive")])
        conftest.pytest_collection_finish(session)
        warned = any("WILL race" in str(w.message) for w in recwarn)
        assert warned is expected
