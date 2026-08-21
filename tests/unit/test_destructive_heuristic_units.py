"""Browser-free unit tests of the destructive-marker name heuristic.

The collection hook warns when a test's NAME suggests mutation but it lacks
``@pytest.mark.destructive`` (INTENTIONAL_DECISIONS.shared.md "Destructive-marker name
heuristic"). The heuristic (``_looks_destructive`` in ``tests/conftest.py``) had
no durable self-check; these pin its verb matching, word-boundary
handling and read-only exclusions.

``_looks_destructive`` lives in the session conftest, which pytest has already
imported as a plugin by the time any test runs, so nothing here re-executes its
import-time side effects: ``from tests import conftest`` returns the cached
module, and ``_conftest()`` finds the same object by scanning ``sys.modules``.

Both routes are present on purpose.  The plain import is the readable one and
is what the hook-level tests below call through.  The scan is the resilient
one: pytest keys a conftest by a name that depends on rootdir and import mode,
so the module is not reliably reachable as ``tests.conftest`` from every
invocation — matching on the ATTRIBUTE instead finds the live object whatever
it was registered as.  If the two ever disagreed, the tests would be pinning a
module nobody runs, which is the failure this belt-and-braces pair avoids.
"""
from __future__ import annotations

import sys

import allure
import pytest
from pathlib import Path

from tests import conftest

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _conftest():
    for name, mod in list(sys.modules.items()):
        if name.rsplit(".", 1)[-1] == "conftest" and hasattr(mod, "_looks_destructive"):
            return mod
    raise RuntimeError("tests/conftest.py is not loaded — cannot reach _looks_destructive")


_looks_destructive = _conftest()._looks_destructive
_needs_destructive_marker = _conftest()._needs_destructive_marker


@allure.epic("Framework")
@allure.feature("Destructive-marker heuristic")
# This module's param ids and method names deliberately contain mutation verbs
# to exercise the heuristic.  It used to need ``@pytest.mark.parallel_safe`` so
# the heuristic would not flag ITSELF — a marker that was simply untrue here.
# ``_needs_destructive_marker`` now skips ``framework`` tests, so the workaround
# is gone; its absence is part of what TestNeedsDestructiveMarker pins.
class TestLooksDestructive:
    @allure.story("A mutation verb in the test name flags it as destructive")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", [
        "test_create_model", "test_delete_widget", "test_submit_invite",
        "test_update_field", "test_toggle_flag", "test_remove_member",
        "test_add_related_model", "test_edit_dashboard", "test_apply_filter_change",
    ])
    def test_mutation_verbs_flag(self, name):
        assert _looks_destructive(name) is True

    @allure.story("A read-only name carries no mutation verb")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", [
        "test_list_models", "test_view_dashboard", "test_navigation",
        "test_paginate_issues_next_then_previous", "test_filter_narrows_grid",
        "test_open_widget",
    ])
    def test_read_only_names_do_not_flag(self, name):
        assert _looks_destructive(name) is False

    @allure.story("The verb must sit on a word boundary — no substring false positives")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", [
        "test_addendum_rendered",   # 'add' inside 'addendum' — not a boundary
        "test_created_column",      # wait: 'created' IS a listed verb → see note
    ])
    def test_word_boundary(self, name):
        # 'addendum' must NOT match (no _ / end after 'add'); 'created_column'
        # DOES match because 'created' is an explicit verb bounded by '_'.
        expected = name == "test_created_column"
        assert _looks_destructive(name) is expected

    @allure.story("A read-only exclusion cancels an otherwise-matching verb")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", [
        "test_create_rejected",              # 'create' matches, 'rejected' excludes
        "test_submit_expecting_failure",     # 'submit' matches, 'expecting_failure' excludes
        "test_cannot_delete_locked_model",   # 'delete' matches, 'cannot' excludes
        "test_remove_blocked_from_queue",    # 'remove' matches, 'blocked_from' excludes
    ])
    def test_read_only_exclusions_cancel_the_verb(self, name):
        assert _looks_destructive(name) is False


class _FakeItem:
    """Minimal stand-in for a pytest Item: only name and markers are consulted."""

    def __init__(self, name: str, *markers: str) -> None:
        self.name = name
        self._markers = set(markers)

    def get_closest_marker(self, marker: str):
        return object() if marker in self._markers else None


@allure.epic("Framework")
@allure.feature("Destructive-marker heuristic")
class TestNeedsDestructiveMarker:
    """The name heuristic is only half the decision; the marker set is the rest.

    The warning exists to catch a test that would race on shared SUT state under
    ``-n``.  A test that never reaches a SUT cannot take part in that race, so
    the mutation verbs in its name are noise.
    """

    @allure.story("An unmarked e2e test with a mutation verb is still flagged")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", [
        "test_create_model", "test_delete_widget", "test_toggle_flag",
    ])
    def test_unmarked_sut_test_is_flagged(self, name):
        assert _needs_destructive_marker(_FakeItem(name)) is True

    @allure.story("Either opt-out marker silences it")
    @pytest.mark.regression
    @pytest.mark.parametrize("marker", ["destructive", "parallel_safe"])
    def test_declared_markers_silence_it(self, marker):
        assert _needs_destructive_marker(_FakeItem("test_create_model", marker)) is False

    @allure.story("A browser-free framework test is never flagged, whatever its name")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", [
        # Real names from this suite that the heuristic used to flag, forcing a
        # rename each time.
        "test_session_override_survives",
        "test_prefixed_keys_apply",
        "test_word_survives_both_modes",
        # …and the verbs at their most blatant, to show the marker decides.
        "test_create_delete_update_everything",
    ])
    def test_framework_tests_are_exempt(self, name):
        assert _looks_destructive(name) is True, "precondition: the NAME does match"
        assert _needs_destructive_marker(_FakeItem(name, "framework")) is False, (
            "a browser-free test cannot race on seeded SUT state"
        )

    @allure.story("A read-only e2e name is left alone")
    @pytest.mark.regression
    def test_read_only_name_not_flagged(self):
        assert _needs_destructive_marker(_FakeItem("test_catalog_lists_products")) is False


@allure.epic("Framework")
@allure.feature("Collection-hook emissions are gated to one worker")
class TestCollectionEmissionsAreGated:
    """Under xdist ``pytest_collection_modifyitems`` runs in EVERY worker.

    All three of its user-facing emissions are therefore gated to
    controller-or-``gw0``, because without a gate every worker emits.

    What that actually buys, measured on this repo with four bait tests and a
    REAL ``-n 4`` run (not ``--collect-only``, which never reaches a worker):

    ======================  =========  =====================
    run                     payload    warnings summary
    ======================  =========  =====================
    gated,   ``-n 4``       1 block    ``1 warning``
    ungated, ``-n 4``       1 block    ``4 warnings``
    ======================  =========  =====================

    So the PAYLOAD is deduplicated by pytest either way — it groups identical
    warnings and prints the block once, listing every nodeid.  The COUNT is not:
    ungated, the console tallies one typo as four warnings.  That tally is the
    whole of what the gate buys, and it is worth stating plainly because THREE
    earlier versions of this comment were wrong: the first claimed the payload
    printed four times, the second claimed the console was unaffected, the third
    claimed the per-worker log files each carried a copy.  They do not —
    ``warnings.warn`` never routes through ``logging``, so this payload reaches
    no log file at all, on any worker.  The table is what the measurement says;
    everything beyond the table has been wrong once already.

    Pinned because the gate is easy to 'simplify' away.
    Gating on "not a worker" would be the opposite bug: under xdist the
    controller never reaches this hook at all, so the message would vanish from
    exactly the runs where a shrinking count is hardest to notice.
    """

    @staticmethod
    def _item(name: str):
        """A fake item with the ``nodeid`` the warning's message interpolates."""
        item = _FakeItem(name)
        # The hook interpolates ``nodeid`` into the warning and may attach a
        # deselection marker; the shared _FakeItem models neither, and is left
        # alone because its own tests do not need them.
        item.nodeid = f"tests/e2e/test_x.py::{name}"
        item.add_marker = lambda *_a, **_k: None
        return item

    @staticmethod
    def _worker_config(workerid: str):
        from types import SimpleNamespace
        cfg = SimpleNamespace(
            option=SimpleNamespace(collectonly=False, numprocesses=2, markexpr=""),
            invocation_params=SimpleNamespace(dir=_REPO_ROOT, args=()),
            getoption=lambda name, default=None: {"-m": "", "-k": "",
                                                  "--env": "shopmock_v2"}.get(name, default),
            hook=SimpleNamespace(pytest_deselected=lambda **kw: None),
        )
        cfg.args = ["tests"]
        if workerid is not None:
            cfg.workerinput = {"workerid": workerid, "workercount": 2}
        return cfg

    @allure.story("A non-gw0 worker emits nothing")
    @pytest.mark.regression
    @pytest.mark.parametrize("workerid", ["gw1", "gw3"])
    def test_secondary_worker_is_silent(self, workerid, recwarn, caplog):
        items = [self._item("test_create_thing")]
        conftest.pytest_collection_modifyitems(self._worker_config(workerid), items)
        assert [w for w in recwarn if issubclass(w.category, UserWarning)] == [], (
            "a secondary worker repeated the destructive-marker warning — "
            "ungated, -n 4 tallies one typo as four warnings and each "
            "worker logs its own copy"
        )

    @allure.story("gw0 and the serial controller DO emit")
    @pytest.mark.regression
    @pytest.mark.parametrize("workerid", ["gw0", None])
    def test_primary_emits(self, workerid, recwarn):
        items = [self._item("test_create_thing")]
        conftest.pytest_collection_modifyitems(self._worker_config(workerid), items)
        assert [w for w in recwarn if issubclass(w.category, UserWarning)], (
            "gating swallowed the warning entirely — it must still be said once"
        )
