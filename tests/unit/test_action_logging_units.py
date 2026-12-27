"""Browser-free unit tests of the central action-logging instrumentation.

The action logger (INTENTIONAL_DECISIONS.shared.md "Optional action logging
(FW_LOG_ACTIONS)", and "Read/query + value logging knobs" for the locate side)
is a core
mechanism with, until now, no durable self-check. These tests cover
the parts that need no live browser: name propagation (``named``/``_label``),
secret masking (``_mask``/``_mask_loc``), the ``_selector`` fallback, the
idempotent install guard (``_PATCHED``), and the OUTCOME lines both wrappers
emit when a delegated call raises — driven through fakes whose delegated call
blows up, so the failure paths are exercised without a browser. Full
derivation-through-``.first`` still needs a real ``Locator`` and stays for the
SUT smoke.
"""
from __future__ import annotations

from types import SimpleNamespace

import allure
import pytest

import infrastructure.action_logging as al
from config.settings import Settings, override_settings, reset_settings
from utils.secret import Secret, hide_secrets, known_secrets, remember_secret


@pytest.fixture
def personal_data_masked():
    """Enable the opt-in personal-data masking for the duration of one test."""
    override_settings(Settings(mask_personal_data=True))
    yield
    reset_settings()


@pytest.fixture
def no_known_secrets():
    """Only the secrets of this test are known while it runs."""
    before = set(known_secrets)
    known_secrets.clear()
    yield
    known_secrets.clear()
    known_secrets.update(before)


class _FakeImpl:
    def __init__(self, selector: str) -> None:
        self._selector = selector


class _FakeLocator:
    """Enough of a Locator for the pure helpers: a private-impl selector plus a
    settable ``_fw_name`` (the real Locator has neither ``__slots__`` nor guards)."""
    def __init__(self, selector: str) -> None:
        self._impl_obj = _FakeImpl(selector)


class _RaisingLocator:
    """Its ``_impl_obj._selector`` access blows up — the PW-internals-moved case."""
    @property
    def _impl_obj(self):
        raise AttributeError("Playwright internals moved")
class _FakeAssertions:
    """Stands in for ``LocatorAssertions`` — one passing matcher, one failing,
    and a non-callable attribute that must pass straight through."""

    timeout = 30_000

    def __init__(self) -> None:
        self.seen: list[object] = []

    def to_have_value(self, value):
        self.seen.append(value)

    def not_to_be_visible(self):
        # Shaped like a real one: the useful part first, the call log after.
        raise AssertionError(
            'Locator expected not to be visible\nActual value: visible\n'
            'Call log:\n  - waiting for locator("#x")'
        )




@allure.epic("Framework")
@allure.feature("Action logging — names")
class TestNamePropagation:
    @allure.story("named() tags a builder locator and returns it unchanged")
    @pytest.mark.regression
    def test_named_sets_fw_name_and_returns_same_object(self):
        loc = _FakeLocator("button.save")
        returned = al.named(loc, "save_button")
        assert returned is loc                      # transparent
        assert loc._fw_name == "save_button"

    @allure.story("_label prefixes [name] when the locator carries one")
    @pytest.mark.regression
    def test_label_uses_name_when_present(self):
        loc = _FakeLocator("button.save")
        assert al._label(loc) == "button.save"       # no name yet
        al.named(loc, "save_button")
        assert al._label(loc) == "[save_button] button.save"


@allure.epic("Framework")
@allure.feature("Action logging — secret masking")
class TestMasking:
    @allure.story("_mask masks the value when the selector names a secret field")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector", [
        "input#password", "input[name='pwd']", "#card-number", "[data-cvv]",
        "input.secret", "#user-passwd",
    ])
    def test_mask_masks_sensitive_selectors(self, selector):
        assert al._mask(selector, "hunter2") == "*******"   # len('hunter2') == 7

    @allure.story("Short words count only where a word starts or ends")
    @pytest.mark.regression
    def test_short_words_are_looked_for_as_words(self):
        secret = ["#otp", "otpInput", "loginOtpCode", "smsotp", "totp", "otp_code", "ssn", "customerSsnField", "userPin", "pinCode",
                  "PINCode", "userPINInput", "loginotpcode", "customerssnfield"]
        ordinary = ["businessName", "className", "addressNumber", "hotPrice", "robotProfile", "footprint", "shippingMethod", "#pinned"]
        assert [name for name in secret + ordinary if al._is_sensitive(name)] == secret

    @allure.story("_mask passes a non-sensitive value straight through")
    @pytest.mark.regression
    def test_mask_passes_through_non_sensitive(self):
        assert al._mask("input#search", "widget") == "widget"

    @allure.story("_mask_loc masks on the variable NAME even if the selector is clean")
    @pytest.mark.regression
    def test_mask_loc_masks_on_fw_name(self):
        # A field whose selector carries no keyword but whose variable name does.
        loc = _FakeLocator("input.form-control")
        al.named(loc, "password_input")
        assert al._mask_loc(loc, "s3cr3t") == "*" * len("s3cr3t")

    @allure.story("_mask_loc leaves an ordinary field value visible")
    @pytest.mark.regression
    def test_mask_loc_passes_through_ordinary_field(self):
        loc = _FakeLocator("input#title")
        al.named(loc, "title_input")
        assert al._mask_loc(loc, "My Model") == "My Model"

    @allure.story("Personal data is VISIBLE by default — the shop fills fabricated seed data")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector, fw_name", [
        ("input[name='email']", "email"),
        ("[data-testid='profile-last-name-input']", "last name"),
        ("[data-testid='shipping-address-input']", "address"),
    ])
    def test_personal_data_visible_by_default(self, selector, fw_name):
        # User decision 2026-07-23: FW_MASK_PERSONAL_DATA defaults to False —
        # masking fabricated seed data would destroy the log's diagnostic value.
        loc = _FakeLocator(selector)
        al.named(loc, fw_name)
        assert al._mask_loc(loc, "Doe") == "Doe"

    @allure.story("FW_MASK_PERSONAL_DATA=true masks the personal-data group")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector", [
        "input[name='email']",
        "[data-testid='profile-last-name-input']",
        "[data-testid='shipping-address-input']",
        "[data-testid='shipping-zip-input']",
        # The four ORDER-SUMMARY reads, whose text is a whole postal address.
        # They are the only selectors that depend on the ``shipping`` token —
        # every other shipping-flavoured selector above is already covered by
        # ``address`` / ``zip`` / a name token, so without these four the token
        # could be deleted and the suite would stay green (measured).
        "#order-shipping",
        "#order-detail-shipping",
        "[data-testid='order-shipping']",
        "[data-testid='order-detail-shipping']",
    ])
    def test_personal_data_masked_when_enabled(self, personal_data_masked, selector):
        loc = _FakeLocator(selector)
        assert al._mask_loc(loc, "Doe") == "***"

    @allure.story("PII tokens never mask product/category name fields")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector", [
        "#name",
        "#product-name",
        "[data-testid='product-name']",
        "[data-testid='admin-product-name']",
        "[data-testid='admin-category-name']",
    ])
    def test_entity_name_fields_stay_visible(self, personal_data_masked, selector):
        loc = _FakeLocator(selector)
        assert al._mask_loc(loc, "Coffee Mug") == "Coffee Mug"

    @allure.story("Name fields mask in ALL THREE spellings the repo actually uses")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector, fw_name", [
        # v1 markup: UNDERSCORED. These three were unmasked with the knob ON
        # until the underscore/space spellings were added to _PERSONAL — the
        # hyphenated tokens matched only v2's markup.
        ("#first_name", "first name"),
        ("#last_name", "last name"),
        ("#shipping_full_name", "shipping full name"),
        # v2 markup: hyphenated.
        ("[data-testid='profile-first-name-input']", "first name"),
        ("[data-testid='shipping-full-name-input']", "full name"),
        # Label-only: BasePage auto-tags as ``attr_name.strip("_").replace("_", " ")``,
        # so the SPACED spelling is the only thing covering a selector that
        # carries no name token at all.
        ("td:nth-child(2)", "first name"),
    ])
    def test_name_fields_mask_in_every_spelling(self, personal_data_masked, selector, fw_name):
        loc = _FakeLocator(selector)
        al.named(loc, fw_name)
        assert al._mask_loc(loc, "Smith") == "*****"

    @allure.story("A message element is never a value, even under a secret token")
    @pytest.mark.regression
    @pytest.mark.parametrize("personal", [False, True])
    def test_message_elements_are_never_masked(self, personal, monkeypatch):
        # The change-password form's validation text sits under a selector
        # containing "password", so the SECRET tier used to mask it on every
        # run — turning the exact string its tests assert on into asterisks.
        # A mask token landing in the CONTAINER is not a reason to hide the data.
        monkeypatch.setattr(al, "_sensitive_tokens",
                            lambda: al._SECRETS + al._PERSONAL if personal else al._SECRETS)
        loc = _FakeLocator("[data-testid='change-password-form'] .form-text.text-danger")
        assert al._mask_loc(loc, "Current password is incorrect") == "Current password is incorrect"

    @allure.story("The exemption cannot unmask a real input")
    @pytest.mark.regression
    def test_message_exemption_does_not_reach_input_fields(self, personal_data_masked):
        # Guard on the guard: the exemption is keyed on message CLASSES, and a
        # password INPUT carries none of them, so the exemption cannot reach it.
        # This pins that one shape; it does NOT sweep pages/ — a field someone
        # newly names ``.form-text`` would need the census in the _MESSAGE_ELEMENTS
        # comment re-run to catch it.
        loc = _FakeLocator("input[name='password']")
        assert al._mask_loc(loc, "Pass123!") == "*" * len("Pass123!")

    @allure.story("PII reads carry a keyword through named() where the selector lacks one")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector, fw_name, value", [
        # The row comes from all(), which cannot propagate a name, and the
        # selector says "customer" rather than "email".
        (".admin-order-customer", "customer email", "bob@example.com"),
        ("[data-testid='admin-order-row-customer']", "customer email", "bob@example.com"),
        # The toggle's auto-tag describes the element, not the PII it holds.
        ("#user-menu-toggle", "signed-in full name", "Alice Customer"),
    ])
    def test_named_labels_put_the_keyword_where_the_mask_looks(
        self, personal_data_masked, selector, fw_name, value,
    ):
        loc = _FakeLocator(selector)
        al.named(loc, fw_name)
        assert al._mask_loc(loc, value) == "*" * len(value)

    @allure.story("The PII reads that need named() still call it")
    @pytest.mark.regression
    @pytest.mark.parametrize("module, method, keyword", [
        ("pages/admin_orders_page.py", "get_visible_customer_emails", "customer email"),
        ("pages/components/customer_navbar.py", "get_signed_in_username", "signed-in full name"),
        ("pages/components/admin_navbar.py", "get_signed_in_username", "signed-in full name"),
    ])
    def test_pii_reads_keep_their_masking_label(self, module, method, keyword):
        """Pin the CALL SITE, not just the mechanism.

        The sibling tests prove a label carrying the keyword masks.  They would
        keep passing if someone dropped ``named(...)`` from these readers, which
        is the whole fix — the selectors alone carry no PII keyword, so the value
        would silently log in clear again.

        Asserted on the CALL, not on the source text: an earlier version checked
        ``keyword in body`` and was blind for ``get_visible_customer_emails``,
        whose own docstring opens with the words "customer email" and satisfied
        the assertion whether or not ``named`` was there.  Walking for the call
        is also reformat-proof.
        """
        import ast
        import pathlib as _pathlib

        path = _pathlib.Path(al.__file__).resolve().parent.parent / module
        if not path.exists():
            pytest.skip(f"{module} belongs to the ShopMock example, which is not here")
        src = path.read_text(encoding="utf-8")
        fn = next(
            (n for n in ast.walk(ast.parse(src))
             if isinstance(n, ast.FunctionDef) and n.name == method),
            None,
        )
        assert fn is not None, f"{module}::{method} is gone — update this guard"
        labelled = [
            call for call in ast.walk(fn)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "named"
            and len(call.args) >= 2
            and isinstance(call.args[1], ast.Constant)
            and call.args[1].value == keyword
        ]
        assert labelled, (
            f"{module}::{method} no longer calls named(..., {keyword!r}). That "
            f"label is what puts a PII keyword where _mask_loc looks; without it "
            f"the value logs in clear even with FW_MASK_PERSONAL_DATA on."
        )

    @allure.story("Secrets stay masked regardless of the personal-data knob")
    @pytest.mark.regression
    def test_secrets_masked_with_knob_off(self):
        loc = _FakeLocator("input[name='password']")
        assert al._mask_loc(loc, "hunter2") == "*******"

    @allure.story("A PIN and a password field named in Polish or German are secrets too")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector, secret", [
        ("#pin", True), ("[name='user_pin']", True), ("#haslo", True), ("text=Hasło", True),
        ("#Passwort", True), ("[autocomplete='one-time-code']", True),
        (".spinner", False), ("#pinned", False), ("#coupon-code", False), ("#shipping", False),
    ])
    def test_secret_words(self, selector, secret):
        assert (al._mask_loc(_FakeLocator(selector), "8642") == "****") is secret

    @allure.story("A Secret stays masked in an f-string with a width")
    @pytest.mark.regression
    def test_secret_with_a_format_spec(self):
        assert f"{Secret('hunter2'):>8}|{Secret('hunter2')}" == "    ****|****"

    @allure.story("Qualified 'card' token masks payment fields + summary")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector, fw_name", [
        ("[data-testid='payment-card-number-input']", "card number"),
        ("[data-testid='payment-card-expiry-input']", "card expiry"),
        ("[data-testid='review-payment-card']", "payment card"),
    ])
    def test_payment_card_still_masked(self, selector, fw_name):
        loc = _FakeLocator(selector)
        al.named(loc, fw_name)
        assert al._mask_loc(loc, "4242") == "****"

    @allure.story("UI 'card' components are NOT masked — fabricated shop data stays visible")
    @pytest.mark.regression
    @pytest.mark.parametrize("selector, fw_name", [
        ("[data-testid='wishlist-card']", "wishlist card SKU-001"),
        ("#admin-order-detail-card", "order detail card"),
        ("[data-testid='admin-order-row-number']", "order number"),
    ])
    def test_ui_card_reads_not_masked(self, selector, fw_name):
        loc = _FakeLocator(selector)
        al.named(loc, fw_name)
        assert al._mask_loc(loc, "SKU-001") == "SKU-001"

    @allure.story("named(owner=self) qualifies the label with the owning class")
    @pytest.mark.regression
    def test_named_owner_qualifies_label(self):
        class CartPage:  # stand-in for a page object
            pass

        loc = _FakeLocator("tr.cart-row")
        al.named(loc, "cart row SKU-001", owner=CartPage())
        assert al._label(loc) == "[CartPage.cart row SKU-001] tr.cart-row"
        assert al._allure_label(loc) == "[CartPage.cart row SKU-001]"


@allure.epic("Framework")
@allure.feature("Action logging — PW internals guard")
class TestSelectorFallback:
    @allure.story("_selector reads the private impl selector on the happy path")
    @pytest.mark.regression
    def test_selector_reads_impl_selector(self):
        assert al._selector(_FakeLocator("div.grid")) == "div.grid"

    @allure.story("_selector falls back to repr() and warns ONCE if internals move")
    @pytest.mark.regression
    def test_selector_falls_back_and_warns_once(self, caplog, monkeypatch):
        # monkeypatch, not a bare assignment: the flag is a MODULE-level one-shot,
        # so a test that only sets it to False leaves it True afterwards and any
        # later test expecting the warning silently sees zero.  Restored on exit.
        monkeypatch.setattr(al, "_selector_warned", False)
        loc = _RaisingLocator()
        with caplog.at_level("WARNING"):
            first = al._selector(loc)
            second = al._selector(loc)
        assert first == repr(loc) and second == repr(loc)   # opaque but safe
        warnings = [r for r in caplog.records if "internals changed" in r.message]
        assert len(warnings) == 1                   # warned once, not per call


@allure.epic("Framework")
@allure.feature("Action logging — idempotent install")
class TestInstallGuard:
    @allure.story("enable_action_logging is idempotent — no double-wrapping")
    @pytest.mark.regression
    def test_enable_is_idempotent(self):
        al.enable_action_logging()                  # ensure installed (no-op if already)
        assert al._PATCHED is True                  # flag set at END of install
        click_after_first = al.Locator.click
        al.enable_action_logging()                  # second call must short-circuit
        assert al.Locator.click is click_after_first  # not re-wrapped a second time

    @allure.story("or_/and_ exist on Locator so the name-propagation wrap applies")
    @pytest.mark.regression
    def test_or_and_are_wrappable_derivations(self):
        # The name carries through ``or_``/``and_`` only if they are real Locator
        # methods the derive loop can wrap. If a future Playwright
        # renames them the wrap silently no-ops — this guard makes that loud.
        assert hasattr(al.Locator, "or_")
        assert hasattr(al.Locator, "and_")

    @allure.story("Every semantic input action carries the action-log wrapper")
    @pytest.mark.regression
    def test_input_actions_are_wrapped(self):
        # set_input_files must be in the _wrap set so an upload emits a trail line
        # The marker is stamped by _wrap.
        al.enable_action_logging()
        for name in ("click", "fill", "type", "press_sequentially", "clear",
                     "select_option", "set_input_files"):
            method = getattr(al.Locator, name)
            assert getattr(method, "_fw_action_logged", False), (
                f"Locator.{name} is not action-logged — missing from the _wrap set (M18)"
            )

    @allure.story("FW_LOG_LOCATES is detectable as explicit via model_fields_set")
    @pytest.mark.regression
    def test_explicit_log_locates_detected(self, monkeypatch):
        # The xdist auto-suppress override reads settings.model_fields_set so an
        # explicit FW_LOG_LOCATES forces the trail on the workers.
        import os
        for key in [k for k in os.environ if k.startswith("FW_LOG_LOCATES")]:
            monkeypatch.delenv(key, raising=False)
        assert "log_locates" not in Settings().model_fields_set   # default: not explicit
        monkeypatch.setenv("FW_LOG_LOCATES", "true")
        assert "log_locates" in Settings().model_fields_set       # env → explicit


@allure.epic("Framework")
@allure.feature("Action logging — call site")
class TestCallSiteInTheRecord:
    """The trail must name the CALLER, not the wrapper.

    Each wrapper logs on behalf of its caller with ``stacklevel=2``, so the
    record's ``module`` / ``funcName`` / ``lineno`` point at the page-object /
    workflow / test method that ran the step; the log FORMAT renders those fields.
    Drop the stacklevel and every line would read ``action_logging.logged:NNN`` —
    which is exactly the "I cannot tell which file/class ran this" complaint that
    motivated SM-NEW-37.
    """

    @allure.story("An action record's module/funcName name the CALLING method")
    @pytest.mark.regression
    def test_action_record_points_at_the_caller(self):
        import logging

        al.enable_action_logging()                    # idempotent
        loc = _FakeLocator("button.save")
        al.named(loc, "save button")

        def click_place_order():                      # stands in for a page object
            try:
                # Wrapped: it logs, then the REAL click rejects the fake locator.
                al.Locator.click(loc)
            except Exception:
                pass

        records: list[logging.LogRecord] = []

        class _Capture(logging.Handler):
            def emit(self, record):
                records.append(record)

        # Own handler rather than caplog: independent of propagate/level setup.
        lg = logging.getLogger("core.actions")
        handler, previous = _Capture(), lg.level
        lg.addHandler(handler)
        lg.setLevel(logging.INFO)
        try:
            click_place_order()
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous)

        rec = next(r for r in records if "Click" in r.getMessage())
        assert rec.funcName == "click_place_order"       # NOT "logged"
        assert rec.module == "test_action_logging_units"  # NOT "action_logging"
        # Trail messages are indented by two spaces (readability); the Allure step
        # title is built separately from the same renderer and stays unindented.
        assert rec.getMessage().startswith(f"{al._INDENT}Click")

    @allure.story("Console (pytest.ini) and file (conftest) formats stay identical")
    @pytest.mark.regression
    def test_console_and_file_log_formats_agree(self):
        from pathlib import Path

        # No %(name)s: the call site already identifies the source, so the logger
        # name in front of it was redundant noise.
        fmt = "%(asctime)s [%(levelname)s] %(module)s.%(funcName)s:%(lineno)d: %(message)s"
        root = Path(al.__file__).resolve().parent.parent
        ini = (root / "pytest.ini").read_text(encoding="utf-8")
        conf = (root / "tests" / "conftest.py").read_text(encoding="utf-8")
        # Both channels must render the call site, and must not drift apart.
        assert f"log_format = {fmt}" in ini
        assert f'"{fmt}"' in conf


@allure.epic("Framework")
@allure.feature("Action logging — outcome")
class TestOutcomeLogging:
    """The trail must record the RESULT, not only the intent.

    Before this, a click that spent its whole timeout and failed produced a line
    byte-identical to one that succeeded in 50 ms — the wrapper logged, then
    delegated, and said nothing afterwards.  The gap is invisible in the worst
    case rather than the obvious one: when the exception propagates the test
    fails and the traceback names it, but a CAUGHT failure left the ``.log``
    with nothing at all.
    """

    @staticmethod
    def _capture():
        """Own handler rather than caplog: independent of propagate/level setup."""
        import logging

        records: list[logging.LogRecord] = []

        class _Collect(logging.Handler):
            def emit(self, record): records.append(record)

        lg = logging.getLogger("core.actions")
        handler = _Collect()
        previous_level = lg.level          # restored by the caller's finally:
        lg.addHandler(handler)             # leaving DEBUG behind would change
        lg.setLevel(logging.DEBUG)         # what every LATER test in the run sees
        return records, lg, handler, previous_level

    @allure.story("A caught action failure emits ONE record, at WARNING, naming the caller")
    @pytest.mark.regression
    def test_failed_action_logs_once_at_warning_against_the_caller(self):
        import logging
        import re

        al.enable_action_logging()
        records, lg, handler, previous_level = self._capture()
        try:
            def click_place_order():          # stands in for a page object
                loc = _FakeLocator("button.save")
                al.named(loc, "save button")
                try:
                    al.Locator.click(loc)     # logs, then the fake rejects the real call
                except Exception:
                    pass                      # a CAUGHT failure — the invisible case
            click_place_order()
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert len(failed) == 1, "exactly one outcome line per failed action"
        rec = failed[0]
        assert rec.levelno == logging.WARNING          # the level is the signal
        assert rec.funcName == "click_place_order"     # NOT "logged" — stacklevel contract
        assert "Click [save button]" in rec.getMessage()
        # Elapsed matched as a shape: a fake always fails in ~0.0s, so pinning
        # the literal would pin the fake rather than the format.
        assert re.search(r"FAILED after \d+\.\ds: ", rec.getMessage())

    @allure.story("A caught READ failure emits its record at the read channel's DEBUG")
    @pytest.mark.regression
    def test_failed_read_logs_at_debug(self):
        import logging
        import os

        # The read trail is AUTO-SUPPRESSED on xdist workers (``_wrap_read`` is
        # only installed when ``log_locates`` is on and either explicit or off
        # xdist), so ``inner_text`` is unwrapped there and this test has nothing
        # to observe.  Skip rather than fail: the suppression is the design, and
        # ``PYTEST_XDIST_WORKER`` is not an ``FW_*`` var, so the ambient-env
        # stripping does not hide it.  Measured: without this guard the test
        # fails under ``-n 2``.
        if os.environ.get("PYTEST_XDIST_WORKER"):
            pytest.skip("read trail is auto-suppressed on xdist workers by design")

        # Deliberately NOT forcing a re-install: clearing ``_PATCHED`` and calling
        # ``enable_action_logging`` again DOUBLE-WRAPS the already-wrapped methods
        # (measured: two FAILED lines instead of one), which under random test
        # ordering would break the sibling test above.
        al.enable_action_logging()                     # idempotent, a no-op here
        # A fake whose DELEGATED read raises the MULTI-LINE shape Playwright
        # produces.  The sibling test pins the first-line slicing on the ACTION
        # wrapper; the read wrapper carries the identical slicing, and pinning
        # only one of a pair is how the other one silently regresses — the same
        # gap that left the ``shipping`` mask token unguarded.
        class _MultilineReadBoom:
            class _Impl:
                _selector = "#order-total_broken_intentionally"

                def inner_text(self, **kwargs):
                    raise RuntimeError(
                        "Locator.inner_text: Timeout 5000ms exceeded.\n"
                        "Call log:\n  - waiting for locator('#order-total')"
                    )

            _sync = staticmethod(lambda result: result)

            @property
            def _impl_obj(self):
                return self._Impl()

        records, lg, handler, previous_level = self._capture()
        try:
            def read_total():
                loc = _MultilineReadBoom()
                al.named(loc, "order total")
                try:
                    al.Locator.inner_text(loc)
                except Exception:
                    pass
            read_total()
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert len(failed) == 1
        assert failed[0].levelno == logging.DEBUG      # the whole read channel is DEBUG
        assert failed[0].funcName == "read_total"
        # First line ONLY — the read wrapper's half of that invariant.
        assert chr(10) not in failed[0].getMessage()
        assert "Call log" not in failed[0].getMessage()

    @allure.story("A wait_for that times out is an answer, logged at DEBUG, not a WARNING")
    @pytest.mark.regression
    def test_failed_wait_for_logs_at_debug(self):
        import logging

        al.enable_action_logging()
        records, lg, handler, previous_level = self._capture()
        try:
            def has_optional_banner():        # a page object asking a question
                loc = _FakeLocator("div.banner")
                al.named(loc, "banner")
                try:
                    al.Locator.wait_for(loc, state="visible")
                except Exception:
                    pass                      # "not there" is the answer it asked for
            has_optional_banner()
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert len(failed) == 1
        assert failed[0].levelno == logging.DEBUG
        assert failed[0].funcName == "has_optional_banner"
        assert "Locate [banner]" in failed[0].getMessage()

    @allure.story("The list reads a column is read through are in the read trail")
    @pytest.mark.regression
    def test_list_reads_are_wrapped(self):
        import os

        if os.environ.get("PYTEST_XDIST_WORKER"):
            pytest.skip("read trail is auto-suppressed on xdist workers by design")
        al.enable_action_logging()
        for name in ("all_inner_texts", "all_text_contents", "inner_text", "count"):
            assert getattr(getattr(al.Locator, name), "_fw_read_logged", False), (
                f"Locator.{name} is not read-logged — missing from the _wrap_read set"
            )

    @allure.story("A list read masks every value the way a single read would")
    @pytest.mark.regression
    def test_list_read_never_logs_a_sensitive_value_verbatim(self):
        import os

        if os.environ.get("PYTEST_XDIST_WORKER"):
            pytest.skip("read trail is auto-suppressed on xdist workers by design")
        al.enable_action_logging()

        class _PasswordCells:
            class _Impl:
                _selector = "td.password-cell"

                def all_inner_texts(self):
                    return ["hunter2-secret", "s3cr3t"]

            _sync = staticmethod(lambda result: result)

            @property
            def _impl_obj(self):
                return self._Impl()

        records, lg, handler, previous_level = self._capture()
        try:
            loc = _PasswordCells()
            al.named(loc, "password cells")
            assert al.Locator.all_inner_texts(loc) == ["hunter2-secret", "s3cr3t"]
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        reads = [r.getMessage() for r in records if "Read texts" in r.getMessage()]
        assert len(reads) == 1, reads
        # Masked (FW_LOG_LOCATE_VALUES on) or redacted to lengths (off) — either
        # way the caller still gets the real list, and the log never shows it.
        assert "hunter2-secret" not in reads[0] and "s3cr3t" not in reads[0], reads[0]

    @allure.story("The read trail's Allure steps follow FW_ALLURE_READ_STEPS per call")
    @pytest.mark.regression
    def test_read_steps_knob_is_read_per_call(self):
        # ``reader_step`` reads the knob per call; the read trail used to freeze
        # it at install, so after an override the two disagreed.
        import os

        import allure_commons

        if os.environ.get("PYTEST_XDIST_WORKER"):
            pytest.skip("read trail is auto-suppressed on xdist workers by design")
        al.enable_action_logging()

        class _Cells:
            class _Impl:
                _selector = "td.name"

                def all_inner_texts(self):
                    return ["Bagel"]

            _sync = staticmethod(lambda result: result)

            @property
            def _impl_obj(self):
                return self._Impl()

        class _Recorder:
            titles: list[str] = []

            @allure_commons.hookimpl
            def start_step(self, uuid, title, params):
                self.titles.append(title)

        recorder = _Recorder()
        allure_commons.plugin_manager.register(recorder)
        try:
            override_settings(Settings(allure_read_steps=False))
            al.Locator.all_inner_texts(_Cells())
            silent = list(recorder.titles)
            override_settings(Settings(allure_read_steps=True))
            al.Locator.all_inner_texts(_Cells())
        finally:
            allure_commons.plugin_manager.unregister(recorder)
            reset_settings()
        assert silent == [], f"knob off, yet the read reached the report: {silent}"
        assert len(recorder.titles) == 1 and recorder.titles[0].startswith("Read texts"), recorder.titles

    @allure.story("A broken failure log cannot replace the real failure")
    @pytest.mark.regression
    def test_logging_the_failure_never_masks_it(self, monkeypatch):
        """The guard around the outcome log, which two documents promise.

        Both the code comment and the register say a problem while REPORTING a
        failure must never replace the failure.  Nothing pinned that: deleting
        the try/except around ``logger.warning`` left the suite green, so the
        day the renderer or the logger raises, the caller would see THAT instead
        of its own timeout.
        """
        al.enable_action_logging()

        def _explode(*args, **kwargs):
            raise ValueError("the failure log itself blew up")

        monkeypatch.setattr(al.logger, "warning", _explode)
        loc = _FakeLocator("button.save")
        al.named(loc, "save button")

        # The REAL failure is the fake's AttributeError.  If the guard were gone
        # the ValueError above would surface here instead, and the reader would
        # chase the logging layer rather than the click.
        with pytest.raises(AttributeError):
            al.Locator.click(loc)

    @allure.story("The outcome line inherits the renderer's masking")
    @pytest.mark.regression
    def test_failed_fill_keeps_the_payload_masked(self):
        al.enable_action_logging()
        records, lg, handler, previous_level = self._capture()
        try:
            loc = _FakeLocator("input[name='password']")
            al.named(loc, "password field")
            try:
                al.Locator.fill(loc, "Pass123!")
            except Exception:
                pass
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert failed, "a failed fill must still produce an outcome line"
        # The line reuses the renderer's own output, so _payload/_mask_loc apply
        # to it exactly as they do to the INFO line above it.
        assert "Pass123!" not in failed[0].getMessage()
        assert "********" in failed[0].getMessage()

    @allure.story("A failed fill does not hand the secret on in its exception")
    @pytest.mark.regression
    @pytest.mark.parametrize("method", ["fill", "type", "press_sequentially"])
    @pytest.mark.parametrize(
        ("selector", "value", "hidden"),
        [
            ("input[name='password']", "Pass123!", True),
            ("#unlabelled", Secret('pa"ss ż'), True),
            ("#search", "mouse", False),
        ],
        ids=["secret field", "Secret value", "ordinary value"],
    )
    def test_failed_fill_hides_the_secret_in_the_exception(
        self, method, selector, value, hidden,
    ):
        # Playwright repeats the typed value in its call log, and that text is
        # what the console, both reports and every Allure step print.
        al.enable_action_logging()
        raw = str.__str__(value)

        def refuse(*_args, **_kwargs):
            raise RuntimeError(f'Locator.{method}: Timeout\n  - {method}("{raw}")')

        loc = _FakeLocator(selector)
        loc._sync = lambda result: result  # what a real Locator runs the call through
        setattr(loc._impl_obj, method, refuse)

        by_name = {"value" if method == "fill" else "text": value}
        for args, kwargs in (((value,), {}), ((), by_name)):
            with pytest.raises(RuntimeError) as failure:
                getattr(al.Locator, method)(loc, *args, **kwargs)

            assert (raw not in str(failure.value)) is hidden
            assert (f'{method}("****")' in str(failure.value)) is hidden

    @allure.story("A failed expect does not print the secret that is still in a field")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("typed", "on_the_page", "left"),
        [
            ("Pass123!", "Pass123!", '- textbox "Password": ****\n- text: Try again'),
            ('a"b: c', '"a\\"b: c"', '- textbox "Password": "****"\n- text: Try again'),
            ("a  b", "a b", " withheld"),  # collapsed, so it cannot be cut out
        ],
    )
    def test_failed_expect_hides_a_typed_secret(self, no_known_secrets, typed, on_the_page, left):
        password = _FakeLocator("input[name='password']")
        password._sync = lambda result: result
        password._impl_obj.fill = lambda *_a, **_k: None
        al.Locator.fill(password, typed)

        message = al._clean(
            "Locator expected to be visible\nAria snapshot:\n"
            f'- textbox "Password": {on_the_page}\n- text: Try again'
        )
        assert typed not in message and on_the_page not in message
        assert message.startswith("Locator expected to be visible\nAria snapshot:")
        assert message.endswith(left)

    @allure.story("Only the secret itself is hidden, the longest one first")
    @pytest.mark.regression
    def test_secrets_are_hidden_where_they_stand_alone(self, no_known_secrets):
        for secret in ("admin", "Pass1!", "Pass1!!", "1234", "123"):
            remember_secret(secret)
        assert hide_secrets(
            "/admin/login is not /users/admin, admin-table, sub-admin or admin_1: "
            'got Pass1!! and Pass1! as admin, PIN "1234", CVV "123" in 12345 ms'
        ) == (
            "/admin/login is not /users/admin, admin-table, sub-admin or admin_1: "
            'got **** and **** as ****, PIN "****", CVV "123" in 12345 ms'
        )

    @allure.story("A secret right after an escape is hidden too")
    @pytest.mark.regression
    @pytest.mark.parametrize(("text", "left"), [
        (r'{"m":"bad login\nhunter2"}', r'{"m":"bad login\n****"}'),
        (r'{"m":"p\u003dhunter2 \u003Chunter2"}', r'{"m":"p\u003d**** \u003C****"}'),
        (repr(["Password:\xa0hunter2"]), r"['Password:\xa0****']"),
        ("/login?next=%2Fa%3Fp%3Dhunter2", "/login?next=%2Fa%3Fp%3D****"),
        ("/login?next=%2fa%3fp%3dhunter2", "/login?next=%2fa%3fp%3d****"),
        ("/login?next=%2Fhunter2&to=%2fhunter2", "/login?next=%2Fhunter2&to=%2fhunter2"),   # a part of an address
    ])
    def test_a_secret_after_an_escape(self, no_known_secrets, text, left):
        Secret("hunter2")
        assert hide_secrets(text) == left

    @allure.story("Typing the word password does not take it out of later selectors")
    @pytest.mark.regression
    def test_the_word_itself_is_not_remembered(self, no_known_secrets):
        field = _FakeLocator("input[name='password']")
        al._remember_typed_secret(field, "Password")
        al._remember_typed_secret(field, "hunter2")
        assert known_secrets == {"hunter2"}

    @allure.story("An address with a secret in it is logged without the secret")
    @pytest.mark.regression
    def test_the_address_opened_is_logged_without_the_secret(self, no_known_secrets, caplog):
        al.enable_action_logging()
        Secret("hunter2")
        page = SimpleNamespace(_sync=lambda result: result, _impl_obj=SimpleNamespace(goto=lambda **_kwargs: None))
        with caplog.at_level("INFO", logger=al.logger.name):
            al.Page.goto(page, "http://qa:hunter2@shop.example/login?token=hunter2")
        assert "Navigate to http://qa:****@shop.example/login?token=****" in caplog.text

    @allure.story("A secret is hidden however the text around it writes it")
    @pytest.mark.regression
    @pytest.mark.parametrize("written", [
        'Ta"j &<ż>%1',
        "Ta&quot;j &amp;&lt;ż&gt;%1",       # an attribute in the page source
        'Ta"j&nbsp;&amp;&lt;ż&gt;%1',       # its text
        'Ta\\"j &<ż>%1', 'Ta\\"j &<\\u017c>%1',  # JSON
        "Ta%22j%20%26%3C%C5%BC%3E%251", "Ta%22j+%26%3C%C5%BC%3E%251",  # a URL, a form
    ])
    def test_every_spelling_of_a_secret_is_hidden(self, no_known_secrets, written):
        Secret('Ta"j\xa0&<ż>%1' if "&nbsp;" in written else 'Ta"j &<ż>%1')
        assert hide_secrets(f'<input value="{written}">') == '<input value="****">'

    @allure.story("With personal data masked, a failed expect does not quote the page at all")
    @pytest.mark.regression
    def test_masked_personal_data_drops_the_page_text(self, personal_data_masked):
        text = "Locator expected to be visible\nAria snapshot:\n- text: John Doe"
        assert al._clean(text) == "Locator expected to be visible\nAria snapshot: withheld"

    @allure.story("A failed request does not print the session it was sent with")
    @pytest.mark.regression
    def test_failed_request_hides_the_session(self):
        text = al._clean(
            "APIRequestContext.fetch: connect ECONNREFUSED\n  - → GET http://sut/x\n"
            "    - accept: */*\n    - Authorization: Bearer abc\n    - X-Api-Key: k1\n    - X-Auth-Token: t1\n    - cookie: session=xyz; a=b\n"
            "  - ← 302 Found\n    - set-cookie: session=new; Path=/"
        )

        assert text.endswith(
            "accept: */*\n    - Authorization: ****\n    - X-Api-Key: ****\n    - X-Auth-Token: ****\n    - cookie: ****\n"
            "  - ← 302 Found\n    - set-cookie: ****"
        )

    @allure.story("Only a header has a dash before it: the message of an error stays")
    @pytest.mark.regression
    @pytest.mark.parametrize("text", [
        "token: must not be empty", "csrf_token: The CSRF token is missing.", "token: str = answer()['x']",
        "\n" * 20_000, ("-" * 80 + "\n") * 1_000,     # an earlier pattern needed minutes for these
    ], ids=["message", "form error", "source line", "empty lines", "separators"])
    def test_what_is_no_header_stays(self, text):
        assert al._clean(text) == text

    @allure.story("A Secret in a form or in the parameters arrives")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("part", "verb"),
        [("params", "get"), ("params", "head")]
        + [("form", verb) for verb in ("post", "put", "patch", "delete", "fetch")],
    )
    def test_a_secret_reaches_the_server(self, no_known_secrets, part, verb):
        def receive(*_args, **kwargs):
            # What Playwright does with them.
            sent = {name: str(value) for name, value in kwargs[part].items()}
            assert sent == {"password": "p&ss1", "page": "2"}
            raise LookupError("received")

        api = SimpleNamespace(_sync=lambda result: result, _impl_obj=SimpleNamespace(**{verb: receive}))
        api._mapping = SimpleNamespace(to_impl=lambda value: value)
        with pytest.raises(LookupError, match="received"):
            getattr(al.APIRequestContext, verb)(api, "http://sut/x", **{part: {"password": Secret("p&ss1"), "page": 2}})

    @allure.story("The outcome line is ONE line, and the exception is re-raised unchanged")
    @pytest.mark.regression
    def test_first_line_only_and_exception_propagates(self):
        al.enable_action_logging()
        records, lg, handler, previous_level = self._capture()
        raised: list[BaseException] = []

        class _MultilineBoom:
            """A fake whose DELEGATED call raises the shape Playwright produces.

            ``_sync`` has to exist: the real ``Locator.click`` resolves it before
            evaluating its argument, so without it the fake dies on a one-line
            ``AttributeError`` and the first-line slicing below is never
            exercised — which is exactly how an earlier version of this test
            passed while proving nothing.
            """

            class _Impl:
                _selector = "button.boom"

                def click(self, **kwargs):
                    # Stashed so the assertion below can check the caller gets back the
                    # SAME object: asserting the TYPE only would pass against a
                    # wrapper that caught and re-built it, which is exactly what
                    # "re-raised untouched" rules out.
                    boom = RuntimeError(
                        "Locator.click: Timeout 5000ms exceeded.\n"
                        "Call log:\n  - waiting for locator('button.boom')"
                    )
                    raised.append(boom)
                    raise boom

            _sync = staticmethod(lambda result: result)

            @property
            def _impl_obj(self):
                return self._Impl()

        try:
            with pytest.raises(RuntimeError) as excinfo:   # observes, does not decide
                al.Locator.click(_MultilineBoom())
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        # Re-raised UNCHANGED: the very object the delegated call raised, not a
        # rebuilt one of the same type.
        assert excinfo.value is raised[0]

        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert failed
        # Playwright packs its whole call log into str(exc); a line-per-action
        # trail must not swallow twenty lines of it.  Both assertions are
        # load-bearing: the fake raises a REAL three-line message, so dropping
        # the ``.splitlines()[0]`` turns the first two red.  The third is a
        # sanity check that we are reading the right record at all — it survives
        # that mutation on purpose, because the mutant message still opens with
        # the same first line.
        assert chr(10) not in failed[0].getMessage()
        assert "Call log" not in failed[0].getMessage()
        assert "Timeout 5000ms exceeded." in failed[0].getMessage()


@allure.epic("Framework")
@allure.feature("Action logging — assertions")
class TestAssertionsReachTheReport:
    """``expect(locator).<matcher>()`` must be visible, and say what it checked.

    The proxy wraps the ASSERTION OBJECT rather than ``expect``, because
    ``expect(locator)`` only builds it: the expectation, the timeout and the
    outcome all belong to the matcher call that follows.  Logging at construction
    time — what this suite did before — could name the element and nothing else,
    filed a line even when no matcher ran, and left the Allure tree with no
    record of any assertion at all.
    """

    @staticmethod
    def _capture():
        """Own handler rather than caplog: independent of propagate/level setup.

        Same shape as ``TestOutcomeLogging._capture`` and deliberately a separate
        copy — a test class that reaches into another one breaks the moment
        either is renamed or reordered.
        """
        import logging

        records: list[logging.LogRecord] = []

        class _Collect(logging.Handler):
            def emit(self, record): records.append(record)

        lg = logging.getLogger("core.actions")
        handler = _Collect()
        previous_level = lg.level
        lg.addHandler(handler)
        lg.setLevel(logging.DEBUG)
        return records, lg, handler, previous_level

    @allure.story("A passing matcher names the element, the matcher and the expected value")
    @pytest.mark.regression
    def test_passing_matcher_is_logged(self):
        target = _FakeAssertions()
        proxy = al.AssertionsProxy(
            target, "[CartPage.summary_total] #summary-total", "[CartPage.summary_total]",
            allure_steps=False,
        )
        records, lg, handler, previous_level = self._capture()
        try:
            def assert_total():        # stands in for a page object
                proxy.to_have_value("42.00")
            assert_total()
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        assert target.seen == ["42.00"], "the matcher was not delegated to"
        line = next(r for r in records if "Expect" in r.getMessage())
        # "Expect", not "Assert": under the layer contract every expect() call
        # site lives in pages/, so these are page objects settling a view. Calling
        # them assertions sent readers looking for the test's own ``assert``
        # statement — which no proxy can see.
        #
        # The TRAIL carries the full label, selector and all; the Allure step
        # title is built from the short one. Same split as the action wrapper.
        assert line.getMessage().endswith(
            "Expect [CartPage.summary_total] #summary-total to have value = '42.00'"
        )
        # stacklevel contract: the record names the CALLER, not the wrapper.
        assert line.funcName == "assert_total"

    @allure.story("A failed matcher is warned about, first line only")
    @pytest.mark.regression
    def test_failed_matcher_is_warned_about(self):
        import logging
        import re

        proxy = al.AssertionsProxy(
            _FakeAssertions(), "[X.thing] #x", "[X.thing]", allure_steps=False,
        )
        records, lg, handler, previous_level = self._capture()
        try:
            def check():
                try:
                    proxy.not_to_be_visible()
                except AssertionError:
                    pass               # a CAUGHT failure — the invisible case
            check()
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        failures = [r for r in records if "FAILED after" in r.getMessage()]
        assert len(failures) == 1, "exactly one outcome line per failed assertion"
        assert failures[0].levelno == logging.WARNING     # the level is the signal
        assert failures[0].funcName == "check"            # stacklevel contract
        message = failures[0].getMessage()
        assert "Locator expected not to be visible" in message
        # The rest of a Playwright assertion message — actual value, call log —
        # belongs in the report, not in a line-per-step trail.
        assert "Call log" not in message
        assert "\n" not in message
        assert re.search(r"FAILED after \d+\.\ds: ", message)

    @allure.story("The proxy stays transparent for non-matcher attributes")
    @pytest.mark.regression
    def test_non_callables_pass_through(self):
        proxy = al.AssertionsProxy(
            _FakeAssertions(), "[X.thing] #x", "[X.thing]", allure_steps=False,
        )
        assert proxy.timeout == 30_000

    @allure.story("A renderer that raises must not stop the assertion")
    @pytest.mark.regression
    def test_unrenderable_argument_does_not_break_the_assertion(self):
        # Instrumentation observes; it never decides. `_wrap` guards its
        # renderers for the same reason — without this, an expected value whose
        # ``repr`` raises turns a logging concern into a test failure.
        class _Exotic:
            def __repr__(self): raise RuntimeError("repr blew up")

        class _Target:
            ran = False
            def to_have_value(self, v): type(self).ran = True

        target = _Target()
        al.AssertionsProxy(target, "[X.y] #y", "[X.y]", False).to_have_value(_Exotic())
        assert target.ran, "the renderer failure swallowed the assertion"

    @allure.story("A failing matcher still raises — the proxy observes, it does not decide")
    @pytest.mark.regression
    def test_failure_propagates(self):
        proxy = al.AssertionsProxy(
            _FakeAssertions(), "[X.thing] #x", "[X.thing]", allure_steps=False,
        )
        with pytest.raises(AssertionError):
            proxy.not_to_be_visible()


@allure.epic("Framework")
@allure.feature("Action logging — assertions honour the value gates")
class TestAssertionsRespectMasking:
    """An assertion's EXPECTED value is as sensitive as a ``fill`` payload.

    ``expect(pw).to_have_value(secret)`` states the secret, so it passes the same
    two gates the action and read wrappers apply: ``FW_LOG_LOCATE_VALUES=false``
    redacts to a length, and otherwise the keyword mask fires on the element's
    label.  Both were missing when the proxy first landed — this pins them, and
    pins the failure line too, because Playwright's own first line restates the
    expected value and would otherwise hand back in clear what the title masked.
    """

    PW_LABEL = "[LoginPage.password field] input[name='password']"
    PLAIN_LABEL = "[CartPage.summary_total] #summary-total"

    @staticmethod
    def _line(label, matcher_name, value, *, raises=False):
        import logging

        records: list[logging.LogRecord] = []

        class _Collect(logging.Handler):
            def emit(self, record): records.append(record)

        class _Target:
            def to_have_value(self, v):
                if raises:
                    raise AssertionError(
                        "Locator expected to have Value 'hunter2'\n"
                        "Actual value: hunter2\nCall log:\n  - x"
                    )

            def to_have_count(self, n): pass

        lg = logging.getLogger("core.actions")
        handler = _Collect()
        previous_level = lg.level
        lg.addHandler(handler)
        lg.setLevel(logging.DEBUG)
        try:
            proxy = al.AssertionsProxy(_Target(), label, "[short]", False)
            try:
                getattr(proxy, matcher_name)(value)
            except AssertionError:
                pass
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)
        return records

    @allure.story("A secret expected value is keyword-masked in the trail")
    @pytest.mark.regression
    def test_sensitive_expected_value_is_masked(self):
        line = self._line(self.PW_LABEL, "to_have_value", "hunter2")[0].getMessage()
        assert "hunter2" not in line, "the password reached the trail in clear"
        assert line.endswith("to have value = '*******'")   # len('hunter2') == 7

    @allure.story("A non-sensitive expected value keeps its diagnostic detail")
    @pytest.mark.regression
    def test_plain_expected_value_is_not_masked(self):
        line = self._line(self.PLAIN_LABEL, "to_have_value", "42.00")[0].getMessage()
        assert line.endswith("to have value = '42.00'")

    @allure.story("FW_LOG_LOCATE_VALUES=false redacts every expected value to a length")
    @pytest.mark.regression
    def test_values_off_redacts_to_length(self):
        override_settings(Settings(log_locate_values=False))
        try:
            plain = self._line(self.PLAIN_LABEL, "to_have_value", "42.00")[0].getMessage()
            secret = self._line(self.PW_LABEL, "to_have_value", "hunter2")[0].getMessage()
        finally:
            reset_settings()
        assert plain.endswith("to have value = '<5 chars>'")
        assert secret.endswith("to have value = '<7 chars>'")
        assert "hunter2" not in secret

    @allure.story("A non-string expectation is structural, not a credential — left alone")
    @pytest.mark.regression
    def test_non_string_expectation_is_left_alone(self):
        # Redacting to_have_count(3) to '<1 chars>' would cost diagnostics for a
        # value that cannot carry a secret.
        line = self._line(self.PLAIN_LABEL, "to_have_count", 3)[0].getMessage()
        assert line.endswith("to have count = 3")

    @allure.story("A sensitive failure withholds Playwright's own text, which restates the expected value")
    @pytest.mark.regression
    def test_sensitive_failure_detail_is_withheld(self):
        records = self._line(self.PW_LABEL, "to_have_value", "hunter2", raises=True)
        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert len(failed) == 1
        message = failed[0].getMessage()
        # Measured: Playwright's line 1 is ``Locator expected to have Value 'x'``.
        assert "hunter2" not in message, "the secret came back via the failure detail"
        assert "<withheld: sensitive element" in message

    @allure.story("A (name, value) matcher reports BOTH args, both gated")
    @pytest.mark.regression
    def test_two_arg_matcher_reports_both(self):
        import logging

        records: list[logging.LogRecord] = []

        class _Collect(logging.Handler):
            def emit(self, record): records.append(record)

        class _Target:
            def to_have_css(self, name, value): pass

        lg = logging.getLogger("core.actions")
        handler = _Collect()
        previous_level = lg.level
        lg.addHandler(handler)
        lg.setLevel(logging.DEBUG)
        try:
            al.AssertionsProxy(_Target(), "[X.box] div#box", "[X.box]", False).to_have_css(
                "color", "rgb(255, 0, 0)"
            )
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        # Reporting args[0] alone named the PROPERTY as though it were the
        # expected value — a line that stated something untrue.
        assert records[0].getMessage().endswith(
            "to have css = 'color', 'rgb(255, 0, 0)'"
        )

    @allure.story("The keyword call form reports its expectation, masked, and names it")
    @pytest.mark.regression
    @pytest.mark.parametrize("label,value,tail", [
        ("[LoginPage.password field] input[name='password']", "hunter2",
         "to have value = value='*******'"),
        ("[CartPage.summary_total] #summary-total", "42.00", "to have value = value='42.00'"),
    ])
    def test_keyword_expectation_is_reported_and_gated(self, label, value, tail):
        import logging

        records: list[logging.LogRecord] = []

        class _Collect(logging.Handler):
            def emit(self, record): records.append(record)

        class _Target:
            def to_have_value(self, value=None, timeout=None): pass

        lg = logging.getLogger("core.actions")
        handler = _Collect()
        previous_level = lg.level
        lg.addHandler(handler)
        lg.setLevel(logging.DEBUG)
        try:
            al.AssertionsProxy(_Target(), label, "[short]", False).to_have_value(value=value)
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        message = records[0].getMessage()
        # Reading positional args only left this line stating no expectation at
        # all — safe, but silent about what was checked.
        assert message.endswith(tail)
        if "password" in label:
            assert value not in message

    @allure.story("A modifier keyword tunes the check and is not an expectation")
    @pytest.mark.regression
    def test_modifier_keywords_are_not_reported(self):
        import logging

        records: list[logging.LogRecord] = []

        class _Collect(logging.Handler):
            def emit(self, record): records.append(record)

        class _Target:
            def to_be_visible(self, timeout=None, ignore_case=None): pass

        lg = logging.getLogger("core.actions")
        handler = _Collect()
        previous_level = lg.level
        lg.addHandler(handler)
        lg.setLevel(logging.DEBUG)
        try:
            al.AssertionsProxy(_Target(), "[X.t] input#t", "[X.t]", False).to_be_visible(
                timeout=5000
            )
        finally:
            lg.removeHandler(handler)
            lg.setLevel(previous_level)

        # ``timeout`` rides on ALL 52 matchers; reporting it as an
        # expectation would put a budget in every assertion line.
        assert records[0].getMessage().endswith("to be visible")

    @allure.story("A non-sensitive failure keeps the full first line")
    @pytest.mark.regression
    def test_plain_failure_detail_is_kept(self):
        records = self._line(self.PLAIN_LABEL, "to_have_value", "42.00", raises=True)
        failed = [r for r in records if "FAILED after" in r.getMessage()]
        assert len(failed) == 1
        message = failed[0].getMessage()
        assert "Locator expected to have Value" in message, "over-withheld a safe detail"
        assert "Call log" not in message and "\n" not in message
