"""A persistent profile must not nag — and must not lose its session doing it.

With a throw-away profile the Chromium launch flags decide, and the "Save
password? / Save card?" bubbles never appear.  A PERSISTENT profile reads
``Default/Preferences`` instead, and those stored values win — so the bubbles
come back, cover the bottom of the page, and intercept clicks meant for what is
underneath.

The fix seeds ``_PROFILE_QUIET_PREFS`` into the profile before launch.  The
load-bearing part is that it **merges**: that same file holds the whole profile,
including the authenticated session the profile exists for, so a careless
``write_text(json.dumps(prefs))`` would silently log you out on every run — and
would look exactly like "the profile mechanism does not work".
"""
from __future__ import annotations

import json

import allure
import pytest

from infrastructure.browser_manager import _deep_merge, silence_profile_prompts

_QUIET_KEYS = [
    ("credentials_enable_service",),
    ("profile", "password_manager_enabled"),
    ("autofill", "credit_card_enabled"),
    ("autofill", "profile_enabled"),
    ("payments", "can_make_payment_enabled"),
    ("download", "prompt_for_download"),
]


def _read(profile_dir):
    return json.loads((profile_dir / "Default" / "Preferences").read_text(encoding="utf-8"))


def _get(data, path):
    for key in path:
        if not isinstance(data, dict) or key not in data:
            return "<missing>"
        data = data[key]
    return data


@allure.epic("Framework")
@allure.feature("Persistent profile: prompt silencing")
class TestSilenceProfilePrompts:
    @allure.story("A fresh profile gets every prompt preference turned off")
    @pytest.mark.regression
    @pytest.mark.parametrize("path", _QUIET_KEYS, ids=lambda p: ".".join(p))
    def test_fresh_profile_is_seeded(self, tmp_path, path):
        silence_profile_prompts(tmp_path)
        assert _get(_read(tmp_path), path) is False

    @allure.story("Existing profile state SURVIVES — including the session")
    @pytest.mark.regression
    def test_merges_instead_of_overwriting(self, tmp_path):
        prefs = tmp_path / "Default" / "Preferences"
        prefs.parent.mkdir(parents=True)
        prefs.write_text(
            json.dumps(
                {
                    "session": {"restore_on_startup": 4},
                    "profile": {"exit_type": "Normal", "name": "Person 1"},
                }
            ),
            encoding="utf-8",
        )

        silence_profile_prompts(tmp_path)

        data = _read(tmp_path)
        assert data["session"] == {"restore_on_startup": 4}, "top-level state was lost"
        assert data["profile"]["exit_type"] == "Normal", "sibling key in a merged dict was lost"
        assert data["profile"]["name"] == "Person 1"
        assert data["profile"]["password_manager_enabled"] is False

    @allure.story("Running twice is a no-op — no drift across runs")
    @pytest.mark.regression
    def test_idempotent(self, tmp_path):
        silence_profile_prompts(tmp_path)
        first = _read(tmp_path)
        silence_profile_prompts(tmp_path)
        assert _read(tmp_path) == first

    @allure.story("A Preferences file we cannot use is left alone, not clobbered")
    @pytest.mark.regression
    @pytest.mark.parametrize("raw", ["{not json", "null", "[]", '"x"', "3"])
    def test_unusable_file_is_left_untouched(self, tmp_path, raw):
        # Better a bubble than a wiped profile: the prompt is a convenience, the
        # profile is the authenticated session.
        #
        # Two branches, one contract.  Only ``{not json`` reaches the
        # ``except (OSError, ValueError)``; the other four PARSE perfectly well
        # and land on the ``isinstance(existing, dict)`` shape guard instead —
        # the branch that had no case of its own, so deleting it left the suite
        # green while ``_deep_merge`` was handed a list or a bare string and
        # raised TypeError out of the ``context`` fixture (measured: "'NoneType'
        # object does not support item assignment").
        # Compared as BYTES: a re-serialised file could come back equal to a
        # whitespace-blind read and still have lost the session.
        prefs = tmp_path / "Default" / "Preferences"
        prefs.parent.mkdir(parents=True)
        prefs.write_bytes(raw.encode("utf-8"))

        silence_profile_prompts(tmp_path)  # must return, not raise

        assert prefs.read_bytes() == raw.encode("utf-8")


@allure.epic("Framework")
@allure.feature("Persistent profile: prompt silencing")
class TestDeepMerge:
    @allure.story("Nested dicts merge; scalars are replaced")
    @pytest.mark.regression
    def test_nested_merge(self):
        base = {"a": {"keep": 1, "override": "old"}, "top": "old"}
        assert _deep_merge(base, {"a": {"override": "new"}, "top": "new"}) == {
            "a": {"keep": 1, "override": "new"},
            "top": "new",
        }

    @allure.story("A dict never silently replaces a scalar's siblings")
    @pytest.mark.regression
    def test_scalar_to_dict_replaces(self):
        assert _deep_merge({"a": 1}, {"a": {"b": 2}}) == {"a": {"b": 2}}
