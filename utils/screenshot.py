"""Allure attachment helpers — failure artifacts plus the run's environment file.

Most of what lives here fires only on a red test (screenshot, page source,
console logs, trace).  :func:`attach_allure_environment` is the exception: it
writes ``environment.properties`` once per session, green runs included.

The test's page gets a live console buffer: Playwright itself keeps only the last
200 messages, and none once the page is closed.  One buffer per ``Page``, keyed by
a ``WeakKeyDictionary`` so a closed page's buffer is collected automatically.  Any
other tab is asked for what Playwright kept, and every tab for its failed requests.

Setup happens in ``tests/conftest.py``: the ``page`` fixture calls
:func:`setup_console_logging` once per test, and the failure hook calls
:func:`attach_browser_logs` to drain the buffer.
"""
from __future__ import annotations

import logging
import weakref
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import allure

from utils.secret import hide_secrets

if TYPE_CHECKING:
    from collections.abc import Iterable

    from config.settings import Settings
    from playwright.sync_api import BrowserContext, Page

logger = logging.getLogger(__name__)

# Per-page console buffers — populated by setup_console_logging.  Using
# a WeakKeyDictionary so the buffer is reclaimed automatically when the
# Page object goes out of scope at test teardown, even if a failure
# hook missed the explicit drain (e.g. teardown error).
_CONSOLE_BUFFERS: "weakref.WeakKeyDictionary[Page, list[str]]" = (
    weakref.WeakKeyDictionary()
)


def _ignore(_event) -> None:
    """A listener that only has to exist; see :func:`setup_console_logging`."""


def setup_console_logging(page: "Page") -> None:
    """Register console + pageerror listeners on *page*.

    Idempotent — the FIRST call registers the two listeners; a second call on
    the same Page only clears the existing buffer and returns, WITHOUT
    registering again.  (Re-registering the same function object would in fact
    be harmless — pyee de-duplicates listeners by identity, and Playwright's
    sync wrapper memoises its wrapper per handler — but these handlers are
    fresh closures on every call, so identity would not match and the page
    would double-log.)
    """
    if page in _CONSOLE_BUFFERS:
        # Reset in place; the existing closures hold a reference to this
        # list object — rebinding ``_CONSOLE_BUFFERS[page] = []`` would
        # leave the closures appending to the old (now-orphaned) list,
        # and ``attach_browser_logs`` would read the fresh empty one.
        _CONSOLE_BUFFERS[page].clear()
        return

    buffer: list[str] = []
    _CONSOLE_BUFFERS[page] = buffer

    def on_console(msg) -> None:
        # ``msg.type`` is one of: log, debug, info, error, warning, trace,
        # dir, dirxml, group, groupCollapsed, groupEnd, assert, profile,
        # profileEnd, count, timeEnd.  Worth keeping verbatim for diagnosis.
        buffer.append(f"[{msg.type.upper()}] {msg.text}")

    def on_pageerror(err) -> None:
        # Uncaught JS errors surface here, not as console messages.
        buffer.append(f"[PAGEERROR] {err}")

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    # Playwright fills ``request.failure`` only while someone listens; on the
    # context, so that a second tab is covered too.
    page.context.on("requestfailed", _ignore)


def attach_screenshot(page: "Page", name: str = "screenshot") -> None:
    """Capture a full-page PNG screenshot and attach it to the Allure report."""
    try:
        png = page.screenshot(full_page=True)
        allure.attach(
            png,
            name=name,
            attachment_type=allure.attachment_type.PNG,
        )
    except Exception:
        logger.warning("Failed to capture screenshot '%s'", name, exc_info=True)


def attach_page_source(page: "Page", name: str = "page_source") -> None:
    """Attach current page HTML to the Allure report, without the secrets typed into it.

    React copies what a field holds to its ``value`` attribute, a password too.
    """
    try:
        # ``content()`` has no timeout and would block for as long as a frozen page
        # does; this wait has one, and returns at once on a healthy page.
        page.wait_for_selector("html", state="attached")
        allure.attach(
            hide_secrets(page.content()),
            name=name,
            attachment_type=allure.attachment_type.HTML,
        )
    except Exception:
        logger.warning("Failed to capture page source", exc_info=True)


def _console_of(page: "Page") -> list[str]:
    """Our buffer for the test's page, Playwright's own record for any other tab."""
    if page in _CONSOLE_BUFFERS:
        return list(_CONSOLE_BUFFERS[page])
    return [
        *(f"[{msg.type.upper()}] {msg.text}" for msg in page.console_messages()),
        *(f"[PAGEERROR] {err}" for err in page.page_errors()),
    ]


def _failed_requests(page: "Page") -> list[str]:
    """The requests among the page's last 100 that failed or got no answer.

    The address goes without its query, fragment and user info: tokens live there.
    ``request.response()`` is not used, because it waits for the answer.
    """
    lines = []
    for request in page.requests():
        url, response = urlsplit(request.url), request.existing_response
        if request.failure:
            outcome = request.failure
        elif response is None:
            outcome = "NO ANSWER"
        elif response.status >= 400:
            outcome = f"HTTP {response.status}"
        else:
            continue
        host = url.netloc.rpartition("@")[2]
        lines.append(f"[{outcome}] {request.method} {url.scheme}://{host}{url.path}")
    return lines


def attach_browser_logs(page: "Page", name: str = "browser_console") -> None:
    """Attach the page's console, uncaught errors and failed requests to Allure.

    Nothing to say, no attachment.  Reading leaves the buffer as it is, so a second
    failing phase of the same test attaches it again.
    """
    buffer: list[str] = []
    for read in (_console_of, _failed_requests):
        try:
            buffer += read(page)
        except Exception as exc:  # a closed page keeps only our buffer
            logger.info("%s: %s", read.__name__, str(exc).partition("\n")[0])
    if not buffer:
        return
    text = hide_secrets("\n".join(buffer))
    try:
        allure.attach(text, name=name, attachment_type=allure.attachment_type.TEXT)
    except Exception:
        # Same guard as the sibling attach_* helpers: this runs from the
        # failure hook, so an exception here would replace the real test
        # failure with an artefact-writing error.
        logger.warning("Failed to attach browser console logs", exc_info=True)
        return
    logger.info("Attached %d browser console entries as '%s'", len(buffer), name)


def attach_trace(trace_path: str | Path, name: str = "playwright_trace") -> None:
    """Attach a Playwright trace zip (if one was recorded) to the Allure report.

    pytest-playwright writes traces under ``--output`` when configured
    with ``--tracing=retain-on-failure`` (default in pytest.ini).

    NOTE: the bundled failure hook in ``tests/conftest.py`` does NOT call
    this helper — on failure the trace zip stays on disk under
    ``reports/playwright`` (open it with ``playwright show-trace``), while
    Allure receives only screenshot + page HTML + console.  Adopters who
    want the trace embedded in the Allure report can wire this helper into
    ``pytest_runtest_makereport``, discovering the per-test trace path
    under ``config.option.output``.
    """
    path = Path(trace_path)
    if not path.exists() or path.stat().st_size == 0:
        return
    try:
        with open(path, "rb") as f:
            allure.attach(
                f.read(),
                name=name,
                attachment_type="application/zip",
                extension="zip",
            )
        logger.info("Attached Playwright trace %s", path)
    except Exception:
        logger.warning("Failed to attach trace %s", path, exc_info=True)


def _escape_properties_value(value: object) -> str:
    """Escape a value for the Java ``.properties`` format.

    ``environment.properties`` is parsed by Allure's Java tooling, which
    follows ``java.util.Properties`` rules: backslash, newline, carriage
    return, and tab are special on the value side and must be escaped.
    """
    s = str(value)
    return (
        s.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def attach_allure_environment(
    settings: Settings,
    env_config: dict[str, str] | None = None,
    allure_dir: str | None = None,
) -> None:
    """Write ``environment.properties`` consumed by Allure's report UI."""
    target = Path(
        allure_dir if allure_dir else settings.allure_results_dir
    ).resolve()
    target.mkdir(parents=True, exist_ok=True)
    props = target / "environment.properties"

    # ``Channel`` is not decoration: since ``FW_BROWSER_CHANNEL`` defaults to
    # ``chrome``, "Browser=chromium" alone no longer says WHICH build ran — the
    # bundled engine and real Chrome report identically without it, and the one
    # question a failed cert-store or autofill run raises is exactly "which
    # browser was this?".  ``bundled`` is spelled out rather than left blank so
    # the answer is never an empty field.
    lines = [
        f"Browser={_escape_properties_value(settings.browser)}",
        f"Channel={_escape_properties_value(settings.launch_channel() or 'bundled')}",
        f"Headless={_escape_properties_value(settings.headless)}",
        f"Timeout={_escape_properties_value(settings.default_timeout)}",
    ]
    if env_config:
        lines.insert(
            0,
            f"URL={_escape_properties_value(hide_secrets(env_config.get('APP_URL', '')))}",
        )
        lines.insert(
            1,
            f"Version={_escape_properties_value(env_config.get('APP_VERSION', ''))}",
        )

    props.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Allure environment.properties written to %s", target)


def collect_artifact_pages(
    pw_page: "Page",
    extra_contexts: "Iterable[BrowserContext]" = (),
) -> list["Page"]:
    """Every OPEN page across ALL contexts the run knows about.

    The on-failure hook attaches artifacts from EVERY open page, not just the
    first funcarg page — so a flow that opened a second tab still gets each
    surface captured.  Swept sources:

    * the page's OWN context — always reachable, needs no ``.browser``;
    * sibling contexts of the same browser (``context.browser`` can be None);
    * *extra_contexts* — a generic hook for contexts a fixture registers
      explicitly.  ShopMock's flows use a single context, so this stays empty
      here; it is kept so a future multi-context fixture can feed the sweep
      without touching this code.

    Best-effort throughout: a dead context degrades to whatever else was
    collected (worst case the single page we were given) — the failure hook
    must never raise."""
    pages: list = []
    seen: set[int] = set()

    def _sweep(ctx) -> None:
        try:
            for p in ctx.pages:
                if id(p) not in seen and not p.is_closed():
                    seen.add(id(p))
                    pages.append(p)
        except Exception:
            pass  # dead/foreign context — skip, never break the failure hook

    try:
        _sweep(pw_page.context)
        browser = getattr(pw_page.context, "browser", None)
        for ctx in (browser.contexts if browser else []):
            _sweep(ctx)
        for ctx in extra_contexts:
            _sweep(ctx)
    except Exception:
        pass
    return pages or [pw_page]
