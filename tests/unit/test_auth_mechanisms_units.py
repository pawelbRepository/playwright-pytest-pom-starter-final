"""Browser-free unit tests for the SSO / client-certificate authentication knobs.

These pin the three mechanisms a corporate SUT needs when it does not have a
plain login form — a persistent browser profile, a client certificate, and an
injected ``storage_state`` — plus the browser-channel switch that lets the
browser read the operating system's certificate store.

Everything here is pure configuration shaping: no browser, no SUT.  The shapes
matter because Playwright is unforgiving about them (camelCase keys, mutually
exclusive certificate material), and a mistake surfaces deep inside a TLS
handshake rather than at startup.
"""
from __future__ import annotations

from pathlib import Path

import allure
import pytest

from config.settings import Settings
from core.types import Browser
from infrastructure.browser_manager import build_context_args, build_launch_args

# A genuinely absolute anchor on every OS — a POSIX-style "/repo" is only
# drive-RELATIVE on Windows, which would make the is_absolute() assertion below
# fail for the wrong reason.
_REPO = Path(__file__).resolve().parents[2]

# Derived from the model so a newly added bool is covered automatically.
_BOOLEAN_FIELDS = sorted(
    name for name, field in Settings.model_fields.items() if field.annotation is bool
)


@allure.epic("Framework")
@allure.feature("Authentication: browser channel")
class TestBrowserChannel:
    """``FW_BROWSER_CHANNEL`` picks a REAL browser, which is what gives the run
    access to the OS certificate store (how a Selenium rig authenticates)."""

    @allure.story("Default: real Chrome, because that is what users run")
    @pytest.mark.regression
    def test_default_is_real_chrome(self):
        # Deliberate trade: the default exercises the branded browser (and its OS
        # certificate store) rather than the bundled engine, at the cost of
        # REQUIRING Chrome on the machine.  A container or CI runner with only
        # `playwright install chromium` must set FW_BROWSER_CHANNEL=chromium.
        assert Settings().launch_channel() == "chrome"
        assert build_launch_args(Settings())["channel"] == "chrome"

    @allure.story("The bundled engine is still one setting away")
    @pytest.mark.regression
    def test_bundled_engine_remains_selectable(self):
        # The escape hatch CI depends on: no `channel` key at all means
        # Playwright uses its own download, which needs no system install.
        cfg = Settings(browser_channel="chromium")
        assert cfg.launch_channel() is None
        assert "channel" not in build_launch_args(cfg)

    @allure.story("Aliases for the bundled engine all resolve to None")
    @pytest.mark.regression
    @pytest.mark.parametrize("raw", ["", "chromium", "bundled", "none", "  CHROMIUM  "])
    def test_bundled_aliases(self, raw):
        assert Settings(browser_channel=raw).launch_channel() is None

    @allure.story("A real channel passes through, normalised")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "raw,expected",
        [("chrome", "chrome"), ("Chrome", "chrome"), ("msedge", "msedge"),
         (" chrome-beta ", "chrome-beta")],
    )
    def test_real_channel_passthrough(self, raw, expected):
        cfg = Settings(browser_channel=raw)
        assert cfg.launch_channel() == expected
        assert build_launch_args(cfg)["channel"] == expected

    @allure.story("Channel is Chromium-only — Firefox/WebKit have no such concept")
    @pytest.mark.regression
    @pytest.mark.parametrize("engine", [Browser.FIREFOX, Browser.WEBKIT])
    def test_channel_skipped_for_other_engines(self, engine):
        args = build_launch_args(Settings(browser=engine, browser_channel="chrome"))
        assert "channel" not in args


@allure.epic("Framework")
@allure.feature("Authentication: persistent browser profile")
class TestBrowserProfile:
    """The gate and the directory are SEPARATE knobs: switching the mechanism
    off must not lose where its profile lives."""

    @allure.story("Default: gate off, directory still configured")
    @pytest.mark.regression
    def test_defaults(self):
        cfg = Settings()
        assert cfg.use_browser_profile is False
        assert cfg.user_data_dir == ".browser-profile"
        assert cfg.profile_dir(_REPO) is None, "gate off must yield no profile"

    @allure.story("Gate off keeps the directory")
    @pytest.mark.regression
    # ``""`` is in this list because it lands on THIS gate's declared default,
    # which is False — not because empty spells "off".  ``TestEmptyBooleanGates``
    # in this file pins the general rule: an empty value is UNSET, so on a knob
    # declared True it disables nothing.
    @pytest.mark.parametrize("raw", [False, "false", "0", "no", "off", ""])
    def test_gate_off_keeps_directory(self, raw):
        cfg = Settings(use_browser_profile=raw)
        assert cfg.use_browser_profile is False
        assert cfg.user_data_dir == ".browser-profile", (
            "disabling the profile must not forget its location"
        )

    @allure.story("Relative directories resolve against the REPO ROOT, not the CWD")
    @pytest.mark.regression
    def test_relative_path_anchors_to_repo(self):
        got = Settings(use_browser_profile=True).profile_dir(_REPO)
        assert got == _REPO / ".browser-profile"
        assert got.is_absolute(), (
            "a CWD-relative profile would silently create a second, "
            "unauthenticated one when pytest is started from elsewhere"
        )

    @allure.story("An absolute directory is taken as given")
    @pytest.mark.regression
    def test_absolute_path_kept(self):
        abs_dir = str(Path("/var/profiles/ci").resolve())
        got = Settings(use_browser_profile=True, user_data_dir=abs_dir).profile_dir(_REPO)
        assert str(got) == abs_dir

    @allure.story("Under xdist each worker gets its OWN profile directory")
    @pytest.mark.regression
    @pytest.mark.parametrize("worker", ["gw0", "gw11"])
    def test_worker_suffix(self, worker):
        # A profile directory admits exactly ONE browser instance, so without
        # the suffix every xdist worker would collide on the same directory.
        got = Settings(use_browser_profile=True).profile_dir(_REPO, worker)
        assert got.name == f".browser-profile-{worker}"
        assert got.parent == _REPO

    @allure.story("No worker id (serial run) means no suffix")
    @pytest.mark.regression
    def test_no_suffix_when_serial(self):
        assert Settings(use_browser_profile=True).profile_dir(_REPO, "").name == ".browser-profile"

    @allure.story("Gate on without a directory fails fast")
    @pytest.mark.regression
    @pytest.mark.parametrize("blank", ["", "   "])
    def test_gate_on_without_a_directory_fails_fast(self, blank):
        # This used to return None — indistinguishable from "the gate is off" —
        # so the run built a throw-away context, every test met the login form,
        # and the mechanism looked broken rather than unconfigured.  A blank value
        # is the CI-template shape (an exported variable whose input was never
        # given), so it is reachable rather than theoretical.
        cfg = Settings(use_browser_profile=True, user_data_dir=blank)
        with pytest.raises(ValueError, match="FW_USER_DATA_DIR"):
            cfg.profile_dir(_REPO)


@allure.epic("Framework")
@allure.feature("Authentication: injected storage_state")
class TestStorageState:
    @allure.story("Default: off, with a ready path")
    @pytest.mark.regression
    def test_default_off(self):
        cfg = Settings()
        assert cfg.use_storage_state is False
        assert cfg.storage_state == "auth.json"
        assert "storage_state" not in build_context_args(cfg)

    @allure.story("Enabling the gate injects the configured path")
    @pytest.mark.regression
    def test_gate_on_injects(self):
        args = build_context_args(Settings(use_storage_state=True))
        assert args["storage_state"] == str(_REPO / "auth.json")

    @allure.story("A custom path is honoured, wherever pytest was started")
    @pytest.mark.regression
    @pytest.mark.parametrize(("given", "used"), [
        (" sessions/admin.json ", _REPO / "sessions" / "admin.json"),
        (str(_REPO.parent / "auth.json"), _REPO.parent / "auth.json"),
    ], ids=["relative", "absolute"])
    def test_custom_path(self, monkeypatch, tmp_path, given, used):
        monkeypatch.chdir(tmp_path)
        cfg = Settings(use_storage_state=True, storage_state=given)
        assert build_context_args(cfg)["storage_state"] == str(used)

    @allure.story("Gate on without a path fails fast")
    @pytest.mark.regression
    @pytest.mark.parametrize("blank", ["", "   "])
    def test_gate_on_without_a_path_fails_fast(self, blank):
        # Same failure as the blank profile directory above: the key was simply
        # omitted from the context args, so the context carried no session at all
        # and nothing said why.
        cfg = Settings(use_storage_state=True, storage_state=blank)
        with pytest.raises(ValueError, match="FW_STORAGE_STATE"):
            build_context_args(cfg)


@allure.epic("Framework")
@allure.feature("Authentication: client certificate (mTLS)")
class TestClientCertificate:
    """Playwright expects camelCase keys here — a snake_case dict is silently
    wrong, so the shape is pinned."""

    @allure.story("Default: off")
    @pytest.mark.regression
    def test_default_off(self):
        assert Settings().client_certificates() is None
        assert "client_certificates" not in build_context_args(Settings())

    @allure.story("PFX bundle shape")
    @pytest.mark.regression
    def test_pfx_shape(self):
        cfg = Settings(
            use_client_cert=True,
            client_cert_origin="https://sso.example.com",
            client_cert_pfx="certs/user.pfx",
        )
        assert cfg.client_certificates() == [
            {"origin": "https://sso.example.com", "pfxPath": "certs/user.pfx"}
        ]

    @allure.story("PEM cert + key shape")
    @pytest.mark.regression
    def test_pem_shape(self):
        cfg = Settings(
            use_client_cert=True,
            client_cert_origin="https://sso.example.com",
            client_cert_path="certs/user.crt",
            client_cert_key_path="certs/user.key",
        )
        assert cfg.client_certificates() == [
            {
                "origin": "https://sso.example.com",
                "certPath": "certs/user.crt",
                "keyPath": "certs/user.key",
            }
        ]

    @allure.story("A PFX wins when both kinds of material are configured")
    @pytest.mark.regression
    def test_pfx_wins_over_pem(self):
        cfg = Settings(
            use_client_cert=True,
            client_cert_origin="https://sso.example.com",
            client_cert_pfx="certs/user.pfx",
            client_cert_path="certs/user.crt",
            client_cert_key_path="certs/user.key",
        )
        entry = cfg.client_certificates()[0]
        assert entry["pfxPath"] == "certs/user.pfx"
        assert "certPath" not in entry

    @allure.story("The passphrase is masked in diagnostics but kept verbatim")
    @pytest.mark.regression
    def test_passphrase_is_masked_not_mangled(self):
        cfg = Settings(
            use_client_cert=True,
            client_cert_origin="https://sso.example.com",
            client_cert_pfx="certs/user.pfx",
            client_cert_passphrase="hunter2",
        )
        passphrase = cfg.client_certificates()[0]["passphrase"]
        assert repr(passphrase) == "'****'", "must not leak into logs / Allure params"
        assert str(passphrase) == "****"
        # …yet Playwright receives the real value over the JSON wire.
        assert passphrase == "hunter2"

    @allure.story("An enabled certificate actually reaches the context args")
    @pytest.mark.regression
    def test_gate_on_injects_into_context_args(self):
        # Shape alone is not enough — the wiring from Settings into
        # build_context_args has to be pinned too, or the whole mechanism can be
        # disconnected without a single test noticing.
        cfg = Settings(
            use_client_cert=True,
            client_cert_origin="https://sso.example.com",
            client_cert_pfx="certs/user.pfx",
        )
        assert build_context_args(cfg)["client_certificates"] == [
            {"origin": "https://sso.example.com", "pfxPath": "certs/user.pfx"}
        ]

    @allure.story("Gate on without an origin fails fast")
    @pytest.mark.regression
    def test_missing_origin_fails_fast(self):
        with pytest.raises(ValueError, match="FW_CLIENT_CERT_ORIGIN"):
            Settings(use_client_cert=True).client_certificates()

    @allure.story("Gate on without certificate material fails fast")
    @pytest.mark.regression
    def test_missing_material_fails_fast(self):
        # The silent alternative is a run that falls back to a login form and
        # looks like "SSO is broken".
        cfg = Settings(use_client_cert=True, client_cert_origin="https://sso.example.com")
        with pytest.raises(ValueError, match="no certificate material"):
            cfg.client_certificates()

    @allure.story("A PEM cert without its key is not enough")
    @pytest.mark.regression
    def test_pem_cert_without_key_fails_fast(self):
        cfg = Settings(
            use_client_cert=True,
            client_cert_origin="https://sso.example.com",
            client_cert_path="certs/user.crt",
        )
        with pytest.raises(ValueError, match="no certificate material"):
            cfg.client_certificates()


@allure.epic("Framework")
@allure.feature("Settings: set-but-empty boolean knobs")
class TestEmptyBooleanGates:
    """CI templates routinely export an empty string for an unset input.  Every
    boolean knob must read that as NOT CONFIGURED — falling back to its declared
    default — rather than aborting collection with a ValidationError."""

    @allure.story("An empty string leaves EVERY boolean knob on its declared default")
    @pytest.mark.regression
    @pytest.mark.parametrize("field", _BOOLEAN_FIELDS)
    def test_empty_string_falls_back_to_the_default(self, field):
        # The parameters are derived from Settings.model_fields, NOT copied from
        # the validator: a hand-written list would only ever pin the fields
        # somebody remembered, which is precisely how a knob gets missed.
        #
        # This asserted `is False` until the validator dropped the key instead of
        # assigning to it.  That was the same mistake the validator itself made:
        # true for the 6 knobs defaulting to False, and an inversion for the 9
        # defaulting to True, where an unsupplied CI input silently switched off
        # failure screenshots, the action trail or the credential gate.  Comparing
        # against the DECLARED DEFAULT is the version that holds for all 15 —
        # see INTENTIONAL_DECISIONS.shared.md (A set-but-empty boolean knob is
        # UNSET, not OFF).
        declared = Settings.model_fields[field].default
        assert getattr(Settings(**{field: ""}), field) is declared

    @allure.story("The suite covers every boolean knob, including future ones")
    @pytest.mark.regression
    def test_parametrisation_covers_the_whole_model(self):
        assert _BOOLEAN_FIELDS, "no boolean fields discovered — the derivation broke"


@allure.epic("Framework")
@allure.feature("Authentication: gate on, material missing")
class TestGateOnWithoutMaterialIsSymmetric:
    """Switched ON with nothing to work with, all three mechanisms fail alike.

    Two of them used to no-op instead: the profile returned ``None`` and the
    storage state simply left its key out of the context args, both without a
    word in the log, while only the client certificate raised.  A mechanism that
    is on and silently does nothing is the worst of the three outcomes — the run
    proceeds UNAUTHENTICATED and then reports the missing session as an
    application failure, which is a long way from the actual cause.

    Pinned as one table rather than three separate assertions so a fourth
    mechanism has an obvious shape to match, and so the symmetry cannot rot back
    apart one mechanism at a time.
    """

    @allure.story("The error names the gate that is on AND the value that is missing")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "kwargs,call,gate_var,material_var",
        [
            (
                {"use_browser_profile": True, "user_data_dir": ""},
                lambda cfg: cfg.profile_dir(_REPO),
                "FW_USE_BROWSER_PROFILE",
                "FW_USER_DATA_DIR",
            ),
            (
                {"use_storage_state": True, "storage_state": ""},
                build_context_args,
                "FW_USE_STORAGE_STATE",
                "FW_STORAGE_STATE",
            ),
            (
                {"use_client_cert": True},
                lambda cfg: cfg.client_certificates(),
                "FW_USE_CLIENT_CERT",
                "FW_CLIENT_CERT_ORIGIN",
            ),
        ],
        ids=["profile", "storage_state", "client_cert"],
    )
    def test_all_three_fail_the_same_way(self, kwargs, call, gate_var, material_var):
        # Settings is built inside the test, not in the class body: the autouse
        # isolation fixture strips ambient FW_* per test, and a class-body
        # instance would be constructed at collection time, before that runs.
        cfg = Settings(**kwargs)
        with pytest.raises(ValueError) as excinfo:
            call(cfg)
        message = str(excinfo.value)
        assert gate_var in message, "the message must name the gate that is on"
        assert material_var in message, "…and the variable that has nothing in it"
