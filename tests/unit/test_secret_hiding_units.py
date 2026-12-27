"""Secrets and tokens stay out of the log, the report of pytest and Allure.

What is hidden: ``utils/secret.py``.  Where: the three gates of
``infrastructure/action_logging.py``.
"""
from __future__ import annotations

import logging
import re
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from _pytest.subtests import SubtestContext
from allure_commons import model2, plugin_manager
from playwright.sync_api import Error as PlaywrightError

import infrastructure.action_logging as al
from tests import conftest
from utils.secret import Secret, hide_secrets

pytestmark = pytest.mark.regression
_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJqa293YWxza2kifQ.c2lnbmF0dXJl"
_LINK = "http://shop.example/reset?token=S3CRET"
_LONG = "S3CRET-0123456789-abcd"


@pytest.fixture(autouse=True)
def no_known_secrets(monkeypatch):
    monkeypatch.setattr("utils.secret.known_secrets", set())


# ── What is hidden ────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "/reset?token=S3CRET", "/reset?lang=pl&reset_token=S3CRET&page=1", "/x?resetToken=S3CRET", "/x?token_hash=S3CRET",
    "/home#access_token=S3CRET&expires_in=3600",
    "/x?API_KEY=S3CRET", "/x?api-key=S3CRET", "/x?apiKey=S3CRET", "/x?client_secret=S3CRET",
    "https://bucket.example/f?X-Amz-Date=1&X-Amz-Signature=S3CRET&X-Amz-Security-Token=S3CRET", "/f?sig=S3CRET",
    "/login?email=a&password=S3CRET", "/login?passwd=S3CRET", "/login?pwd=S3CRET",
    "/x?mode=resetPassword&oobCode=S3CRET", "/sso?SAMLResponse=S3CRET", "/page;jsessionid=S3CRET?tab=1",
    "https://qa:S3CRET@stage.example/x", "https://qa:p@S3CRET@stage.example/x",
    # These names are harmless with a short value.
    f"/callback?code={_LONG}&state=xyz", f"/ResetPassword?code={_LONG}", f"/cas?ticket={_LONG}", f"/x?subscription-key={_LONG}",
    # In HTML, in JSON and JavaScript, inside another address.
    '<a href="/invoice?id=7&amp;sig=S3CRET">', '<a href="/x?token&#x3D;S3CRET">',
    r'{"next": "/x?a=1\u0026token\u003dS3CRET"}', r"'/x?a\x3d1\x26token\x3dS3CRET'",
    "/login?next=%2Freset%3Ftoken%3DS3CRET", "/login?next=%2Fx%3Fa%3D1%26token%3DS3CRET", "/login?next=%2Fhome%23access_token%3DS3CRET",
    "/login?next=%2Fa%3Fr%3D%252Freset%253Ftoken%253DS3CRET",
])
def test_a_token_in_an_address_is_hidden(text) -> None:
    hidden = hide_secrets(text)
    assert "S3CRET" not in hidden and "****" in hidden
    assert hide_secrets(hidden) == hidden


@pytest.mark.parametrize("text", [
    "/cart?code=RABAT10&page=2", "/x?code=94110&state=CA", "/x?key=5&ticket=1234",
    "/x?tokens=5", "/x?token_type=bearer", "/x?design=modern", "/x?sign=plus", "/x?secretary=Anna",
    "/x?token=", "/x?token=&page=1", "The token= field", 'fetch("/api?token=" + token)',
    "http://shop.example:8080/a@b", "keyJavascriptLoader.config.url", "eyJournal",
])
def test_an_ordinary_text_is_left_alone(text) -> None:
    assert hide_secrets(text) == text


@pytest.mark.parametrize("before", ["", "Bearer ", "/verify/", "a%3D", r"line\n", r"a\u003d", "'"])
def test_a_json_web_token_is_hidden_wherever_it_stands(before) -> None:
    assert hide_secrets(f"{before}{_JWT}") == f"{before}****"


def test_the_rest_of_the_address_stays() -> None:
    assert hide_secrets("http://x/reset?token=S3CRET&lang=pl#top") == "http://x/reset?token=****&lang=pl#top"
    assert hide_secrets("/page;jsessionid=S3CRET?tab=1") == "/page;jsessionid=****?tab=1"


def test_a_registered_token_is_hidden_in_the_path_too() -> None:
    Secret("c5x2ab-0a1b2c3d4e5f")       # long enough to be no ordinary word
    Secret("admin")
    assert hide_secrets("/reset/MQ/c5x2ab-0a1b2c3d4e5f/ and /admin/login") == "/reset/MQ/****/ and /admin/login"
    assert hide_secrets("xc5x2ab-0a1b2c3d4e5fx, as admin") == "x****x, as ****"


def test_a_password_with_a_hash_is_hidden_whole() -> None:
    """The rule for tokens stops at a "#"; a known password goes first."""
    Secret("P@ss#word1")
    assert hide_secrets("/login?user=jan&password=P@ss#word1") == "/login?user=jan&password=****"


@pytest.mark.parametrize("secret", ["Hunter-22", "Pa\\ss-w0rd", "100%safeXY", "ab{0}cdefg", _JWT])
def test_a_secret_is_hidden_in_a_coloured_comparison(secret) -> None:
    """pytest colours the values of a failed ``==``: with ``-n`` always."""
    from _pytest._io import TerminalWriter

    Secret(secret)
    writer = TerminalWriter()
    writer.hasmarkup = True
    coloured = writer._highlight(repr({"key": secret, "other": 7}))
    assert "\x1b[" in coloured
    assert re.sub(r"\x1b\[[\d;]*m", "", hide_secrets(coloured)) == "{'key': '****', 'other': 7}"


def test_a_text_without_a_secret_keeps_its_colours() -> None:
    Secret("Hunter-22")
    for text in ("\x1b[33mhello\x1b[0m", "\x1b[2K\x1b[1Aprogress", "cut off \x1b["):
        assert hide_secrets(text) == text


@pytest.mark.parametrize("code", ["\x1b[2K\x1b[1A", "\x1b[K", "\x1b[?25l", "\x1b[ ", "\x1b["])
def test_a_secret_after_another_terminal_code_is_hidden(code) -> None:
    """A progress bar writes them.  The last two are cut off."""
    Secret("Hunter-22")
    assert "unter-22" not in hide_secrets(f"{code}Hunter-22")


def test_two_words_a_terminal_code_keeps_apart_are_hidden_both() -> None:
    """Without the code the first one would touch the second."""
    Secret("Hunter-22")
    Secret("Pass-word-1")
    assert hide_secrets("Hunter-22\x1b[0mPass-word-1") == "********"
    assert hide_secrets("Hunter-22\x1b[0mdone, \x1b[33mPass-word-1\x1b[0m") == "****done, ****"


def test_a_secret_with_both_quotes_is_hidden_in_a_repr() -> None:
    secret = "it's\"x9-1"
    Secret(secret)
    assert hide_secrets(repr([secret])) == "['****']"


def test_the_word_password_is_no_secret() -> None:
    Secret("Password")
    assert hide_secrets("Fill input[name='password'], Password") == "Fill input[name='password'], Password"


@pytest.mark.parametrize("part", ["&state=A", "-eyJ", "%25", "://a:"])
def test_a_long_text_takes_no_time(part) -> None:
    """An earlier pattern needed more than a minute for the first one."""
    text = part * 20_000
    assert hide_secrets(text) == text


# ── Where: the log ────────────────────────────────────────────────────────

def test_the_log_of_anybody_is_clean(caplog) -> None:
    with caplog.at_level(logging.INFO):
        logging.getLogger("a.project").info("Opening %s for %s", _LINK, "jan")
        logging.getLogger("a.project").info("100 %")
    assert caplog.messages == ["Opening http://shop.example/reset?token=**** for jan", "100 %"]


def test_the_exception_a_log_record_carries_is_clean(caplog) -> None:
    try:
        raise PlaywrightError(f"goto {_LINK}")
    except PlaywrightError:
        logging.getLogger("a.project").exception("no answer")
    assert "Error: goto http://shop.example/reset?token=****" in caplog.text
    assert "S3CRET" not in caplog.text


def test_a_wrong_format_string_stays_a_matter_of_logging() -> None:
    record = logging.getLogRecordFactory()("a.project", logging.INFO, "f.py", 1, "%d items", ("many",), None)
    assert (record.msg, record.args) == ("%d items", ("many",))


# ── Where: the report of pytest ───────────────────────────────────────────

def _report_of(request, test, **options):
    """The report the gate hands on for *test*, and the exception behind it."""
    call = pytest.CallInfo.from_call(test, "call")
    hook = conftest._ReportGate().pytest_runtest_makereport(call)
    next(hook)
    report = pytest.TestReport.from_item_and_call(request.node, call)
    if options:
        report.longrepr = call.excinfo.getrepr(**options)
    report.sections.append(("Captured stdout call", f"opened {_LINK}"))
    report.user_properties += [("link", _LINK), ("answer", {"links": [_LINK]}), ("address", urlsplit(_LINK))]
    with pytest.raises(StopIteration):
        hook.send(SimpleNamespace(get_result=lambda: report))
    return report, call.excinfo.value


def test_an_assertion_of_the_project_is_clean(request) -> None:
    def test_x():
        raise AssertionError(f"assert '{_LINK}' == '/home'")

    report, _ = _report_of(request, test_x)
    assert "reset?token=****" in report.longreprtext and "S3CRET" not in report.longreprtext
    assert "S3CRET" not in report.longrepr.reprcrash.message
    assert report.capstdout == "opened http://shop.example/reset?token=****"
    assert report.user_properties[:2] == [
        ("link", "http://shop.example/reset?token=****"), ("answer", {"links": ["http://shop.example/reset?token=****"]}),
    ]


def test_a_report_pytest_makes_later_is_clean() -> None:
    """The report of a subtest gets its output after ``pytest_runtest_makereport``."""
    context = SubtestContext(msg=f"opened {_LINK}", kwargs={"url": _LINK})
    report = SimpleNamespace(
        when="call", longrepr=None, sections=[("Captured stdout call", _LINK)], user_properties=[], context=context,
    )
    conftest._ReportGate().pytest_runtest_logreport(report)
    assert report.sections == [("Captured stdout call", "http://shop.example/reset?token=****")]
    assert context.msg == "opened http://shop.example/reset?token=****"
    assert "S3CRET" not in repr(context) and "****" in context.kwargs["url"]
    assert conftest._ReportGate.pytest_runtest_logreport.pytest_impl["tryfirst"]    # before the one of xdist


def test_the_order_of_the_report_hooks(request) -> None:
    """From the inside: the gate, so that Allure copies clean text; pytest, which turns a
    failure into an xfail; the evidence of a failure."""
    hooks = request.config.hook.pytest_runtest_makereport.get_hookimpls()
    wrappers = [impl.plugin for impl in hooks if impl.hookwrapper or impl.wrapper]
    names = [getattr(plugin, "__name__", type(plugin).__name__) for plugin in wrappers]
    assert names[0] == "_ReportGate"
    assert names.index("_pytest.skipping") < names.index(conftest.__name__)


def test_the_arguments_a_long_traceback_prints_are_clean(request) -> None:
    def open_link(link):
        raise ValueError("no")

    report, _ = _report_of(request, lambda: open_link(_LINK), style="long", funcargs=True, showlocals=True)
    assert "link = 'http://shop.example/reset?token=****'" in report.longreprtext
    assert "S3CRET" not in report.longreprtext


def test_everything_an_exception_carries_is_clean(request) -> None:
    def test_x():
        try:
            raise PlaywrightError(f"goto {_LINK}")
        except Exception as cause:
            error = BaseExceptionGroup("two", [ValueError(_LINK), pytest.fail.Exception(_LINK)])
            error.add_note(f"opened {_LINK}")
            raise error from cause

    _, error = _report_of(request, test_x)
    value, failed = error.exceptions
    texts = [error.__cause__.message, str(error.__cause__), *error.__notes__, str(value), failed.msg, str(failed)]
    assert [text for text in texts if "S3CRET" in text or "****" not in text] == []


def test_something_odd_does_not_stop_the_run(request, caplog) -> None:
    class Odd(Exception):
        args = property(lambda self: ("S3CRET",))   # nothing can be assigned to it

    def test_x():
        raise Odd from ValueError(_LINK)

    report, error = _report_of(request, test_x)
    assert report.failed and str(error.__cause__) == "http://shop.example/reset?token=****"
    assert "Secrets may be left in a Odd" in caplog.text


# ── Where: Allure ─────────────────────────────────────────────────────────

def test_a_result_of_allure_is_clean() -> None:
    step = model2.TestStepResult(
        name=f"Open {_LINK}", parameters=[model2.Parameter(name="link", value=f"'{_LINK}'")],
        statusDetails=model2.StatusDetails(message=f"no answer from {_LINK}", trace=f"goto('{_LINK}')"),
    )
    result = model2.TestResult(uuid="1", name="test_x", status="failed", steps=[model2.TestStepResult(name="outer", steps=[step])])
    container = model2.TestResultContainer(befores=[model2.TestBeforeResult(name="page", statusDetails=model2.StatusDetails(message=_LINK))])
    for gate in [plugin for plugin in plugin_manager.get_plugins() if isinstance(plugin, al._AllureGate)]:
        gate.report_result(result)
        gate.report_container(container)
    assert step.name == "Open http://shop.example/reset?token=****"
    assert "S3CRET" not in repr(result) + repr(container)
    assert (result.uuid, result.name, result.status) == ("1", "test_x", "failed")
