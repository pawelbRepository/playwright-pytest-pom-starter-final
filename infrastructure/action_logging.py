"""Selenium-style action + locate logging for the native Playwright suite.

**ON by default** (toggle with ``FW_LOG_ACTIONS``). Emits one INFO line per
click / fill / select / press … AND per explicit ``wait_for`` into the
framework logger — a Selenium-grade "what happened" trail in the text ``.log``.

The two ``Locator`` wrappers also record the OUTCOME: if the delegated call
raises, a second line follows — ``… FAILED after 5.0s: Locator.click: Timeout
5000ms exceeded.`` — and the exception is re-raised untouched.  The
non-element wrappers (``Keyboard.press`` / ``Page.goto`` / ``Page.wait_for_url``
/ ``Page.reload``) log intent only.  Without it the trail was
byte-identical for a click that succeeded in 50 ms and one that burned its whole
timeout, and a CAUGHT failure left no trace at all.  A failed action logs its
outcome at WARNING — except ``wait_for``, whose "not there yet" is an answer a
page object asks for, at DEBUG — and the read/query trail at its own DEBUG.
Each line carries the element's **variable name** when the ``Locator`` was tagged
(BasePage auto-tag on ``@property`` locators, or the :func:`named` helper on
builder / derived locators); otherwise the raw selector, as before.

Every line is also stamped with its **call site**, in the log's source slot right
after the level — so the trail says not just *what* was done to *which* element
but *who ran the step*::

    2026-08-13 09:24:12 [INFO] checkout_shipping_page.fill_shipping:65: Fill [CheckoutShippingPage.city] … = 'London'

That comes from the FORMAT
(``%(asctime)s [%(levelname)s] %(module)s.%(funcName)s:%(lineno)d: %(message)s``,
in pytest.ini's ``log_format`` and the file handler in ``tests/conftest.py``;
note the logger NAME is deliberately not rendered, so do not grep the trail for a
channel prefix) plus
``stacklevel=_CALLER_STACKLEVEL`` on every WRAPPER log call in this module (the
module's own install and diagnostic lines log about themselves and pass none):
the wrappers log
on behalf of their caller, so without it each record would resolve to
``action_logging.logged`` and name only the wrapper. The bracketed ``[Owner.name]``
names the **runtime** page-object class that performed the step — for an
inherited locator that is the SUBCLASS, not the class declaring it (a
``_row_for_sku`` declared on ``CartPage`` logs as ``[V2CartPage.cart row …]``
when the factory resolved the v2 override). The source slot instead names the
module/method that *invoked* the step, so the two diverge for shared components:
a ``[FlashMessages.success]`` line points at ``flash_messages.wait_for_success``,
and the page that triggered it is the action logged immediately above. Lines
that touch no ``Locator`` at all (``base_page.open`` emitting ``Open url …``)
carry a source slot but no bracket.

Read/query trail at DEBUG, gated by ``FW_LOG_LOCATES`` — the "which element
was located" trail (is_visible / count / inner_text / …). **ON by default** in
this project (``Settings.log_locates = True``); it is verbose, so it is
auto-suppressed on pytest-xdist workers and can be silenced with
``FW_LOG_LOCATES=false``. VALUE-returning reads show the actual value read
(**``Settings.log_locate_values = True`` by default** — a deliberate project
choice), with secrets (password/card/token) masked by keyword — always, with
one carve-out: an element that carries a MESSAGE rather than a value
(``_MESSAGE_ELEMENTS``) is never masked, because a token landing in the
container is not a reason to hide a validation string — and
common customer PII (email / name / address / city / zip) masked **only when
``FW_MASK_PERSONAL_DATA=true``** (OFF by default — this framework targets test
rigs with fabricated seed data). With the knob off, PII field text lands in the
``.log`` like ordinary field text (product & category names, quantities, search terms).
Set ``FW_LOG_LOCATE_VALUES=false`` to redact every read value AND every
``fill``/``type`` payload to its length only (``-> <12 chars>``; payload
parity). ``FW_ALLURE_READ_STEPS=false`` keeps the read trail in
the ``.log`` but stops emitting the reads as Allure steps — an actions-only
report without losing the forensic text trail.

Names PROPAGATE through derivation (``.first`` / ``.last`` / ``.filter`` /
``.nth`` / ``.locator`` / ``.get_by_*``), so a named locator keeps its name after
chaining. ``expect(...)`` assertions are logged separately in ``tests/conftest.py``
(it must be patched BEFORE page modules import it by name).

The framework keeps no element-helper layer: page objects call native ``Locator``
methods directly. This is a single, central instrumentation of those methods —
Playwright's own Trace Viewer (``--tracing=on``) and ``DEBUG=pw:api`` remain the
richer native diagnostics. See ``INTENTIONAL_DECISIONS.shared.md``.
"""
from __future__ import annotations

import logging
import os
import re
import sys
import time
from contextlib import contextmanager, suppress
from functools import wraps
from typing import TYPE_CHECKING, ParamSpec, TypeVar

from playwright.sync_api import (
    APIRequestContext, Keyboard, Locator, Page,
)

import allure
from allure_commons import hookimpl, plugin_manager
from config.settings import get_settings
from utils.secret import Secret, hide_secrets, known_secrets, remember_secret

if TYPE_CHECKING:
    from collections.abc import Callable

T = TypeVar("T")
P = ParamSpec("P")

logger = logging.getLogger("core.actions")

_PATCHED = False
# Selectors containing any of these have their FILLED value masked in the log.
# Substring match over selector + variable name, so keep tokens collision-safe:
# "auth" (author/authorize) and "code" (coupon, zip) are deliberately NOT listed —
# they would keyword-mask ordinary fields.  "pin", "otp" and "ssn" are looked for as
# words (``_SHORT_SECRETS``), because of spinner, hotPrice and businessName.
#
# TWO tiers (user decision 2026-07-23): SECRETS are masked ALWAYS (password /
# card / token); PERSONAL data (email / name / address / phone) is masked
# only when ``FW_MASK_PERSONAL_DATA=true``, because on the test
# rigs this framework targets the "personal" data is FABRICATED seed data and
# masking it (``Fill [last name] … = '****'``) destroys the log's diagnostic
# value. Flip the knob on for any environment carrying real customer data.
# The name tokens are QUALIFIED (never a bare ``name``) so they mask the PII
# inputs WITHOUT masking a product or category ``name`` (``#product-name`` /
# ``admin-category-name``), which is not PII.  All THREE spellings are listed
# because this repo uses all three: v2 markup is hyphenated
# (``profile-first-name-input``), v1 markup is underscored (``#first_name``),
# and the auto-tag label is spaced — ``BasePage`` builds it as
# ``attr_name.strip("_").replace("_", " ")``, so ``_first_name`` becomes
# ``first name``.  Listing only the hyphenated form left the v1 name fields
# unmasked with the knob ON — and any label whose selector carried no hyphenated
# token either (a label beside a v2 selector was already covered BY that
# selector, since ``_mask_loc`` searches selector and label together).
_SECRETS = (
    "password", "passwd", "pwd", "cvv", "cvc", "secret",
    "token", "passphrase", "mfa", "apikey", "api_key",
    "one-time-code", "hasło", "haslo", "passwort", "kennwort",
    # Payment card — QUALIFIED: the bare "card" token masked UI "card"
    # layout reads (wishlist-card, admin-order-detail-card, order numbers/SKUs).
    # These match the payment number/expiry fields + the review summary, never a
    # product/wishlist card. "expiry" has no other covering token.
    "card_number", "card-number", "card number", "cardnumber",
    "payment-card", "payment card", "expiry", "card-expiry", "card_expiry",
)
# Only where a word starts or ends, or before what such a field is called (``loginotpcode``).
_SHORT_SECRETS = re.compile(
    r"(?<![a-z])(?:pin(?![a-z])|t?otp|ssn)|(?:otp|ssn)(?=$|[^a-z]|code|input|field|box)"
)
_NEW_WORD = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")    # userPin, PINCode
_PERSONAL = (
    "email", "address", "street", "shipping",
    # ``shipping`` covers the ORDER SUMMARY reads (``#order-detail-shipping`` /
    # ``#order-shipping`` and their v2 twins), whose text is the whole postal
    # address.  Without it the same address was asterisked on the review page
    # (``review-shipping-address`` matches ``address``) and printed in full on
    # the confirmation page one step later.  Checked against every selector in
    # ``pages/`` (the ``locator(...)`` sites plus the row-relative string
    # templates they compose):
    # every other ``shipping`` hit is either a PII form field or a non-value
    # element (the form container, read as a bool; the submit button, clicked).
    "city", "zip", "postal", "phone", "iban", "dob",
    # Name — all three spellings (see the note above): hyphenated (v2 markup),
    # underscored (v1 markup), spaced (the auto-tag label).
    "full-name", "full_name", "full name",
    "first-name", "first_name", "first name",
    "last-name", "last_name", "last name",
)


def _sensitive_tokens() -> tuple:
    """Active mask tokens: secrets always; personal data behind the knob."""
    try:
        if get_settings().mask_personal_data:
            return _SECRETS + _PERSONAL
    except Exception:
        pass
    return _SECRETS
_selector_warned = False


def _selector(loc: "Locator") -> str:
    """Best-effort selector string. Warns ONCE if PW internals moved, so a
    version bump that breaks the private-attr path is a loud signal, not a silent
    fall-back to opaque ``repr()``."""
    global _selector_warned
    try:
        # Private attribute on purpose — stable across Playwright 1.x, and the
        # only way to recover the selector string a Locator was built from.
        return loc._impl_obj._selector
    except Exception:
        if not _selector_warned:
            _selector_warned = True
            logger.warning(
                "action_logging: Locator._impl_obj._selector unavailable — "
                "Playwright internals changed; action logs fall back to repr()."
            )
        return repr(loc)


def _qualified_name(loc: "Locator") -> str | None:
    """``Owner.name`` when the Locator carries an owning class, else the bare name."""
    name = getattr(loc, "_fw_name", None)
    if not name:
        return None
    owner = getattr(loc, "_fw_owner", None)
    return f"{owner}.{name}" if owner else name


def _label(loc: "Locator") -> str:
    """Selector prefixed with the element's ``[Owner.variable name]`` when the
    Locator carries one (set by BasePage auto-tag or :func:`named`); otherwise
    the raw selector."""
    name = _qualified_name(loc)
    return f"[{name}] {_selector(loc)}" if name else _selector(loc)


def _allure_label(loc: "Locator") -> str:
    name = _qualified_name(loc)
    return f"[{name}]" if name else _selector(loc)


def named(loc: "Locator", label: str, owner: object | None = None) -> "Locator":
    """Explicitly name a locator built OUTSIDE a ``@property`` (a builder method,
    e.g. ``field_by_label``) so it shows a name in the log. Transparent — returns
    *loc* unchanged. ``@property`` locators are named automatically by BasePage;
    this is the opt-in escape hatch for the residual builder / dynamic cases.

    ``owner`` (optional) stamps the OWNING page-object class into the label —
    pass ``self`` from a builder method and the log reads
    ``Click [CartPage.cart row SKU-001] …`` instead of a bare element name.
    Accepts the instance itself (its runtime class name is used) or a string."""
    try:
        loc._fw_name = label
        if owner is not None:
            loc._fw_owner = owner if isinstance(owner, str) else type(owner).__name__
    except Exception:
        pass
    return loc


def reader_step(title: str) -> "Callable[[Callable[P, T]], Callable[P, T]]":
    """``@allure.step`` for a page-object READER (a ``get_*`` that returns a value),
    shown in the report only while ``FW_ALLURE_READ_STEPS`` is on.

    Use it instead of ``@allure.step`` on readers: a plain step stays in the
    report with ``FW_ALLURE_READ_STEPS=false``, so the report would not be the
    actions-only view that knob describes.  The domain-level name ("Get cart
    total" reads better than the selector-level "Read text [x]" under it) is
    kept while the knob is on.  Actions keep ``@allure.step``: they are always
    reported.  ``tests/unit/test_reader_steps_units.py`` holds every ``get_*``
    in ``pages/`` to this.

    The knob is read at CALL time, not at decoration time, so the singleton a
    test session installs (after this module is imported) is the one that
    decides.  ``.log`` lines are unaffected either way.
    """
    def decorate(func: "Callable[P, T]") -> "Callable[P, T]":
        stepped = allure.step(title)(func)

        @wraps(func)
        def wrapper(*args: "P.args", **kwargs: "P.kwargs") -> T:
            __tracebackhide__ = True  # a failing reader's traceback starts at the reader
            if get_settings().allure_read_steps:
                return stepped(*args, **kwargs)
            return func(*args, **kwargs)

        wrapper._fw_reader_step = True
        return wrapper

    return decorate


#: Elements that CARRY A MESSAGE rather than a value.  Checked before the token
#: match, because a mask token can land in the CONTAINER instead of the data:
#: ``[data-testid='change-password-form'] .form-text.text-danger`` holds a
#: WTForms validation string — the exact text its tests assert on — and the word
#: "password" in the form id put it behind asterisks on every run, knob or no
#: knob.  Same shape as the qualified ``card`` tokens above, one level up.
#: Measured over every selector in ``pages/`` — the ``locator(...)`` sites
#: plus the row-relative string templates they compose: exactly ONE matches (the
#: change-password error text above), and no input field is in scope, so this
#: cannot unmask a real secret.
_MESSAGE_ELEMENTS = ("text-danger", "invalid-feedback", "form-text")


def _is_sensitive(haystack: str) -> bool:
    """Would a value read from this element be masked?

    Split out of :func:`_mask` so the answer has ONE source of truth: the mask
    itself asks it, and so does :class:`AssertionsProxy`, which needs the
    QUESTION as well as the answer — it withholds Playwright's own failure text
    for a sensitive element, and that text is not a value it can mask.
    """
    low = haystack.lower()
    if any(marker in low for marker in _MESSAGE_ELEMENTS):
        return False
    words = _NEW_WORD.sub(" ", haystack).lower()
    return bool(_SHORT_SECRETS.search(words)) or any(tok in low for tok in _sensitive_tokens())


def _mask(selector: str, value: str) -> str:
    return "*" * len(value) if _is_sensitive(selector) else value


def _mask_loc(loc: "Locator", value: str) -> str:
    """Keyword-mask (via :func:`_mask`) over the selector AND the element's variable
    name — so a field named e.g. ``password_input`` is masked even when its selector
    carries no keyword. Under the default (``FW_LOG_LOCATE_VALUES=true``, values
    revealed) this keyword mask is the primary thing keeping obvious secrets masked
    in read-backs and in ``fill``/``type`` logs; only ``FW_LOG_LOCATE_VALUES=false``
    redacts every read value to its length (a path that bypasses ``_mask_loc``)."""
    haystack = f"{_selector(loc)} {getattr(loc, '_fw_name', '') or ''}"
    return _mask(haystack, str(value))


_HIDING_SECRETS = False


def _remember_typed_secret(loc: "Locator", value: object) -> None:
    """Note what is about to be typed into a secret field.  A ``Secret`` is known already."""
    haystack = f"{_selector(loc)} {getattr(loc, '_fw_name', '') or ''}"
    if isinstance(value, str) and _is_sensitive(haystack):
        remember_secret(value)


# Playwright prints a header as "    - x-api-key: ...".  Without the dash "token: must not be
# empty" is the message of an error.
_AUTH_HEADER = re.compile(
    r"^([^\w\n]*+(?:(?:proxy-|set-)?(?:cookie|authorization)|(?<=- )[\w-]*(?:token|api-?key)): ).+$",
    re.IGNORECASE | re.MULTILINE,
)


def _clean(text: str) -> str:
    """*text* without secrets, tokens and the session a failed API call prints.

    A failed ``expect`` ends with an "Aria snapshot": the page as text, with what the
    fields hold.  The snapshot escapes and collapses some characters, so it is dropped
    when a secret made of them is still recognisable, and with ``FW_MASK_PERSONAL_DATA``
    always.
    """
    def bare(text: str) -> str:
        return re.sub(r'[\s"\\]', "", text)

    text, header, snapshot = hide_secrets(_AUTH_HEADER.sub(r"\1****", text)).partition("\nAria snapshot:")
    escaped = [bare(secret) for secret in known_secrets if bare(secret) != secret] if header else []
    if header and (
        get_settings().mask_personal_data or any(secret in bare(snapshot) for secret in escaped)
    ):
        snapshot = " withheld"
    return text + header + snapshot


def _cleaned(value: object) -> object:
    """*value* with every text in it cleaned: a list, a dict, or a part of a result or a report."""
    if isinstance(value, str):
        return _clean(value)
    if isinstance(value, dict):
        return {name: _cleaned(part) for name, part in value.items()}
    if isinstance(value, (list, tuple)):
        make = getattr(type(value), "_make", type(value))   # of a named tuple
        return make([_cleaned(part) for part in value])
    if type(value).__module__.startswith(("allure_commons.", "_pytest.")) and hasattr(value, "__dict__"):
        for name, part in vars(value).items():
            setattr(value, name, _cleaned(part))
    return value


@contextmanager
def _never_fatal(what: str):
    """A gate that meets something odd says so, and lets the run go on."""
    try:
        yield
    except Exception:
        logger.warning("Secrets may be left in %s: it could not be cleaned", what, exc_info=True)


def hide_in_exception(exc: BaseException | None) -> None:
    """Clean an exception and those it was raised from, before pytest writes them down.

    Cleaning the report is not enough: pytest cuts the text into lines there, and the page
    a failed ``expect`` quotes is recognised only as a whole.
    """
    seen: set[int] = set()
    waiting = [exc]
    while waiting:
        exc = waiting.pop()
        if exc is None or id(exc) in seen:
            continue
        seen.add(id(exc))
        waiting += [exc.__cause__, exc.__context__, *getattr(exc, "exceptions", ())]
        with _never_fatal(f"a {type(exc).__name__}"):
            exc.args = tuple(_clean(arg) if isinstance(arg, str) else arg for arg in exc.args)
            for name in ("_message", "msg"):    # what Playwright's ``Error`` and ``pytest.fail`` print
                if isinstance(getattr(exc, name, None), str):
                    setattr(exc, name, _clean(getattr(exc, name)))
            if notes := getattr(exc, "__notes__", None):
                exc.__notes__ = [_clean(note) for note in notes]


def hide_in_report(report) -> None:
    """Clean the report of a test: its traceback, also the arguments ``--tb=long`` adds, what
    the test printed and what ``record_property`` puts into a JUnit file."""
    with _never_fatal("the report of pytest"):
        report.longrepr = _cleaned(report.longrepr)
        report.sections = [(title, _clean(text)) for title, text in report.sections]
        report.user_properties = [(name, _cleaned(value)) for name, value in report.user_properties]
        if context := getattr(report, "context", None):     # what ``subtests.test`` was given
            for name in ("msg", "kwargs"):
                object.__setattr__(context, name, _cleaned(getattr(context, name)))


class _AllureGate:
    """Every result passes here on its way to the disk: titles, parameters and errors of
    tests, steps and fixtures, the project's own ones too."""

    @hookimpl(tryfirst=True)
    def report_result(self, result) -> None:
        with _never_fatal("a result of Allure"):
            _cleaned(result)

    @hookimpl(tryfirst=True)
    def report_container(self, container) -> None:
        with _never_fatal("a fixture of Allure"):
            _cleaned(container)


def _hide_in_the_log() -> None:
    """Clean every log record, whoever writes it, and the exception it carries."""
    make_record = logging.getLogRecordFactory()

    def make_clean_record(*args, **kwargs) -> logging.LogRecord:
        record = make_record(*args, **kwargs)
        with suppress(Exception):   # a wrong format string is reported where it is printed
            text = record.getMessage()
            if (clean := _clean(text)) != text:
                record.msg, record.args = clean, None
        if record.exc_info:     # a formatter takes this text instead of making its own
            record.exc_text = _clean(logging.Formatter().formatException(record.exc_info))
        return record

    logging.setLogRecordFactory(make_clean_record)


def _hide_typed_secret(exc: Exception, loc: "Locator", value: object) -> None:
    """Take a secret out of the exception a failed ``fill`` / ``type`` raised.

    Playwright repeats the typed value in its call log (``- fill("<password>")``),
    so the console, test.log and both reports would print it.  Other values stay
    readable, because the text that could not be typed often explains the failure
    — unless ``FW_LOG_LOCATE_VALUES=false`` hides them all.
    """
    if not isinstance(value, str) or not value:
        return
    haystack = f"{_selector(loc)} {getattr(loc, '_fw_name', '') or ''}"
    if not (
        isinstance(value, Secret)
        or _is_sensitive(haystack)
        or not get_settings().log_locate_values
    ):
        return
    # Concatenation reads the raw text; an f-string of a Secret would give ****.
    # With its quotes, so that a password "admin" does not blank out /admin/login.
    quoted = '"' + value + '"'
    exc.args = tuple(
        arg.replace(quoted, '"****"') if isinstance(arg, str) else arg for arg in exc.args
    )
    if isinstance(getattr(exc, "_message", None), str):  # what ``Error.message`` returns
        exc._message = exc._message.replace(quoted, '"****"')


def enable_secret_hiding() -> None:
    """Keep secrets and tokens out of everything a run leaves behind.  Idempotent.

    There are three ways out, and each has one gate: a log record (here), a result of
    Allure (here) and the report of pytest (``pytest_runtest_makereport`` in conftest).
    So a step, a log line or an assertion a project adds is covered as well.

    Separate from the action log on purpose: it has to work with ``FW_LOG_ACTIONS=false``
    too.
    """
    global _HIDING_SECRETS
    if _HIDING_SECRETS:
        return

    def _guard(name: str, keyword: str) -> None:
        original = getattr(Locator, name)

        @wraps(original)
        def guarded(self, *args, **kwargs):
            __tracebackhide__ = True
            value = args[0] if args else kwargs.get(keyword)
            _remember_typed_secret(self, value)
            try:
                return original(self, *args, **kwargs)
            except Exception as exc:
                try:
                    _hide_typed_secret(exc, self, value)
                except Exception:  # pragma: no cover - never replace the real failure
                    pass
                raise

        setattr(Locator, name, guarded)

    def _send_real_secrets(name: str) -> None:
        original = getattr(APIRequestContext, name)

        @wraps(original)
        def guarded(self, *args, **kwargs):
            __tracebackhide__ = True
            for part in ("form", "params"):  # Playwright sends str(value), **** for a Secret
                if isinstance(kwargs.get(part), dict):
                    kwargs[part] = {
                        k: "".join(v) if isinstance(v, Secret) else v
                        for k, v in kwargs[part].items()
                    }
            return original(self, *args, **kwargs)

        setattr(APIRequestContext, name, guarded)

    for name, keyword in (("fill", "value"), ("type", "text"), ("press_sequentially", "text")):
        _guard(name, keyword)
    for name in ("fetch", "get", "post", "put", "patch", "delete", "head"):
        _send_real_secrets(name)
    _hide_in_the_log()
    plugin_manager.register(_AllureGate())
    _HIDING_SECRETS = True


#: Every wrapper here logs ON BEHALF OF its caller, so each log call passes
#: ``stacklevel=_CALLER_STACKLEVEL``: the record's ``module`` / ``funcName`` /
#: ``lineno`` then point at the page-object / workflow / test method that ran the
#: step instead of at this module's wrapper. The log FORMAT renders those fields
#: (``%(module)s.%(funcName)s:%(lineno)d`` — pytest.ini ``log_format`` +
#: ``tests/conftest.py``'s file handler), which is what puts the call site in the
#: line. Always exactly 2: the wrappers call ``logger.*`` directly in their own
#: body, so frame 1 is the wrapper and frame 2 is its caller.  The one exception
#: is :func:`_action_stacklevel` below.
_CALLER_STACKLEVEL = 2


def _action_stacklevel() -> int:
    """The stacklevel for an ACTION wrapper: 2, or 3 under ``_click_and_load``.

    ``BasePage._click_and_load`` clicks on behalf of a page-object method, so its
    own frame is skipped as well.  Otherwise every navigation in the trail would
    read ``base_page._click_and_load`` instead of the method that ran the step.
    """
    caller = sys._getframe(2)  # 0 = here, 1 = the wrapper, 2 = whoever called it
    return _CALLER_STACKLEVEL + (caller.f_code.co_name == "_click_and_load")

#: Two-space indent on every trail message. Applied HERE (once per emission point)
#: rather than in the ~20 renderer strings, so it cannot drift and the Allure step
#: titles — built from the same renderers — stay unindented.
_INDENT = "  "

#: Matcher keyword arguments that TUNE the check rather than state it.  Measured
#: across ``LocatorAssertions``: ``timeout`` rides on ALL 52 matchers,
#: ``ignore_case`` on 12, ``use_inner_text`` on 4 and ``pseudo`` on 1.  Every
#: OTHER parameter — ``expected`` / ``value`` / ``count`` / ``visible`` /
#: ``checked`` / ``ratio`` / … — is part of the expectation and belongs in the
#: trail.  A four-name denylist, not a 52-matcher table: the same reasoning that
#: lets one ``__getattr__`` rule cover every matcher.
_EXPECTATION_MODIFIERS = frozenset({"timeout", "ignore_case", "use_inner_text", "pseudo"})


class AssertionsProxy:
    """Makes each ``expect(locator).<matcher>()`` a trail line AND an Allure step.

    **Wraps the ASSERTION OBJECT, not ``expect`` itself, and that is the whole
    point.**  ``expect(locator)`` only BUILDS this object; the matcher call that
    follows is where the expectation, the timeout and the outcome live.  The
    older instrumentation logged one line from inside ``expect()``, so it could
    report WHICH element was about to be asserted but never what was expected of
    it nor whether it held — and it filed a line even when no matcher was called
    at all.  Worse, Playwright's matchers do not go through the instrumented
    ``Locator`` methods, so the REPORT saw nothing: the suite could assert fifty
    things and the Allure tree would not mention one of them.

    **Reads ``Expect [CartPage.title] to be visible``, not "Assert".**  The word
    names the API that produced the line, so a reader can grep the code for it —
    and, more importantly, it does not claim to be the TEST's assertion.  Under
    this framework's layer contract every one of the ``expect(...)`` call sites
    lives in ``pages/``: they are page objects settling a view before returning a
    value, while a test's own ``assert`` is a Python statement no instrumentation
    can see.  Titling a page object's settle "Assert" invites exactly one wrong
    conclusion — a report showing ``Assert [CartPage.title] to be visible``
    inside a step whose code reads ``assert cart.get_item_count() == 2`` looks
    like the assertion was mangled, when the two are simply unrelated.

    One ``__getattr__`` rule covers every matcher because the API is flat:
    ``LocatorAssertions`` exposes 55 public methods — 52 matchers, ``to_be_visible``
    and ``not_to_have_value`` alike, plus ``on`` / ``once`` / ``remove_listener`` —
    with no ``.not_`` property to special-case.
    Names print with underscores turned to spaces, which reads as English for all
    of them ("Expect [CartPage.summary total] to have text = '$40.00'") and needs no
    per-matcher mapping table to maintain.

    Non-callables and dunders pass straight through, so this stays a transparent
    stand-in for the object it wraps.

    **Both call forms report their expectation.**  Positional arguments render
    as bare values, keyword ones as ``name=value`` so the line says WHICH
    expectation it carries, and ``_EXPECTATION_MODIFIERS`` filters out the
    keywords that only tune the check.  Both forms go through :meth:`_expected`,
    so a secret is masked whichever way it was passed — an earlier revision read
    positional arguments only, which left ``to_have_value(value=secret)``
    logging the matcher with no value at all.
    """

    def __init__(
        self, orig: object, label: str, allure_label: str, allure_steps: bool
    ) -> None:
        self._orig = orig
        self._label = label
        # Short label for the step TITLE, full one (with selector) for the log —
        # the same split ``_wrap`` makes, and for the same reason: a report reads
        # as a list of intentions, while the trail is forensic and wants the
        # selector.  Passed in already rendered rather than resolved here, so this
        # class needs no opinion about what a Locator is.
        self._allure_label = allure_label
        self._allure_steps = allure_steps
        # Asked once, off the FULL label: it carries the getter name AND the
        # selector, so ``password field`` masks even when the selector does not
        # say so — the same haystack ``_mask_loc`` builds for actions and reads.
        self._sensitive = _is_sensitive(label)

    def _expected(self, value: object) -> str:
        """Render an expected value with the discretion the other wrappers apply.

        Parity, not a new policy.  ``_payload`` already redacts a ``fill``
        payload to its length under ``FW_LOG_LOCATE_VALUES=false`` and
        keyword-masks it otherwise, and the read wrapper does the same to a
        read-back.  An assertion's expected value is exactly as sensitive as
        either — ``expect(pw).to_have_value(secret)`` STATES the secret — so it
        passes the same two gates.

        Non-strings pass straight through as ``repr``: a count, a list or a
        compiled pattern is a structural expectation, never a credential, and
        redacting ``to_have_count(3)`` to ``'<1 chars>'`` would cost diagnostics
        for nothing.
        """
        if not isinstance(value, str):
            return repr(value)
        if not get_settings().log_locate_values:
            return repr(f"<{len(value)} chars>")
        return repr(_mask(self._label, value))

    def __getattr__(self, name: str):
        attr = getattr(self._orig, name)
        if name.startswith("_") or not callable(attr):
            return attr

        @wraps(attr)
        def stepped(*args, **kwargs):
            matcher = name.replace("_", " ")
            # EVERY positional arg, not just the first: four matchers take a
            # (name, value) pair — ``to_have_css`` / ``to_have_js_property`` and
            # their ``not_`` twins — and logging ``args[0]`` alone reported the
            # PROPERTY NAME as though it were the expected value.  Joining needs
            # no per-matcher table, which is the same reason ``__getattr__``
            # covers all 52 matchers with one rule.
            try:
                parts = [self._expected(a) for a in args]
                # ``k=v`` for the keyword form, so the line names WHICH
                # expectation it is reporting; modifiers are filtered out so a
                # bare ``to_be_visible(timeout=…)`` still states no expectation.
                parts += [
                    f"{k}={self._expected(v)}"
                    for k, v in kwargs.items()
                    if k not in _EXPECTATION_MODIFIERS
                ]
                expected = " = " + ", ".join(parts) if parts else ""
            except Exception:
                # Instrumentation must never break the thing it observes — the
                # same guard ``_wrap`` puts around its renderers, and the same
                # principle as the guarded WARNING below.  An expected value
                # whose ``repr`` raises would otherwise stop the assertion from
                # running at all, turning a logging concern into a test failure.
                expected = ""
            title = f"Expect {self._label} {matcher}{expected}"
            logger.info("%s%s", _INDENT, title, stacklevel=_CALLER_STACKLEVEL)
            started = time.monotonic()
            try:
                if self._allure_steps:
                    with allure.step(
                        f"Expect {self._allure_label} {matcher}{expected}"
                    ):
                        return attr(*args, **kwargs)
                return attr(*args, **kwargs)
            except Exception as exc:
                # WARNING, like a failed ACTION and unlike a failed ``wait_for``:
                # an assertion states a belief about the app, so its failure is
                # never a routine answer.  Most propagate and fail the test — but
                # the line matters most for a CAUGHT one, where the test still
                # goes green and the trail would otherwise show nothing at all.
                #
                # FIRST LINE ONLY: a Playwright assertion message carries the
                # locator, the expected and actual values and its own call log,
                # which belongs in the report rather than in a line-per-step
                # trail.  Line 2 is ``Actual value: …`` — the app's own data —
                # so taking line 1 already keeps that out.
                #
                # But line 1 is ``Locator expected to have Value 'x'``: it
                # restates the EXPECTED value, and would hand back in clear the
                # secret ``title`` has just masked.  For a sensitive element the
                # detail is therefore withheld rather than masked — it is prose,
                # not a value, so there is nothing to star out without
                # destroying it, and ``title`` above already says what was
                # expected.  The report keeps the full message either way.
                #
                # The logging is itself guarded by the same reasoning as
                # ``_wrap``: an exception raised while REPORTING the failure must
                # never replace the failure.
                detail = (
                    "<withheld: sensitive element — see the report>"
                    if self._sensitive
                    else (str(exc).splitlines() or [""])[0]
                )
                try:
                    logger.warning(
                        "%s%s FAILED after %.1fs: %s",
                        _INDENT,
                        title,
                        time.monotonic() - started,
                        detail,
                        stacklevel=_CALLER_STACKLEVEL,
                    )
                except Exception:  # pragma: no cover - diagnostics must not mask
                    pass
                raise

        return stepped



def enable_action_logging() -> None:
    """Idempotently instrument the sync ``Locator`` (+ ``Keyboard`` / ``Page``)
    for action, locate and (opt-in) read logging.

    No double-wrapping by construction: the three patched method sets —
    derivation (first/filter/nth/…), actions+wait (click/fill/…/wait_for) and
    reads (is_visible/count/…) — are DISJOINT, so install order is irrelevant
    for correctness (an earlier comment wrongly credited ordering).
    Derivation wrappers merely happen to be installed first.
    """
    global _PATCHED
    if _PATCHED:
        return
    # The flag is set at the very END of this function: an exception
    # mid-patching must NOT leave _PATCHED=True with logging half-installed.

    # If a future Playwright gives Locator __slots__, tagging silently fails
    # and names vanish everywhere; warn once so it is diagnosable.
    if getattr(Locator, "__slots__", None):
        logger.warning(
            "action_logging: Locator now defines __slots__ — element names may be "
            "unavailable; logs fall back to selectors."
        )

    settings = get_settings()

    # ── Propagate the name through derivation ──
    # ``some_named_locator.first`` / ``.filter(...)`` builds a NEW Locator that
    # would otherwise lose ``_fw_name``. Copy it across so the name survives.
    def _carry(dst, src):
        n = getattr(src, "_fw_name", None)
        if n and isinstance(dst, Locator):
            try:
                dst._fw_name = n
                o = getattr(src, "_fw_owner", None)
                if o:
                    dst._fw_owner = o
            except Exception:
                pass
        return dst

    for _p in ("first", "last"):                       # .first / .last are properties
        _orig_prop = getattr(Locator, _p, None)
        if isinstance(_orig_prop, property):
            setattr(Locator, _p, property(
                lambda self, _o=_orig_prop: _carry(_o.fget(self), self)
            ))

    def _mk_derive(orig: "Callable"):
        def wrapped(self, *args, **kwargs):
            return _carry(orig(self, *args, **kwargs), self)
        wrapped.__name__ = getattr(orig, "__name__", "derive")
        return wrapped

    for _m in ("nth", "filter", "locator", "get_by_role", "get_by_text",
               "get_by_label", "get_by_placeholder", "get_by_test_id",
               "get_by_title", "get_by_alt_text",
               # ``or_`` / ``and_`` are the readiness-race idiom (e.g. catalog_page:
               # ``self._grid.or_(self._empty).first.wait_for``); without wrapping
               # them the combined Locator logs nameless. The result
               # carries the RECEIVER's name — better than anonymous.
               "or_", "and_"):                          # these are methods
        _orig_m = getattr(Locator, _m, None)
        if _orig_m is not None:
            setattr(Locator, _m, _mk_derive(_orig_m))

    # ── action wrapper: log BEFORE delegating, at INFO ──
    def _wrap(name: str, render: "Callable[[Locator, tuple, dict, Callable], str]") -> None:
        original = getattr(Locator, name, None)
        if original is None:
            return

        # ``wait_for`` ANSWERS a question — "is it there yet?" — and "no" is a
        # routine answer a page object asks for on purpose (an optional element,
        # a retry that waits for the first attempt to take).  Reporting it at
        # WARNING dressed an answer up as a defect and buried the real warnings
        # in noise.  A ``wait_for`` that fails for real takes the test down with
        # it and is reported by the failure itself.  Every other wrapped method
        # is an ACTION on an element the caller believes is there, so ITS
        # failure is abnormal by construction and stays at WARNING.  The Allure
        # step of a caught ``wait_for`` still ends "broken" — allure marks every
        # step an exception leaves — so a red step under a green test is that
        # answer, not a hidden failure.
        failure_level = logging.DEBUG if name == "wait_for" else logging.WARNING

        def logged(self, *args, **kwargs):
            try:
                # Build BOTH strings straight from the renderer, passing the label
                # resolver to use: full ``_label`` for the log line, short
                # ``_allure_label`` for the Allure step title. This avoids a
                # ``str.replace(_label, _allure_label)`` that mangles an empty
                # label (replace("") inserts between every char) and double-
                # substitutes when the label text also appears in the value.
                description = render(self, args, kwargs, _label)
                allure_description = render(self, args, kwargs, _allure_label)
            except Exception:
                description = f"{name} {_label(self)}"
                allure_description = f"{name} {_allure_label(self)}"

            stacklevel = _action_stacklevel()
            logger.info("%s%s", _INDENT, description, stacklevel=stacklevel)

            started = time.monotonic()
            with allure.step(allure_description):
                try:
                    return original(self, *args, **kwargs)
                except Exception as exc:
                    # Record the OUTCOME, not just the intent.  Without this the
                    # trail is byte-identical for a click that succeeded in 50 ms
                    # and one that burned its whole timeout and failed — the
                    # elapsed time is the only thing that separates them, and
                    # subtracting timestamps by hand is not a diagnostic.
                    #
                    # FIRST LINE ONLY: Playwright packs its entire call log into
                    # ``str(exc)``; that belongs in the report, not in a
                    # line-per-action trail.  Verified payload-free for actions —
                    # the client builds line 1 as ``f"{apiName}: {error}"`` and
                    # prefixes the call log with a newline.  ``description`` is
                    # the renderer's own output, so ``fill``/``type`` payloads
                    # are already masked by ``_payload``.
                    #
                    # The logging is itself guarded: an exception raised while
                    # REPORTING the failure must never replace the failure.
                    # Same ``stacklevel`` as the line above: this call sits
                    # directly in the wrapper's body too.
                    try:
                        logger.log(
                            failure_level,
                            "%s%s FAILED after %.1fs: %s",
                            _INDENT, description, time.monotonic() - started,
                            (str(exc).splitlines() or [""])[0],
                            stacklevel=stacklevel,
                        )
                    except Exception:
                        pass
                    raise

        logged.__name__ = name
        logged.__qualname__ = f"Locator.{name}"
        logged._fw_action_logged = True   # marker for the M18 coverage meta-test
        setattr(Locator, name, logged)

    def _first_arg(a: tuple, k: dict, name: str) -> str:
        """The action's payload: positional first, else its keyword form —
        ``fill(value=...)`` / ``type(text=...)`` / ``press(key=...)`` previously
        logged an EMPTY value."""
        if a:
            return str(a[0])
        return str(k.get(name, ""))

    def _payload(loc: "Locator", value: str) -> str:
        """fill/type payload for the log — parity with the read redaction: an action's input is exactly as PII-laden as a read-back
        of the same field, yet only reads honoured FW_LOG_LOCATE_VALUES. With
        values revealed (default) obvious secrets stay keyword-masked."""
        if not settings.log_locate_values:
            return f"<{len(str(value))} chars>"
        return _mask_loc(loc, value)

    _wrap("click", lambda loc, a, k, label: f"Click {label(loc)}")
    _wrap("dblclick", lambda loc, a, k, label: f"Double-click {label(loc)}")
    _wrap("hover", lambda loc, a, k, label: f"Hover {label(loc)}")
    _wrap("fill", lambda loc, a, k, label: f"Fill {label(loc)} = {_payload(loc, _first_arg(a, k, 'value'))!r}")
    _wrap("type", lambda loc, a, k, label: f"Type into {label(loc)} = {_payload(loc, _first_arg(a, k, 'text'))!r}")
    # ``press_sequentially`` is Playwright's current name for ``type``; ``clear``
    # empties a field, which the next ``fill`` in the trail would not reveal.
    _wrap("press_sequentially", lambda loc, a, k, label: f"Type into {label(loc)} = {_payload(loc, _first_arg(a, k, 'text'))!r}")
    _wrap("clear", lambda loc, a, k, label: f"Clear {label(loc)}")
    _wrap("press", lambda loc, a, k, label: f"Press {_first_arg(a, k, 'key')!r} on {label(loc)}")
    _wrap("check", lambda loc, a, k, label: f"Check {label(loc)}")
    _wrap("uncheck", lambda loc, a, k, label: f"Uncheck {label(loc)}")
    _wrap("set_checked", lambda loc, a, k, label: f"Set checked={a[0] if a else k.get('checked')} on {label(loc)}")
    _wrap("select_option", lambda loc, a, k, label: f"Select option {a or k} on {label(loc)}")
    # set_input_files: kept wrapped for parity with the other input actions. No
    # ShopMock page uploads today, but completing the action set keeps the shared
    # core aligned and the forensic trail whole if an upload flow is added.
    _wrap("set_input_files", lambda loc, a, k, label: f"Upload file(s) {_first_arg(a, k, 'files')} to {label(loc)}")

    # scroll_into_view_if_needed: an actionability-bound action with its own
    # timeout, not a free positioning call.  Unwrapped, a failure here left the
    # trail ending on whatever preceded it and the click it was preparing never
    # appeared — the reader could not tell a mis-scrolled row from a missing one.
    _wrap("scroll_into_view_if_needed", lambda loc, a, k, label: f"Scroll into view {label(loc)}")

    # ── Explicit locate / wait (INFO) ──
    _wrap("wait_for", lambda loc, a, k, label: f"Locate {label(loc)} (state={k.get('state', 'visible')})")

    # ── A4: keyboard + navigation (not element-bound — no name available) ──

    _kp = getattr(Keyboard, "press", None)
    if _kp is not None:
        @wraps(_kp)
        def _keyboard_press(self, key, *args, **kwargs):
            description = f"Press {key!r} using keyboard"
            logger.info("%s%s", _INDENT, description, stacklevel=_CALLER_STACKLEVEL)

            with allure.step(description):
                return _kp(self, key, *args, **kwargs)

        _keyboard_press.__name__ = "press"
        _keyboard_press.__qualname__ = "Keyboard.press"
        Keyboard.press = _keyboard_press

    _goto = getattr(Page, "goto", None)
    if _goto is not None:
        @wraps(_goto)
        def _page_goto(self, url, *args, **kwargs):
            description = f"Navigate to {url}"
            logger.info("%s%s", _INDENT, description, stacklevel=_CALLER_STACKLEVEL)

            with allure.step(description):
                return _goto(self, url, *args, **kwargs)

        _page_goto.__name__ = "goto"
        _page_goto.__qualname__ = "Page.goto"
        Page.goto = _page_goto

    # Page.wait_for_url: the framework's cross-page sync primitive — every
    # navigator that lands on another page waits on it — and it logged NOTHING, so
    # the trail read as a click followed straight by the next page's reads.  That
    # hid this framework's top race class (a navigator missing its wait) in exactly
    # the artefact you reach for to diagnose it: with no "Wait for URL" line, an
    # unsynced navigator and a synced one produce the same .log.
    _wait_for_url = getattr(Page, "wait_for_url", None)
    if _wait_for_url is not None:
        @wraps(_wait_for_url)
        def _page_wait_for_url(self, url, *args, **kwargs):
            # ``url`` may be a glob string, a compiled pattern, or a PREDICATE.
            # The predicate case is the one that matters: it is the only shape
            # `BasePage.navigate_to_and_wait` uses, and it reaches this wrapper
            # exclusively on the mis-landing branch — the branch you read the
            # trail to diagnose. Formatted raw it renders
            # ``<function ..._landed at 0x00000191...>``: no URL, and a fresh
            # Allure step title on every run, since Allure groups steps by title.
            # A compiled pattern's own repr is stable and informative, so only
            # callables are substituted.
            target = getattr(url, "__name__", "<predicate>") if callable(url) else url
            description = f"Wait for URL {target}"
            logger.info("%s%s", _INDENT, description, stacklevel=_CALLER_STACKLEVEL)

            with allure.step(description):
                return _wait_for_url(self, url, *args, **kwargs)

        _page_wait_for_url.__name__ = "wait_for_url"
        _page_wait_for_url.__qualname__ = "Page.wait_for_url"
        Page.wait_for_url = _page_wait_for_url

    # Page.reload: reached only via BasePage.refresh(), patched alongside goto so the
    # nav trail has no hole.
    _reload = getattr(Page, "reload", None)

    if _reload is not None:
        @wraps(_reload)
        def _page_reload(page: Page, *args, **kwargs):
            description = "Reload page"
            logger.info("%s%s", _INDENT, description, stacklevel=_CALLER_STACKLEVEL)

            with allure.step(description):
                return _reload(page, *args, **kwargs)

        Page.reload = _page_reload

    # ── Reads / queries (DEBUG, opt-in; auto-off under xdist; values redacted) ──
    # Auto-suppress the high-volume read trail under xdist BY DEFAULT (N workers
    # each spooling it is noisy), but HONOUR an explicit FW_LOG_LOCATES — a
    # parallel-only flake is exactly when the trail is wanted, and each worker
    # writes its own log file now, so file logs no longer interleave.
    under_xdist = bool(os.environ.get("PYTEST_XDIST_WORKER"))
    # Explicit iff FW_LOG_LOCATES was set via any channel Settings reads.
    # ``model_fields_set`` covers it (process env here — ShopMock ships no .env;
    # a sibling framework reads the same shared .env). Kept in PARITY with its
    # fix so the shared logging core does not drift between the two frameworks.
    explicit_locates = "log_locates" in settings.model_fields_set
    if settings.log_locates and under_xdist and not explicit_locates:
        logger.info(
            "action_logging: locate/read trail auto-suppressed under xdist "
            "(set FW_LOG_LOCATES=true to force it on the workers)."
        )
    if settings.log_locates and (explicit_locates or not under_xdist):
        reveal = settings.log_locate_values
        # FW_ALLURE_READ_STEPS=false → reads keep the DEBUG .log trail but stop
        # emitting Allure steps, so the report shows only real actions (the
        # readiness-check "Visible?/Count/Read …" flood is the toggle's target).
        # Read per CALL, like ``reader_step``: frozen here at install, the two
        # disagreed after an ``override_settings`` ("Get …" gone, "Read …" kept).

        def _wrap_read(name: str, verb: str) -> None:
            original = getattr(Locator, name, None)
            if original is None:
                return

            valueish = name in ("inner_text", "text_content", "input_value", "get_attribute")
            # A LIST of values, each one under the same rules as a single read:
            # redacted to its length without FW_LOG_LOCATE_VALUES, keyword-masked
            # with it.  Logging the list verbatim would let a column read bypass
            # both, which is exactly what a single ``inner_text`` cannot do.
            listish = name in ("all_inner_texts", "all_text_contents")

            def logged(self, *args, **kwargs):
                started = time.monotonic()
                try:
                    if get_settings().allure_read_steps:
                        with allure.step(f"{verb} {_allure_label(self)}"):
                            result = original(self, *args, **kwargs)
                    else:
                        result = original(self, *args, **kwargs)
                except Exception as exc:
                    # The read wrapper had the identical hole: it logs only AFTER
                    # ``original`` returns, so a failing read left no line at all.
                    # DEBUG, not WARNING: this whole channel is DEBUG, opt-in and
                    # auto-suppressed under xdist, and a failure line that
                    # outlived its own trail would be the odd one out.
                    try:
                        logger.debug(
                            "%s%s %s FAILED after %.1fs: %s",
                            _INDENT, verb, _label(self), time.monotonic() - started,
                            (str(exc).splitlines() or [""])[0],
                            stacklevel=_CALLER_STACKLEVEL,
                        )
                    except Exception:
                        pass
                    raise

                if listish and result is not None:
                    shown = (
                        [_mask_loc(self, str(v)) for v in result] if reveal
                        else [f"<{len(str(v))} chars>" for v in result]
                    )
                elif valueish and not reveal:
                    shown = f"<{len(str(result))} chars>" if result is not None else None
                elif valueish:
                    shown = _mask_loc(self, str(result)) if result is not None else None
                else:
                    shown = result

                try:
                    logger.debug("%s%s %s -> %r", _INDENT, verb, _label(self), shown,
                                 stacklevel=_CALLER_STACKLEVEL)
                except Exception:
                    pass

                return result

            logged.__name__ = name
            logged.__qualname__ = f"Locator.{name}"
            logged._fw_read_logged = True   # marker for the read-coverage test
            setattr(Locator, name, logged)

        for _m2, _v in (
            ("is_visible", "Visible?"), ("is_enabled", "Enabled?"), ("is_checked", "Checked?"),
            ("count", "Count"), ("inner_text", "Read text"), ("text_content", "Read text"),
            ("get_attribute", "Read attr"), ("input_value", "Read value"),
            # The LIST reads a column or a set of labels is read through. Without
            # them a test could log "these values disagree with the filter" and
            # the trail above it showed the click that applied the filter, then
            # nothing about what the page answered.
            ("all_inner_texts", "Read texts"), ("all_text_contents", "Read texts"),
        ):
            _wrap_read(_m2, _v)

    _PATCHED = True
    logger.debug(
        "Action logging enabled (FW_LOG_ACTIONS; locates=%s, values=%s, xdist=%s).",
        settings.log_locates, settings.log_locate_values, under_xdist,
    )
