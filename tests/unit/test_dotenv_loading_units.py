"""``.env`` reaches Settings through os.environ — NOT through ``env_file=``.

The distinction is the whole design and it is easy to "simplify" back into a
defect, so it is pinned here.

``pydantic-settings`` offers two ways to read a dotenv file:

* **Bind it to the model** (``env_file=".env"`` in ``SettingsConfigDict``).  That
  source hands the model EVERY key in the file, ignoring ``env_prefix`` — so a
  legitimate non-``FW_`` line (``TEST_PASSWORD``) arrives as an "extra input"
  and ``extra="forbid"`` raises ``ValidationError`` during collection.  The only
  way to keep that combination working is to weaken the model to
  ``extra="ignore"``, which also stops catching typos in constructor kwargs.

* **Load it into the process environment first** (``load_dotenv`` in
  ``tests/conftest.py``).  pydantic then reads the file through its ordinary ENV
  source, which DOES honour ``env_prefix`` — non-``FW_`` keys never reach the
  model, ``extra="forbid"`` survives untouched, and ``TEST_PASSWORD`` lands
  somewhere the credential gate can actually see it (it reads ``os.environ``,
  not the model).

The second is what this framework does.  Re-adding ``env_file=`` would force the
first, so these tests fail if anyone does.
"""
from __future__ import annotations

import os

import allure
import pytest
from dotenv import load_dotenv

from config.settings import Settings, assert_known_env_vars
from tests.conftest import _load_env_file


@allure.epic("Framework")
@allure.feature("Configuration sources")
class TestSettingsIsNotBoundToADotenvFile:
    @allure.story("The model declares no env_file")
    @pytest.mark.regression
    def test_no_env_file_binding(self):
        assert Settings.model_config.get("env_file") is None, (
            "Binding a dotenv file to the model bypasses env_prefix and forces "
            "extra='ignore'. Load it into os.environ from conftest instead."
        )

    @allure.story("The model stays strict about extra inputs")
    @pytest.mark.regression
    def test_extra_is_forbid(self):
        assert Settings.model_config.get("extra") == "forbid"

    @allure.story("A typo in constructor kwargs is still rejected")
    @pytest.mark.regression
    def test_kwarg_typo_rejected(self):
        # This is the one thing extra='forbid' actually guards (env-var typos
        # are caught by assert_known_env_vars instead) — so losing it would be
        # a silent downgrade.
        with pytest.raises(Exception) as excinfo:
            Settings(headles=True)
        assert "headles" in str(excinfo.value)


@allure.epic("Framework")
@allure.feature("Configuration sources")
class TestDotenvReachesSettingsThroughEnviron:
    """Exercises the real chain: file → load_dotenv → os.environ → Settings."""

    @staticmethod
    def _write_env(tmp_path, body: str):
        target = tmp_path / ".env"
        target.write_text(body, encoding="utf-8")
        return target

    @allure.story("FW_ keys from the file configure Settings")
    @pytest.mark.regression
    def test_prefixed_keys_apply(self, tmp_path, monkeypatch):
        # Same containment as its sibling below: ``load_dotenv`` writes into
        # ``os.environ`` and nothing takes it back out, so ``delenv`` BEFORE the
        # load was no protection — the load simply put the key back, and
        # FW_DEFAULT_TIMEOUT=7.5 leaked into every later test in the process.
        # Swapping the mapping for a copy contains the write; keeping a handle
        # to the real one lets the leak be asserted rather than assumed.
        real_environ = os.environ
        monkeypatch.setattr(os, "environ", dict(os.environ))
        env_file = self._write_env(tmp_path, "FW_DEFAULT_TIMEOUT=7.5\n")
        load_dotenv(env_file)
        assert Settings().default_timeout == 7.5
        assert "FW_DEFAULT_TIMEOUT" not in real_environ, (
            "load_dotenv wrote into the REAL process environment — a later test "
            "asserting a pristine Settings() default would fail for no visible reason"
        )

    @allure.story("A file saved with a BOM keeps its first variable")
    @pytest.mark.regression
    def test_bom_does_not_swallow_the_first_key(self, tmp_path, monkeypatch):
        monkeypatch.setattr(os, "environ", dict(os.environ))
        env_file = tmp_path / ".env"
        env_file.write_text("FW_DEFAULT_TIMEOUT=7.5\n", encoding="utf-8-sig")
        _load_env_file(env_file)
        assert Settings().default_timeout == 7.5

    @allure.story("A non-FW_ key in the file cannot break the model")
    @pytest.mark.regression
    def test_unprefixed_key_does_not_trip_forbid(self, tmp_path, monkeypatch):
        # The exact shape that crashed collection when the file was bound to the
        # model: a legitimate credential line living alongside the FW_ knobs.
        env_file = self._write_env(
            tmp_path, "TEST_PASSWORD=Pass123!\nSOME_OTHER_TOOL=x\n"
        )
        # ``load_dotenv`` defaults to override=False, so an ambient
        # TEST_PASSWORD wins and the assertion below would compare the SHELL's
        # value against the file's.  This passes today only because the shipped
        # .env happens to carry the same literal — the moment an adopter exports
        # their own password (the first thing README tells them to do) an
        # unrelated framework test turns red, blaming "the credential gate".
        # Contained the same way as its two siblings above, and for the same
        # reason: ``delenv`` BEFORE the load is no protection, because the load
        # writes the key straight back.  Without the swap this leaves both
        # TEST_PASSWORD and SOME_OTHER_TOOL in the real process environment.
        real_environ = os.environ
        monkeypatch.setattr(os, "environ", dict(os.environ))
        monkeypatch.delenv("TEST_PASSWORD", raising=False)
        load_dotenv(env_file)
        Settings()  # must not raise
        assert "SOME_OTHER_TOOL" not in real_environ, (
            "load_dotenv leaked a non-FW_ key into the REAL process environment"
        )
        assert os.environ["TEST_PASSWORD"] == "Pass123!", (
            "the credential gate reads os.environ, so the value has to land there"
        )

    @allure.story("An exported variable wins over the file")
    @pytest.mark.regression
    def test_real_export_is_not_shadowed(self, tmp_path, monkeypatch):
        # override=False: a CI secret must never be replaced by a stale local
        # copy of the file.
        monkeypatch.setenv("FW_DEFAULT_TIMEOUT", "9.0")
        env_file = self._write_env(tmp_path, "FW_DEFAULT_TIMEOUT=1.0\n")
        load_dotenv(env_file)
        assert Settings().default_timeout == 9.0


@allure.epic("Framework")
@allure.feature("Configuration sources")
class TestSweepCoversTheFileToo:
    @allure.story("A typo made in .env is caught, because the sweep runs after the load")
    @pytest.mark.regression
    def test_typo_from_file_is_caught(self, tmp_path, monkeypatch):
        # pydantic silently DROPS an unknown FW_-prefixed key, so without the
        # sweep the run would proceed on defaults and report green.
        #
        # ``load_dotenv`` writes straight into ``os.environ`` and nothing takes
        # it back out, so this test used to LEAVE ``FW_HEADLESSS`` set for every
        # later test in the process — including the ones that assert a bare
        # ``Settings()`` sees pristine defaults.  Swapping ``os.environ`` for a
        # plain copy contains both halves: ``load_dotenv`` writes into the copy
        # and ``assert_known_env_vars`` reads the same one, while the real
        # process environment is never touched and monkeypatch restores the
        # attribute at teardown.  (``monkeypatch`` was already requested here
        # but never used — the fixture was declared and the isolation was not.)
        # Hold a reference to the REAL mapping BEFORE swapping it out.  Asserting
        # on ``os.environ`` after the fact cannot pin this: the autouse fixture
        # ``_framework_tests_ignore_ambient_env`` strips every FW_* before each
        # framework test, so a separate "did it leak?" test passes whether or not
        # this isolation exists — measured, it survived deleting the very line it
        # claimed to pin.
        real_environ = os.environ
        monkeypatch.setattr(os, "environ", dict(os.environ))
        env_file = tmp_path / ".env"
        env_file.write_text("FW_HEADLESSS=true\n", encoding="utf-8")
        load_dotenv(env_file)
        with pytest.raises(RuntimeError, match="FW_HEADLESSS"):
            assert_known_env_vars()
        assert "FW_HEADLESSS" not in real_environ, (
            "load_dotenv wrote the typo into the REAL process environment — the "
            "os.environ swap above is what keeps it out of the rest of the session"
        )
