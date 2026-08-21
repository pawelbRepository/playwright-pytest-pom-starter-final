"""Unit tests for config.settings.assert_known_env_vars.

Browser-free — pin the fail-fast sweep that closes the pydantic env-source
gap (unknown FW_-prefixed keys are silently dropped, never rejected).
"""
import allure
import pytest

from config.settings import Settings, assert_known_env_vars


@allure.epic("Framework")
@allure.feature("FW_* env-var typo sweep")
class TestAssertKnownEnvVars:
    @pytest.mark.regression
    def test_clean_environment_passes(self, monkeypatch):
        # Drop every FW_* var, then the sweep must be a no-op.
        import os
        for key in [k for k in os.environ if k.upper().startswith("FW_")]:
            monkeypatch.delenv(key, raising=False)
        assert_known_env_vars()  # must not raise

    @pytest.mark.regression
    def test_known_var_passes(self, monkeypatch):
        monkeypatch.setenv("FW_HEADLESS", "true")
        assert_known_env_vars()  # must not raise

    @pytest.mark.regression
    def test_typoed_var_fails_fast_naming_the_offender(self, monkeypatch):
        monkeypatch.setenv("FW_BROWSEER", "chromium")  # the canonical typo
        with pytest.raises(RuntimeError, match="FW_BROWSEER"):
            assert_known_env_vars()

    @pytest.mark.regression
    def test_multiple_offenders_all_named(self, monkeypatch):
        monkeypatch.setenv("FW_BROWSEER", "chromium")
        monkeypatch.setenv("FW_HEDLESS", "true")
        with pytest.raises(RuntimeError) as exc:
            assert_known_env_vars()
        assert "FW_BROWSEER" in str(exc.value)
        assert "FW_HEDLESS" in str(exc.value)

    @pytest.mark.regression
    def test_non_fw_vars_are_ignored(self, monkeypatch):
        monkeypatch.setenv("TEST_PASSWORD", "Pass123!")
        monkeypatch.setenv("SOME_UNRELATED_VAR", "x")
        assert_known_env_vars()  # only the FW_ family is swept

    @pytest.mark.regression
    def test_every_settings_field_alias_is_known(self, monkeypatch):
        # The sweep's 'known' set must cover the real alias of every field —
        # otherwise a LEGITIMATE var would be rejected.
        for name in Settings.model_fields:
            monkeypatch.setenv(f"FW_{name.upper()}", "")
        # values are empty strings — we only care that no name is flagged
        try:
            assert_known_env_vars()
        finally:
            for name in Settings.model_fields:
                monkeypatch.delenv(f"FW_{name.upper()}", raising=False)
