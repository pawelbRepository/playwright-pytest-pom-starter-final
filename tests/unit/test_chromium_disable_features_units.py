"""`--disable-features` must EXTEND Playwright's list, never replace it.

`--disable-features` is a single switch carrying a comma-separated list, and the
LAST occurrence wins. Playwright emits its own list first and appends the
caller's `args` after it, so a framework that passes a bare list of its own
REPLACES everything Playwright disables for test stability.

Measured on the renderer's resolved switch (the browser process shows both
occurrences; the renderer shows what took effect):

    without our argument -> 16 features   (Playwright's full list)
    with a 4-entry ours  ->  5 features   (our 4 + PaintHolding)

(That measurement is historical: `_FW_DISABLED_FEATURES` carried four entries
when it was taken and carries three now.  The ratio is the point, not the
arithmetic.)

so 14 of 16 came back ON, including `AvoidUnnecessaryBeforeUnloadCheckSync`
(hanging navigations), `DestroyProfileOnBrowserClose` (which the
`FW_USE_BROWSER_PROFILE` mechanism depends on) and `HttpsUpgrades`.

This module exists because that measurement is easy to get wrong, and it was got
wrong once: a spot-check that looked only at `PaintHolding` — which survives for
renderer-specific reasons — and at `Translate`, which appears in BOTH lists,
"proved" the lists merge, and the fix was reverted on that basis. The two
survivors are exactly the two that make a careless check look benign.

The fix re-declares Playwright's list, which buys a copy that goes stale on a
version bump. This module is the interest payment: it diffs the constant against
the installed driver, so a bump that moves the list fails a three-second
browser-free run instead of silently restoring the original bug.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

import allure
import pytest

import playwright
from infrastructure.browser_manager import (
    _CHROMIUM_DIALOG_ARGS,
    _FW_DISABLED_FEATURES,
    _PLAYWRIGHT_DISABLED_FEATURES,
)

# The framework's own suppressions, SPELLED OUT rather than imported.
#
# This literal is the whole point of the guard.  Parametrising over
# ``_FW_DISABLED_FEATURES`` — the constant under test — made the check
# tautological: mutating it could not fail, it could only change how many cases
# ran.  Measured on this tree: dropping one entry left 392 passed (down from
# 393) and rc=0; emptying the tuple left 390 passed, 1 skipped and rc=0.  The
# same mutation against ``_PLAYWRIGHT_DISABLED_FEATURES``, which IS compared to
# something independent, went red — so the harness was fine, the guard was not.
#
# Editing this list is therefore a deliberate two-file act, which is exactly the
# friction a suppression that hides browser UI should carry.
_EXPECTED_FW_FEATURES: tuple[str, ...] = (
    "AutofillServerCommunication",
    "PasswordLeakDetection",
    "AutofillEnableAccountWalletStorage",
)

# The ASSIGNMENT, not the bare name.  ``disabledFeatures`` occurs three times in
# 1.62's ``coreBundle.js``: the hoisted ``var disabledFeatures, chromiumSwitches;``,
# this assignment, and ``disabledFeatures.join(",")``.  Anchoring on the name and
# taking the next ``[`` reads from the FIRST of those and lands on whatever array
# comes next — correct today only because nothing bracketed happens to sit in the
# 186 characters in between.  ``(...) =>`` covers the arrow spelling 1.55 used.
_ASSIGNMENT = re.compile(r"\bdisabledFeatures\s*=\s*(?:\([^()]*\)\s*=>\s*)?\[")


class _DriverParse(NamedTuple):
    """The driver's list, plus why it must not be trusted when it must not be.

    ``problem`` is empty ONLY when a single unambiguous assignment was found and
    read.  Anything else — no candidate on disk, no assignment, or more than one
    assignment — fills it, and the caller fails rather than skipping.  The
    previous shape returned a bare ``[]`` for every one of those, which is why a
    mis-located slice could not be told apart from a healthy parse.
    """

    features: tuple[str, ...]
    problem: str


_DRIVER_LIB = Path(playwright.__file__).parent / "driver" / "package" / "lib"

# The driver moves this list between layouts, and NOT in one direction: 1.62
# (the declared floor) bundles it into ``coreBundle.js``, while 1.55 shipped it
# unbundled at ``server/chromium/chromiumSwitches.js``.  Both are therefore
# tried.  This is not speculative generality — it is two measured data points
# showing the layout flips, and the cost is three lines against a guard that
# otherwise reports "cannot read" on a perfectly ordinary install.
_DRIVER_CANDIDATES: tuple[Path, ...] = (
    _DRIVER_LIB / "coreBundle.js",
    _DRIVER_LIB / "server" / "chromium" / "chromiumSwitches.js",
)

# One list entry, on its own line, with no condition attached:  ``"Name",``.
# Playwright ≤1.5x ended the list with a CONDITIONAL entry
# (``assistantMode ? "AutomationControlled" : ""``) that must not be re-declared,
# because it is off unless the caller opts into assistant mode.  1.62 no longer
# carries it — the trailing ``.filter(Boolean)`` is its only residue, and on this
# version the anchored read and a bare quoted-string sweep return the same 16
# names.  The anchor is kept anyway: it costs nothing and that shape can come
# back, whereas a bare sweep would silently absorb it.
_PLAIN_ENTRY = re.compile(r'^"([A-Za-z][A-Za-z0-9_]*)",?$')


def _driver_disabled_features(
    candidates: "Sequence[Path]" = _DRIVER_CANDIDATES,
) -> _DriverParse:
    """The unconditional `disabledFeatures` the installed Playwright passes to Chromium.

    Read from the shipped driver rather than hardcoded a second time, so this
    tracks the installed version instead of the one current when it was written.

    ``candidates`` is a parameter so the pins can feed real files on disk instead
    of monkeypatching — the seam is the file list, which is also the only thing
    that varies between driver layouts.

    Never returns a quiet empty list.  Every way of not knowing fills
    ``problem``, because the caller must be able to tell "Playwright disables
    nothing" apart from "this module can no longer find the list", and the old
    shape returned ``[]`` for both.
    """
    tried: list[str] = []
    for path in candidates:
        if not path.exists():
            tried.append(f"{path}: not installed")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        sites = list(_ASSIGNMENT.finditer(text))
        if not sites:
            tried.append(f"{path}: no `disabledFeatures = [` assignment in it")
            continue
        if len(sites) > 1:
            return _DriverParse(
                (),
                f"{path}: {len(sites)} `disabledFeatures = [` assignments — "
                "cannot tell which one Chromium is launched with",
            )
        open_at = sites[0].end() - 1
        depth, close_at = 0, -1
        for i in range(open_at, len(text)):
            if text[i] == "[":
                depth += 1
            elif text[i] == "]":
                depth -= 1
                if depth == 0:
                    close_at = i
                    break
        if close_at == -1:
            return _DriverParse((), f"{path}: the assignment's `[` is never closed")
        found = tuple(
            m.group(1)
            for line in text[open_at + 1 : close_at].splitlines()
            if (m := _PLAIN_ENTRY.match(line.strip()))
        )
        if found:
            return _DriverParse(found, "")
        tried.append(f"{path}: the assignment's list held no plain string entries")
    return _DriverParse((), " | ".join(tried))


@allure.epic("Framework")
@allure.feature("Reading the driver's disabledFeatures list")
class TestDriverListParse:
    """Pins the LOCATOR, which is what actually failed.

    The previous design cross-checked two parses of the same slice against each
    other.  Both found the slice the same way, so a wrong slice was read wrong
    twice and they agreed — the guard could pass on the wrong array entirely.
    These feed real files to the real parser instead.
    """

    @staticmethod
    def _fake_driver(tmp_path, body: str, name: str = "coreBundle.js") -> Path:
        """A file shaped like the region the real bundle keeps this list in."""
        path = tmp_path / name
        path.write_text(
            "// esbuild banner\n"
            "var disabledFeatures, chromiumSwitches;\n"
            "__esm({\n"
            + body
            + "\n  chromiumSwitches = (options) => [\n"
            '    "--disable-field-trial-config",\n'
            '    "--disable-background-networking",\n'
            "  ];\n});\n",
            encoding="utf-8",
        )
        return path

    _REAL_LIST = (
        "  disabledFeatures = [\n"
        '    "AlphaFeature",\n'
        "    // a comment between entries\n"
        '    "BetaFeature",\n'
        '    "GammaFeature",\n'
        "  ].filter(Boolean);\n"
    )

    @allure.story("A plain list parses completely")
    @pytest.mark.regression
    def test_plain_list_parses_completely(self, tmp_path):
        # The CONTROL, and load-bearing: without it a parser that reported a
        # problem for everything would satisfy every negative case below.
        parsed = _driver_disabled_features([self._fake_driver(tmp_path, self._REAL_LIST)])
        assert parsed.problem == ""
        assert parsed.features == ("AlphaFeature", "BetaFeature", "GammaFeature")

    @allure.story("A decoy array before the assignment is NOT read")
    @pytest.mark.regression
    def test_decoy_array_before_the_assignment_is_not_read(self, tmp_path):
        # This is the defect, reproduced.  Anchoring on the bare NAME matched the
        # hoisted `var disabledFeatures, ...` and then took the next `[`, which is
        # the decoy.  Both old parses did that, so both returned the decoy and the
        # cross-check agreed while the real list went unexamined.
        body = '  var kRendererOnly = [ "DecoyFeature" ];\n' + self._REAL_LIST
        parsed = _driver_disabled_features([self._fake_driver(tmp_path, body)])
        assert parsed.features == ("AlphaFeature", "BetaFeature", "GammaFeature"), (
            "the parser read an array that is not disabledFeatures"
        )

    @allure.story("Two assignments are ambiguous, and ambiguity must be reported")
    @pytest.mark.regression
    def test_two_assignments_are_ambiguous(self, tmp_path):
        # A spread refactor upstream (`disabledFeatures = [...base, ...extra]`
        # written as two statements) must not be silently resolved by picking one.
        body = self._REAL_LIST + '  disabledFeatures = [ "OtherFeature" ];\n'
        parsed = _driver_disabled_features([self._fake_driver(tmp_path, body)])
        assert not parsed.features
        assert "2 `disabledFeatures = [` assignments" in parsed.problem

    @allure.story("The arrow-function spelling still parses")
    @pytest.mark.regression
    def test_arrow_function_spelling(self, tmp_path):
        # 1.55 shipped `disabledFeatures = (assistantMode) => [`.  The declared
        # floor is 1.62, but the candidate list still covers the older layout, so
        # the regex must too.
        body = (
            "  disabledFeatures = (assistantMode) => [\n"
            '    "AlphaFeature",\n'
            '    "BetaFeature",\n'
            "  ];\n"
        )
        parsed = _driver_disabled_features([self._fake_driver(tmp_path, body)])
        assert parsed.problem == ""
        assert parsed.features == ("AlphaFeature", "BetaFeature")

    @allure.story("A renamed list is reported, never returned empty and quiet")
    @pytest.mark.regression
    def test_no_assignment_at_all_is_reported(self, tmp_path):
        body = '  somethingElse = [ "AlphaFeature" ];\n'
        parsed = _driver_disabled_features([self._fake_driver(tmp_path, body)])
        assert not parsed.features
        assert "no `disabledFeatures = [` assignment" in parsed.problem

    @allure.story("A candidate that is not installed is reported by NAME")
    @pytest.mark.regression
    def test_missing_files_are_reported(self, tmp_path):
        parsed = _driver_disabled_features([tmp_path / "nowhere.js"])
        assert not parsed.features
        assert "not installed" in parsed.problem
        assert "nowhere.js" in parsed.problem


@allure.epic("Framework")
@allure.feature("Chromium launch args: --disable-features")
class TestDisableFeaturesExtendsPlaywright:
    @allure.story("Exactly one --disable-features switch is emitted")
    @pytest.mark.regression
    def test_single_switch(self):
        # Two would be worse than one: Chromium keeps only the last, so which
        # one wins would depend on tuple order rather than intent.
        switches = [a for a in _CHROMIUM_DIALOG_ARGS if a.startswith("--disable-features=")]
        assert len(switches) == 1, f"expected exactly one, got {switches}"

    @allure.story("The framework's own suppression list is exactly what we declared")
    @pytest.mark.regression
    def test_framework_feature_list_matches_the_declaration(self):
        # Equality, not containment, and against a LITERAL: an added entry is as
        # much a change as a removed one, and a silently longer --disable-features
        # switch is how browser behaviour drifts away from what CI observed.
        assert _FW_DISABLED_FEATURES == _EXPECTED_FW_FEATURES, (
            "the framework's own --disable-features list changed.\n"
            f"  declared here: {_EXPECTED_FW_FEATURES}\n"
            f"  in browser_manager: {_FW_DISABLED_FEATURES}\n"
            "If the change is intended, update _EXPECTED_FW_FEATURES too — the "
            "duplication is the guard."
        )

    @allure.story("Our own suppressions survive into the emitted switch")
    @pytest.mark.regression
    @pytest.mark.parametrize("feature", _EXPECTED_FW_FEATURES)
    def test_framework_features_present(self, feature):
        # Parametrised over the LITERAL, so an entry deleted from the production
        # constant fails here instead of quietly removing a case.
        (switch,) = [a for a in _CHROMIUM_DIALOG_ARGS if a.startswith("--disable-features=")]
        assert feature in switch.split("=", 1)[1].split(",")

    @allure.story("Playwright's stability list is carried through, not dropped")
    @pytest.mark.regression
    def test_playwright_features_present(self):
        (switch,) = [a for a in _CHROMIUM_DIALOG_ARGS if a.startswith("--disable-features=")]
        emitted = set(switch.split("=", 1)[1].split(","))
        missing = [f for f in _PLAYWRIGHT_DISABLED_FEATURES if f not in emitted]
        assert not missing, f"dropped from the emitted switch: {missing}"

    @allure.story("The pinned copy still covers the INSTALLED driver's list")
    @pytest.mark.regression
    def test_pinned_copy_covers_installed_driver(self):
        parsed = _driver_disabled_features()
        # NOT pytest.skip.  An unreadable driver is the one state in which this
        # module cannot do its job, and skipping there is how the constant lost
        # ``AcceptCHFrame`` unnoticed: the guard went quiet, the suite stayed
        # green, and the feature came back ON for every Chromium run.  A guard
        # that cannot check must fail, not fall silent.
        assert not parsed.problem, (
            "Could not read disabledFeatures from the installed driver:\n"
            f"  {parsed.problem}\n"
            "Candidate layouts:\n"
            + "\n".join(f"  {p}  (exists={p.exists()})" for p in _DRIVER_CANDIDATES)
            + "\nThe driver moved or changed shape again.  Re-derive the list by "
            "hand, update _PLAYWRIGHT_DISABLED_FEATURES, and add the new layout to "
            "_DRIVER_CANDIDATES.  Do NOT convert this back into a skip."
        )

        # There is no second parse here any more, and that is the fix rather than a
        # loss of coverage.  A cross-check used to compare this read against an
        # independent quoted-string sweep of the same slice, but both located the
        # slice the same way -- so a MIS-LOCATED slice was read identically wrong
        # twice and the two agreed.  Anchoring on the ASSIGNMENT removes the
        # failure mode instead of adding a second observer of it, and refusing to
        # answer when a file offers more than one assignment removes the guessing.
        # The shapes that used to be caught by disagreement are caught at the
        # source now: a reformat that breaks the line anchor yields no entries and
        # fills ``problem``; a spread or a second definition yields more than one
        # assignment and fills ``problem``.  ``TestDriverListParse`` pins each.
        pinned, installed = set(_PLAYWRIGHT_DISABLED_FEATURES), set(parsed.features)
        # COVERAGE, not equality.  Ours is emitted last and therefore REPLACES
        # Playwright's, so the property that keeps the browser stable is
        # "everything the installed driver disables is also in ours".  The
        # declared range is open at the top (``<2.0``), so a later Playwright
        # that stops disabling something would leave a harmless extra here —
        # Chromium ignores feature names it does not know.  Equality would turn
        # that into a failure and make the guard satisfiable on exactly one
        # version.  Like the pytest-rerunfailures guard, this asserts BEHAVIOUR
        # (what the installed driver actually does) rather than a version number.
        missing = sorted(installed - pinned)
        assert not missing, (
            "infrastructure/browser_manager.py::_PLAYWRIGHT_DISABLED_FEATURES no "
            "longer covers the installed Playwright driver.\n"
            f"  Playwright disables but we do NOT re-declare: {missing}\n"
            f"  (extras we carry that it no longer lists, harmless: {sorted(pinned - installed)})\n"
            "Chromium keeps only the LAST --disable-features, so every name in "
            "the first list is silently re-enabled for every run.\n"
            "If that list looks like a whole Playwright generation, check the "
            "installed version against the floor in pyproject.toml — the constant "
            "is sourced from 1.62 and an OLDER install will differ here."
        )
