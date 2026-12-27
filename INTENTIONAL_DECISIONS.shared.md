# Intentional Decisions

<!--
  PACKAGING NOTE (maintainer only — not rendered).
  This is the distribution copy: no maintenance log, no ticket ids, no dates,
  no internal tool names.  Section numbering and anchors are identical to the
  private copy, so the deep links that point into this document — all of
  them in CONTRIBUTING.md; README.md and RUNNING.md carry none — resolve
  against either file.  This file ships under this name; the private copy
  stays behind.  Section 19 differs on purpose: the
  private copy cites the maintenance log, which does not exist here.
-->


This document captures the architectural and stylistic decisions of
this **native Playwright** POM framework that are **non-obvious by
reading the code alone**.  Each entry pairs the rule with the failure
mode it prevents and the reasoning behind it, so future contributors do
not re-litigate them after a quick glance.

If the rationale for a decision no longer applies (the framework
evolves, the SUT changes, Playwright grows a new primitive), update the
section in place — do **not** delete it; explain why the constraint
relaxed.

---

## Table of contents

1. [Inline `Locator` getters on the page object](#1-inline-locator-getters-on-the-page-object)
2. [Thin `BasePage` — only the cross-cutting native toolkit, nothing speculative](#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)
3. [PageFactory + `@version_page` + autodiscovery + sanity sweep](#3-pagefactory--version_page--autodiscovery--sanity-sweep)
4. [Web-first navigation via `wait_for_url` + the PATH-less `wait_until_loaded()` fallback](#4-web-first-navigation-via-wait_for_url--the-path-less-wait_until_loaded-fallback)
5. [`__init_subclass__` readiness sweep + `PATH` sentinel](#5-__init_subclass__-readiness-sweep--path-sentinel)
6. [Strict POM layer contract — tests assert on page-object snapshots](#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots)
7. [Seconds + `_ms()` timeout convention — deliberate parity with the sibling starters](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)
8. [Pydantic Settings `extra="forbid"`](#8-pydantic-settings-extraforbid)
9. [`destructive` / `parallel_safe` markers + two-phase CI](#9-destructive--parallel_safe-markers--two-phase-ci)
10. [Money parsing centralised in `utils/money.py`](#10-money-parsing-centralised-in-utilsmoneypy)
11. [Browser console capture via `page.on()` listeners](#11-browser-console-capture-via-pageon-listeners)
12. [Dialog handling — the handler is registered before the action](#12-dialog-handling--the-handler-is-registered-before-the-action)
13. [Destructive-marker name heuristic — safety net for forgotten markers](#13-destructive-marker-name-heuristic--safety-net-for-forgotten-markers)
14. [Cleanup in a finalizer + pre-test reset for destructive tests](#14-cleanup-in-a-finalizer--pre-test-reset-for-destructive-tests)
15. [Browser dialog suppression via launch args](#15-browser-dialog-suppression-via-launch-args)
16. [`--reruns=1` policy (not 0, not 3)](#16---reruns1-policy-not-0-not-3)
17. [Dual-channel config — `FW_*` env vars + pytest-playwright CLI flags](#17-dual-channel-config--fw_-env-vars--pytest-playwright-cli-flags)
18. [Mock app co-location](#18-mock-app-co-location)
19. [Commit-message conventions are loose by design](#19-commit-message-conventions-are-loose-by-design)
20. [UTF-8 report write on non-UTF-8 Windows locales](#20-utf-8-report-write-on-non-utf-8-windows-locales)
21. [Optional action logging (FW_LOG_ACTIONS)](#21-optional-action-logging-fw_log_actions)
22. [Credential masking across diagnostic channels (`Secret`)](#22-credential-masking-across-diagnostic-channels-secret)
23. [Login-less SUT support (`FW_REQUIRE_AUTHENTICATION_DATA`)](#23-login-less-sut-support-fw_require_authentication_data)
24. [Auto-tag locator naming — variable name into the log](#24-auto-tag-locator-naming--variable-name-into-the-log)
25. [`named()` + name propagation through Locator derivation](#25-named--name-propagation-through-locator-derivation)
26. [`NavigationHTTPError` + the `open()` HTTP-status guard](#26-navigationhttperror--the-open-http-status-guard)
27. [Four-tier timeout model + ordering validator + `page_load_timeout_ms`](#27-four-tier-timeout-model--ordering-validator--page_load_timeout_ms)
28. [`expect.set_options` binding + the `_ExpectProxy`](#28-expectset_options-binding--the-_expectproxy)
29. [Read/query + value logging knobs (`FW_LOG_LOCATES` / `FW_LOG_LOCATE_VALUES` / `FW_ALLURE_READ_STEPS`)](#29-readquery--value-logging-knobs-fw_log_locates--fw_log_locate_values--fw_allure_read_steps)
30. [`FW_IGNORE_HTTPS_ERRORS` — TLS-error tolerance in the context options and the SUT probe](#30-fw_ignore_https_errors--tls-error-tolerance-in-the-context-options-and-the-sut-probe)
31. [`pytest.ini` reporting policy — reruns + retain-on-failure + rerun-aware artifacts](#31-pytestini-reporting-policy--reruns--retain-on-failure--rerun-aware-artifacts)
32. [PageFactory hardening — duplicate-registration warning + `**ctor_kwargs`](#32-pagefactory-hardening--duplicate-registration-warning--ctor_kwargs)
33. [The guard + unit test suite as enforced invariants](#33-the-guard--unit-test-suite-as-enforced-invariants)
34. [Three mutually-exclusive authentication mechanisms, all off by default](#34-three-mutually-exclusive-authentication-mechanisms-all-off-by-default)
35. [SUT pre-flight — one readable line instead of a cascade](#35-sut-pre-flight--one-readable-line-instead-of-a-cascade)
36. [A run that executes nothing must not exit 0](#36-a-run-that-executes-nothing-must-not-exit-0)
37. [Driving pytest-playwright's recorder by hand for a persistent profile](#37-driving-pytest-playwrights-recorder-by-hand-for-a-persistent-profile)
38. [Exception width: diagnostics swallow, page and workflow code does not](#38-exception-width-diagnostics-swallow-page-and-workflow-code-does-not)
39. [Verbose status words, coloured only when pytest itself would](#39-verbose-status-words-coloured-only-when-pytest-itself-would)
40. [Framework tests leave the Playwright classes pristine](#40-framework-tests-leave-the-playwright-classes-pristine)
41. [Report isolation — pytest-html rewrites its own copies](#41-report-isolation--pytest-html-rewrites-its-own-copies)
42. [A listing run creates no `reports/` directory at all](#42-a-listing-run-creates-no-reports-directory-at-all)
43. [A set-but-empty boolean knob is UNSET, not OFF](#43-a-set-but-empty-boolean-knob-is-unset-not-off)
44. [Either-branch readiness for list readers](#44-either-branch-readiness-for-list-readers)

---

## 1. Inline `Locator` getters on the page object

**Rule.**  Every page object (and component) declares its locators as
**native Playwright `Locator` `@property` getters** directly on the
class:

```python
class CatalogPage(BasePage):
    PATH = "/catalog"

    @property
    def _title(self) -> Locator:
        return self.page.locator("#catalog-title")

    @property
    def _product_cards(self) -> Locator:
        return self.page.locator("[data-sku]")

    def _card_for_sku(self, sku: str) -> Locator:
        # A builder takes a RUNTIME value, so two rules from the locator
        # conventions apply that the plain @property getters above do not need:
        # escape the value (`css_string` / `xpath_literal`) and name the Locator
        # (`named`), because the auto-tag only reaches @property getters.
        return named(
            self.page.locator(f'[data-sku="{css_string(sku)}"]'),
            f"product card {sku}", owner=self)
```

Actions call the getters and use native Locator methods (`.click()`,
`.fill()`, `.inner_text()`, `.is_visible()`, `.count()`,
`.select_option(value=)`, `.scroll_into_view_if_needed()`) plus
web-first `expect(loc).to_be_visible()`.  `scroll_into_view_if_needed()`
precedes the action at all 14 of its call sites, where the target can sit below the
fold on a long grid or table; Playwright auto-scrolls on click anyway, so
the explicit call is there to document the intent and to survive a
viewport change.  There is **no** separate locator package, **no**
locator-class layer, and **no** strategy enum.

**Why this, and not a dedicated locator-class layer?**

- **One fewer indirection.**  A locator-class layer (a data class of
  `(strategy, value, description)` tuples plus a `resolve()` step that
  translates them into Playwright `Locator`s at call time) buys nothing
  here: Playwright's `Locator` is *already* the lazy, re-resolving,
  description-carrying handle that such a layer would hand-roll.  A
  getter `return self.page.locator("#id")` is the locator definition
  **and** its resolution in one line.
- **`Locator` is lazy and re-resolves on every action.**  Returning a
  fresh `Locator` from a getter is cheap and never goes stale — the
  selector is re-queried each time `.click()` / `.inner_text()` runs.
  This is exactly the property a separate definition layer would try to
  preserve.
- **Version overrides become trivial.**  Because actions call getters
  (not raw selectors), a v2 override redefines *only the getters whose
  markup changed* and every inherited action reroutes automatically
  (see [§3](#3-pagefactory--version_page--autodiscovery--sanity-sweep)
  and `pages/versions/v2/catalog_page.py`).
- **Parameterised and row-relative lookups stay readable.**
  Per-row/per-SKU lookups are **methods** (`_card_for_sku(sku)`);
  row-relative control selectors that the v2 markup swaps are **string
  getters** (`_card_view_link_css`, `_row_remove_button_css`) so the
  action method is version-agnostic.

**Bonus the `@property` form now buys — free log names.**  Because each
locator is a named getter, `BasePage.__init_subclass__` auto-tags it with
its own variable name at class-definition time (`_title` → `title`,
`add_to_cart_button` → `add to cart button`), so the action/locate log
prints `Click [ProductPage.add to cart button] …` instead of a bare selector — no
call-site annotation required
([§24](#24-auto-tag-locator-naming--variable-name-into-the-log)).  The
parameterised **method** locators (`_card_for_sku(sku)`) fall outside the
`@property` sweep and are named explicitly via `named()`
([§25](#25-named--name-propagation-through-locator-derivation)).

**Selector form for a `data-testid` getter.**  Write
`self.page.locator("[data-testid='cart-empty']")`, the form every page object
here uses.  `self.page.get_by_test_id("cart-empty")` finds the same element,
but the row-relative `_..._css` templates that a v2 override swaps in have to be
CSS anyway, and one form keeps a page object readable.  An adopter whose SUT
marks elements with `data-qa` changes the attribute name with one search and
replace.

**Pinned by** `pages/catalog_page.py`, `pages/cart_page.py`,
`pages/login_page.py`, `core/types.py` module docstring (which states
there is no `By` / translation layer).

**Anti-pattern to avoid:**

```python
# WRONG — leaking a locator into a return value / reintroducing a
# tuple-and-resolve layer.  The getter IS the definition; just return it.
def title_locator_tuple(self):
    return ("css", "#catalog-title")

# RIGHT
@property
def _title(self) -> Locator:
    return self.page.locator("#catalog-title")
```

---

## 2. Thin `BasePage` — only the cross-cutting native toolkit, nothing speculative

**Rule.**  `core/base_page.py` is **thin**, and deliberately stays
thin.  It owns only what is genuinely cross-cutting — operations that
need `self.page` / `self.page.context`, are *not* element-scoped, and
recur across pages or guard a framework invariant.  The **complete**
current surface is:

- **Page handle + identity** — `page`, `current_url`.
- **Navigation + readiness** — `open` (with the HTTP-status guard that
  raises `NavigationHTTPError` on a 4xx/5xx response,
  [§26](#26-navigationhttperror--the-open-http-status-guard)),
  `navigate_to`, `navigate_to_and_wait`, `is_page_loaded`, the
  `wait_until_loaded` stub every `PATH` page overrides, `refresh`,
  `wait_for_page_load`, `wait_for_network_idle`, the `_ms()` seconds→ms
  converter ([§7](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)),
  the `__init_subclass__` readiness sweep + `PATH` sentinel
  ([§5](#5-__init_subclass__-readiness-sweep--path-sentinel)).
- **Timeout tiers** — the two named `SECONDS` attributes populated in
  `__init__` (`_probe_timeout`, `_page_load_timeout`) alongside the base
  `_timeout`, plus the public read-only `page_load_timeout_ms` property
  ([§27](#27-four-tier-timeout-model--ordering-validator--page_load_timeout_ms)).
- **Action-default binding** — `__init__` calls
  `set_default_timeout(self._ms(self._timeout))`, so page ACTIONS honour
  `FW_DEFAULT_TIMEOUT`, and `set_default_navigation_timeout(...)` on the page-load
  tier, so a bare `wait_for_url` honours `FW_PAGE_LOAD_TIMEOUT`;
  `switch_to_window` and `close_current_window_and_switch` re-apply both. (The `expect(...)` *assertion* default is bound
  separately — once per session in `tests/conftest.py::settings` to
  `FW_ASSERTION_TIMEOUT` (30 s), deliberately **not** in `__init__`;
  see [§28](#28-expectset_options-binding--the-_expectproxy)).
- **Action-log naming** — the `__init_subclass__` auto-tag machinery
  (`_tag_locator_properties`) that stamps every `@property` `Locator`
  with its variable name for the action/locate log
  ([§24](#24-auto-tag-locator-naming--variable-name-into-the-log)).
- **Dialogs** — `expect_dialog_accept` / `expect_dialog_dismiss`
  ([§12](#12-dialog-handling--the-handler-is-registered-before-the-action)),
  the register-before-action pattern.
- **Clicks that load a document** — `_click_and_load`, the wait for the page
  behind a link or a form submit
  ([§4](#4-web-first-navigation-via-wait_for_url--the-path-less-wait_until_loaded-fallback)).
- **Window / tab management** — `window_count`, `switch_to_window`,
  `close_current_window_and_switch`, for the new-tab → interact →
  back-to-main flow.
- **Files the SUT hands us** — `_download_via` (reads a download the browser
  was not allowed to write — over the session, from the page, or from the
  browser's copy with `FW_ACCEPT_DOWNLOADS` on) and `keep_downloaded_text` /
  `keep_downloaded_bytes` (the copy a human opens, under
  `FW_DOWNLOAD_DIR/<env>`; never fails a test).  RUNNING.md §4.4 explains the
  default.

That is the whole list.  Element-level interactions are **NOT** on
`BasePage` — they live on the page objects as native Locator calls
([§1](#1-inline-locator-getters-on-the-page-object)).

**Why a thin base, when the sibling Selenium starter has a fat one?**

- **Playwright's `Locator` already is the element toolkit.**  Under
  Selenium, a `BasePage` had to wrap every interaction (find + wait +
  click + retry + stale-element recovery) because raw WebDriver gave
  you none of it.  Playwright's `Locator` ships auto-waiting,
  actionability checks, and auto-retry built in — so a base-class
  element wrapper would only re-export methods that already exist on
  `Locator`, adding indirection and a second place to look.
- **What survives on the base earns its place by being cross-cutting
  AND carrying teaching value or guarding an invariant.**  Dialogs,
  multi-tab management, `refresh`, the two `wait_for_*` escape hatches,
  and `current_url` are page-level (not element-level), recur across
  the suite, and each encodes a non-obvious lesson — the
  register-the-handler-*before*-the-action dialog rule, re-pointing
  `self.page` after a tab switch, the "prefer a concrete `expect(...)`
  over `networkidle`" caveat.  They stay so they are discoverable in
  **one** flat file: `Ctrl-F` finds `expect_dialog_accept`,
  `switch_to_window`, `wait_for_network_idle`.

**What was deliberately REMOVED — and why it is NOT coming back.**  An
earlier revision speculatively grew a generic infrastructure toolkit on
`BasePage`: `evaluate(expression, *args)`, `frame(selector)` →
`FrameLocator`, four cookie helpers (`get_cookie` / `add_cookie` /
`delete_cookie` / `delete_all_cookies`), eight local/session web-storage
helpers (get/set/remove/clear ×2), plus a `title` property and an
`is_on_page` URL-predicate.  **All of that was removed** under the
[Rule 7 / YAGNI](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)
discipline this framework applies elsewhere (ghost enum versions, dead
Settings knobs):

- **The SUT never exercised them.**  ShopMock is server-rendered:
  no iframe-embedded widgets, no cookie-auth assertions, no
  web-storage-backed UI state, no test reading `document.title`.  Every
  one of these helpers had **zero** call sites — they were
  carrying-cost-only code: a wider surface to read, test, and keep
  honest against Playwright API drift, justified by a "some adopter
  might…" that no current test validated.
- **`self.page` already exposes the raw handle for the genuine
  one-off.**  No page object needs JavaScript today (the base's `blob:`
  download reader is the only use of it), and one that does calls
  `self.page.evaluate(...)` **directly**: a thin `BasePage.evaluate` wrapper
  would only re-export it under a new name.  The same logic applies to the
  rest: an adopter who genuinely needs cookies, storage, an iframe, or
  the page title reaches through `self.page` / `self.page.context`
  (`self.page.context.add_cookies(...)`,
  `self.page.frame_locator(...)`, `self.page.title()`) — the same
  Playwright objects the wrappers delegated to, with no second name to
  learn and no dead surface to maintain.
- **`title` / `is_on_page` were redundant from day one.**  `title`
  duplicated `self.page.title()`; `is_on_page` re-derived a URL match
  that `navigate_to_and_wait`'s `wait_for_url` predicate and each
  page's `is_page_loaded()` anchor already cover more precisely.

**The contrast with the append-only rule elsewhere.**  This is *not* a
licence to prune things the current suite happens not to touch on a
whim — the kept toolkit (dialogs, tabs, the `wait_for_*` pair) stays
**even though** eight of its nine members have **zero** call sites in
`pages/`, `workflows/` or `tests/e2e/` (only `current_url` is used there), because each is
cross-cutting *and* teaches a non-obvious lesson *or* guards an
invariant.  The line is: **keep cross-cutting page-level helpers with
real teaching value / invariant-guarding; delete speculative generic
infrastructure that merely re-exports `self.page` and has no call
site.**  If a future SUT genuinely needs (say) a shared cookie-auth
bootstrap across many pages, add a focused helper back **then**, with
its call sites — not pre-emptively.

**Note on what the base carries beyond navigation — still cross-cutting,
not a regression to fatness.**  The base holds a
handful of genuinely cross-cutting pieces, each guarding an invariant
rather than re-exporting `self.page`: the `open()` HTTP-status guard +
`NavigationHTTPError` ([§26](#26-navigationhttperror--the-open-http-status-guard)),
the named timeout tiers + `page_load_timeout_ms`
([§27](#27-four-tier-timeout-model--ordering-validator--page_load_timeout_ms)),
and the `__init_subclass__` auto-tag machinery
([§24](#24-auto-tag-locator-naming--variable-name-into-the-log)).  (The
session-wide `expect(...)` assertion default the upgrade also introduced
lives in `tests/conftest.py::settings`, **not** on the base —
[§28](#28-expectset_options-binding--the-_expectproxy).)  None of the base
additions is an element-level wrapper; each is page-level and encodes a
lesson or an invariant — the same bar §2 already applies to dialogs and tabs.

**One further zero-call-site symbol, outside `BasePage`.**
`utils/screenshot.py::attach_trace` has no callers, no test and no mention
in any doc, so it does not inherit the argument above by default.  It is
retained on the same grounds — an adopter-wiring helper for a SUT that keeps
a trace per test — and is named here so the next reader finds a mandate
rather than assuming an oversight.  The same applies to the `extra_contexts`
parameter of `utils/screenshot.py::collect_artifact_pages`.

**Pinned by** `core/base_page.py` module + class docstrings (the module
docstring enumerates navigation/readiness + timeout tiers + dialogs +
tabs + the "Action-log naming" category).

---

## 3. PageFactory + `@version_page` + autodiscovery + sanity sweep

**Rule.**  Version-specific page resolution is handled by three
cooperating pieces:

1. **`PageFactory.create(PageClass, page)`** inspects
   `Settings.app_version` and returns the registered subclass for that
   version, or the base class if none is registered.  `version` /
   `timeout` are keyword-only so a stray positional 3rd arg can't be
   misread as the version.
2. **`@version_page(BaseClass, AppVersion.V2)`** registers a subclass
   into the global `_REGISTRY`.  Both ends are validated **at
   decoration time**: the `base` must be a `BasePage` subclass, and the
   decorated class must subclass `base` — typos fail loudly at import,
   not silently at lookup.
3. **Autodiscovery + sanity sweep** in `pages/versions/__init__.py`:
   `pkgutil.walk_packages` **enumerates** every submodule and the loop body
   imports each one, so all `@version_page` decorators run before any test
   calls the factory.  A broken versioned module **must** take the run down
   here, and that `importlib.import_module` is what guarantees it — not any
   error hook.  `walk_packages` does `yield info` **before** its own
   `__import__`, so for every package it finds the consumer's import runs
   first and an `ImportError` propagates; pkgutil's own
   `except ImportError` branch is unreachable from this call site, which is
   why passing it an `onerror` callback is dead code (one revision did,
   believing the ordering incidental — it is fixed by the generator
   protocol).  The failure that loudness prevents is the worst one this
   registry has: a versioned module that raises on import never runs its
   `@version_page` calls, `PageFactory` silently falls back to the base
   class, and the whole v2 suite runs **green against v1 page objects**.  (A
   *missing* `pages/versions/v2/` is a different case, and deliberately
   survivable: `walk_packages` simply yields nothing, so there is no import
   to fail — a single-version adopter keeps this package and leaves it
   empty.)  After the imports,
   a sweep iterates every `BasePage` subclass *defined* in a
   versioned module and emits a `warnings.warn(UserWarning)` for any that
   is **not** in the registry (the "forgot the decorator" footgun).  It
   uses `warnings.warn`, not `logger.warning`, for the same reason the
   `__init_subclass__` readiness sweep does
   ([§5](#5-__init_subclass__-readiness-sweep--path-sentinel)): this runs
   during the eager `import pages.versions` before any log handler is
   attached, so a log record would be swallowed — the warning lands in
   pytest's summary and is fatal under `-W error`.  Opt out per class
   with `__skip_version_check__ = True`.

**Why this matters.**  Forgetting `@version_page` on a
`V2RecommendationsPage` fails **silently** without the sweep: the class
is imported but never enters `_REGISTRY`, so
`PageFactory.create(RecommendationsPage, page)` returns the **v1** base
even on `--env=shopmock_v2`.  Tests run, but observe v1 markup —
diagnosable only by reading source.  The sweep surfaces it at session
start, before any test executes:

```
=============================== warnings summary ===============================
pages/versions/__init__.py
  UserWarning: pages.versions.v2.recommendations_page.V2RecommendationsPage
  subclasses BasePage but is NOT in the PageFactory registry —
  did you forget @version_page(BaseClass, AppVersion.X)? …
```

Note the shape: it is a `UserWarning` in pytest's **warnings summary**, not a
`WARNING` log line.  The sweep runs during the eager `import pages.versions`,
before any log handler is attached, so `logger.warning` would go nowhere —
and a `UserWarning` is additionally **fatal under `-W error`**, which is how CI
can refuse to run a suite whose version registry is incomplete.

The factory + decorator + registry are the **template's reason for
existing** — an adopter targeting a single-version SUT still inherits
the machinery for free the day they add a second version.

**Pinned by** `core/page_factory.py` (factory + decorator + decoration-
time validation), `pages/versions/__init__.py` (autodiscovery + sweep),
[CONTRIBUTING.md — Adding a New Page Object, Step 2](CONTRIBUTING.md#step-2--optional-add-a-v2-override).

---

## 4. Web-first navigation via `wait_for_url` + the PATH-less `wait_until_loaded()` fallback

**Rule.**  Navigation synchronisation is **web-first**, using
Playwright's own waiters rather than a manual retry loop:

- **Opening a page by URL** — `navigate_to_and_wait(base_url)` opens
  `base_url + PATH`.  `open()` uses `wait_until="domcontentloaded"`, which
  already follows the SUT's server-side 302 chain, so `page.url` is
  normally settled the moment `goto` returns; the method therefore checks
  the landing path **immediately** and fast-fails with expected-vs-actual,
  binding a `wait_for_url` only as a brief **probe-tier** grace for a
  genuinely-pending redirect rather than to the 30 s page-load tier.
  Once the URL matches, the page is handed back through its own
  `wait_until_loaded()` ([§5](#5-__init_subclass__-readiness-sweep--path-sentinel)):
  ShopMock is server-rendered, so that wait returns at once, but on a
  client-rendered SUT the right URL arrives before the anchor does, and
  "the URL is right" must not stand in for "the page is rendered".

  ```python
  def navigate_to_and_wait(self, base_url, *, timeout=None):
      self.navigate_to(base_url)                       # open() = domcontentloaded

      # BOTH sides go through page_address(): APP_URL may have a path of its own
      expected = page_address(f"{base_url.rstrip('/')}{self.PATH}", self.PATH)

      def _landed(url):
          return page_address(url, self.PATH) == expected

      if _landed(self._page.url):
          return self.wait_until_loaded()              # 302 already resolved by goto
      try:                                             # brief PROBE-tier grace only
          self._page.wait_for_url(
              _landed,
              wait_until="commit",                         # only the address counts here
              timeout=self._ms(timeout if timeout is not None else self._probe_timeout),
          )
      except PlaywrightTimeoutError as exc:            # wrong landing → expected-vs-actual
          got = page_address(self._page.url, self.PATH)  # normalised, like `expected`
          raise RuntimeError(f"Navigation landed on {got!r}, expected {expected!r}") from exc
      return self.wait_until_loaded()
  ```

  A click that navigates to a `PATH` page follows the same two steps:
  `self.page.wait_for_url(f"**{next_page.PATH}", wait_until="domcontentloaded")`, then
  `return next_page.wait_until_loaded()`.  The default of `wait_until` is `load`: every
  image and script counts, and one that never answers fails a page that is ready.
  `LoginPage.sign_in`,
  `AdminLoginPage.sign_in` and `RegisterPage.submit` are the one deliberate
  exception, and only in their timeout handler — they give the redirect the
  probe tier and return the destination even when it never arrives (a
  rejection), so the caller decides from the URL or the flash.

  `page_address` is applied to **both** sides, and to `got`, for a reason worth
  copying.  Comparing the browser's path with `PATH` alone failed every page of an
  application under `https://host/app`.  Normalising only `PATH` left a root-mounted page (`PATH = "/"`)
  permanently unable to land: `expected` became `"/"` while the observed
  side was `"/".rstrip("/")` — the empty string — so the predicate was
  False for the one URL that was actually correct, and the run died on the
  probe-tier timeout.  The message then compared a normalised `expected`
  against a RAW `got` and read `landed on '/', expected '/'`, which sends
  the reader hunting a redirect bug that does not exist.  No page in this
  repo mounts at the root, so nothing here exercises it — an adopter whose
  SUT has a landing page hits it on day one.  For a `PATH` with a hash route
  (`/#/tasks`) the route is compared too, so a redirect to `/#/login` is noticed;
  parameters never count.

- **Cross-page navigation that lands on a page with a `PATH`** — after
  the click, wait on the destination URL, then on the page itself:

  ```python
  self._click_and_load(self._cart_link)
  cart = PageFactory.create(CartPage, self.page)
  self.page.wait_for_url(f"**{cart.PATH}", wait_until="domcontentloaded")
  return cart.wait_until_loaded()
  ```

- **Landing on a PATH-less destination** (dynamic-id detail page, or a
  panel that swaps in without a URL change) — there is no URL to wait for,
  so the destination's own `wait_until_loaded()` — an `expect` on its
  page-unique anchor, the one its `is_page_loaded()` reads — is the whole
  sync:

  ```python
  detail = PageFactory.create(OrderDetailPage, self.page)
  return detail.wait_until_loaded()   # expect(self._number) inside OrderDetailPage
  ```

  The navigator does not reach into the destination's private getters
  (`expect(detail._number)`): the destination owns its anchor, so a v2
  override that moves it fixes every navigator at once.
  `tests/test_readiness_contract.py` fails on such a reach-in.

- **Every click that loads a document**, also one that comes back to the same
  URL (delete a row, update a quantity, toggle a flag), goes through
  `BasePage._click_and_load(locator)`:

  ```python
  with self._page.expect_navigation(wait_until="domcontentloaded"):  # navigation tier
      locator.click(no_wait_after=True)                              # action tier
  ```

  A plain `click()` used to do this job, by relying on Playwright's implicit
  wait for the navigation it started.  That wait is too weak in two ways, both
  measured.  It ends when the new document STARTS to arrive, so on a page whose
  table is drawn 2 s after its title a delete that deleted nothing was reported
  as a success: `expect(self._title)` is equally true before and after.  And it
  runs inside the action tier, so a cart that answers after 7 s failed as
  `Locator.click: Timeout 5000ms` although the click had worked.
  `no_wait_after=True` only switches that implicit wait off; Playwright
  announces it as the future default, so this form survives the change.

  The `expect` after the call stays: it says what the page must show, not when
  it is ready.  Prefer an element the action creates (the flash, the marker that
  replaces the review form), and never wait for the deleted row's ABSENCE: it is
  absent from a half-drawn document too.  (In a single-page application no document
  is replaced, so there it is the right wait: CONTRIBUTING, section 12.)

  It is not an element wrapper: it waits for a page event, like `_download_via`,
  which is why it lives on the thin `BasePage`
  ([§2](#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)).
  `tests/test_readiness_contract.py` reports a native `.click()` whose next wait
  is a URL or the page title.  A link of a client-side router, which changes the
  address without a document, may use the helper too.

  A click that changes neither (a menu, a radio button, an app that updates itself
  with `fetch`) stays a native `locator.click()` followed by an `expect` on the
  element that changes.  Used on such a click by mistake, the helper fails after
  the navigation tier and its message says why.

**Why this matters.**  `PageFactory.create(NextPage, page)` is a Python
object instantiation, not a Playwright action — Playwright auto-waits
on the *next* locator action but cannot auto-wait on a navigation that
has not been driven yet.  Without an explicit web-first sync, a caller
reading `next_page.<something>` races the still-pending 302 → GET.

This **replaces the Selenium-era manual retry loop** (navigate →
verify URL+DOM → re-navigate up to N times).  Playwright's
`wait_for_url` and `expect(...)` poll internally with proper
actionability semantics, so the retry loop is redundant: there is no
hand-rolled "Navigate retry N/3" anymore.

**Pinned by** `core/base_page.py::navigate_to_and_wait`,
every navbar navigator in `pages/components/customer_navbar.py` /
`admin_navbar.py` (and v2 overrides), `pages/cart_page.py::click_checkout`,
`workflows/auth_workflow.py::AuthWorkflow._open`.

**When to use raw `navigate_to`.**  Two cases, both of which give up
the landing assertion on purpose.

The first is negative-path fixtures that explicitly want to skip
readiness — e.g. checking `page.url` after submitting bad credentials
without needing the destination "ready".

The second is an **idempotent opener whose landing is not knowable in
advance**.  `AuthWorkflow.login_as_admin` is the one in this repo: the
SUT bounces an already-authenticated admin from `/admin/login` straight
to `/admin/`, so `navigate_to_and_wait` — which asserts it landed on the
page it asked for — raises on exactly the runs where the session is
still live.  That raise lands inside the cleanup that undoes destructive
admin mutations, so the cleanup dies and the shared seeded state leaks to
every later test.  The workflow therefore navigates
without the assertion and *reads* where it ended up, branching on
`page.url`.  Note this is not a licence to skip readiness generally: the
method still returns a ready page object, because both branches end in
either `sign_in` (which settles) or a dashboard the URL check just
proved is loaded.

**Why only the ADMIN opener.**  ShopMock's customer `/login` redirects a
signed-in browser too, but a customer opener meets one only when something went
wrong: every test starts in a fresh context, and every later sign-in follows
`AuthWorkflow.logout`.  There the landing assertion is a guard worth keeping (it
catches a sign-out that did not work), so the openers built on `_open` raise
`Navigation landed on '/catalog', expected '/login'`.  `login_as_admin` is
re-entered over a live session on purpose: by cleanups, and by the tests that
sign a customer in through a fixture and then need the admin.

**A session carried in from outside is the exception.**  `FW_USE_STORAGE_STATE`
and a browser profile start a test already signed in.  With either switch on,
`login_as_customer` looks who is signed in and returns the catalog when it is
`env.user_name`; the other openers need the form, so `_open` drops the
application's cookies first (those of a single-sign-on host stay).  In a browser
profile that signs the profile out, so sign in again before relying on it.  With both switches off, which is every ordinary run, none of this
happens and the landing assertion stays.

**The destination class is imported TWICE, on purpose.**  A navigator
returns a page that navigates back, so a module-level import would be a
circular import failing at collection time — hence the function-scoped
import inside the method body.  That fixes the runtime cycle and creates
a second, quieter problem: the name is then invisible to static
analysis, so `-> "NextPage"` degrades to an unresolved string.

Both are therefore declared:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:                                   # static analysis
    from pages.cart_page import CartPage

    def click_cart(self) -> "CartPage":
        from pages.cart_page import CartPage        # runtime, breaks the cycle
```

The `TYPE_CHECKING` block never executes (the constant is `False` at
runtime), so it adds no import and no cycle — it exists purely so the
annotation resolves.

The same reasoning covers **composed components**.  `PageFactory.create`
is generic, but it resolves the concrete class through a registry and
carries a `# type: ignore` on the return, so inference through it is
unreliable; the attribute states its type outright:

```python
self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
```

**Compose a component whose ABSENCE you assert.**  The natural instinct is to
compose a component only where it renders — an anonymous-visitor page "has no
navbar", so why give it one?  Because the absence is itself a test subject:
`AdminNavbar.is_present()` exists precisely so the sign-out test can prove the
session is gone.  While `AdminLoginPage` skipped the composition, the only way to
ask that question was for the TEST to build the component itself
(`PageFactory.create(AdminNavbar, page).is_present()`) — the one thing the layer
contract says the test layer never does, and a pattern that reads as sanctioned
once it sits in a shipped example.  Its customer twin never had the problem
because `LoginPage` composes `CustomerNavbar` and the parallel test just calls
`login.navbar.is_anonymous()`.  Composition is lazy — the getters build Locators
on access — so a component that does not render costs one attribute assignment.
Rule 7 still applies in the other direction: `RegisterPage` has no consumer
asking about its navbar, so it composes none.

**Why it is worth the two extra lines.**  Without them the annotations
are decoration: every `page.navbar.…` chain resolves to nothing, and
"Find Usages" on a page-object method returns every same-named method in
the layer — `get_total_value` is defined on five page objects, each
reading a different locator, so a usage search answers with every call site in
the suite when only the handful on the page you meant are relevant.  With them, navigation, autocomplete,
Rename and type checkers are exact.  Applied repo-wide: **22** page
objects carry the block, **49** component attributes are annotated, and
all **85** navigator return annotations resolve statically.

---

## 5. `__init_subclass__` readiness sweep + `PATH` sentinel

**Rule.**  Two adopter-side footguns on the `BasePage` surface are
caught at class-definition / first-call time, instead of silently
falling back to defaults:

1. **`PATH` sentinel.**  `BasePage.PATH` defaults to the empty-string
   sentinel.  Any call to `navigate_to(base_url)` (transitively
   `navigate_to_and_wait`) on a page that hasn't set `PATH =
   "/your/route"` raises `RuntimeError` naming the class.  Component-
   style subclasses (navbars, flash) never navigate, so the sentinel is
   invisible to them.  `PATH` means **directly addressable** — `base_url +
   PATH` renders the page on its own — so a route that exists only with an
   id or a required query string (`/product/<id>`, `/admin/orders/<id>`)
   intentionally skips it: it is reached via clicks, the guard never fires
   for it, and a `PATH` there would let `navigate_to` open a page that cannot
   render.

2. **`is_page_loaded` `__init_subclass__` sweep.**  At every `BasePage`
   subclass definition, the framework checks: if the subclass declares
   its own `PATH` (signals "navigable") AND does not override
   `is_page_loaded()` (neither here nor in any non-`BasePage`
   ancestor), it emits a **`UserWarning` via `warnings.warn(...,
   stacklevel=2)`** naming the class.  Opt out with
   `__skip_is_page_loaded_check__ = True` on abstract intermediate
   classes that legitimately don't need an anchor.

3. **`wait_until_loaded` — the blocking half, swept the same way.**
   `is_page_loaded()` is a snapshot: it answers "rendered right now?"
   without waiting.  `wait_until_loaded()` waits on the same anchor
   (`expect(self._title).to_be_visible(); return self`) and is what
   `navigate_to_and_wait` and every PATH-landing action return through.
   There is no safe generic implementation, so the `BasePage` stub
   **raises `NotImplementedError`** (a `RuntimeError`, the framework's
   programmer-contract signal) naming the class — never a silent no-op
   wait.  The sweep emits a second `UserWarning` for a `PATH` page that
   does not override it, with its own opt-out
   (`__skip_wait_until_loaded_check__`), read per class like the first —
   for a `PATH`-marked test double, since a class without its own `PATH`
   is never swept.  `tests/test_readiness_contract.py` turns the warning
   into a failure for every `PATH` page in `pages/` (no flag exempts one),
   checks that both halves name the same element on every page that has
   both — PATH-less destinations implement `wait_until_loaded()` too —
   and fails on an action returning a page bare after waiting for its URL,
   or syncing on another page's private element instead of calling its
   `wait_until_loaded()`.

   **Why `warnings.warn`, not `logger.warning`.**  This sweep runs
   during the eager `import pages.versions` in `conftest.py`, **before
   any logging handler is attached** — a log record would be swallowed.
   A `UserWarning` instead lands in pytest's warnings summary and, under
   `pytest -W error`, escalates to a hard collection failure, so the
   missing anchor cannot be ignored.  The **separate** forgot-`@version_page`
   sweep in `pages/versions/__init__.py`
   ([§3](#3-pagefactory--version_page--autodiscovery--sanity-sweep)) and
   the duplicate-registration check in `core/page_factory.py`
   ([§32](#32-pagefactory-hardening--duplicate-registration-warning--ctor_kwargs))
   now use `warnings.warn` for the **same** reason — all three fire at
   import time before any handler attaches.  (An earlier revision of this
   note claimed the §3 sweep "runs after logging is configured and stays
   on `logger.warning`"; that was false — it runs during the same eager
   import and was switched to `warnings.warn`.)

**Why this matters.**  The footguns otherwise produce **silent
fallbacks** or a crash far from the cause:

- Forgotten `PATH` → `navigate_to` would open the SUT root and the
  first locator lookup times out later with a misleading "element not
  found".  The `RuntimeError` instead points straight at the missing
  `PATH`.
- Forgotten `is_page_loaded` override → the base default returns
  `True`, so every `assert page.is_page_loaded()` passes without
  looking at the DOM.  Symptom: intermittent flake when a slow render
  aligns with a redirect.  The session-start warning converts a 30-60 min
  bisect into a <1 min fix.
- Forgotten `wait_until_loaded` override → the first navigation to that
  page raises `NotImplementedError` at the cause, with the fix in the
  message — and the import-time warning names it before any test runs,
  even in a run that never navigates there.

The concrete overrides are one-liners on the same page-unique element
— e.g. `return self._title.is_visible()` / `expect(self._title).to_be_visible()`
(`pages/catalog_page.py`) or the submit button on `pages/login_page.py`, where
the submit button is page-unique and the email field is not — it also lives
on `/admin/login` and `/register`.

**Pinned by** `core/base_page.py::BasePage.PATH` + `navigate_to` raise,
`core/base_page.py::BasePage.__init_subclass__` + `wait_until_loaded`,
`tests/unit/test_base_page_units.py` (both sweep halves, the stub, both
landing branches of `navigate_to_and_wait`),
`tests/test_readiness_contract.py` (every `PATH` page, same anchor, no
bare return after a `wait_for_url`).

---

## 6. Strict POM layer contract — tests assert on page-object snapshots

**Rule.**  Each layer has a single responsibility, enforced by what it
may and may not call:

| Layer | May call | Must not |
|---|---|---|
| `tests/e2e/` | `assert` on page-object **return values**, workflows, page objects via `PageFactory.create`, fixtures, `@allure.*`.  **One exception:** a direct-URL authorization probe may use `page.goto(...)` + `page.content()` — see the note below | Build locators — `page.locator(...)`, `get_by_*`, `expect(locator)` |
| `workflows/` | Multiple page objects via `PageFactory.create`, return page objects, `@allure.step`.  **One exception:** the browser session itself, `page.url` and `context.clear_cookies()` in `AuthWorkflow` (see the note below) | `assert`, `page.locator(...)`, `get_by_*` |
| `pages/` + `pages/components/` | Own `Locator` getters, native Locator actions, `expect(locator)`, `wait_for_url`, `PageFactory.create` for the next page, plus the leaf helpers: `utils/` (`parse_money`, `css_string`, `xpath_literal`, `is_token_in_text`), `infrastructure.action_logging.named` / `reader_step`, and the frozen dataclasses in `test_data/` used as parameter TYPES (`MockCard`, `ShippingAddress`) | `assert`, orchestrate >1 page |
| `core/base_page.py` | Navigation + readiness + the curated native toolkit (dialogs, tabs, the `wait_for_*` pair, downloads via `_download_via` / `keep_downloaded_*`) | `assert`, page-specific logic |

**The workflow exception — the browser session.**  `AuthWorkflow.login_as_admin`
reads `page.url` to decide whether the SUT already bounced an authenticated admin
past the login form, and `AuthWorkflow._open` clears the cookies of a carried-in
session (see *When to use raw `navigate_to`* above).  That is the Page API, not
the Locator API — the contract this table protects is *"only `pages/` + `core/`
build Locators"*, and that still holds.

**The test exception — direct-URL authorization probes.**  A test that
verifies *"a customer typing an admin URL gets bounced"* is asserting on a
response the SUT never renders as a page, so there is no page object to own it —
building one would mean modelling a screen that only exists to be refused.  Two
tests therefore navigate raw and read the body:

```python
page.goto(f"{env.app_url.rstrip('/')}/admin/products")
assert is_token_in_text(page.content(), AuthorizationMessages.FORBIDDEN_PAGE)
```

Pinned by `tests/e2e/test_account.py` and
`tests/e2e/test_admin_orders_and_users.py`.  The boundary that still holds
absolutely: **no test builds a `Locator`** — no `page.locator(...)`, no
`get_by_*`, no `expect(locator)`.  Reading `page.content()` through
`is_token_in_text` is a whole-document text check, not a selector.

**The load-bearing nuance: tests assert on snapshots, NOT on
locators.**  The page objects are **web-first internally** — they call
`expect(locator).to_be_visible()` and `page.wait_for_url(...)` *before*
a method returns, so the returned value is already a settled snapshot.
That is precisely **why tests do not use `expect(locator)` directly**:

```python
# ✅ Test layer — assert on the page object's return value
assert cart.get_item_count() == 2
assert cart.has_row_for_sku(SKU_WIRELESS_MOUSE)

# ❌ Test layer — leaks a locator (and the page's internal markup)
#    into the test.  `expect(locator)` is the right tool, but it
#    belongs INSIDE the page object, not here.
expect(cart.page.locator("#summary-items")).to_have_text("2")
```

`expect(locator)` *is* used heavily — inside page objects, where the
web-first wait belongs (`expect(self._title).to_be_visible()` after a
cart mutation, `expect(self._submit_button).to_be_visible()` on a login
rejection — the PAGE-UNIQUE submit button, not the email field, which the
register cited until all three rejection paths moved off it).  Keeping it there means a locator never crosses the
page-object boundary: the test reads like a behaviour spec, and a
markup change touches exactly one file.

**Why this matters.**  Tests are the **only** layer that asserts;
page objects return data, workflows return page objects — so a failing
test is diagnosed by reading one file.  Page objects are the **only**
layer that builds `self.page.locator(...)`, keeping the locator surface
(and the web-first waits over it) in one place.

**Enforcement (greps that must return 0):**

```powershell
# No assertions in page objects / workflows.
# -Recurse matters: PowerShell's ** in -Path is NOT recursive, so a
# `pages/**/*.py` wildcard silently skips pages/versions/v2/ entirely.
# ^\s+assert (indented) avoids matching the word inside a docstring line.
Get-ChildItem -Recurse -Filter *.py pages, workflows |
    Select-String -Pattern "^\s+assert "

# No locators or expect() in workflows / tests
Get-ChildItem -Recurse -Filter *.py workflows, tests/e2e |
    Select-String -Pattern "^\s+(self\.)?page\.locator\(|^\s+expect\("
```

The greps above are the manual spot-check; the invariant itself is
enforced by `tests/test_layer_contract.py`, which asserts both rules over
the AST — plus a third the greps never covered: the layer table's "May call"
column read as an import allowlist, so `pages/` can reach `core/`, the named
leaf helpers and the `test_data/` parameter types, and never `workflows/`.
It runs under `-m framework`
([§33](#33-the-guard--unit-test-suite-as-enforced-invariants)).

**Pinned by** `tests/test_layer_contract.py` (all rules, AST),
`tests/e2e/test_catalog_and_cart.py` (asserts only on page-object
methods), every page object (web-first `expect` internal),
`workflows/auth_workflow.py` / `workflows/checkout_workflow.py` (never
assert).

---

## 7. Seconds + `_ms()` timeout convention — deliberate parity with the sibling starters

**Rule.**  Timeouts are expressed in **seconds** at every public
boundary (Settings fields, page-object method `timeout=` params) and
converted to Playwright's milliseconds at the edge via
`BasePage._ms()`:

```python
@staticmethod
def _ms(timeout: float | None) -> float | None:
    if timeout is None:
        return None
    return float(timeout) * 1000.0
```

`Settings.default_timeout = 5.0` and `page_load_timeout = 30.0` are
seconds; `set_default_timeout(self._ms(self._timeout))` pushes ms into
Playwright.

**Why seconds, when Playwright is natively milliseconds?**  This is the
**one deliberate ergonomic parity** carried across the three sibling
starters — the Selenium / pytest, the Playwright-TS, and this
Playwright-Python framework all express timeouts in human-readable
seconds at the public surface.  A team moving between the three reads
`default_timeout = 5.0` identically everywhere; only the thin `_ms()`
boundary differs.  The alternative (raw ms in this framework, seconds
in the others) would be a silent 1000× footgun every time someone
copies a timeout value across repos.

**This is also the YAGNI yardstick the framework applies elsewhere.**
The same "keep only what earns its place" discipline that trims
speculative `BasePage` infrastructure
([§2](#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)),
ghost `AppVersion` entries, and unused `FW_*` Settings knobs is why this
single convention is kept: it has a concrete, recurring payoff (cross-
repo copy-paste safety), not a hypothetical one.

**Pinned by** `core/base_page.py` module docstring + `_ms`,
`config/settings.py` field comments ("in seconds … multiply by 1000 at
the boundary").

---

## 8. Pydantic Settings `extra="forbid"`

**Rule.**  `Settings` (`config/settings.py`) sets
`model_config = SettingsConfigDict(env_prefix="FW_", ..., extra="forbid")`.
`extra="forbid"` rejects a stray unknown key that reaches the model
through the **init / programmatic** source (`Settings(some_typo=...)`),
crashing with `pydantic.ValidationError` at construction.

**Scope correction — `forbid` does NOT catch a mistyped `FW_*` *env*
var.**  It is tempting to assume `FW_BROWSEER=chromium` (instead of
`FW_BROWSER`) would be rejected at startup.  It is **not**:
pydantic-settings' environment source only feeds keys it recognises as
declared fields into the model, so an unknown `FW_`-prefixed env var is
**silently dropped before `extra="forbid"` ever sees it** — the run
proceeds on the default, exactly the footgun one hoped `forbid` closed.
`forbid` guards only the init/programmatic surface, not the process
environment.  (This does **not** change the conclusion elsewhere that a
`FW_BROWSEER` comment typo is harmless — it is harmless because the
unknown env key is ignored, not because `forbid` rejects it.)

**Gap closed by the typo sweep.**  Backported from a sibling framework:
`config/settings.py` now ships `assert_known_env_vars()`, a sweep that scans `os.environ` for `FW_*`-prefixed keys matching
no `Settings` field and **raises `RuntimeError` naming every offender**,
wired at conftest import BEFORE the Settings singleton is built.  A
mistyped knob now aborts the run instead of silently running on defaults;
pinned by `tests/unit/test_env_sweep_units.py` (incl. the canonical
`FW_BROWSEER` case and an all-legit-aliases-pass case).

**Config source — the process environment, which `.env` feeds.**  Settings
are read from **process** environment variables, and `tests/conftest.py`
loads the repo-root `.env` into that environment (`load_dotenv`) before
anything reads configuration.  A file and an export are therefore the same
thing to the model, and an exported variable wins (`override=False`), so a
CI secret is never shadowed by a stale local copy.

**Why the file is NOT bound to the model.**  `model_config` deliberately
declares no `env_file=`.  That source hands the model *every* key in the
file regardless of `env_prefix`, so a legitimate non-`FW_` line
(`TEST_PASSWORD=...`) arrives as an extra input and trips
`extra="forbid"` — crashing collection.  The only way to keep a
model-bound dotenv working is to weaken the model to `extra="ignore"`,
which also stops rejecting typos in constructor kwargs.  Routing the file
through `os.environ` instead keeps the prefix filter in play: non-`FW_`
keys never reach the model, and the strictness costs nothing.

The ordering has a second payoff.  `TEST_PASSWORD` is read from
`os.environ` by the credential gate, not from the model — so loading the
file into the environment is what makes credentials work from it at all.
A model-bound dotenv would populate the model and leave the gate blind.

Pinned by `tests/unit/test_dotenv_loading_units.py`, which fails if anyone
re-adds `env_file=` or relaxes `extra`.

The model also fail-fasts on impossible configs, through two
`@model_validator(mode="after")` hooks.  `_check_timeouts` rejects
non-positive timeouts, a negative `slow_mo_ms`, and any out-of-order
tier (`probe ≤ default ≤ assertion ≤ page_load`); `_check_video_size`
requires both video dimensions or neither.  A misconfiguration therefore
crashes immediately rather than 30 minutes into a run
([§27](#27-four-tier-timeout-model--ordering-validator--page_load_timeout_ms)).

The `FW_*` schema is **lean but no longer tiny** — it declares only knobs
the suite actually reads, and that is **40 fields** (39 `FW_*` knobs plus
`env_name`, which the run fills from `--env` and an exported `FW_ENV_NAME` is
refused for — `RUN_FILLED_FIELDS`).  A tier nobody
consumes does not get a field: the knob and its call site land together
or not at all.  What it covers now:

- **Version + run identity** — `app_version`, `env_name`.
- **Browser** — `browser`, `headless`,
  `in_container`, `ignore_https_errors`
  ([§30](#30-fw_ignore_https_errors--tls-error-tolerance-in-the-context-options-and-the-sut-probe)).
- **Four timeout tiers** — `probe_timeout` (2s), `default_timeout` (5s),
  `assertion_timeout` (30s), `page_load_timeout` (30s)
  ([§27](#27-four-tier-timeout-model--ordering-validator--page_load_timeout_ms)).
- **Viewport + video + pacing** — `window_width`, `window_height`,
  `locale`, `timezone`, `video_width`, `video_height`, `slow_mo_ms`.
- **Diagnostics** — `log_actions`, `log_locates`, `log_locate_values`,
  `mask_personal_data`, `allure_read_steps`
  ([§29](#29-readquery--value-logging-knobs-fw_log_locates--fw_log_locate_values--fw_allure_read_steps)),
  `allure_assert_steps`, `screenshot_on_failure`, `allure_results_dir`,
  `report_per_run_dir`.
- **Downloads** — `download_dir`, `accept_downloads`.
- **Auth gate** — `require_authentication_data`
  ([§23](#23-login-less-sut-support-fw_require_authentication_data)).
- **SSO / certificate authentication** (all off by default) —
  `browser_channel`, `use_browser_profile`, `user_data_dir`,
  `use_storage_state`, `storage_state`, `use_client_cert`,
  `client_cert_origin`, `client_cert_pfx`, `client_cert_path`,
  `client_cert_key_path`, `client_cert_passphrase`.

Speculative knobs are still not declared; a stray `FW_CLICK_RETRIES` or
`FW_POLL_FREQUENCY` left over from the Selenium era simply has no field
to bind to.  Note the asymmetry made explicit above: passed
**programmatically** it fails loudly under `extra="forbid"`; set in the
**process env** it is silently dropped by pydantic-settings' env source.
That second half is precisely the gap `assert_known_env_vars()` closes
above — pydantic does not fail-fast on a `FW_*` env typo, the sweep does,
which is the entire reason the sweep exists.

**Pinned by** `config/settings.py::Settings.model_config` inline
comment + `_check_timeouts`.

**When to revisit.**  If the framework ever adds a plugin system that
must pass through unknown env vars to a sub-component, this relaxes
(and the sub-component validates its own surface).

---

## 9. `destructive` / `parallel_safe` markers + two-phase CI

**Rule.**  Every test that **mutates shared seeded state** carries
`@pytest.mark.destructive`.  Tests that mutate via **unique entities
only** (`unique_sku`, `unique_email`, `unique_slug`, a throw-away user)
carry `@pytest.mark.parallel_safe` instead.  Unmarked tests are
read-only; one whose name suggests a change says so with
`@pytest.mark.read_only`.

| Bucket | Marker | Examples |
|---|:-:|---|
| Pure read (catalog browse, order list view) | none | `test_catalog_lists_seeded_products` |
| Pure read with a mutation verb in its name | `read_only` | `test_edit_form_shows_current_values` |
| Auth (sign-in / sign-out / rejection — session-only) | none | `test_login_rejects_wrong_password` |
| Mutates a **unique** entity (create product with `unique_sku`, register a fresh user) | `parallel_safe` | `test_admin_can_create_product` |
| Mutates **shared** seeded users / products / cart / wishlist | `destructive` | `test_add_product_to_cart_shows_correct_subtotal`, `test_cart_survives_logout_login` |

**Why this matters.**  Under `pytest -n auto`, two workers racing on
the same shared seeded row produce non-deterministic failures (worker A
mutates Jane's cart while worker B reads it).  Strict-parallel
correctness would need per-worker user isolation or per-test DB
snapshots — both significant infrastructure.  Marker partitioning is
the pragmatic compromise:

- Read-only + `parallel_safe` → run with `-n auto` (linear speedup).
- `destructive` → run serial (deterministic on the shared SQLite DB).

**Scope — single concurrent runner.**  This partition assumes **one**
pytest process against the mock DB at a time.  Two independent runners
sharing the same SQLite file (two developers, or local + CI hitting the
same instance) can still race shared seeded rows — the marker strategy
does not cover that case.  Give each developer/runner its own mock
instance (own DB file) or serialise; per-process DB isolation is
deliberately out of scope (same infrastructure trade-off as above).

**Two-phase CI (canonical):**

```yaml
- name: Phase 1 — destructive tests (serial)
  run: pytest -m destructive --env=shopmock_v2

- name: Phase 2 — everything else (parallel)
  run: pytest -m "not destructive" -n auto --env=shopmock_v2
```

`-m "not destructive"` covers BOTH read-only AND `parallel_safe`
mutations — both are safe in parallel.  The `parallel_safe` marker also
opts a mutating-but-unique test out of the destructive-marker name
heuristic ([§13](#13-destructive-marker-name-heuristic--safety-net-for-forgotten-markers)).

**Naive-parallel guard (the backstop when someone skips phase 1).**
`tests/conftest.py::pytest_collection_finish` warns when `@destructive`
tests are in the FINAL selection of a parallel run, because the resulting
failures read as flaky asserts with no hint of the cause.  Two placement
facts are load-bearing, and getting either wrong makes the guard useless:

- It must run in `pytest_collection_finish`, **not**
  `pytest_collection_modifyitems`.  `modifyitems` runs before pytest's own
  `-k` / `-m` deselection (so it sees the whole suite, not the selection)
  and, under xdist, never runs on the controller at all — the workers
  collect.
- It must read the worker count from `workerinput["workercount"]` when
  inside a worker: xdist strips `-n` from the workers' argv so they cannot
  spawn their own pools, which leaves `config.option.numprocesses is None`
  in the very process that runs the tests.

The guard is gated to the controller or `gw0` so one message is emitted
per run rather than one per worker, and it is pinned by
`tests/unit/test_naive_parallel_guard_units.py` — including a structural
assertion that it has not drifted back into `modifyitems`.

**Marker-based version auto-deselect (sister mechanism).**  v2-only
tests carry `@pytest.mark.v2`; on `--env=shopmock_v1`,
`pytest_collection_modifyitems` **deselects** them (and the reverse for
`@pytest.mark.v1_only` on v2).  Deselect, not `pytest.skip`, keeps the
summary readable — the v2 tests count as `deselected`, not as `skipped` —
so real skips (missing env config) don't drown in noise.  The `v2_env`
fixture keeps a defensive `pytest.skip` for forced selections that
bypass the hook.

**An unrecognised `APP_VERSION` warns loudly.**  The comparison is
against `AppVersion` members (`1.0` / `2.0`) and nothing else validates
the field — `Environment.app_version` is a bare `str`, so a `"2"`,
`"v2"` or `"2.0 "` in `environments.json` is accepted without complaint
and version deselection simply fails **OPEN**: the version-specific tests
stay selected and then ERROR at setup, because the session-scoped `settings`
fixture feeds the same raw string into `Settings(app_version=...)`, whose
field is typed — a wall of setup errors that reads like a framework bug.
`pytest_collection_modifyitems` therefore emits a
`UserWarning` naming the offending value and the members it could have
matched.  Note that `-W error` does NOT turn this into a clean failure: the
warning is raised inside `pytest_collection_modifyitems`, so promoting it to an
exception aborts the hook and pytest reports **exit 3 with an INTERNALERROR
traceback** rather than a tidy usage error — measured.  Treat the warning as a
signal to read, not as something to escalate with `-W error`.  It is purely
additive —
deselection behaviour is unchanged — and an **empty** value stays silent,
because by then the real error has already been raised somewhere else:
`pytest_sessionstart` ends the session with a `pytest.UsageError` for an
unloadable file or a blank `APP_VERSION`, before collection.  (This used to
credit `env_config`, which is where the error lived before the session-start
gate took it over.)  An empty value therefore only reaches this hook on a run
`environment_is_required` exempts — a listing, a browser-free selection, or an
xdist worker — and none of those wants the message.

**Pinned by** `pytest.ini` markers block,
`tests/conftest.py::pytest_collection_modifyitems`,
`core/types.py::VERSION_MARKERS`, `tests/e2e/conftest.py::v2_env`.

---

## 10. Money parsing centralised in `utils/money.py`

**Rule.**  All `$<amount>` parsing goes through
`utils.money.parse_money`.  No regex duplication in page objects.

```python
from utils.money import parse_money

@reader_step("Get cart total (from summary)")
def get_total_value(self) -> Decimal:
    if self.is_empty():
        return Decimal("0.00")
    return parse_money(self._summary_total.inner_text())
```

**Why this matters.**  Currency parsing belongs in **one** pure,
data-in/data-out helper.  If the SUT ever localises currency (`€` /
`£` / `1.234,56`), one edit suffices instead of N edits across page
objects with drift risk.  It is a `utils/` function, not a `BasePage`
method, precisely because it takes only a string and returns a
`Decimal` — it never touches `self.page`.  (This is also why it never
became a speculative `BasePage` helper:
[§2](#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)
keeps non-`self.page` logic off the base.)

**Pinned by** `utils/money.py`, `pages/cart_page.py` (`get_total_value`
/ `get_row_subtotal_value`), `pages/versions/v2/cart_page.py`
(`get_discount_value`).

**Exception.**  SKU labels (`SKU: ABC-123`) are a string-tag parse, not
money — they keep a local regex on the product page.

**Sibling centralisation.**  `utils/text_match.py::is_token_in_text`
applies the same discipline to a different concern — a pure,
data-in/data-out helper that centralises *whole-token* matching, so
`ORD-00001` never matches inside `ORD-000010` and `"Forbidden"` matches
as a word (not as a prefix of `"ForbiddenRoom"`) in ACL/403
`page.content()` checks.  It lives in `utils/` for the same reason
`parse_money` does: it takes only strings and never touches `self.page`.
**Pinned by** `utils/text_match.py`, `tests/e2e/test_account.py`,
`tests/e2e/test_admin_orders_and_users.py`.

---

## 11. Browser console capture via `page.on()` listeners

**Rule.**  The console messages and uncaught errors of the test's page are
captured by Playwright event listeners registered at test setup, into a
`WeakKeyDictionary` keyed by the page.  The failure hook writes them to the
Allure attachment, with the requests of that page that failed.

**Files:** `utils/screenshot.py::setup_console_logging`,
`tests/conftest.py::page` fixture (registers once per test),
`tests/conftest.py::pytest_runtest_makereport` (drains on failure).

**Why event-based, not post-hoc.**  Playwright can be asked afterwards
(`page.console_messages()`, `page.page_errors()`), but it keeps the last 200
messages only, and none once the page is closed.  Registering the listener
once per test (in the `page` fixture wrapper) guarantees every message
produced during the test reaches the buffer.  A tab the test opened has no
listener, so the failure hook asks Playwright for that one.

**Failed requests** are read after the failure from `page.requests()`, the
last 100 of that page: status 400 and above, a network error, or no answer.
Each address goes without its query, fragment and user info, where tokens live.
Playwright fills `request.failure` only while something listens to
`requestfailed`, hence the empty listener on the context.  Requests made with
`page.request` / `context.request` are not in that list.

**Why `WeakKeyDictionary`, not a `Page` attribute.**  Mutating
Playwright objects with framework attributes is fragile.
`WeakKeyDictionary` gives per-`Page` isolation with automatic cleanup
when the page closes at teardown — no leak across tests.

Two channels (`console` and `pageerror`) feed one buffer so the Allure
attachment shows the full front-end-facing problem sequence in
DOM-order.

**Pinned by** `utils/screenshot.py` docstring + `setup_console_logging`,
`tests/conftest.py::page`.

---

## 12. Dialog handling — the handler is registered before the action

**Rule.**  Playwright dialogs (`alert`, `confirm`, `prompt`) are handled by
**registering a handler BEFORE the triggering action**, through
`expect_dialog_accept(action)` / `expect_dialog_dismiss(action)`:

```python
_, question = self.expect_dialog_accept(
    lambda: self._click_and_load(delete_btn),
)
if not question:
    raise RuntimeError(f"Deleting {sku} did not ask for confirmation.")
```

`BasePage.expect_dialog_accept` registers the handler with
`page.on("dialog", handler)` **before** running the callable and tears it
down in a `finally` via `remove_listener` — never `page.once`
(`core/base_page.py::expect_dialog_accept`: a `once` that never fires stays
armed and could swallow the NEXT unrelated dialog). The handler captures
`dialog.message` (returned alongside the action's result) and dispatches
`dialog.accept()` (or `dismiss()` for the symmetric helper; `prompt_input=`
fills a prompt).  These two helpers are the dialog half of the thin
[§2](#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)
`BasePage` toolkit — kept because the register-*before*-the-action rule
is a genuine, easy-to-get-wrong cross-cutting concern.

**One pattern, also for `<form onsubmit="return confirm(...)">`.**  Earlier
revisions replaced `window.confirm` with `() => true` for such forms, on the
belief that the form is sent before the handler can answer.  It is not: the
page's JavaScript stands still inside `confirm()` until the handler replies
(checked on Playwright 1.62).  The replacement had a real cost: the delete
tests stayed green after the confirmation was removed from the template.
Hence the check on `question` above.

**What does NOT work — post-action accept.**  Registering a handler
*after* the click is too late: Playwright doesn't block on the dialog,
and with no handler it **auto-dismisses**, silently aborting the form
action with no exception raised.

**Pinned by** `tests/unit/test_base_page_units.py` (the helpers),
`pages/admin_products_page.py::click_delete_for` and
`pages/admin_categories_page.py::click_delete_for`,
[CONTRIBUTING.md — Common Pitfalls](CONTRIBUTING.md#10-common-pitfalls).

---

## 13. Destructive-marker name heuristic — safety net for forgotten markers

**Rule.**  `tests/conftest.py::pytest_collection_modifyitems` runs a
**name-based heuristic** alongside the v1/v2 deselection: if a test
name matches a mutation verb (`_DESTRUCTIVE_VERBS` — `create /
edit / update / delete / register / toggle / block / unblock /
transition / cancel / apply / remove / submit / change / complete /
place / survive / add / checkout / clear / buy / save / upload / enable /
disable`, in any regular inflection) AND carries none of
`@pytest.mark.destructive`, `@pytest.mark.parallel_safe` and
`@pytest.mark.read_only` AND is not
cancelled by an exclusion token AND is not `framework`-marked,
a `UserWarning` lists the suspicious nodeids at collection time — from
`pytest_collection_modifyitems`, which is also why it is gated to
controller-or-`gw0`: under xdist that hook runs in every worker.

**Stems, not spellings.**  The list holds STEMS; `_inflections` adds the
regular forms (`creates` / `created` / `creating`, `applies`, `submitting`,
`cancelling`).  The literal list it replaced matched only the forms someone had
thought of, and so missed two of this suite's own `@destructive` tests
(`test_express_delivery_adds_shipping_cost`,
`test_coupon_discount_lands_on_the_placed_order`) while flagging nothing new.

**Three kinds of exclusion.**  `expecting_failure` vetoes the whole name —
the test drives the app into its refusal by design.  `cannot / blocked_from`
cancel only the verbs AFTER the first of them: what follows the refusal never
happens, but a verb before it does
(`test_admin_blocks_user_then_user_cannot_log_in` blocks a shared seeded user
for real).  `rejects / rejected` cancel
only the verbs BEFORE them: a verb after the LAST rejection is a second,
successful action (`…_is_rejected_then_a_valid_one_applies`), so the name
still asks for a marker.

**The name read is `originalname`.**  pytest-playwright parametrizes every e2e
test by browser, so `item.name` is `test_order_is_cancelled[chromium]` — a verb
ending the name would meet `[` instead of the regex's trailing `_`-or-end and
never match.  The parametrize id is not part of what the test is called.

That last clause is not a detail.  Framework tests are browser-free by
construction — the marker is applied by location — so they cannot touch seeded
state whatever their name says, and flagging them produced pure false positives
on names like `test_session_override_survives`.  The only ways to silence one
would have been to rename a perfectly good test, or to attach `parallel_safe`,
whose meaning (*mutates unique entities only*) is simply untrue of a test that
mutates nothing.

**Why this matters.**  Per
[§9](#9-destructive--parallel_safe-markers--two-phase-ci), a forgotten
`destructive` marker turns into a race-condition flake under `-n auto`
whose root cause ("missing marker") is invisible without manual review.
The heuristic is a precision-oriented safety net — it flags the common
"named like a mutation but unmarked" mistake early.

**Adopter responsibility.**  The verb list is the **suite-exercised**
set; extend it for your SUT vocabulary (medical: `prescribe`,
`dispense`; finance: `debit`, `credit`, `settle`).  `parallel_safe` is
the explicit opt-out: "yes, the name has a mutation verb; yes, that's
intentional; it uses unique entities, so don't warn."  `read_only` is the other
one: the test changes nothing (`test_edit_form_shows_current_values`).  A third
marker, because `test_no_false_alarm_in_the_real_suite` fails on an unmarked
name, and the two others would have to lie about such a test.

**Pinned by** `tests/conftest.py::_DESTRUCTIVE_VERBS`, `_inflections`,
`_DESTRUCTIVE_EXCLUSIONS`, `_DESTRUCTIVE_REFUSAL_EXCLUSIONS`,
`_DESTRUCTIVE_OUTCOME_EXCLUSIONS`, `_looks_destructive`,
`_needs_destructive_marker` (the `framework`-marker exemption and the
already-marked check live there, not in `_looks_destructive`), and
`tests/unit/test_destructive_heuristic_units.py`.

---

## 14. Cleanup in a finalizer + pre-test reset for destructive tests

**Rule.**  Every test that **mutates seeded data** (block/unblock user,
edit profile, create/delete admin entity, change cart contents that
persist across logout) must guarantee two things: it **starts** on a known
baseline, and it **leaves** one behind.  There are two sanctioned ways to
satisfy that — only one of them restores anything — plus one case, lettered
alongside them below, where the rule does not apply at all:

**(a) Explicit reset + a restoring finalizer** — for a test that mutates a
*shared seeded entity* it cannot recreate (Jane's blocked flag, the seeded
customer's profile, that customer's cart):

1. **Defensively reset baseline before the body** (idempotent).
2. **Register the restore with `request.addfinalizer(...)`** on the line right
   before the mutation, idempotently — it checks the state itself rather than
   trusting a flag set after the mutation returned.
3. **Mutate and assert** in the plain test body.

**(b) A unique throw-away entity** — for a test whose mutation is scoped to
something it **created**: an account registered via `unique_email`, a product
via `unique_sku`, a category via `unique_slug`.  There is no shared baseline to
restore, so these carry `@pytest.mark.parallel_safe` and need no *restoring*
cleanup.

They may still register one, and most do — for the other job:
**deleting what they created**.  The mock app's DB persists between runs, so a `CREATE-…` SKU
left behind by a failed assertion accumulates into admin-list bloat run after
run.  That cleanup is idempotent and about the test's OWN entity, so it never
races another worker — which is what keeps route (b) parallel-safe regardless.
Those without one DO leave something behind — each registers an account, and
the review test also writes a review row — but the SUT exposes no delete for
either, so there is no idempotent cleanup to write.  The entities are unique per
run and referenced by nothing else, which is what keeps them harmless; it is the
absence of a delete route, not the absence of a creation, that explains the
missing cleanup.

The distinction that matters for the marker is therefore **whose** state the
cleanup touches, not whether one exists: route (a) restores a SHARED baseline
and must run serial; route (b) removes its own creation and does not.

**(c) A negative test whose only protection is the guard under test** — the case
neither route above covers, because it is not supposed to mutate anything at all.
`test_wrong_current_password_rejected` submits the change-password form against
the SHARED seeded customer with a deliberately wrong *current* password.  Nothing
is written **provided** `if not check_password(...)` in
`mock_app/v2/routes/account.py` holds — which is precisely the branch the test
exists to catch regressing.  On the day it does regress, an arbitrary
`new_password` is committed to the persistent v2 DB and every later customer test
fails to sign in until someone resets it by hand: the test that was supposed to
report the bug also detonates the suite.

The rule: **make the regression a no-op, not a catastrophe.**  Here the new
password is the account's current one, so a broken guard writes the same value
back; the test still goes red on the missing flash, and the blast radius stays at
one test.  Where the negative path CAN commit something meaningful, use route (b)
and register a throw-away account instead — which is what the two sibling
change-password tests do, and why they differ from this one on purpose.

**A clean-start fixture is not route (b).**  `customer_with_empty_cart`,
`customer_with_empty_wishlist` and `customer_with_one_item_in_cart` satisfy
**step 1** — they establish the baseline at setup, which is exactly the "prior
crashed run" case the defensive pre-reset exists for, so a test using one does
not need to hand-roll that part.  But the cart/wishlist still belongs to the
**shared seeded customer**, so the restore still applies: every test built on
those fixtures is `@pytest.mark.destructive`, and none is `parallel_safe`.

**A destructive test with no cleanup at all is legitimate in two cases, and
only two.**  Something already re-establishes the baseline before the next
reader — a clean-start fixture, or every user of that state resetting it before
it reads — or nothing CAN undo the mutation, and the marker is then the whole
contract.  **Honest state of the suite:** only a few of the `@destructive` tests
register a cleanup; the others lean on the next test's clean-start
fixture instead.  That is a deliberate trade-off, not an oversight: it works
because the fixtures are idempotent, and it breaks the day a mutation has no
fixture that resets it.  When you add a destructive test, ask *which fixture
would undo this if my test died here?* — if the answer is "none", you need the
finalizer.

```python
def test_cart_survives_logout_login(self, request, page, env, customer_with_empty_cart):
    catalog = customer_with_empty_cart
    cart_after = None  # set after re-login; the finalizer reads it then

    def clear_the_cart() -> None:
        if cart_after is not None and not cart_after.is_empty():
            cart_after.clear_all_items()
    request.addfinalizer(clear_the_cart)

    ...  # add items, sign out, sign back in, assert persistence
```

**Why a finalizer, not `try/finally`?**  Both run the cleanup after a failure;
they differ in what the report then says.  An exception raised in a `finally`
REPLACES the one in flight, so a cleanup that also fails — a timeout after the
browser died — becomes the test's verdict: measured, Allure marks such a test
**broken** with the cleanup's `RuntimeError`, and the assertion that actually
failed survives only as chained context in the traceback.  A finalizer runs in
teardown, so the same pair is reported as the test **failed** with its own
assertion plus a separate teardown **error** for the cleanup — the verdict is
never masked, and a cleanup that fails after a GREEN test is still loud.  Its
`allure.step` lands in the test's own step list.  It also sits next to what it
cleans up instead of a `finally` two hundred lines below, covers a failure in
ANY later step, and runs before the function-scoped fixtures it uses (`page`)
are torn down.

When a cleanup has to run in the MIDDLE of a test — before a later step of the
same test — it cannot wait for teardown and goes in a `finally`.  Then it must
not raise over the verdict: wrap the tidy-up in
`with contextlib.suppress(Exception):`, never a step whose outcome the test
asserts.  No test in the suite needs this today.

**Why both `pre` and the finalizer?**

- The finalizer covers the current test's mutation — an assertion failure
  between mutation and restore otherwise leaves shared state dirty,
  cascading into every downstream test that uses it.
- The pre-test reset covers residual state from a *prior* crashed run
  (process kill, OOM, sleep) — teardown never ran there, so without it the
  next run's body starts on a broken baseline.

Together they guarantee that, regardless of upstream state, the test
starts on baseline and leaves baseline behind.

**Pinned by**
`tests/e2e/test_catalog_and_cart.py::TestCatalogAndCart::test_cart_survives_logout_login`
(clears the cart in a finalizer).

---

## 15. Browser dialog suppression via launch args

**Rule.**  Chromium and Firefox launch args must disable **every**
native or browser-injected dialog that can intercept clicks on the page
below — autofill, password manager + breach toast, translate bar,
notifications / geolocation prompts, "Save card?" / "Save address?" on
checkout, first-run welcome.  ("Save password?" has no Chromium switch any
more: Firefox gets a preference, a persistent Chromium profile gets seeded
settings, see below.)

**Files:** `infrastructure/browser_manager.py` (Chromium dialog args +
Firefox user prefs), wired in via the `browser_type_launch_args`
fixture override in `tests/conftest.py`.

**`--disable-features` must re-declare Playwright's own list.**  It is one
switch carrying a comma list, and the LAST occurrence wins.  Playwright emits
its list first and appends ours after it, so passing a bare list of our own
REPLACES everything it disables for test stability.  Measured on the renderer's
resolved switch: without our argument 16 features; with a four-entry ours, **5**
— 14 of Playwright's came back ON, among them
`AvoidUnnecessaryBeforeUnloadCheckSync` (hanging navigations),
`DestroyProfileOnBrowserClose` (which
[§34](#34-three-mutually-exclusive-authentication-mechanisms-all-off-by-default)'s
profile mechanism depends on) and `HttpsUpgrades`.  So
`_PLAYWRIGHT_DISABLED_FEATURES` mirrors the driver's list and
`_FW_DISABLED_FEATURES` extends it.

Those figures are a **historical measurement, left as taken**:
`_FW_DISABLED_FEATURES` held four entries the day it was read and holds
three today, so a re-run would report 4 rather than 5 while 14-of-16 would
not move at all.  The ratio is the finding, not the arithmetic — which is
why the numbers are not chased, and the same note sits on the constant in
`infrastructure/browser_manager.py`.

That copy goes stale on a Playwright bump, which
`tests/unit/test_chromium_disable_features_units.py` exists to catch by asserting
the constant **covers** the installed driver's list.  Coverage, not equality: ours
is emitted last and replaces Playwright's, so the property that matters is that
nothing the driver disables is missing from ours.  An extra name we carry that a
later Playwright stopped listing is harmless — Chromium ignores feature names it
does not know — and equality would turn that into a failure, making the guard
satisfiable on exactly one Playwright version.

**A guard that cannot check must FAIL, not skip.**  That test used to call
`pytest.skip` when it could not parse the driver, and that is how it hid a
different problem: on a checkout whose installed Playwright was **older than the
declared floor** (1.55 against a constant sourced from 1.62), the list sat at a
different path *and* a different spelling — `lib/server/chromium/chromiumSwitches.js`,
declared as `disabledFeatures = (assistantMode) => [` — so the guard skipped, the
browser-free suite stayed green at "322 passed, 1 skipped", and the skip drew no
attention.  A review then measured the constant against that non-conforming
install and reported drift (`AcceptCHFrame` missing) that does not exist on a
conforming one: on 1.62 the pinned copy matches the driver exactly, 16 for 16.

Two rules come out of it.  First, a self-check whose *inability to run* is
reported as a skip is indistinguishable from a pass on any dashboard, so the
unreadable case must be the loud one — the skip is now an assertion that names
every path it tried and says not to convert it back.  Second, **the declared
dependency floor is part of the guard**: while `pyproject.toml` said
`playwright>=1.49` but the constant came from 1.62, every conclusion drawn on a
1.49–1.61 install was noise.  The floor is now `>=1.62`, matching the source of
the copy.

The driver also moves this list *between* layouts rather than in one direction —
1.62 bundles it into `coreBundle.js`, 1.55 shipped it unbundled — so the reader
tries both and anchors on the name rather than on a spelling.

Worth recording *how this was got wrong* the first time: a
spot-check that looked only at `PaintHolding` — which survives for
renderer-specific reasons — and at `Translate`, which appears in BOTH lists,
"proved" the switches merge, and the fix was reverted on that evidence before
being restored.  Those two survivors are exactly what makes a careless check
look benign; count the whole resolved list, on the RENDERER process, or the
measurement means nothing.

**A persistent profile needs MORE than launch args.**  The flags above are
enough for a throw-away profile — there are no stored settings to consult, so
the command line decides.  With `FW_USE_BROWSER_PROFILE=true` Chromium reads
`<profile>/Default/Preferences`, and those stored values win: "Save password?"
and "Save card?" come back, cover the bottom of the page and swallow clicks.
Verified on a real profile — none of the relevant keys existed in it, so Chrome
used its own (enabled) defaults.

`browser_manager.silence_profile_prompts()` therefore seeds five ordinary
preferences (`credentials_enable_service`, `profile.password_manager_enabled`,
`autofill.credit_card_enabled`, `autofill.profile_enabled` and
`payments.can_make_payment_enabled`) into the profile before launch, plus the
download preferences (`download.prompt_for_download`,
`download.directory_upgrade` and, when a `download_dir` is passed — both call
sites pass one — the profile's download directory).  Both persistent-context
call sites use it (`tests/conftest.py::context` and `check_session.py`).  None
of these belong to Chrome's MAC-protected set (homepage, default search,
extensions), so seeding them does not trigger the "your settings were reset"
warning — confirmed for the original five by re-reading the file after a
clean exit, where Chrome had kept them all.

The load-bearing detail is that it **merges**: that same file holds the entire
profile, including the authenticated session the profile exists for, so
overwriting it would log you out on every run — a failure that would present as
"the profile mechanism does not work".  A corrupt or unreadable file is left
untouched rather than replaced: a bubble is a nuisance, a wiped profile is not.
Pinned by `tests/unit/test_profile_prompt_silencing_units.py`.

**Why this matters.**  These dialogs are **headed-mode only** — they
don't appear on CI in headless, so local-dev runs fail intermittently
when (e.g.) Chrome offers to save the credit card after a checkout
submit and the overlay intercepts the next CTA click.

**WebKit asymmetry.**  The bundled WebKit engine has no autofill /
password-manager / translate UI, so no equivalent args are needed; add
a WebKit branch only if it ever grows a click-intercepting dialog.

**Why launch args are the DEFAULT, not a custom profile.**  For the
throw-away profile every ordinary run gets
(`FW_USE_BROWSER_PROFILE=false`), a custom-profile directory would need
pre-populated preferences on disk, complicating CI and Docker; inline
launch args replicate the effect with zero filesystem state.

That reasoning is scoped to the ephemeral profile on purpose.  With the
**persistent** profile opted in, stored preferences beat the launch
flags, so the flags alone are provably not enough and
`silence_profile_prompts()` does seed them on disk — see the persistent-profile
note above.  The two are not in tension: zero filesystem state is the
default *because* there is no profile to carry it.

**Pinned by** `infrastructure/browser_manager.py` (Chromium args +
Firefox prefs — extend together when any engine adds a dialog
category).

---

## 16. `--reruns=1` policy (not 0, not 3)

**Rule.**  `pytest.ini` sets `--reruns=1 --reruns-delay=2`.  Not 0, not
3.

**Why this matters.**

- **`--reruns=0`** — any cosmic-ray transient bumps the suite to red.
- **`--reruns=3`** — masks real regressions; anything failing 3× in a
  row is genuinely broken, and finding out on the 3rd attempt costs 3×
  wall-clock and obscures the cause.

Playwright's auto-wait and `Locator` auto-resolve remove most "element
not yet actionable" / stale-element flakiness, so reruns are rarely
needed.  What remains — cross-test state leakage from a crashed
destructive test ([§14](#14-cleanup-in-a-finalizer--pre-test-reset-for-destructive-tests)),
slow CI runners stretching navigation past `page_load_timeout`,
first-run cold cache — `--reruns=1` absorbs the transient cases without
masking a real, repeatable slowdown.

**Dependency floor: `pytest-rerunfailures >= 16.2`.**  The retry is only
worth having if the second attempt actually runs.  Up to 16.1 it did not
whenever the thing that failed was a **fixture** rather than the test
body: the plugin cleared the failed fixture's `cached_result` so it would
be rebuilt, but left its `_finalizers` populated, and pytest 9 opens
`FixtureDef.execute()` with `assert not self._finalizers`.  The retry
then died with a **bare `AssertionError` from pytest's internals** — no
message, and the original cause never reported.  Found in a parallel
checkout run where the shared-cart fixture lost a race
([§9](#9-destructive--parallel_safe-markers--two-phase-ci)); reproduced
in twelve lines and bisected to 16.2 as the first fixed release.  Pinned
by `tests/unit/test_rerun_fixture_recovery_units.py`, which asserts the
BEHAVIOUR (a fixture-level failure recovers on retry) rather than a
version number, so it keeps its value across upstream refactors.

**Rule of thumb.**  If a test fails on rerun-1 *twice in two different
CI runs*, it's a real regression — investigate, don't bump reruns.  The run
names every retried test at its end (`-rfER`), and `--fail-on-flaky` turns a run
that needed a retry into exit code 7 — without `-n` only, because the plugin
counts the retries in the workers.

**Pinned by** `pytest.ini` inline comment.

---

## 17. Dual-channel config — `FW_*` env vars + pytest-playwright CLI flags

**Rule.**  Framework runtime config is settable through **two kinds of
channel** — `FW_*` env vars (Pydantic-validated `Settings`) and CLI flags.
The CLI side spans two families: the framework's own `--env`, and the
pytest-playwright flags (the two flag rows below).  Intentional, not
duplication.

| Channel | Use case | Examples |
|---|---|---|
| `FW_*` env vars | CI / Docker / IDE run config — the **process** environment, which the repo-root `.env` feeds at conftest import ([§8](#8-pydantic-settings-extraforbid)); declarative, set-once-per-context | `FW_BROWSER`, `FW_HEADLESS`, `FW_IN_CONTAINER`, `FW_DEFAULT_TIMEOUT`, `FW_PAGE_LOAD_TIMEOUT`, `FW_WINDOW_WIDTH/HEIGHT`, `FW_SLOW_MO_MS`, `FW_REQUIRE_AUTHENTICATION_DATA`, `FW_SCREENSHOT_ON_FAILURE` |
| Framework CLI flag | Framework-specific, frequently changed per-run | `--env` |
| pytest-playwright CLI flags | Browser + tracing + video knobs, per-run | `--browser`, `--headed`, `--slowmo`, `--browser-channel`, `--tracing`, `--video`, `--screenshot`, `--output` |

**Overlap is intentional and limited to `browser`, `headless`, `slow_mo_ms`
and `browser_channel`** (`--browser`, `--headed`, `--slowmo`, `--browser-channel`).
These are the parameters developers most often override per-run.
Precedence: **CLI > env var > default** (the `settings` fixture only
applies `--browser` / `--headed` when actually passed, so a bare
`--headed` default never clobbers `FW_HEADLESS`).

**How `FW_BROWSER` actually reaches the engine.**  Not through the `settings`
fixture — pytest-playwright parametrises the run over `--browser` at
COLLECTION time, long before any fixture exists, and defaults it to chromium.
So a `pytest_configure` hook in `tests/conftest.py` fills the option in when
the command line left it empty, seeding it from `Settings`.  Without that,
`FW_BROWSER=firefox` would validate happily and still run Chromium: the env
channel would look wired while quietly doing nothing, which is the failure
shape this whole section exists to prevent.  It is also why the precedence
above reads CLI > env var and not the reverse — an explicit `--browser` is
already in place by the time the hook looks.

**`--slowmo` is mirrored, not inherited.**  Because the framework
**fully replaces** pytest-playwright's `browser_type_launch_args`
fixture (to drive launch from `Settings`), pytest-playwright's own
`--slowmo` handling never reaches `browser_type.launch()`.  The
`settings` fixture therefore re-feeds `--slowmo` into
`Settings.slow_mo_ms` (which `build_launch_args` maps to the launch
`slow_mo`), so `pytest --slowmo 400` actually slows actions and
`FW_SLOW_MO_MS` / `--slowmo` stay a single knob (CLI wins).  Any *other*
pytest-playwright launch knob we come to care about must be mirrored the
same way — the replaced fixture is the trade-off for Settings-driven
launch.

**Why these channels.**  CI/Docker workflows are declarative
(`FW_HEADLESS=true` is cleaner than exploding the CLI); most settings
(timeouts, viewport) rarely need a per-run flag and would clutter
`--help`; `--env` is positional intent; and pytest-playwright already
owns the browser/tracing/video surface — re-implementing those flags
would conflict with its parser.

**Pinned by** `config/settings.py::Settings` (`FW_*` schema with
`extra="forbid"`, [§8](#8-pydantic-settings-extraforbid)),
`tests/conftest.py::pytest_addoption` (`--env` only),
`tests/conftest.py::settings` /
`browser_type_launch_args` / `browser_context_args` fixtures.

---

## 18. Mock app co-location

**Rule.**  `mock_app/` lives **inside** the framework repo, sibling to
`pages/`, `tests/`, `core/`.  NOT a separate repo, NOT a submodule, NOT
under `examples/`.

**Why this matters.**  The framework is a TEMPLATE.  Adopters fork it,
delete the mock, point `APP_URL` at their own SUT.  Co-location means
the full worked example arrives **in one clone** (no `git submodule
update --init`), a single `Remove-Item -Recurse mock_app/` +
`environments.json` edit removes the example application (the rest:
CONTRIBUTING.md, section 11), and CI uses the
bundled mock with no cross-repo plumbing.

A submodule / separate `…-shopmock-example` repo would add ceremony,
double the maintenance (two CI workflows, two release cadences,
version-pinning), and replace "delete a directory" with "remove the
submodule + edit `.gitmodules` + commit".

**Reviews proposing to move the mock OUT of this repo should be
REJECTED** — settled, not an iterative concern.

**Pinned by** the `mock_app/` directory location; the run recipes in
`README.md`, `RUNNING.md` and `mock_app/README.md` reference
`mock_app/run_v*.py` directly.  (This repo ships no CI config of its own —
an adopter's pipeline would pin the same paths.)

---

## 19. Commit-message conventions are loose by design

**Rule.**  This template repo intentionally uses **terse, generic**
commit subjects (`improvements`, `fixes`, `cleanup pass`).  Per-change
rationale lives in **this document**, in the decision section it belongs
to, not in commit messages.  Conventional Commits / gitmoji / signed-by
trailers are NOT required.

**Why acceptable here specifically.**

- **Template lifecycle.**  A project that adopts the starter keeps this history
  only so that `git merge` can bring later updates
  ([CONTRIBUTING.md, section 11](CONTRIBUTING.md#11-adopting-the-framework-for-your-sut),
  step 7).  Its own commits follow its own team's conventions.
- **Single contributor.**  Coordination value of detailed subjects
  approaches zero with one author.
- **This document is the source of truth** — the "what and why" of every
  meaningful decision lives in its own section here, which survives
  squashes / rebases / cherry-picks far better than commit subjects, and
  is where a newcomer actually looks.

**When this does NOT apply.**  A downstream project where the framework
is adopted (their history matters for their team), or if this template
ever gains a second contributor (coordination cost rises; adopting
`feat: … (decision topic)` subjects would let `git log --grep`
cross-reference decisions).  What a project that uses the starter will notice
after an update is listed in [CHANGELOG.md](CHANGELOG.md), not in commit messages.

---

## 20. UTF-8 report write on non-UTF-8 Windows locales

**Rule.**  `tests/conftest.py::_patch_pytest_html_utf8` monkeypatches
pytest-html's `HTMLReport._save_report` so the HTML report is written with
an explicit `encoding="utf-8"` instead of the OS-preferred encoding.

**Why this matters.**  pytest-html (pinned to **3.2.0** in
`requirements.txt`) saves the report via
`self.logfile.write_text(report_content)` with **no** encoding argument, so
Python falls back to `locale.getpreferredencoding()`.  On a Windows whose
ANSI code page is not UTF-8 — e.g. Polish `cp1250` — any character outside
that code page that the report contains (`→`, `—`, `≥`, accented letters
from test names, Allure step labels, or docstrings) raises
`UnicodeEncodeError` inside `pytest_sessionfinish`.  Because the report is
written **after** the whole suite runs, a fully-green run is reported as a
hard crash and the HTML plus every artifact for that invocation is lost — a
reporting-only failure that masks otherwise-passing tests.

The framework's *own* writes are already UTF-8-safe — `pytest_configure`'s
log `FileHandler(encoding="utf-8")` and
`attach_allure_environment`'s `write_text(..., encoding="utf-8")` — so
pytest-html's internal write is the single locale-dependent path, and we
pin only that.

**Why patch, not just document `PYTHONUTF8=1`.**  Requiring every
contributor, CI runner, and adopter to export `PYTHONUTF8=1` (or flip the
Windows "Use Unicode UTF-8" beta) is a silent footgun: forget it once and a
clean run dies at the finish line with a cryptic `charmap` traceback.  The
patch is ~12 lines, mirrors upstream `_save_report` **exactly** (same
`assets/` handling for the non-`--self-contained-html` branch), and is
wrapped in `try/except` so a future pytest-html refactor degrades to "report
may need `PYTHONUTF8=1`" rather than an import error.  It makes the suite
**locale-independent out of the box**.  `PYTHONUTF8=1` remains the right fix
for any *other* tool in the stack that writes Unicode with the OS encoding.

**When to revisit.**  If the pinned pytest-html is bumped to a version that
already writes UTF-8 (the 4.x line reworked the reporter), drop **both**
pytest-html patches — this one and the report-isolation clone patch
([§41](#41-report-isolation--pytest-html-rewrites-its-own-copies)) — and
verify a report write on a `cp1250` locale (`python -c "import locale;
print(locale.getpreferredencoding(False))"` → not `utf-8`).  They share one
trigger and are re-checked as a pair: leaving one behind means a patch
against a plugin layout nobody re-verified, which is the same hazard in a
quieter form.

**Pinned by** `tests/conftest.py::_patch_pytest_html_utf8`,
`requirements.txt` (pytest-html pin),
[README.md — Troubleshooting](README.md#troubleshooting).

---

## 21. Optional action logging (FW_LOG_ACTIONS)

**Rule.**  Action-level logging (one line per click / fill / select) is
**on by default** and toggled with ``FW_LOG_ACTIONS`` (set
``FW_LOG_ACTIONS=false`` to silence it).  When on,
`tests/conftest.py::settings` calls
`infrastructure/action_logging.py::enable_action_logging`, which wraps the
**public sync `Locator` methods** (`click` / `fill` / `press` /
`select_option` / `check` / …) to emit one line before delegating to the
real method, and a second one — at WARNING, with the elapsed time and the
first line of the error — if that call raises (at DEBUG for `wait_for`, whose
"not there yet" is an answer a page object asks for, not a defect).  The wrapper observes and never
decides: the exception is re-raised unchanged, and the failure log is itself
guarded so a problem while REPORTING can never replace the real failure.  Each line **prepends the element's variable name in
brackets, prefixed by the OWNING class** — e.g.
``[INFO] login_page.sign_in:NNN:   Click [LoginPage.submit button]
#login-submit`` / ``Fill [LoginPage.email field] input[name='email'] =
'customer@shopmock.io'`` — so the trail reads in the page object's own
vocabulary rather than raw CSS.  The bracketed name comes from the
`@property` auto-tag ([§24](#24-auto-tag-locator-naming--variable-name-into-the-log))
or from an explicit `named()` on a builder locator
([§25](#25-named--name-propagation-through-locator-derivation)); a locator
that carries no name falls back to the bare selector.  Filled values are
logged with password-like selectors (and names) masked
([§22](#22-credential-masking-across-diagnostic-channels-secret)).

**Every line is also stamped with its call site** — it occupies the log's source
slot, and the message carries a two-space indent for readability — so the trail says
who **ran** the step, not just what was done to which element:

```
[INFO] login_page.sign_in:NNN:   Fill [LoginPage.password field] input[name='password'] = '****'
[INFO] checkout_shipping_page.fill_shipping:NNN:   Fill [CheckoutShippingPage.city] … = 'London'
[DEBUG] cart_page.is_empty:NNN:   Count [V2CartPage.empty] [data-testid='cart-empty'] -> 1
```

Two halves make that work, and both must stay in place:

1. **The format** — `%(module)s.%(funcName)s:%(lineno)d` in pytest.ini's
   `log_format` (console) and in the file handler in `tests/conftest.py`.  The two
   are kept byte-identical so the console and `.log` trails read the same.  The
   logger **name is deliberately not rendered**: the call site already says where a
   line comes from, so a leading `core.actions:` / `core.page_factory:` was
   redundant noise.  To filter the trail, grep the verbs
   (`Click`/`Fill`/`Expect`/…) or the two-space indent rather than a channel name.
2. **`stacklevel=_CALLER_STACKLEVEL` (=2)** on every WRAPPER log call in
   `action_logging.py` — the module's own install / diagnostic lines report on
   themselves and pass none — the wrappers log *on behalf of* their caller, so without
   it `%(funcName)s` would resolve to the wrapper and every line would read
   `action_logging.logged:NNN`.  It is always exactly 2 because each wrapper calls
   `logger.*` directly in its own body.  One exception: an action wrapper adds 1 when
   its caller is `BasePage._click_and_load`, which clicks on behalf of a page-object
   method, so the line names that method and not the helper.  (Inside
   `expect_dialog_accept(lambda: …)` the method reads `<lambda>`; file and line are
   right.)  The `expect(...)` proxy
   ([§28](#28-expectset_options-binding--the-_expectproxy)) passes the same
   stacklevel so an `Expect` line names the page object, not the proxy.

Python's native mechanism is used deliberately here — an earlier revision resolved
the call site with a hand-rolled `sys._getframe` walk appended to the message; the
formatter + `stacklevel` route is less code, faster, and puts the information in the
slot a reader already scans for provenance.  The bracketed `[Owner.name]` carries the
**runtime** class — `named(owner=self)` stamps `type(owner).__name__`, so a
getter declared on `CustomerNavbar` and used through the v2 override logs as
`[V2CustomerNavbar.user menu toggle]`.  The bracket says WHICH ELEMENT was
touched; the source slot says WHERE it was touched from — they
diverge for inherited helpers (`base_page.open:NNN` on a `LoginPage`) and for shared
components (`flash_messages.wait_for_success:NNN`, with the page that triggered it in
the action logged immediately above).  The two-space indent is applied once per
emission point (`_INDENT` in `action_logging.py`), **not** in the ~20 renderer
strings — so it cannot drift, and the Allure step titles, built from those same
renderers, stay unindented.  No new knob: this rides on `FW_LOG_ACTIONS` with the
rest of the trail.  Pinned by
`tests/unit/test_action_logging_units.py::TestCallSiteInTheRecord` (a captured
record's `funcName`/`module` must name the caller and the message must carry the
indent; the two format strings must not drift).

**Why on by default.**  A test that fails is most useful when the `.log`
already shows *what it did* — `Click [LoginPage.submit button] #login-submit`,
`Fill [LoginPage.email field] input[name='email'] = …` — so you read the
failure story without re-running under a tracer.  The
trail is cheap (a thin decorator over native `Locator` methods, no extra layer)
and gives the sibling **Selenium** starter's "what happened" parity out of the
box.  **Parallel runs — leave it ON.**  An earlier revision of this section
told you to disable the trail under `-n`, on the grounds that there were "N
times as many" lines.  That is backwards.  Since the per-worker log split
(`tests/conftest.py` writes `…_<workerid>.log` — `test_gw0.log` under the
default per-run layout) each worker keeps its
own file, so the lines neither cross NOR multiply — the same run's volume is
DIVIDED across N files.  And the expensive half never reaches a worker at all:
the read trail (`FW_LOG_LOCATES`) auto-suppresses itself there, and it is 47%
of the lines (56% of the bytes).  Measured on a 68-test v2 run: 4662 lines /
663 KB total, of which ~2500 lines / ~286 KB are actions — roughly 600 lines
and 71 KB per worker at `-n 4`, against the 1.9 MB of Allure results the same
run writes anyway.  Turning the knob off also
silences the `FAILED after` outcome lines, which is the worst possible trade in
the phase where flakes concentrate.  Figures live in `.env.example`.
For deeper, visual post-mortem the **Trace Viewer** (`--tracing=on`, then
`playwright show-trace`) and `DEBUG=pw:api` remain the richer, fully-native
diagnostics — the `.log` trail complements them, it does not replace them.

**Why this is NOT the removed element zoo
([§2](#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)).**
The native migration deleted a *layer* — `element_click` / `wait_for_element`
/ `is_element_displayed` helpers on `BasePage` that page objects called
*instead of* native `Locator` calls, re-implementing find + wait + retry.
This helper deletes nothing and adds no layer: page objects still call
`loc.click()` natively; `enable_action_logging` is a single, central
**diagnostic decorator** over the native method, applied once at session
start and only when the flag is set.  It instruments behaviour, it does not
abstract it — so it does not reintroduce the indirection §1/§2 removed.

**Pinned by** `infrastructure/action_logging.py`,
`config/settings.py::Settings.log_actions`,
`tests/conftest.py::settings` (the `enable_action_logging()` call).

---

## 22. Credential masking across diagnostic channels (`Secret`)

**Rule.**  The credentials the framework *itself* handles — the ones that
arrive through `Environment` from `TEST_PASSWORD` / `TEST_ADMIN_PASSWORD`,
plus the client-certificate passphrase — never reach a human-readable
diagnostic channel in clear text.  `config/env_model.py::Environment.__post_init__` wraps
every field whose name ends with `_password` in `utils/secret.py::Secret` — a
`str` subclass whose `__repr__` / `__str__` render `****` while the
underlying character buffer stays intact, so `Locator.fill(...)` still
transmits the real password (Playwright serialises the raw buffer via
JSON).  `Environment.__repr__` **delegates** to `Secret`
(`user_password={self.user_password!r}`) instead of hard-coding
`'****'`.

How:

1. **`Environment.__repr__` / logs / tracebacks** — the dataclass repr
   masks both credentials.
2. **Action log ([§21](#21-optional-action-logging-fw_log_actions))** —
   `infrastructure/action_logging.py::_mask` blanks fills into
   password-like selectors.  The upgrade added `_mask_loc`, which
   keyword-masks over the selector **and the element's variable name**
   (so a field tagged `password_input` is masked even when its selector
   carries no keyword), and the same mask now also covers **read-back
   values** — the values `FW_LOG_LOCATE_VALUES` reveals for reads
   ([§29](#29-readquery--value-logging-knobs-fw_log_locates--fw_log_locate_values--fw_allure_read_steps)),
   not just `fill`/`type` payloads.  The mask runs in **two tiers**
   (`_sensitive_tokens()`): secrets (`_SECRETS`: password / token / cvv /
   passphrase / …, plus QUALIFIED payment tokens — `card_number`,
   `payment-card`, `expiry` — never a bare `card`, which masked UI reads like
   `wishlist-card` and `admin-order-detail-card`) are masked **always** — with one
   carve-out: an element that carries a MESSAGE rather than a value
   (`_MESSAGE_ELEMENTS`: `text-danger` / `invalid-feedback` / `form-text`) is
   never masked, because a keyword landing in a validation string is not a
   secret
   ([§29](#29-readquery--value-logging-knobs-fw_log_locates--fw_log_locate_values--fw_allure_read_steps))
   — while a **customer-PII token group**
   (`_PERSONAL`: `email`, the three spellings of each name token, `address`,
   `street`, `shipping`, `city`, `zip`, `postal`, `phone`, `iban`, `dob` — the
   code is the list, this is the shape.  `shipping` is the odd one out: it
   matches a SECTION id rather than a field type, and exists because the order
   summaries print a whole postal address under `#order-shipping`)
   is masked **only when `FW_MASK_PERSONAL_DATA=true`**
   (`Settings.mask_personal_data`, default **False**).  So by default the shop's fabricated checkout / profile PII
   stays **visible** in the log (consistent with §21's
   `email='customer@shopmock.io'` example); flip the knob on for an
   environment carrying real data.  The name tokens are **qualified** — never
   a bare `name` — so they mask the PII inputs **without** masking a product-
   or category-`name` field (`#product-name` / `admin-category-name`), which
   are not PII and stay visible.  All three spellings are listed
   (`first-name` / `first_name` / `first name`) because the repo uses all
   three: v2 markup is hyphenated, v1 markup is underscored, and the auto-tag
   label is spaced.  Listing only the hyphenated form left every v1 name field
   unmasked with the knob ON; pinned by
   `tests/unit/test_action_logging_units.py::TestMasking::test_name_fields_mask_in_every_spelling`.

   **The mask matches on the selector and the label, but only ever replaces the
   VALUE.**  A selector or a `named()` label that itself carries PII is printed
   in clear — `AdminUsersPage._row_for_email` interpolates the address into
   both, so `[AdminUsersPage.user row jane@…] xpath=//tr[…'jane@…'…]` survives
   the knob.  Masking those would mean rewriting how elements are addressed,
   which is out of scope for a logging knob; `FW_LOG_LOCATE_VALUES=false` does
   not close it either, for the same reason.
3. **`@allure.step` parameters** — allure-commons serialises a decorated
   method's args via `str(value)`, so a plain `password: str` argument
   would land verbatim in every published Allure report.
   `Secret.__str__` closes this one.
4. **Three gates for everything a run leaves behind.**  Texts nobody here writes hold
   secrets too: Playwright repeats the typed value in its call log
   (`- fill("<password>")`), prints an element with its attributes (React keeps the
   typed text in `value=`), quotes the page after a failed `expect` ("Aria snapshot")
   and prints the session of a failed `context.request` call; an address holds a token.
   Cleaning every place where such a text arises always missed one, so
   `action_logging.py::enable_secret_hiding` cleans where the texts leave:
   - a log record, whoever writes it;
   - a result of Allure on its way to the disk: titles, parameters and errors of tests,
     steps and fixtures;
   - the report of pytest (`pytest_runtest_makereport`, and `pytest_runtest_logreport`
     for a subtest), which the console, `report.html` and a JUnit file print: the error,
     what `--tb=long` adds, what the test printed, its properties.

   A step, a log line or an assertion a project adds is therefore covered without any
   work, also with `FW_LOG_ACTIONS=false`.  The page source and the browser's console
   attached on a failure are cleaned the same way.
5. **What the gates look for** (`utils/secret.py::hide_secrets`), as text, HTML, JSON and
   an address write it:
   - every `Secret` that was created and every text typed into a secret field.  From 16
     characters on it is hidden wherever it stands; a shorter one only on its own,
     because a password `admin` would otherwise blank out `/admin/login`;
   - tokens in addresses, which nobody types: a password-reset link, the way back from
     a single sign-on, a signed link.  They are known by the name of the parameter
     (`_TOKEN_PARAMETERS`; `code`, `key` and `ticket` only with 20 characters or more,
     because a short one is a coupon), `user:password@host` by its form and a JSON Web
     Token by its shape.

   Now and then this hides something harmless: a parameter named `page_token`, or an
   e-mail typed in a form whose id says "password" (`#forgot-password-form #email`).

   `FW_MASK_PERSONAL_DATA=true` drops the Aria snapshot altogether.

   Not covered:
   - a screenshot, a video and `trace.zip` (below);
   - a secret of up to three characters, the words `password`, `token` and the like, and a
     secret under 16 characters inside a longer word;
   - a token without such a name: in the path of an address (`/reset/<token>`) or outside
     an address (`"token": "a1b2"` in the source of a page).  Register it:
     `Secret(token)`;
   - plain text typed with `page.fill()` instead of a locator (a `Secret` is known either
     way);
   - what a test attaches itself (`allure.attach`), a `warnings.warn`, the console of a run
     with `-s`, and the header of a run with `--base-url`: its plugins print the address.

**A `Secret` turned into text is `****`.**  `fill`, JSON `data=`, `multipart=` and
headers send the real value, and so do `form=` and `params=` given as a `dict`
(`enable_secret_hiding` unwraps them, because Playwright runs `str()` on them).
An f-string, `str()`, `urlencode()` and Playwright's `FormData` send `****`, and
the application answers "wrong password".  Build such a text with `+` or
`"".join(secret)`.

**`trace.zip` is NOT covered.**  Playwright's trace stores every typed value and
the body of the sign-in request, and it has no option to mask them.  Traces are
kept for every failed test, so a failed test that signed in leaves its password
under `reports/run_*/playwright/`.  Use accounts that exist only for tests, and
treat that folder as confidential: do not attach a trace to a public issue, and
do not publish the folder from CI outside the team.

**Test data.**  A literal of a test (`password='RegPass123!'`, a card number) is hidden
from the moment it is typed into a secret field; a literal that never is stays readable.
That is fine for the fabricated values of a mock app.  If your test data holds anything
sensitive that is not typed there, wrap the constant in `Secret` yourself.

**Empty password renders `''`, not `'****'`.**  An unset password (the
login-less SUT case, [§23](#23-login-less-sut-support-fw_require_authentication_data))
must read as empty — a masked `'****'` would look like a real 4-char
secret in logs / Allure / tracebacks.  `Secret` special-cases length 0,
and because `__repr__` delegates to it, `repr(Environment(...))` shows
`user_password=''` for an anonymous SUT and `user_password='****'` for a
real one.

**Idempotency guard.**  `__post_init__` wraps only when the value is not
already a `Secret`.  Without the guard, re-running `__post_init__` on an
already-wrapped value — e.g. `dataclasses.replace(env, …)` on the frozen
dataclass — would double-wrap into `Secret(Secret(pw))`, whose real
buffer collapses to `"****"` (verified: `json.dumps(Secret(Secret("hunter2")))`
→ `'"****"'`), **silently corrupting the password**.

**Why a `str` subclass, not a wrapper object.**  A wrapper with a
`.value` attribute would force every call site
(`login.sign_in(email, env.user_password)`, `page.fill`) to unwrap
first, and one forgotten `.value` leaks the secret.  `Secret` IS a
`str`, so it flows through fills, equality (`Secret("x") == "x"`), dict
lookups, and `json` unchanged — masking is the default and leaking
requires effort, not the reverse.

**Pinned by** `utils/secret.py`, `config/env_model.py::Environment`
(`__post_init__` + `__repr__`),
`infrastructure/action_logging.py::_mask` / `_mask_loc` / `enable_secret_hiding` /
`_sensitive_tokens` (the `_SECRETS`/`_PERSONAL` split),
`config/settings.py::Settings.mask_personal_data`
([§21](#21-optional-action-logging-fw_log_actions)), and the
`@allure.step` decorators in `pages/*` / `workflows/auth_workflow.py`.

---

## 23. Login-less SUT support (`FW_REQUIRE_AUTHENTICATION_DATA`)

**Rule.**  The credential gate in `tests/conftest.py::env_config` —
which `pytest.skip`s the whole suite when `TEST_PASSWORD` is unset — runs
**only** when `Settings.require_authentication_data` is `True` (the
default).  (A missing `TEST_ADMIN_PASSWORD` does **not** skip the suite;
the admin-password requirement is enforced lazily and per-test by the
function-scoped `require_admin_credentials` fixture, so the customer
tests still execute.  The run then ends with exit code 4, see
[§36](#36-a-run-that-executes-nothing-must-not-exit-0); leaving the admin
tests out on purpose is `-m "not admin"`.)  Set
`FW_REQUIRE_AUTHENTICATION_DATA=false` for a
SUT that needs no login (SSO / anonymous / already-authenticated
session, e.g. an internal SSO-fronted application): the gate is skipped
entirely, `USER_PASSWORD` stays empty, and the suite runs without
exported credentials.

**The flag skips the GATE, not the schema.**  `Environment.from_dict`
still requires all five keys of `environments.json` to be present, and
all of them except `USER_PASSWORD` to be non-empty (a `USER_EMAIL`
with an `@` must be a well-formed address).  A login-less entry therefore
keeps its user block and empties only the password — dropping
`USER_EMAIL` / `USER_NAME` fails at load with *"missing required keys"*,
blanking them with *"has empty values for"*.  Worth stating because the
flag's name suggests the whole user section becomes optional, and it does
not.

**Why a flag, not "just don't set the env var".**  Without the flag, an
unset `TEST_PASSWORD` is indistinguishable from a *forgotten* export —
so the framework must skip with an actionable message (the common
ShopMock failure mode: "you forgot to export the password").  Silently
letting an empty password through would strand every real login-based
SUT with a confusing wrong-credentials failure deep in the run instead
of a clear skip up front.  The flag makes the two states explicit:
`require_authentication_data=True` + no password → **skip with guidance**
(protects the login-based SUT); `=false` → **run anonymously** (enables
the login-less SUT).  It defaults `True` so ShopMock and every existing
adopter behave exactly as before.

**Connects to [§22](#22-credential-masking-across-diagnostic-channels-secret).**
A login-less SUT has an empty `USER_PASSWORD`; §22's `Secret` ensures
that renders as `user_password=''` (not a misleading `'****'`) in every
diagnostic channel.

**Pinned by** `config/settings.py::Settings.require_authentication_data`,
`tests/conftest.py::env_config` (the
`if get_settings().require_authentication_data and not config["USER_PASSWORD"]:`
suite gate), and `tests/conftest.py::require_admin_credentials` (the per-test
admin gate, which skips on a missing `ADMIN_EMAIL` as well as a missing
password).

---

## 24. Auto-tag locator naming — variable name into the log

**Rule.**  Every `@property` that returns a `Locator` is **automatically
tagged with its own variable name** at class-definition time.
`BasePage.__init_subclass__` calls `_tag_locator_properties(cls)`, which
walks `cls.__dict__`, and for each `property` with a real getter wraps the
getter so that when it yields a `Locator` it stamps
`loc._fw_name = attr_name.strip("_").replace("_", " ")` (`_title` →
`title`, `add_to_cart_button` → `add to cart button`) **and**
`loc._fw_owner = type(self).__name__` — the RUNTIME class, so a v2
override identifies itself.  The action/locate
logger ([§21](#21-optional-action-logging-fw_log_actions),
[§29](#29-readquery--value-logging-knobs-fw_log_locates--fw_log_locate_values--fw_allure_read_steps))
then prints `[V2ProfilePage.title]` / `[ProductPage.add to cart button]`
in front of the selector — the log answers *which class executed the
step*, not just which element it touched.  (`named()` builders pass
`owner=self` for the same effect; a locator without an owner keeps the
historical bare `[name]` format.)

**Why do this at all — the log speaks the page object's vocabulary.**
A raw selector trail (`Click #catalog-title`) forces the reader to
reverse-map CSS back to intent; a named trail (`Click [CatalogPage.title]
#catalog-title`) reads like the test's own narration and survives a
selector change (the *name* is stable even when the markup churns).
Deriving the name from the **variable name** means there is nothing
extra to write or keep in sync — the getter you already declared
([§1](#1-inline-locator-getters-on-the-page-object)) is the source of
truth.

**Why in `__init_subclass__`, and why BEFORE the readiness sweep's
early-return.**  Tagging runs once per subclass at import, so there is
zero per-action cost.  It is called **first**, ahead of the PATH check
that `return`s for component subclasses
([§5](#5-__init_subclass__-readiness-sweep--path-sentinel)) — otherwise
PATH-less components (navbars, flash) would get no names.  The wrapper
uses `functools.wraps` (getter metadata preserved) and sets `_fw_name`
inside a `try/except`: a non-`Locator` return passes through untouched,
and if a future Playwright ever gives `Locator` `__slots__`, tagging
silently no-ops and the log falls back to selectors — the trail
degrades, it never crashes.

**Pinned by** `core/base_page.py::_tag_locator_properties` +
`__init_subclass__`, `infrastructure/action_logging.py::_label` /
`_allure_label` (which read `_fw_name`).

---

## 25. `named()` + name propagation through Locator derivation

**Rule.**  A locator built **outside** a `@property` — a builder method
that interpolates a runtime argument — cannot be reached by the auto-tag
sweep ([§24](#24-auto-tag-locator-naming--variable-name-into-the-log)),
so it is named explicitly with
`infrastructure/action_logging.py::named(loc, label)`:

```python
def _card_for_sku(self, sku: str) -> Locator:
    return named(
        self.page.locator(f'[data-sku="{css_string(sku)}"]'),
        f"product card {sku}",
        owner=self,
    )
```

`named()` sets `loc._fw_name = label` (in `try/except`) and returns the
**same** locator unchanged — a transparent pass-through, safe to wrap
around any expression.  Such BUILDER call sites are the dynamic per-row /
per-SKU lookups, in `pages/` and its v2 overrides — plus a handful of
non-builder ones described below.

**Selector escaping for the runtime value.**  The interpolated runtime value
goes through `utils/selector_escape.py`: **XPath** template slots are
DE-QUOTED and receive a complete `xpath_literal(value)` (quotes included;
`concat(...)` when the value carries both quote kinds), while **CSS**
attribute slots KEEP their quotes and wrap the value in
`css_string(value)` (escapes backslash + both quote kinds).  Without
this, an apostrophe in an email (`o'brien@…`) is an XPath **parse
error** — not a clean no-match — and a `27" Monitor` SKU breaks a CSS
attribute selector the same way.  The `named()` **label** argument stays
UNESCAPED by design: it is a log label, not selector syntax.  Pinned by
`tests/unit/test_selector_escape_units.py`.

**Why a separate helper instead of extending auto-tag.**  Auto-tag keys
off the *property name*, which is fixed at class-definition time; a
builder locator's identity only exists at call time and carries a
runtime value (`product card SKU-001`).  There is no attribute name to
harvest, so the name must be supplied — `named()` is the minimal
opt-in escape hatch for that residual case.

**A second, deliberate use: putting a keyword where the mask looks.**  A read
whose element name describes the ELEMENT rather than the data it holds is
invisible to `_mask_loc`, which searches the selector and the label together.
Both navbar toggles (`#user-menu-toggle`, `#admin-user-menu-toggle`) auto-tag as
`user menu toggle` and hold a full name; and the admin-orders customer column
says "customer" while holding an email address — doubly invisible, because its
row locator comes from `all()`, which returns a LIST and so cannot propagate a
name at all.  Those three reads call
`named(..., "signed-in full name" / "customer email", owner=self)` so a
`_PERSONAL` token reaches the mask.  Pinned by
`tests/unit/test_action_logging_units.py::TestMasking::test_pii_reads_keep_their_masking_label`,
which asserts on the CALL rather than on the source text — an earlier version
matched the label as a substring and was satisfied by a docstring that happened
to contain the same words.

**Name propagation through derivation.**  A named locator frequently
gets refined — `.first`, `.nth(0)`, `.filter(...)`, `.locator(...)`,
`.get_by_*`, `.or_(...)`, `.and_(...)`.  The logging layer re-wraps
those derivation methods so the derived locator **inherits the
receiver's `_fw_name`** (`_carry` copies it across).  Without this, the
first `.first` after a `named()` would drop the name and the log would
fall back to a bare selector on the very locator you bothered to name.
`or_`/`and_` were added for the readiness race in `catalog_page`
(`self._grid.or_(self._empty).first.wait_for`); the combined locator
inherits the **receiver's** name.

**Pinned by** `infrastructure/action_logging.py::named` / `_carry` /
`_mk_derive`, and the builder methods (e.g. `pages/catalog_page.py`,
`pages/cart_page.py`, `pages/versions/v2/product_page.py`).

---

## 26. `NavigationHTTPError` + the `open()` HTTP-status guard

**Rule.**  `BasePage.open(url)` navigates with
`goto(url, wait_until="domcontentloaded", timeout=_ms(self._page_load_timeout))`,
then **inspects the response status**: if `response is not None and
response.status >= 400` it raises `NavigationHTTPError` (a dedicated
`RuntimeError` subclass) naming the URL and the exact status.

**Why guard the status at all — a 404 body is not "loaded".**  Without
the check, `goto` returning a 404/500 error page counts as success:
`is_page_loaded()` and the first locator lookup then fail later with a
confusing "element not found" / readiness timeout, 30–60 s and one
layer removed from the real cause (the SUT is down, or the route was
removed).  The guard converts that into an immediate, self-describing
failure at the navigation boundary.  The `>= 400` threshold catches any
4xx/5xx.

**A click has the same guard, for 5xx only.**  `_click_and_load` raises
`NavigationHTTPError` when the page behind the click answers 500 or more.  A 403
or 404 is left alone there: a test of a refusal may click its way to one.

**Why a dedicated `NavigationHTTPError` subclass.**  It lets a caller
distinguish an **environment** failure (SUT down / route gone) from a
plain `RuntimeError` (a programmer-contract violation like a missing
`PATH`, [§5](#5-__init_subclass__-readiness-sweep--path-sentinel)).
Subclassing `RuntimeError` rather than `Exception` keeps existing broad
`except RuntimeError` handlers catching it — it narrows intent without
breaking anyone who already catches the base.

**Pinned by** `core/base_page.py::NavigationHTTPError` + `open()`, and
`tests/unit/test_click_and_load_units.py`.

---

## 27. Four-tier timeout model + ordering validator + `page_load_timeout_ms`

**Rule.**  Timeouts are no longer "the two" — the framework declares
**four** named tiers, all in seconds
([§7](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)),
each mapping to a distinct kind of wait:

| Tier (`FW_*`) | Default | For |
|---|--:|---|
| `probe_timeout` | 2 s | shortest — optional / expected-absent element probes; **also the post-goto landing grace inside `navigate_to_and_wait`**, so a mis-landing fails after ~2 s, not 30 s |
| `default_timeout` | 5 s | ordinary ACTIONS, and `wait_for` / `expect_popup` / `expect_response` without a `timeout=` (per-page `set_default_timeout`).  For a click that loads a document it covers the click alone: `_click_and_load` waits for the document in the navigation tier |
| `assertion_timeout` | 30 s | session-global `expect(...)` default, bound once in conftest; per-assertion `timeout=` overrides locally |
| `page_load_timeout` | 30 s | every NAVIGATION: bound per page via `set_default_navigation_timeout`, so bare `wait_for_url` / `wait_for_load_state` / `go_back` inherit it, plus `goto` (open) and `wait_for_page_load()` / `wait_for_network_idle()` when called with no arg (they now default to this tier, not the 5 s action default).  **Not** `navigate_to_and_wait`'s landing grace — that one is on the probe tier, so raising `FW_PAGE_LOAD_TIMEOUT` will not extend it |

**Playwright keeps TWO page-level defaults, and both must be set.**
`set_default_timeout` governs actions and locators; `set_default_navigation_timeout`
governs `goto` / `wait_for_url` / `wait_for_load_state` / `go_back`.  Only the
first was set for a long time, so the bare `wait_for_url` calls across
`pages/` bounded a full page load with the 5 s ACTION tier while this table
promised 30 s — surfacing as `Timeout 5000.0ms exceeded ... waiting for
navigation`, a message that reads like a broken app rather than a budget six
times too small for what it bounds.  Both defaults are **per page**, so
`switch_to_window` / `close_current_window_and_switch` re-apply them; otherwise a
newly adopted window silently reverts to Playwright's own 30 s.  An explicit
constructor `timeout=` moves the ACTION tier only — letting it drag navigation
along would make the two knobs impossible to reason about separately.  Pinned by
`tests/unit/test_navigation_timeout_tier_units.py`.

`BasePage.__init__` stores **three of the four** as `SECONDS` attributes
(`_probe_timeout`, `_timeout`, `_page_load_timeout`) — the assertion tier is
process-global and bound once in conftest, never per page; page objects
reference the named attribute (`timeout=self._ms(self._probe_timeout)`)
instead of a raw ms literal.  `open()` consumes `_page_load_timeout`; `navigate_to_and_wait` uses the
probe tier for its brief post-goto landing grace.  `_probe_timeout`
is genuinely consumed by the three rejection-tolerant sign-in / register
navigators — `pages/login_page.py::LoginPage.sign_in`,
`pages/admin_login_page.py::AdminLoginPage.sign_in` and
`pages/register_page.py::RegisterPage.submit` — each of which waits
`wait_for_url(..., timeout=self._ms(self._probe_timeout))` and tolerates the
timeout as the rejection path.  The tier replaced a hardcoded `2.0` literal.
The short budget is the point: on a rejected credential the wait is EXPECTED to
expire, so binding it to the 30 s page-load tier would make every negative
auth test take half a minute.  Note:
`product_page.py`'s add-to-cart sync was rebased off probe onto the 5 s
action default — it is a must-pass wait, not an optional probe.

**Prior revision had five tiers.**  A `grid_load_timeout` (15 s) and an
`async_job_timeout` (30 s) were declared alongside the core
probe/default/page_load tiers but had **zero consumers** in ShopMock — no page object ever named
`_grid_timeout` / `_async_job_timeout`.  Both Settings fields, their
`FW_GRID_LOAD_TIMEOUT` / `FW_ASYNC_JOB_TIMEOUT` env vars, their ordering
clauses, and the two dead `BasePage` attributes were removed under the
[§7 / YAGNI](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)
discipline; add a tier back with its call sites the day a wait
genuinely needs it.

**Why tiers, not one number.**  A single default forces a false choice:
set it high and a genuinely-absent optional element costs the full wait
on every negative check; set it low and a slow table render flakes.
Named tiers let each wait declare *what kind* of wait it is, so a probe
fails fast (2 s) while a page load is patient (30 s) — and the name at
the call site documents intent.

**Ordering validator — fail fast on an incoherent config.**  A single
`@model_validator(mode="after")` (`_check_timeouts`,
[§8](#8-pydantic-settings-extraforbid)) enforces the order at startup:
`probe ≤ default ≤ assertion ≤ page_load` (each violated pair raises `ValueError`).
A config where, say, `probe_timeout` exceeds `page_load_timeout` is
nonsensical and now crashes before any test runs rather than producing
baffling waits.

**`page_load_timeout_ms` — the one public ms surface.**  Most callers
never touch raw ms (`_ms()` handles the boundary), so the rare caller that
must hand an explicit PAGE-LOAD-tier timeout to a native Playwright API
*would* read the read-only `page_load_timeout_ms` property instead of
hardcoding `30000`, keeping the value named and tunable via
`FW_PAGE_LOAD_TIMEOUT`.  Nothing in ShopMock does — the property has
**zero call sites** — and that emptiness is evidence rather than an
embarrassment: `self._ms(<tier>)` at the Playwright call has covered every
case so far, which is exactly what the seconds-at-the-boundary convention
of [§7](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)
predicts.  It is kept as the deliberate ms escape hatch for an adopter
whose SUT needs one.

**Pinned by** `config/settings.py` (the four tier fields + `_check_timeouts`),
`core/base_page.py::__init__` (the three attrs it carries) +
`page_load_timeout_ms`.

---

## 28. `expect.set_options` binding + the `_ExpectProxy`

**Rule.**  The
process-global assertion default is bound **once per session**: the
`settings` fixture calls
`expect.set_options(timeout=assertion_timeout * 1000)` with the dedicated
`FW_ASSERTION_TIMEOUT` tier (default **30 s** — user decision: assertions
wait for APP STATE, which may legitimately take a while; Playwright's
built-in default is 5 s).  Playwright keeps assertions on a *separate*
default from actions (`set_default_timeout` governs actions only), and
`expect.set_options` is the **only** knob — and it is process-global.

**What changed and why.**  Previously `BasePage.__init__` re-bound the
global on every construction, so a page object built with an explicit
`timeout=` silently retuned `expect(...)` for the whole process until the
next construction (last-constructor-wins — assertion behaviour depended on
page-construction ORDER).  Now: the ctor `timeout=` governs **actions on
that page only**; the assertion default is stable session-wide; and a
non-standard assertion overrides it **locally** with the native
per-assertion argument — `expect(x).to_be_visible(timeout=...)` — which
always wins over the global without polluting it.  The ASSERTION re-apply in
the window-switch helpers became unnecessary and was removed — the assertion
default is process-global, so re-pointing at another window cannot lose it.
The two PAGE-level defaults are a different matter and ARE still re-applied
there (`set_default_timeout` + `set_default_navigation_timeout`), because those
belong to the `Page` object being switched away from.

**Trade-off accepted.**  A genuinely failing assertion now takes up to
30 s to fail (was 5 s).  That is the deliberate price for assertions that
survive slow renders without per-call boilerplate; tight readiness probes
use the `probe` tier via actions or pass an explicit short `timeout=`.

**`_ExpectProxy` — logging the assertion without breaking the binding.**
`tests/conftest.py` wraps `playwright.sync_api.expect` in `_ExpectProxy`
(gated on `log_actions`): calling `expect(locator)` builds the assertion
object and wraps it in `AssertionsProxy` (below); each matcher call then logs
`Expect [label] …`.  `expect(page)` is wrapped the same way, with the label `page`.
Crucially its `__getattr__` **forwards every other attribute** — notably
`set_options`, which the session `settings` fixture calls — to the real
`expect`.  A proxy that forwarded only `__call__` would break the
assertion-default binding above.  The proxy must be installed **before** the eager
`import pages.versions`, because page modules do
`from playwright.sync_api import expect` **by name** at import time and
would otherwise bind the unwrapped original.

**The proxy wraps the ASSERTION OBJECT, not `expect` itself.**  An earlier
revision logged one line from inside `expect()`, and that placement was the
mistake: `expect(locator)` only BUILDS the assertion object, so the line could
name the element and nothing else — never what was expected of it, never
whether it held — and it was filed even when no matcher was called at all.
Playwright's matchers also do not go through the instrumented `Locator`
methods, so the Allure tree recorded no assertion whatsoever: a suite could
verify fifty things and the report would mention none of them.

`_ExpectProxy` therefore returns
`infrastructure/action_logging.py::AssertionsProxy`, whose one `__getattr__`
rule covers all 52 `LocatorAssertions` matchers (the API is flat — there is no
`.not_` property to special-case; the class's 55 public methods are those 52
plus `on` / `once` / `remove_listener`).  Each matcher logs
`Expect [CartPage.summary total] #summary-total to have text = '$40.00'` at INFO, opens an
Allure step under `FW_ALLURE_ASSERT_STEPS`, and on failure emits the same
`… FAILED after Ns:` outcome line the two `Locator` wrappers already did —
first line only, because a Playwright assertion message carries its own call
log and that belongs in the report, and withheld for a sensitive element,
because that first line repeats the expected value.  The line matters most for a CAUGHT
failure, where the test still goes green and the trail would otherwise show
nothing at all.

**`Expect`, not `Assert`.**  Under the layer contract every `expect(...)` call
site lives in `pages/` — these are page objects settling a view before
returning a value, not the test's own judgement.  Titling them "Assert" sent
readers looking for an `assert` statement that no instrumentation can see: a
report showing `Assert [CartPage.title] to be visible` inside a step whose code
reads `assert cart.get_item_count() == 2` looks like the assertion was mangled,
when the two are simply unrelated.

**Pinned by** `tests/conftest.py::settings` (session-scoped
`expect.set_options`), `tests/conftest.py::_ExpectProxy` (install-order
caveat), `tests/unit/test_settings_knobs_units.py::TestAssertionTimeoutTier`,
`tests/unit/test_action_logging_units.py::TestAssertionsReachTheReport`
(delegation, the trail line, the caught-failure outcome, transparency) and
`tests/unit/test_settings_knobs_units.py::TestAllureAssertStepsKnob`.

---

## 29. Read/query + value logging knobs (`FW_LOG_LOCATES` / `FW_LOG_LOCATE_VALUES` / `FW_ALLURE_READ_STEPS`)

**Rule.**  Beyond the action trail
([§21](#21-optional-action-logging-fw_log_actions), `FW_LOG_ACTIONS`),
the upgrade added a **read/query trail** and two value knobs, all
default-`True`:

- **`FW_LOG_LOCATES`** — logs read/query ops
  (`is_visible` / `is_enabled` / `is_checked` / `count` / `inner_text` /
  `text_content` / `get_attribute` / `input_value` / `all_inner_texts` /
  `all_text_contents`) at **DEBUG**.  It is
  **auto-suppressed under pytest-xdist** (`under_xdist =
  bool(os.environ.get("PYTEST_XDIST_WORKER"))`): the read trail is the
  fine-grained half — 47% of the lines and 56% of the bytes on a measured
  68-test run — so parallel runs drop it without anyone setting a flag, while an
  explicit `FW_LOG_LOCATES` still wins.  (The volume does not MULTIPLY across
  workers: each writes its own file, so the same run's lines are divided, not
  duplicated.  Dropping the read half is about keeping a worker's file readable,
  not about an N-fold total.)  A read that RAISES logs its own
  `… FAILED after N.Ns: <first line>` on this same DEBUG channel, so it is
  suppressed here along with the rest of the trail.  Note the reason is volume, *not* interleaving: since the
  per-worker log split (`…_<workerid>.log`) the lines no longer
  cross.  Same rationale as §21.
- **`FW_LOG_LOCATE_VALUES`** — when `True`, value-returning reads and
  `fill`/`type` payloads show the **actual** value (secrets keyword-masked
  ALWAYS via `_mask_loc`,
  [§22](#22-credential-masking-across-diagnostic-channels-secret)); when
  `False`, every read value **and** every fill/type payload is redacted
  to length only (`<N chars>`).  Read↔write parity is deliberate — the
  same knob governs both directions.
- **`FW_MASK_PERSONAL_DATA`** (default **`False`**) — additionally keyword-masks the
  personal-data token group (email / qualified name tokens in all three
  spellings / address / city / zip / phone; `_PERSONAL` in
  `action_logging.py`).  Off by
  default because this SUT's "personal" data is fabricated seed data and
  masking `Fill [last name] … = 'Doe'` to `'****'` destroys the log's
  diagnostic value; flip on for any environment carrying real customer
  data.  Secrets (`_SECRETS`) are masked regardless of this knob — with one
  carve-out: an element that carries a MESSAGE rather than a value
  (`_MESSAGE_ELEMENTS`: `text-danger` / `invalid-feedback` / `form-text`) is
  never masked.  The change-password form's validation text sits under a
  selector containing "password" and was asterisked on every run until that
  exemption existed; a token matching the CONTAINER is not a reason to hide the
  data.  Exactly one selector in `pages/` is in scope, and no input field is.
- **`FW_ALLURE_READ_STEPS`** — controls **only** whether the read trail
  also becomes Allure steps.  With it `False`, the DEBUG `.log` line is
  still emitted (the forensic text trail survives), but the Allure report
  stays actions-only — useful when the read steps would bloat the report.
  The page objects' own reader steps ("Get cart total") follow the same
  knob: every `get_*` in `pages/` is decorated with `@reader_step`, not
  `@allure.step`, because a plain step would stay in the report and break
  the actions-only promise.  Actions keep `@allure.step` and are always
  reported.  Both the read trail and `@reader_step` read the knob on every
  call, so an `override_settings` switches them together.

**Why three separate knobs, not one verbosity level.**  They cut along
independent axes: *whether* to record reads at all (`FW_LOG_LOCATES`),
*how much value* to expose (`FW_LOG_LOCATE_VALUES` — a privacy dial:
`True` can surface real field text / PII in `.log`), and *which
channel* the reads land in (`FW_ALLURE_READ_STEPS` — text log vs Allure).
A team wants different points in that space for CI vs a local debug
session, so collapsing them into one level would remove exactly the
control the trail exists to give.

**Interaction to keep in mind.**  The read trail needs `FW_LOG_LOCATES`
on **and** (it was set explicitly **or** the run is not under xdist) — an
explicitly-set `FW_LOG_LOCATES=true` forces the trail on even under xdist
(a parallel-only flake is exactly when it is wanted; `action_logging.py`
prints a hint to that effect).  When reads are already suppressed,
`FW_ALLURE_READ_STEPS` is moot for the automatic trail; the `@reader_step`
"Get …" steps still follow it, since they are not part of that trail.

**Pinned by** `config/settings.py` (`log_locates` / `log_locate_values`
/ `allure_read_steps`), `infrastructure/action_logging.py` (`_wrap_read`
+ the `under_xdist` gate + `_mask_loc` + `reader_step`),
`tests/unit/test_reader_steps_units.py` (knob on/off, read per call, every
`get_*` in `pages/` decorated).

---

## 30. `FW_IGNORE_HTTPS_ERRORS` — TLS-error tolerance in the context options and the SUT probe

**Rule.**  `Settings.ignore_https_errors` (`FW_IGNORE_HTTPS_ERRORS`,
default `True`) feeds the browser **context** options
(`browser_manager.build_context_args`), so a SUT served over a
self-signed / staging certificate does not fail navigation on a TLS
error.  The **SUT pre-flight probe** (`tests/conftest.py::assert_sut_is_up`)
reads the same knob and skips certificate verification when it is on.

**Why default `True` — the SUT reality.**  Test targets routinely run
behind self-signed or internal-CA certificates (local Flask over HTTPS,
staging boxes, dev proxies); a strict TLS default would make every such
navigation fail with a certificate error that has nothing to do with the
test.  Defaulting to tolerant keeps the framework usable against those
targets out of the box; a team that specifically wants to assert
certificate validity flips it to `False`.  It is a declared `FW_*` field
(not a hardcoded launch flag) precisely so it stays a per-context knob
under the [§8](#8-pydantic-settings-extraforbid) schema.

**Why the probe must agree with the browser.**  `urllib.request.urlopen`
verifies the certificate chain by default; the browser context does not.
A reachability probe that is **stricter** than the thing whose
reachability it reports is a false negative by construction: a staging
SUT the browser loads happily answers the pre-flight with
`SSLCertVerificationError`, which falls into the transport branch of
`assert_sut_is_up` and ends the whole session with `USAGE_ERROR` and the
message *"SUT is not answering"* — while the server is up and listening.
That misfires on exactly the targets this knob exists for.  The probe
therefore mirrors the posture rather than owning one:
`FW_IGNORE_HTTPS_ERRORS=false` tightens **both**.
*Complements [§8](#8-pydantic-settings-extraforbid); differs because that
section governs the schema, this one a cross-component invariant.*

**Pinned by** `config/settings.py::Settings.ignore_https_errors`,
`infrastructure/browser_manager.py` (context-args wiring),
`tests/conftest.py::assert_sut_is_up` (probe wiring),
`tests/unit/test_sut_preflight_units.py::TestPreflightTlsMirrorsTheBrowser`.

---

## 31. `pytest.ini` reporting policy — reruns + retain-on-failure + rerun-aware artifacts

**Rule.**  `pytest.ini` `addopts` fixes a deliberate reporting posture,
of which the `--reruns=1` decision
([§16](#16---reruns1-policy-not-0-not-3)) is one part:

- **No plugin-specific option of an OPTIONAL plugin.** pytest-html's
  self-contained mode and allure-pytest's `tms` link pattern are set by
  `tests/conftest.py` (`config.option.self_contained_html`,
  `_add_test_case_link_pattern`), not in `addopts`: there an option is
  "unrecognized" in any run that disables its plugin (`-p no:html`,
  `-p no:allure_pytest`), and that run dies on argument parsing.  `--reruns`
  and the Playwright options stay, because nothing in this repo runs without
  those plugins.  `tests/unit/test_html_duration_units.py` starts a real run
  with both report plugins disabled to pin it.
- **`--reruns=1 --reruns-delay=2`** (pytest-rerunfailures) — one
  transient-flake retry with a 2 s delay
  ([§16](#16---reruns1-policy-not-0-not-3)).
- **`--tracing=retain-on-failure`**, **`--screenshot=only-on-failure`** — a
  failed test keeps its trace and a screenshot.  Only KEEPING depends on the
  outcome: the trace is recorded for every test.
- **`--video=off`** — recording works the same way, so every green test paid for
  a video nobody would see.  The trace holds each action, the DOM at that moment
  and its own screenshots, so little is lost.  `--video=retain-on-failure` brings
  it back for one run; the persistent-profile code and the `no_video` marker
  serve that case.
- **`-rfER`** — the run ends with the names of the tests that failed, errored or
  were rerun.  Without the `R` a test that passed only on the second try was a
  number in the last line.
- **`--output=reports/playwright`** — a fixed home for those artefacts,
  redirected into `reports/run_<ts>_<env>/playwright/` when the default
  per-run grouping (`FW_REPORT_PER_RUN_DIR`) is on.
- **`-vv`**, not `-v` — pytest only stops cutting the "short test summary
  info" line to terminal width at verbosity 2
  (`_pytest.terminal._get_line_with_reprcrash_message`), so below it a long
  assertion message ends in "..." mid-sentence.  The cost is a longer failure
  report — messages and assertion diffs print in full instead of being cut
  (`-v` already prints one line per test); on CI (`CI` set) pytest already
  skips the cut.
- **`enable_assertion_pass_hook = true` + `verbosity_assertions = 2`** (ini keys
  beside `addopts`) — `tests/conftest.py::pytest_assertion_pass` writes every
  passing `assert` of a non-`framework` test to `test.log` with the values it
  compared (the browser-free tests would only flood the console with their own
  `caplog.text`), keeping only the
  value line and its `+  where` lines: the rest of pytest's explanation is
  failure-diff text it hands over on a pass too, and a passing `'zz' not in 'abc'`
  would otherwise log "'zz' is contained here".  `pytest_runtest_makereport`
  logs each failure with its phase and attempt number to the same file.

**Rerun-aware artefact naming (the load-bearing subtlety).**  Because a
failing test is retried, the failure hook must not let attempt 2
overwrite attempt 1's diagnostics.
`tests/conftest.py::pytest_runtest_makereport` embeds `report.when` +
`attempt{execution_count}` + a sanitised nodeid into each artefact's
suffix, so pytest-rerunfailures retries produce **distinct** screenshot
/ page-source / console attachments per attempt.  The `output_path` fixture does
the same for the trace: the retry writes to a folder ending in `-retry1`, the
name pytest-playwright itself uses from 0.10 on.  The hook iterates **all**
open pages of the context (`ctx{i}` tag), not just the active one, so a
multi-tab flow attaches every surface.

**Why pin this in `addopts` rather than leave it to each runner.**  The
retain-on-failure + rerun-aware pairing only works as a set: reruns
without per-attempt suffixes would clobber artefacts, and
capture-always without retain-on-failure would bloat green runs.
Encoding it once in `pytest.ini` makes the whole suite behave
identically for every contributor, CI job, and adopter.

**One run folder, N processes.**  Each xdist worker runs its own
`pytest_configure` and would compute its own second-granularity timestamp,
scattering that worker's Allure results away from the controller's HTML
report.  `pytest_configure_node` runs on the CONTROLLER only and pushes its
stamp into `node.workerinput["report_run_ts"]`; each worker's
`pytest_configure` prefers that over a fresh one.  The failure mode is
silent — the report indexes a directory the results never reached — which is
why the mechanism is written down rather than left to be re-derived from the
hook.

**Pinned by** `pytest.ini` (`addopts`),
`tests/conftest.py::pytest_runtest_makereport` (rerun-aware suffix +
all-pages iteration).

---

## 32. PageFactory hardening — duplicate-registration warning + `**ctor_kwargs`

**Rule.**  The factory ([§3](#3-pagefactory--version_page--autodiscovery--sanity-sweep))
gained two robustness features:

1. **Duplicate-registration warning.**  If two `@version_page` decorators
   register the **same** `(base, version)` key, `_REGISTRY` emits a
   `warnings.warn` (a `UserWarning`, **not** `logger.warning` — the
   decorators run at import before any log handler is attached, same
   reasoning as [§5](#5-__init_subclass__-readiness-sweep--path-sentinel))
   and then overwrites.  A silent overwrite would let a stray second
   registration shadow the intended class with no trace; the warning
   surfaces the collision at session start.
2. **`**ctor_kwargs` forwarding.**  `PageFactory.create(page_cls, page,
   *, version=None, timeout=None, **ctor_kwargs)` forwards
   `**ctor_kwargs` verbatim to the resolved class's constructor, so a
   page object that needs an extra ctor parameter (e.g. an `id_prefix`)
   stays constructible **through the factory** — without it, such a page
   would have to be built directly, breaking the "everything through
   `PageFactory.create`" guard
   ([§33](#33-the-guard--unit-test-suite-as-enforced-invariants)).
   `version` and `timeout` remain keyword-only so a stray positional 3rd
   arg can't be misread as the version, and a non-`AppVersion` `version`
   raises `TypeError` immediately.

**Why these two together.**  Both close a gap that would otherwise force
a workaround *around* the factory: the duplicate warning protects the
registry's correctness, and `**ctor_kwargs` keeps even parameterised
pages inside the single construction seam the guard enforces — so the
"one way to build a page" invariant holds for every page, not just the
zero-extra-arg majority.

**Pinned by** `core/page_factory.py::create` (`**ctor_kwargs`,
keyword-only `version`/`timeout`) + `version_page` (duplicate-key
`warnings.warn`).  `tests/test_versioning.py` pins the registration and
version-key contracts; the duplicate-key warning itself is deliberately NOT
exercised there — that module suppresses it as noise — so that branch has no
test today.

---

## 33. The guard + unit test suite as enforced invariants

**Rule.**  Several decisions in this document are not left to reviewer
discipline — they are **enforced by tests that run in CI**.  What §6's
manual greps describe as conventions, these tests assert as invariants:

- **`tests/test_no_direct_page_construction.py`** — proves every page
  object is built through `PageFactory.create`, not a bare
  `SomePage(page)`.  It AST-walks `pages/` + `workflows/` + `tests/`
  flagging any construction of a factory-compatible page class with a
  page handle as first arg, with a line-level `allow-direct-construct`
  opt-out.  This is what makes the FlashMessages-through-factory contract
  and [§32](#32-pagefactory-hardening--duplicate-registration-warning--ctor_kwargs)
  actually hold.
- **`tests/test_versioning.py`** — proves the `@version_page` registry
  resolves correctly, from a **synthetic** `(base, override)` pair
  registered through the real decorator rather than from named ShopMock
  classes: V1 falls back to the base, an explicit `V2` and
  `Settings.app_version` both reach the override, the override's getter
  addresses different markup, and a bogus `'v2-typo'` version raises
  `TypeError` and never registers.  That autodiscovery ran at all is
  checked from EVIDENCE — something in the registry came from
  `pages/versions/` — so the module names no page class, and an
  application that ships no version layer skips rather than fails to
  collect.  A class there without `@version_page`, or a misspelled override,
  fails by name; the import-time sweep only warns.  This pins
  [§3](#3-pagefactory--version_page--autodiscovery--sanity-sweep).
- **`tests/test_marker_taxonomy.py`** — proves every `tests/e2e/` test
  carries **at least one run marker** (today `smoke` / `regression`) and
  that every programmatically-added marker is registered in `pytest.ini`
  (unregistered auto-markers `INTERNALERROR` collection under
  `--strict-markers`).  This pins the marker discipline of
  [§9](#9-destructive--parallel_safe-markers--two-phase-ci).  It also reports a
  test pytest never collects (`cart_test.py`, `class CartTest`): it would be
  missing from every run without a word.
- **`tests/test_layer_contract.py`** — walks the AST of `pages/`,
  `workflows/` and `core/` and proves none of them ever `assert`s, and of `workflows/` +
  `tests/e2e/` and proves neither builds a `Locator` (`.locator(...)`,
  `get_by_*`) or calls `expect(...)`.  A third rule enforces the layer
  table's "May call" column as an import allowlist over `pages/`, catching a
  page that imports `workflows/` even lazily inside a method.  A fourth keeps
  `core/`, `utils/`, `infrastructure/` and `config/` from importing the layers a
  new project replaces.  The first two are
  the two greps
  [§6](#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots)
  prints as manual PowerShell — rule 1 **widened**, sweeping `core/` as well,
  which the grep stopped short of; they were the one pair in that section with
  no test behind them, which made the opening claim of this section false
  until this guard existed.  AST rather than the documented
  `^\s+assert ` regex, which cannot separate an assertion from the word
  "assert" opening a wrapped docstring line.  Line-level opt-out:
  `allow-layer-breach`.  Scope is `tests/e2e/`, not all of `tests/`, on
  purpose: `test_versioning.py` builds locators in throw-away synthetic classes
  — framework plumbing, not the test layer the contract governs.
  (`conftest.py` wraps `expect` for action logging, but through a proxy rather
  than a call the AST would flag, so it is out of scope by construction rather
  than by exemption.)  A last rule covers what a Playwright tutorial teaches
  first, `page.click("#x")` and its siblings: a selector given straight to the
  page has no getter, so no name in the log and no v2 override.
- **`tests/test_named_timeout_tiers.py`** — walks the AST of `pages/`,
  `workflows/`, `core/`, `utils/` and `tests/e2e/` and proves no waiting site
  spells its duration as a number: not in `timeout=` / `…_timeout=` /
  `timeout_ms=`, not in `_ms(…)`, not as the argument of `wait_for_timeout` /
  `set_default_timeout`, and not as the default of a `…timeout` / `…settle`
  parameter — every explicit timeout names a tier
  (`self._ms(self._probe_timeout)`).  This pins the seconds-at-the-boundary
  convention of [§7](#7-seconds--_ms-timeout-convention--deliberate-parity-with-the-sibling-starters)
  and the tier model of [§27](#27-four-tier-timeout-model--ordering-validator--page_load_timeout_ms).
- **`tests/test_no_inline_selectors.py`** — a public page-object method (or an
  `__init__`) never writes a selector itself, so a v2 override replaces a
  getter instead of copying a method body.
- **`tests/test_assertion_strength.py`** — an e2e test can fail: it asserts
  something, it does not assert nothing but a widget's presence, it never
  compares a reading with itself, and no assertion is a constant, a method
  without its `()`, or has its failure swallowed.
- **`tests/test_wiring_contract.py`** — the mechanisms that would otherwise pass
  while checking nothing: package `__init__.py`s for the pkgutil sweeps, the
  guards' scan roots, reads of `Settings` attributes that do not exist, and the
  keys every environment entry must carry.
- **`tests/test_readiness_contract.py`** — every `PATH` page waits on its own
  anchor ([§5](#5-__init_subclass__-readiness-sweep--path-sentinel)), every
  navigation returns through that wait, and a native `.click()` whose next wait
  is a URL or the page title is reported: it should be `_click_and_load`.
- **`tests/test_test_case_corpus.py`** — the manual cases in `test-cases/` keep
  their parsed header, and a case and the e2e test that automates it name each
  other (**Automated by:** one way, `@allure.testcase` the other) with
  matching suite, mutation axis and version.  Both halves are hand-written; the
  link the Allure report renders from them is dead the day one side is renamed.
- The AST detectors of `test_named_timeout_tiers`, `test_no_inline_selectors`,
  `test_assertion_strength`, `test_wiring_contract` and `test_readiness_contract`,
  and the readers of `test_test_case_corpus`, each carry a self-test on
  hand-written input: a guard that reports "no offenders" is only evidence if
  it can see one.
- **`tests/unit/`** (browser-free, auto-marked `@framework`) — unit-tests
  the framework machinery itself: action-logging label/mask behaviour, the
  `open()` HTTP-status guard (`NavigationHTTPError`) + `collect_artifact_pages`
  (`test_base_page_units.py`), the destructive-name heuristic, and the
  Settings knobs/validators.  `test_conftest_wiring_units.py` asks the question
  the others cannot: is the mechanism still plugged in?  It runs the real hooks
  and fixture bodies of `conftest.py` on doubles, because a unit test of a
  function stays green after the line that calls it is deleted.

**They are OPT-IN, and CI needs its own step for them.**  Running in CI is what
makes the invariants above real, but they no longer ride along on an e2e run:
`pytest`, `pytest -m smoke` and `pytest -m "not destructive" -n auto` all select
the SUT suite only.  They answer a different question — *is the framework sound*
rather than *is the SUT sound* — and were inflating every e2e run's count by
the whole browser-free suite (it grows every time a contract gains a pin, so the
number is deliberately not written down here — `pytest -m framework` reports
it).  A command line opts in by naming the marker (`-m framework`, or any
expression containing it) or by pointing at a path: `tests/unit/`, a file inside
it, a nodeid, or a `tests/test_*.py` guard.

Path arguments are resolved against `config.invocation_params.dir`, **not**
`Path.cwd()`, so `pytest tests/unit` opts in from the repo root, from `tests/`,
and from the IDE's own working directory alike.  That property is easy to lose
in the TEST DOUBLES rather than in the production code: the `_config()` stands-in
originally omitted `dir` (and one pinned it to `Path.cwd()`), which made the
predicate fall back to the cwd and the suite's own repo-relative literals resolve
only from the root — measured, `cd tests && pytest unit/` turned 10 of these
tests red while the production code was correct throughout.  A double that hard-codes
the cwd cannot test a cwd-independence property; both now derive the root from
`__file__`.

`-k` deliberately does **not** opt in.  It filters what was already selected
rather than widening it, so a name search stays aimed at the e2e suite;
`-k timeout -m framework` (or `pytest tests/unit -k timeout`) searches the
framework tests' names.  When a `-k` run leaves them out the collection log says
which flag to add, because a bare "no tests ran" would otherwise be baffling.

Two properties keep this honest.  They are **deselected, never skipped**, so
they cannot show green in a report that did not execute them; and the drop is
**logged**, because a count that silently shrinks is how a suite ends up
"passing" without having run what everyone assumed it ran.  The corollary is a
CI pipeline that runs only e2e steps has verified the SUT and *nothing* about
the framework — so the reference workflow carries a dedicated
`pytest -m framework` step, which needs no app and no credentials.

**Framework tests also run with the caller's `FW_*` variables stripped.**  An
autouse fixture removes them (and resets the Settings singleton) for every
`framework`-marked test.  `Settings()` reads the environment by design, so a
bare `Settings()` in a unit test would otherwise assert against whatever the
developer last exported rather than against the default — a shell left carrying
`FW_USE_BROWSER_PROFILE=true` from an SSO experiment turned an unrelated default
assertion red.  A test that wants a variable still sets it with
`monkeypatch.setenv`; e2e tests are untouched, because for them the ambient
configuration IS the subject.  Both rules are pinned by
`tests/unit/test_framework_optin_units.py`.

**Why tests, not just docs or greps.**  A convention documented in this
file but checked only by a reviewer's eye rots the first time a hurried
change slips past review.  An AST/registry test fails the build the
moment the invariant is violated, naming the offending file — so the
decisions here stay true of the code, not just of the prose.  The unit
tests additionally let the framework layer be refactored with confidence
that its own contracts (naming, masking, timeout conversion) still hold.

**Pinned by** `tests/test_no_direct_page_construction.py`,
`tests/test_versioning.py`, `tests/test_marker_taxonomy.py`,
`tests/test_named_timeout_tiers.py`, `tests/test_layer_contract.py`,
`tests/test_no_inline_selectors.py`, `tests/test_assertion_strength.py`,
`tests/test_wiring_contract.py`, `tests/test_readiness_contract.py`,
`tests/test_test_case_corpus.py`, `tests/unit/*`.

---

## 34. Three mutually-exclusive authentication mechanisms, all off by default

**Rule.**  For a SUT whose login is not a form — SSO, a client certificate,
an already-established session — the framework offers **three** mechanisms.
Each is an explicit ON/OFF gate plus a ready default path, so switching one
off never loses where it pointed, and **all three default to OFF** because the
bundled ShopMock signs in through a form and needs none of them.

| Mechanism | Gate | Material | What it is for |
|---|---|---|---|
| Persistent profile | `FW_USE_BROWSER_PROFILE` | `FW_USER_DATA_DIR` | An interactive login (SSO, cert prompt, MFA) survives between runs: sign in once, later runs start authenticated |
| Client certificate | `FW_USE_CLIENT_CERT` | `FW_CLIENT_CERT_ORIGIN` + PFX **or** PEM pair (+ passphrase) | CI / headless / containers, where no OS store and no interactive login exist |
| Injected session | `FW_USE_STORAGE_STATE` | `FW_STORAGE_STATE` | The universal fallback, and the way to fan ONE login out across parallel workers |

**Why three and not one.**  They fail in different environments, so no single
one covers the matrix.  A persistent profile is closest to how a Selenium rig
behaves against a machine-local certificate, but a profile directory admits
exactly ONE browser instance — hence the per-environment suffix
(`.browser-profile-shopmock_v2`, from `--env`) and the per-worker one under
xdist (`…-gw0`), and hence N interactive logins the first time.  A client certificate works
headless but must be handed over as a file.  A captured `storage_state`
spreads one login everywhere but expires.

**Why they are mutually exclusive in practice.**  With the profile on,
`storage_state` is stripped **and logged** (`launch_persistent_context`
rejects it); `client_certificates` is kept, because it accepts that.  The
combination that silently does nothing is the one the framework refuses to
pretend works.

**Load-bearing details that are not obvious.**  `FW_BROWSER_CHANNEL` picks a
REAL browser (`chrome` / `msedge`) so the OS certificate store is readable —
Playwright's bundled Chromium does not read it, so a cert-authenticated SUT
would silently fall through to a login form.  It **defaults to `chrome`** for
that reason, and because a suite is worth more when it exercises the browser
real users have.  The trade is explicit: the default requires Chrome to be
installed, so a container or CI runner carrying only
`playwright install chromium` must set `FW_BROWSER_CHANNEL=chromium`.  There is
deliberately NO silent fallback to the bundled engine — swapping engines behind
the caller's back would invalidate the cert-store behaviour the default exists
to exercise, and "which browser actually ran?" is not a question a report should
leave open.  A relative `FW_USER_DATA_DIR`
resolves against the REPO ROOT, never the CWD: pytest may be started from
anywhere, and a CWD-relative profile would quietly create a second,
unauthenticated one that looks like "the session expired".  The passphrase is
wrapped in `Secret` ([§22](#22-credential-masking-across-diagnostic-channels-secret)).
A persistent Chromium profile additionally gets session-restore files removed
and `Default/Preferences` **merged** (never overwritten) — see
[§15](#15-browser-dialog-suppression-via-launch-args).

**Gate on, material blank, is an error — on all three.**  `profile_dir()`,
`client_certificates()` and `build_context_args`'s storage-state branch each
raise `ValueError` naming the variable that is empty.  Same message shape,
same reason: the silent alternative is a run that builds a context with no
session at all and logs nothing, so every test meets the login form and the
mechanism looks *broken* rather than *misconfigured*.  Note the third one
does not live in `config/settings.py` with the other two — a storage state is
consumed where the context is built, not where the settings are validated.
This is the **material** half of the empty-CI-variable shape —
`FW_STORAGE_STATE: ${{ inputs.storage_state }}` with no input supplied.
[§43](#43-a-set-but-empty-boolean-knob-is-unset-not-off) handles the **gate**
half, and handles it the opposite way round: an empty boolean is *dropped*
rather than refused, because a blank gate falls back to a declared default
and a blank path has none to fall back to.

**Why it is not verified by the e2e suite.**  An ordinary run has all three
switches off, so none of these paths is exercised there.  `check_session.py` in
the repo root is the "am I signed in?" probe for exactly that reason, and the
behaviour is pinned browser-free by
`tests/unit/test_auth_mechanisms_units.py`.

**Pinned by** `config/settings.py` (the ten auth fields, `profile_dir()`,
`client_certificates()`),
`infrastructure/browser_manager.py::build_context_args` (the storage-state
branch and its blank-path raise), `tests/conftest.py::context`,
`tests/unit/test_auth_mechanisms_units.py`.

---

## 35. SUT pre-flight — one readable line instead of a cascade

**Rule.**  The SUT is probed before any test runs.  If the app is not
answering, the run ends immediately with `pytest.exit(..., USAGE_ERROR)` —
exit code **4** — naming the URL and how to start it.  **Where** the probe
fires depends on the run shape: a serial run probes in the session fixture
`env_config`; a parallel run (`-n`) probes on the **controller** in
`pytest_sessionstart`, before any worker starts.

**Why.**  Without it, a run against a stopped app dies one test at a time on
`net::ERR_CONNECTION_REFUSED`: dozens of red tests that read like a framework
fault rather than "the app is not up".  The check used to live in a PowerShell
launcher, which meant CI, the IDE and every non-Windows user went without it;
moving it into `env_config` gave it to every entry point.

**Two behaviours are load-bearing and easy to get wrong.**

- **Any HTTP status means UP** — including 401/403/404.  A corporate SUT may
  legitimately refuse an unauthenticated `GET /`, and that still proves a
  server is listening.  Treating a 401 as "down" would block exactly the SSO
  targets [§34](#34-three-mutually-exclusive-authentication-mechanisms-all-off-by-default)
  exists to support.  Only a transport-level failure means down.  A server that
  ends the TLS handshake is up as well: it wants a client certificate, which
  this probe does not have and the browser does.  (A tunnel whose application is
  down looks the same; the run goes on and the warning names both causes.)
- **The patience mirrors the browser**: the limit is the page-load tier
  (`FW_PAGE_LOAD_TIMEOUT`).  It used to be a fixed 3 s, which refused to start
  against an app that needed 5 s for its first answer.
- **The TLS posture mirrors the browser**, not `urlopen`'s stricter default —
  see [§30](#30-fw_ignore_https_errors--tls-error-tolerance-in-the-context-options-and-the-sut-probe).
  A probe stricter than the thing whose reachability it reports is a false
  negative by construction.

**Why `-n` needed a second entry point.**  `pytest.exit` is only safe where
pytest owns the process.  Reached through `env_config` it runs inside an xdist
**worker**, which kills that process while an item is still marked running; the
controller then dies on xdist's `assert not crashitem`, and the run ends with
**exit 3 and 39 lines of `INTERNALERROR`** — the pre-flight's one readable line
never printed at all.  Measured: serial gave exit 4 and the message; `-n 2`
gave exit 3, zero occurrences of the message, and the wall of internal
traceback.  So the exit-4 guarantee above held for SERIAL runs only, and the
shape it failed on was `-m "not destructive" -n auto` — phase 2 of the
two-phase CI in
[§9](#9-destructive--parallel_safe-markers--two-phase-ci), i.e. precisely the
command this repo recommends.

The probe is therefore **hoisted to the controller** for parallel runs:
`pytest_sessionstart` runs it before any worker is spawned, gated by
`preflight_runs_on_controller`, which answers no for a serial run and
otherwise defers to `environment_is_required` — no inside a worker
(`config.workerinput`), for a listing run (`--collect-only`, `--setup-plan`,
`--fixtures`, `--fixtures-per-test`) and for a browser-free selection.  The serial path is unchanged — `env_config`
still probes — because there is nothing to hoist there.

**Why it never fires for `-m framework`.**  The browser-free suite does not
request `env_config`, so the framework's own tests need no SUT — which is what
makes them runnable on a machine that has never started the mock app.  The
controller hoist runs *before* any fixture, so it cannot inherit that
protection and derives it instead: `preflight_runs_on_controller` returns
`environment_is_required(config)`, which is False for a browser-free selection
and for every listing run — a re-listed copy of those exemptions drifted once,
leaving out `--setup-plan`.

That helper is deliberately **not** `framework_tests_explicitly_requested`, which
looks like the obvious one to reuse and is the wrong question: it answers "are the
framework tests INCLUDED" with a substring test.  Reused here it inverted every
fail-fast for ordinary command lines — measured, `-m "not framework"` (which
selects ONLY e2e tests) disabled both the SUT pre-flight and the environment gate,
and `pytest tests/unit tests/e2e/...` did the same.  `selection_is_browser_free`
asks the narrower question instead — can this command line be *proven* to select
no browser test — and defaults to False, so being wrong merely restores the old
slower diagnostics rather than re-opening the cascade these gates exist to
prevent.

**The same door, one step deeper: a loadable but UNUSABLE entry.**  Finding the
`--env` key proves the file parses and the name exists — nothing more.  The
entry's shape is `Environment.from_dict`'s job (required keys, non-empty values,
an http(s) `APP_URL`, a well-formed `USER_EMAIL`), and that had exactly one
call site: the session-scoped `env` fixture, which runs *after* this gate, after
the SUT probe and after the browser launched.  So the shape error came back as
the very cascade the paragraph below abolishes for the unloadable case —
measured, one missing `USER_NAME` over six tests gave **"6 errors, 6 rerun"** and
exit 1, versus one line and exit 4 now that `pytest_sessionstart` builds the
`Environment` itself.

Two details that are easy to get wrong when touching it.  `USER_PASSWORD` is
defaulted rather than demanded: it is injected later by `env_config` from
`TEST_PASSWORD`, so requiring it of the raw JSON would reject every correctly
written `environments.json` (`from_dict` wants the key present but tolerates it
empty, which is what the `{"USER_PASSWORD": "", **env}` spread buys).  And the
gate must run BEFORE `assert_sut_is_up`, not after: a scheme-less `APP_URL`
otherwise reaches the probe first and is reported as "SUT is not answering …
Start it first", sending the reader to restart a server that is already running.

**The same door, one step earlier: an unloadable environment.**  A bad `--env`,
a malformed `environments.json` or a missing config file produced the identical
cascade by a different route.  `pytest_collection_modifyitems` already called
`load_environment` to decide version deselection and discarded the failure, so
the diagnosis arrived at fixture setup instead — once per test, doubled by
`--reruns=1`.  Measured: `--env=nonexistent` over five tests gave **"5 errors,
5 rerun"**, ten tracebacks for one typo.  `pytest_sessionstart` now loads the
environment on the controller first and raises a single `pytest.UsageError`
(exit **4**, same code, same reasoning), gated by `environment_is_required` —
which answers no inside a worker (the controller already answered), for a
listing run (`--collect-only`, `--setup-plan`, `--fixtures`,
`--fixtures-per-test`), and for a browser-free selection (`-m framework`, or a
`tests/unit/` path).  That last exemption carries the same promise as
[§33](#33-the-guard--unit-test-suite-as-enforced-invariants): the framework's
own suite needs no app, no credentials and no config, so it must still run on a
fresh clone that has never created `environments.json`.  Measured:
`-m framework --env=nonexistent` runs the browser-free suite in full.

That gate is answered from the COMMAND LINE, not from the collected items, and
the two rejected placements are worth recording because both were measured:
- In `pytest_collection_modifyitems` the item-level answer is not available yet
  — that hook runs BEFORE pytest's own `-k`/`-m` deselection, so `kept` still
  held the e2e tests under `pytest -m framework` and the browser-free run died
  on a config it never reads (the same ordering trap documented for the
  naive-parallel guard in
  [§9](#9-destructive--parallel_safe-markers--two-phase-ci)).
- In `pytest_collection_finish` the ordering is right but the process is wrong:
  xdist runs it in the WORKERS, and raising there reproduced exit 3 plus 39
  `INTERNALERROR` lines — the exact failure this section's main rule removes.

**Pinned by** `tests/conftest.py::assert_sut_is_up`,
`tests/conftest.py::preflight_runs_on_controller`,
`tests/conftest.py::selection_is_browser_free`,
`tests/conftest.py::environment_is_required`,
`tests/conftest.py::pytest_sessionstart`,
`config/env_model.py::Environment.from_dict`,
`tests/unit/test_sut_preflight_units.py` (`TestAssertSutIsUp`,
`TestPreflightTlsMirrorsTheBrowser`, `TestPreflightRunsOnController`,
`TestEnvironmentIsRequired`, `TestEnvironmentShapeIsGated`).

---

## 36. A run that executes nothing must not exit 0

**Rule.**  If a session COLLECTED tests and EXECUTED none — every one skipped —
`pytest_sessionfinish` overrides pytest's exit **0** with **4**
(`USAGE_ERROR`) and logs the count plus the skip reasons that actually fired
(the first eight, then "… and N more"), falling back to the usual cause —
`TEST_PASSWORD` — only when no skip carried a message.

**Why.**  The credential gate lives in the session-scoped `env_config` fixture,
so with `TEST_PASSWORD` unset every e2e test skips and pytest reports success:
measured, `6 skipped` and exit code **0**.  On CI a secret that was renamed,
rotated, or scoped away from a fork therefore produces a **green build that ran
nothing**, which no dashboard reading the exit code can distinguish from a real
pass — the most expensive failure mode a suite has, because it is invisible for
as long as nobody looks.

This is the framework's third door on the same hazard, and the other two settle
the design.  [§35](#35-sut-pre-flight--one-readable-line-instead-of-a-cascade)
exits 4 rather than let a stopped app cascade; the framework tests are
**deselected** rather than skipped
([§33](#33-the-guard--unit-test-suite-as-enforced-invariants)) precisely so they
cannot show green unexecuted.  Both say the same thing: a run that did not do
what you asked must not look like one that did.  Leaving the third case to CI
discipline ("check the secret in a step before pytest") is the
documented-but-unenforced shape this register exists to refuse.

**Deliberately keyed on the OUTCOME, not the cause.**  The predicate asks "were
tests collected and none run?", not "did the credential gate fire?".  A narrower
check would pass a forced `-m v2 --env=shopmock_v1`, where the `v2_env` gate
skips every item for an unrelated reason and the run is just as vacuous.

**The exemptions, each load-bearing.**  Deliberately not counted in the
heading: this list has been enumerated wrongly twice, once when it grew to
`--setup-only` and again when it grew to `--fixtures`.  A number here is a
fact that has to be maintained in lockstep with a predicate two files away,
and it never was.  `tests/conftest.py::_is_vacuous_run` carries the same
refusal for the same reason.

- **An already-failing run is left alone** — there is nothing to escalate, and
  overwriting `INTERNAL_ERROR` with `USAGE_ERROR` would hide the worse outcome.
- **`--collect-only` executes nothing by design.**  Without this exemption the
  documented collection commands would all start failing.
- **An empty selection keeps pytest's own exit 5** (`NO_TESTS_COLLECTED`).
  Claiming it here would relabel a well-understood outcome.
- **`--setup-only` / `--setup-plan` list the fixture graph and never reach the
  call phase.**  Measured: without this a perfectly successful listing exits 4.
  They are the standard tool for debugging fixtures, so breaking them to catch a
  vacuous run would trade a real workflow for a false alarm.  `--setup-plan`
  implies `setuponly`, so one check covers both.
- **`--fixtures` / `--fixtures-per-test` only PRINT the fixture graph** —
  the same shape as `--collect-only`, which was exempt from the start while
  these two were not.  Measured before the fix: with a bogus `--env` both
  exited 4 and printed no listing at all, and this guard piled on with its
  "collected but NONE executed" error, which pytest's listing path then
  discarded anyway.  Read from `option.showfixtures` /
  `option.show_fixtures_per_test` via `getattr(..., False)`, because the
  attributes are absent on a stub config.

(The worker check alongside them is a role gate, not an exemption: only the
controller decides the session's exit code.)

**The same goes for a run that lost only SOME tests to a missing password.**  With
`TEST_ADMIN_PASSWORD` missing the customer tests pass, about a third of the v2
tests skip, and plain pytest calls that green.  With `TEST_PASSWORD` missing one
API or framework test in the same run is enough for the same green.
`_missing_passwords` turns both into exit 4.  It looks for the sentence
`TEST_…PASSWORD environment variable is not set` in the skip reasons, so a fixture
for a role a project adds is covered when it skips with the same words.  A run
without those tests is a legitimate choice, but it is made by selection
(`-m "not admin"`, a marker added to every test that reaches
`require_admin_credentials`; `-m "not e2e"`), not by a variable somebody forgot.
An environment that declares no `ADMIN_EMAIL` says there is no admin, and stays
at 0.

**Why `USAGE_ERROR` and not `TESTS_FAILED`.**  Nothing failed; the run was
started wrong.  Sharing the code with §35 gives CI a clean split: **4** means
"you invoked this wrong", **1** means "the SUT is broken".

**Mechanism.**  `pytest_runtest_logreport` sets a module flag when any report
carries `when == "call"` — the phase that exists only for tests which survived
setup, so a fixture-level skip never produces one.  Under xdist the workers'
reports are forwarded to the CONTROLLER, which is where the exit status is
decided, so one counter covers both run shapes; verified by measurement, not by
inference (all-skipped gives 4 serially **and** under `-n 2`).  The flag resets
in `pytest_sessionstart` so an in-process rerun (PyCharm "rerun failed") cannot
inherit a stale `True`.

**The message names the gate that fired, not the usual suspect.**  The same hook
collects every distinct setup-phase `pytest.skip(...)` message (reset alongside
the flag), and the exit-4 error lists them — the first `_SKIP_REASONS_CAP`, then
a count of the rest, so a long list neither floods the log nor silently loses a
reason.  An `xfail(run=False)` reaches the hook as a setup "skip" too; it is
named by its reason, never by the traceback its report carries.
Without that it could only guess, and it always guessed `TEST_PASSWORD` — a run
skipped for an unrelated reason (a missing admin password, a forced `-m v2` on a
v1 environment) sent the reader after the wrong variable.  The `TEST_PASSWORD`
line remains as the fallback when no skip carried a message.

**Pinned by** `tests/conftest.py::_is_vacuous_run`,
`tests/conftest.py::pytest_runtest_logreport`,
`tests/conftest.py::pytest_sessionfinish`,
`tests/unit/test_vacuous_run_guard_units.py`.

---

## 37. Driving pytest-playwright's recorder by hand for a persistent profile

**Rule.**  On the `FW_USE_BROWSER_PROFILE` path the `context` fixture calls
pytest-playwright's own `ArtifactsRecorder` directly, and copies the video out
itself.  Trace, video and native screenshot land in the same folder, under the
same names and the same `--tracing` / `--video` / `--screenshot` flags as a run
without the profile.

**Why not just let the plugin do it.**  It cannot see this context.  The plugin
wires recording inside its `new_context()`, and
[§34](#34-three-mutually-exclusive-authentication-mechanisms-all-off-by-default)'s
profile path builds its own via `launch_persistent_context`.  Previously that
meant NO Playwright artefacts at all here — precisely on the runs that need them
most, since a profile is what you reach for against an SSO SUT you cannot easily
re-drive by hand.

**Why not re-implement the policy instead.**  The keep-or-delete rules,
the per-test folder naming and the retain-on-failure decision would become a
second source of truth, drifting from the plugin on every bump.  Driving the
plugin's recorder keeps one.

**Video is the exception, and the reason is structural.**
`launch_persistent_context` has no separate `Browser` object, so closing the
context ends the browser PROCESS — and the video is only finalised at that
moment, leaving `Video.save_as` no connection to fetch it over.  It raises
`TargetClosedError`, which the plugin swallows in its "silent catch empty videos"
branch, so the artefact used to vanish without a word.  `video.path()` DOES
answer while the page is alive, so the name is resolved up front and the finished
file copied off disk afterwards — for EVERY page the context holds, not just the
first.  One page yields `video.webm`, several yield `video-1.webm` … , matching
how pytest-playwright names them, so a report reads identically whether or not
the profile was in use.  That also removes the guesswork about which `.webm` is
ours: a restored profile tab records a stub of its own, and the stubs are
deleted rather than left to look like missing evidence.

**Teardown order is load-bearing, and got this wrong once.**
`on_will_close_browser_context` begins with `tracing.stop()`, which RAISES when
the context is already gone (a browser crash, an OOM kill in a container).  Left
unguarded it skipped `ctx.close()` entirely — measured: a leaked browser process,
a held profile lock that poisons every later test in that worker, and a teardown
ERROR pointing at `conftest.py`, so the report blamed the framework rather than
the SUT.  The recorder call is therefore wrapped, with `ctx.close()` in a nested
`finally`; the preparation block between the launch and the yield is likewise
guarded by `except BaseException: ctx.close(); raise`.

**The test drives the tab the browser opened.**  `launch_persistent_context`
always brings up a blank tab; opening another for the test and closing the first
made every headed run flash a second tab.  The recorder is armed before anything
else, and both video (`record_video_dir`) and tracing are context-level, so the
pre-existing tab is filmed and traced like any other — only the trace's
`newPage` entry is lost.  A blank tab is preferred over one the profile restored.

**Tabs close before the context, after the recorder.**  Closing a persistent
context with the app still loaded in a tab measured ~31 s on a remote SUT, and
under a second once the tab was closed first — so teardown closes every tab
(each in its own `try`) between `on_will_close_browser_context`, which still
needs the live tab for its failure screenshot, and `ctx.close()`.  One
`Context teardown: trace …s, tabs …s, context …s, video …s` line per test keeps
the next slow close from reading as silence in `test.log`; a close that raised
is marked `close failed …s` there, so its time is not charged to the video
copy that follows.

**The accepted risk, stated precisely.**  `_artifacts_recorder` is
underscore-private surface, which is one reason `pytest-playwright` is held to
the tested minor version.  A *rename* is the benign case: the `context`
fixture requests it by name, so the fixture would simply not resolve and every
browser test would error at setup — loud, immediate, unmissable.  The dangerous
case is **semantic drift**: the names survive but the behaviour moves — the
plugin stops injecting `record_video_dir`, or its recorder stops starting the
trace on a context handed to it.  Nothing would fail; the artefacts would just
stop appearing, which is the silent loss this section exists to end.  Hence a
guard suite that asserts the semantics as well as the symbols where it can (that
the recorder really starts the trace is only seen in a browser run), and the
version limit as the complementary half: the guard detects drift, the limit
prevents it.

**Artefacts under a profile carry a live session** — DOM snapshots of a
signed-in application, cookies and tokens in the trace's network panel, the video
itself.  Against a corporate SSO SUT `reports/` deserves the same handling as
`auth.json` ([§34](#34-three-mutually-exclusive-authentication-mechanisms-all-off-by-default)).
This is a new exposure: before, that path produced nothing.

**Pinned by** `tests/conftest.py::_prepare_persistent_context`,
`tests/conftest.py::_resolve_video_path`,
`tests/conftest.py::_save_persistent_video`,
`tests/unit/test_persistent_artifacts_units.py`,
`tests/unit/test_plugin_artifact_api_units.py`.

---

## 38. Exception width: diagnostics swallow, page and workflow code does not

**Rule.**  The width of a `try/except` follows the ROLE of the code, not the
directory it sits in.  Code whose job is DIAGNOSTIC — the action/locate log, the
screenshot and artefact helpers, the failure hook — may catch broadly and must
never propagate.  Code that carries PRODUCTION behaviour — a page object, a
workflow, a navigator — must name the exact exception it tolerates.

Directory is the wrong axis, and `core/base_page.py::_tag_locator_properties` is
the case that proves it: the locator auto-tag lives in `core/`, yet wraps its two
attribute writes in a bare `except Exception: pass`, because failing to attach a
LOG LABEL must never break the locator the caller asked for.  That is diagnostics
living in the core package, and it is correct.  Judge each catch by what breaks
when it fires, not by where the file is.

The convention was enforced consistently across the codebase and written down
nowhere — so it read as inconsistency rather than as a rule, and the obvious
"clean-up" in either direction breaks something.

**Why the halves differ.**  Diagnostics run *because* something already went
wrong.  A logging wrapper that raises replaces the real failure with its own, and
the reader loses the thing they came for — which is why `named()`, `_selector()` and the
locator auto-tag all swallow and carry on with a degraded label.  (`_label`
itself has no `try`: it only reads what those three already stored.)  Production page code has the opposite duty: it is the only thing standing
between a real defect and a green run.  `BasePage.navigate_to_and_wait` records
the cost of getting this backwards — a broad `except Exception` there relabelled a
crashed browser (`TargetClosedError`) as `Navigation landed on ''`, sending the
reader after a routing bug that did not exist.

**Applying it.**  Widening a `pages/` catch to `Exception` is a defect even when
it makes a test pass; narrowing a diagnostics catch is a defect even though it
looks more precise.  The one case that is neither: an artefact WRITE inside a
pytest hook, which is diagnostics living in production control flow — catch the
IO family (`OSError`) so a full disk cannot fail an otherwise-green session, but
let a `TypeError` from our own signature surface.

**Pinned by** `infrastructure/action_logging.py` (`named`, `_label`,
`_selector`), `core/base_page.py::_tag_locator_properties` (diagnostics in
`core/`, broad on purpose), `core/base_page.py::navigate_to_and_wait`,
`tests/conftest.py::pytest_sessionfinish`,
`tests/unit/test_base_page_units.py::TestNavigateToAndWaitCatchesExactly`,
`tests/unit/test_vacuous_run_guard_units.py::TestVacuousRunWiring`.

---

## 39. Verbose status words, coloured only when pytest itself would

**Rule.**  `pytest_report_teststatus` handles exactly THREE call-phase outcomes
— passed, failed, skipped — returning pytest's own short letters (`.` / `F` /
`s`) and verbose words (`PASSED` / `FAILED` / `SKIPPED`), with ANSI colour added
to the word **only when pytest's own terminal writer reports markup is enabled**.
Every other phase returns `None`, which hands the outcome back to pytest.  So does
a report carrying `wasxfail`: an `xfail` arrives as a call-phase report with
`skipped=True`, and labelled `SKIPPED` a known bug looked like a test that did not
run.  pytest prints its own `XFAIL` / `XPASS` for those.

**Why ask pytest rather than decide.**  The terminal writer has already resolved
`--color=yes/no/auto` and, under `auto`, whether the stream is a TTY.  Deferring
to it means the words follow a redirect to a file or a CI log exactly like the
rest of pytest's output.  Hardcoding the escapes — which this hook did first —
wrote them into `pytest > out.txt` and into `reports/`, where they are invisible
noise rather than colour, and skewed pytest's column arithmetic, because it
measures width in bytes and an escape sequence is bytes that occupy no columns.

**The related singleton accessor.**  `config/settings.py::current_settings()`
returns the installed `Settings` or `None` and never BUILDS one — `get_settings()`
cannot answer *"is one installed?"*, because asking installs it.  The framework-test
isolation fixture has to save and restore the singleton around each test, so it
must distinguish "nothing installed yet" from "an instance is installed" without
creating one as a side effect of looking.

**Pinned by** `tests/conftest.py::pytest_report_teststatus`,
`tests/conftest.py::_markup_enabled`, `config/settings.py::current_settings`,
`tests/unit/test_status_colour_units.py` (the status words + the markup gate),
`tests/unit/test_settings_singleton_restore_units.py` (`current_settings`).

---

## 40. Framework tests leave the Playwright classes pristine

**Rule.**  An autouse fixture snapshots the class dictionaries of
Playwright's `Locator`, `Keyboard` and `Page` — plus
`infrastructure.action_logging._PATCHED` — around every `framework`-marked
test, and puts all four back on the way out.  E2E tests are untouched.

**Why.**  `enable_action_logging`
([§21](#21-optional-action-logging-fw_log_actions)) installs the trail by
**rebinding methods on those imported classes**, and it has no inverse.
That is the right shape for production — one install per session, then the
process exits — but the browser-free suite reaches it too: some tests call
it directly because it is what they are about, and others simply run the
real `settings` fixture body, which calls it as a side effect.  A unit test
that mutates process-global state has not confined the mutation to itself;
it has confined it to the **process**, which is every test that runs after
it.  Measured with `FW_LOG_ACTIONS=false` exported: a browser-free run
still ended with `Locator.click` wrapped and `_PATCHED` True, so the knob
did not mean what it says for anything downstream.

**Restoring the flag matters as much as restoring the methods.**
`enable_action_logging` short-circuits on `_PATCHED`.  Put the classes back
but leave the flag True and the session's own later install returns
immediately having done nothing — clean classes, no wrappers, and the
framework silently produces **no trail at all**.  That is a worse outcome
than the leak this fixture undoes, because a missing trail looks like a
configuration choice rather than a bug.  The two are one invariant, not
two tidyings, so they are saved and restored together.

**Restore, do not assert.**  The fixture never fails a test for having
installed the wrappers.  The tests that install them are entitled to: it is
their subject.  What must not survive them is the mutation, so the contract
is undo, not forbid.

**Put the class DICT back, not the names we happen to know.**  Teardown
deletes every attribute that appeared inside the window and rebinds every
snapshotted one that changed identity.  Restoring a hand-listed set of
method names would be a second copy of the patch set, needing an edit every
time `enable_action_logging` wraps one more method — and silently
incomplete until someone noticed.  Working from the class dictionary undoes
a wrapper added anywhere, including upstream, for free.

*Complements [§33](#33-the-guard--unit-test-suite-as-enforced-invariants);
differs because the fixture there hides the ambient environment a framework
test **reads**, while this one restores the process a framework test
**writes**.*

**Pinned by**
`tests/conftest.py::_framework_tests_leave_playwright_pristine`,
`infrastructure/action_logging.py::enable_action_logging` (`_PATCHED`),
`tests/unit/test_playwright_global_isolation_units.py`.

---

## 41. Report isolation — pytest-html rewrites its own copies

**Rule.**  `tests/conftest.py::_patch_pytest_html_report_isolation`
monkeypatches pytest-html's `HTMLReport.pytest_runtest_logreport` so the
plugin stores `copy.copy(report)` clones instead of the report objects
pytest itself still owns.

**Why.**  The plugin keeps every report it is handed and, at sessionfinish,
rewrites the **last** one per nodeid into a synthetic `call` row:
`_post_process_reports` sets `when = "call"` and a duration summed over
setup + call + teardown.  That object is the **teardown** report — and
pytest's terminal reporter is still holding the very same object in
`terminalreporter.stats`.  `--durations` walks stats, so every test was
listed twice: once for real, and once as a phantom carrying whole-test time
under the `call` label.  Measured: with the plugin loaded a run reported
duplicate nodeids in `--durations`; with `-p no:html`, none.  The HTML
report is unaffected either way, because the plugin only ever reads back
what it stored here — which is exactly what makes handing it clones safe.

**Why a SHALLOW copy is sufficient.**  `_post_process_reports` only
**rebinds** attributes on the object it holds (`outcome` / `when` /
`nodeid` / `longrepr` / `extra` / `duration`).  The containers the two
copies would share — `sections`, `user_properties` — are read, never
mutated in place, so no write of the plugin's can reach pytest's report
through them.  A deep copy would have to walk `longrepr`, an arbitrary
traceback object, on every report of every run, for no gain.

**Both pytest-html patches share one trigger and must be dropped
together.**  This is the **second** monkeypatch of the plugin;
[§20](#20-utf-8-report-write-on-non-utf-8-windows-locales) is the first.
That section's *When to revisit* names only its own patch, which reads as
though the UTF-8 one could be retired on its own.  It cannot, and neither
can this one.  When the pinned pytest-html moves off **3.2.0** — the 4.x
line reworked the reporter — re-check **both** against the new internals
and remove them as a pair.  A lone survivor is a patch against a layout
nobody re-verified, which is the same hazard in a quieter form.  Both are
wrapped in `try/except` around the import for the same reason: a plugin
that is absent or restructured degrades to unpatched, never to a collection
error.

**Its guard drives the hook rather than reading the plugin back.**
`tests/unit/test_report_isolation_units.py` hands the **registered** hook a
sentinel report and asserts that what the plugin kept is not the object it
was given.  Reading back what the plugin stored for the test's own nodeid
is the more end-to-end-looking shape, and it cannot work:
pytest-rerunfailures owns `pytest_runtest_protocol` and buffers an item's
reports until it has decided whether to retry
([§16](#16---reruns1-policy-not-0-not-3)), so during a test's own `call`
phase the plugin has been handed nothing yet — `html.reports[nodeid]` is
`[]`.  That version failed on every first attempt and passed only on the
rerun, off the previous attempt's leftovers: a green bought with its own
red, asserting against a report from a run that was already over.  The
sentinel is popped in a `finally`, because `_post_process_reports` walks
`reports` at sessionfinish and would otherwise build a row out of it.

**Pinned by** `tests/conftest.py::_patch_pytest_html_report_isolation`,
`requirements.txt` (pytest-html pin),
`tests/unit/test_report_isolation_units.py`.

---

## 42. A listing run creates no `reports/` directory at all

**Rule.**  `tests/conftest.py::produces_no_report` answers one question —
*can this invocation finish without writing a single artefact?* — for
`--collect-only`, `--setup-plan`, `--fixtures`, `--fixtures-per-test`,
`--markers` and `--help`.
When it says yes, `pytest_configure` skips the `reports/run_<ts>_<env>/` mkdir,
the file log handler and the `--html` path.

**Why.**  A listing runs no test body, so there is no HTML report, no
Allure result, no screenshot and no trail worth keeping — but the run
folder was created for it anyway, and IDE tooling, editor integrations and
ordinary `--collect-only` habits invoke listings constantly.  Measured
before this: **1976 run directories, 943.8 MB, 1254 of them created in a
single day of ordinary work** — and `reports/` is in `.gitignore`, so none
of it ever appeared in `git status` to prompt anyone to look.

One condition, deliberately computed once and reused for three decisions.
The first version skipped only the mkdir, and the `FileHandler` a few lines
below then opened `run_<ts>_<env>/test.log` inside a directory that no longer
existed: `pytest tests/e2e --collect-only` died with an `INTERNALERROR`
`FileNotFoundError`.  The `htmlpath` default is left unset for the same
reason — `pytest.ini` sets no `--html`, so nothing is written and the
folder is not recreated behind the skip.

**Nothing is deleted here, now or ever.**  The stance is *decline to create
empty evidence*, not *garbage-collect old evidence*.  Existing run folders
hold traces and videos of failures that in the general case cannot be
reproduced, and a framework that prunes them on a schedule or a size
threshold will eventually delete the one run somebody needed.  `RUNNING.md`
documents both the growth and the cleanup command, so the decision to
discard stays with the person who owns the disk.

**Why this list is not the vacuous-run guard's list.**  `--setup-only` is
the flag the two predicates disagree about, and both are right:

- [§36](#36-a-run-that-executes-nothing-must-not-exit-0)'s `_is_vacuous_run`
  **exempts** it.  It walks the fixture graph and deliberately never reaches
  the call phase, so no report ever carries `when == "call"`; without the
  exemption a perfectly successful listing would exit **4**.
- `produces_no_report` **excludes** it — that is, `--setup-only` still gets
  its run folder.  It really does execute fixture setup, which is real work
  with a `test.log` worth keeping, so it is not artefact-free at all.

The lesson is that "listing-like" is not one property.  *Executes no call
phase* and *writes no artefact* look like the same predicate and separate
on exactly this flag.  A third gate, `environment_is_required`, splits the
same pair a third way again: `--setup-plan` only prints the plan, while
`--setup-only` runs the setup where `env_config` needs the environment, so
that one exempts `--setup-plan` alone.  A fourth,
`should_warn_about_unloadable_environment`, splits the same flags a fourth
way: it takes the listing runs `environment_is_required` lets through and
subtracts two more — an xdist worker (the controller already answered) and a
browser-free selection (which expects no environment at all) — so
`--collect-only --env=typo` gets one warning line instead of a silence that
reads as approval, while `-m framework` stays quiet.  It is DERIVED from `environment_is_required`
rather than re-listing the flags, because the version that re-listed them
called `--setup-only` a valid listing.  Four predicates, four questions —
and the register's standing warning applies: each has been wrong at least
once, always by copying a sibling's list instead of re-deriving it from its
own question.

**The `None` Allure dir had to be guarded at both writes.**
`pytest_configure` stashes `None` for a listing precisely so nothing is
written, but `attach_allure_environment` falls back to
`settings.allure_results_dir` when handed `None` — which turned *write
nothing* back into *mkdir plus a degraded `environment.properties`* (no
URL, no Version, import-time-default browser and timeout).  Every listing
therefore recreated the very folder this section exists to suppress.
`pytest_sessionfinish` now tests `and allure_dir` at **both** artefact
writes; the `categories.json` copy beside it was already guarded, and one
guard on a two-write block only ever looked complete.

**Pinned by** `tests/conftest.py::produces_no_report`,
`tests/conftest.py::pytest_configure` (mkdir / file handler / `htmlpath`
skips), `tests/conftest.py::pytest_sessionfinish` (`and allure_dir` on both
writes),
`tests/unit/test_vacuous_run_guard_units.py::TestVacuousRunWiring::test_no_allure_dir_means_no_write_at_all`.

---

## 43. A set-but-empty boolean knob is UNSET, not OFF

**Rule.**  `config/settings.py::Settings._empty_boolean_gate_is_unset` — a
`mode="before"` model validator — **drops** any `bool`-typed field whose
incoming value is an empty or whitespace-only string, so the field's
**declared default** applies.

**Why.**  The motivating shape is a CI template line:

```yaml
env:
  FW_HEADLESS: ${{ inputs.headless }}
```

With no input supplied the expression renders to nothing and the variable
is exported as the **empty string** — set, but empty.  Pydantic rejects
`""` as an invalid bool (`Input should be a valid boolean`) and the run
dies before a single test is collected, over a knob whose author's whole
intent was to leave it alone.  Worse, the same template with the input
omitted is the normal way to express "use the default", so the failure
arrives on the path of least configuration.

**Why dropped, and not coerced to `False`.**  This validator originally
assigned `False`, on the reasoning that "not configured" means "off, which
is the declared default anyway".  That reasoning holds for the 7 knobs
that default to `False` and is exactly backwards for the **9 that default
to `True`**: `ignore_https_errors`, `log_actions`, `log_locates`,
`log_locate_values`, `allure_read_steps`, `allure_assert_steps`,
`require_authentication_data`, `screenshot_on_failure` and
`report_per_run_dir`.  For those, an empty
template variable did not confirm the default — it **inverted** it, and
silently, because after coercion `FW_LOG_ACTIONS=""` was indistinguishable
from a deliberate `FW_LOG_ACTIONS=false`.

Read that against the very template shape this section exists for.
`FW_SCREENSHOT_ON_FAILURE: ${{ inputs.shots }}` with no input rendered to
`""`, so `screenshot_on_failure` became `False` and the
`pytest_runtest_makereport` hook returned before capturing anything — the
one run that needed a screenshot was the run that had none.
`FW_LOG_ACTIONS: ""` removed the entire action trail that
[§21](#21-optional-action-logging-fw_log_actions) calls the reason a
failing test is diagnosable without re-running it.
`FW_REQUIRE_AUTHENTICATION_DATA: ""` disarmed the credential gate in
`tests/conftest.py::env_config`
([§23](#23-login-less-sut-support-fw_require_authentication_data)), so a
run with no `TEST_PASSWORD` proceeded into the suite instead of producing
the single readable skip that gate exists for.  Nor was the flip confined
to diagnostics: `ignore_https_errors` arriving at the context as `False`
fails every test against a self-signed SUT
([§30](#30-fw_ignore_https_errors--tls-error-tolerance-in-the-context-options-and-the-sut-probe)).
In each case the operator wrote nothing, meant nothing, and got a
behaviour change.

Dropping the key instead of assigning to it removes the whole class:
"unset" now resolves to whatever the field declares, for all 16 knobs
alike, and `FW_HEADLESS=""` still yields `False` — because that is its
default, not because anything was forced.  The cost is a real contract
change for the nine: anyone who wrote `FW_LOG_ACTIONS=""` expecting
silence now gets the trail back and must write `false` to mean false.
That is the intended reading — an empty template variable and a deliberate
`false` are different statements and must not collapse into one.

**A mistyped variable is a different failure, and still loud.**  An unset
templated input does not mean the operator typed something wrong.  A
misspelt name does, and `assert_known_env_vars` sweeps the environment at
conftest import and raises `RuntimeError` naming every `FW_*` key that
matches no `Settings` field — necessary because pydantic-settings silently
**drops** an unknown prefixed key rather than rejecting it, so
`extra="forbid"` ([§8](#8-pydantic-settings-extraforbid)) never sees it.
The pair is deliberate: `FW_HEADLESS=""` starts the run on the declared
default, while `FW_HEDLESS=true` refuses to start at all.  Both answers are
what the operator meant, and neither run proceeds on a value nobody chose.

**Derived from `model_fields`, never a hand-written list.**  The validator
walks `cls.model_fields` and acts on every field whose annotation *is*
`bool`, matching the field name exactly — the env source hands the validator
lower-case names, and popping an upper-case *kwarg* would swallow the very
typo `extra="forbid"` exists to reject:

```python
for name, field in cls.model_fields.items():
    if field.annotation is not bool:
        continue
```

A literal tuple of knob names would be correct on the day it was written
and quietly wrong the day someone adds a boolean — and wrong in the least
visible way, since the gap sits in the newest knob, the one nobody has
exercised through a CI template yet.  Deriving the set means a new `bool`
field is covered the moment it is **declared**, with no second place to
remember.  Same instinct as the sweep above, which builds its `known` set
from `Settings.model_fields` rather than from a list of documented
variables.

**Both halves are pinned.**  `tests/unit/test_auth_mechanisms_units.py::TestEmptyBooleanGates`
is the per-field pin: it parametrises over every `bool` field discovered in
`Settings.model_fields` and requires `Settings(**{field: ""})` to come back on
that field's **declared default**, so a knob added tomorrow is covered the day
it is declared.  `tests/unit/test_settings_knobs_units.py::TestEmptyBooleanIsUnset`
covers what a per-field sweep cannot: the value arriving through a real `FW_*`
environment variable, whitespace rather than `""`, the distinction between `""`
and an explicit `false`, and every `bool` field set empty at once — that last
one asserting the `model_fields` derivation itself rather than restating a
count that would rot.  Both mutations were checked against the whole
browser-free suite: reverting the drop to `data[name] = False` reddens the pins
named above, and detaching the validator reproduces the
`Input should be a valid boolean` collection failure it exists to prevent.

**Pinned by** `config/settings.py::Settings._empty_boolean_gate_is_unset`,
`config/settings.py::assert_known_env_vars`,
`tests/unit/test_auth_mechanisms_units.py::TestEmptyBooleanGates` (every
`bool` field, empty → declared default),
`tests/unit/test_settings_knobs_units.py::TestEmptyBooleanIsUnset` (the
environment-variable and whitespace half), `tests/unit/test_env_sweep_units.py`
(the mistyped-variable half).

---

## 44. Either-branch readiness for list readers

A page that renders **one of two mutually exclusive branches** — a populated
table *or* an empty-state placeholder — cannot be made ready with a `count()`
predicate.  `count()` is a SNAPSHOT, not a wait.  Taken before either branch has
painted, the empty-state marker counts `0`, so `is_empty()` (which is
`self._empty.count() > 0`) answers **False**, the `if self.is_empty(): return []`
guard is skipped as though rows were present — and `.all()` then matches nothing,
so the reader hands back `[]` regardless.  The test asserts against an empty list
and fails somewhere else entirely, with a message about a missing order rather
than about a page that had not finished rendering.

`expect(row).to_be_visible()` is the wrong repair.  The empty branch is a
LEGITIMATE state, so on a genuinely empty list that wait burns the full
assertion tier before failing — turning a correct answer into a timeout.

The idiom is to wait for **whichever branch arrives**:

```python
self._row_any.or_(self._empty).first.wait_for(state="visible")
if self.is_empty():
    return []
return [
    text.strip()
    for text in self._row_any.locator(self._row_number_css).all_inner_texts()
]
```

The column is read in ONE call, not one `inner_text()` per row: the seeded
customer's history grows with every run, and the per-row form measured ~30 s at
300 orders — long enough for the table to change under the reader.

The wait settles the view; the `is_empty()` guard below it then only has to say
WHICH of the two branches rendered — which is a question a snapshot can answer
correctly, once something has painted.  (`WishlistPage` reads
`get_attribute(...)` off its cards rather than an inner text, but is otherwise
identical.  `CatalogPage` deviates further: it defines no `is_empty()` and so
carries no guard — its card locator simply matches nothing on the empty branch,
which reaches the same answer by a different route.  The settle is the part
every one of them shares.)

`Locator.or_` matches either side, `.first` collapses the union to one handle,
and `wait_for` is a real wait with the page's own timeout.  Whichever branch the
server rendered, the reader proceeds the moment it exists — and only then takes
its snapshot.

**A predicate has the same problem and no wait of its own.**  `is_empty()` and
`has_x()` are snapshots, so on a client-rendered page they answer "no" about data
that is still loading, and `assert not page.has_x()` always passes.  The page
template (CONTRIBUTING, section 1) therefore puts the either-branch wait into
`wait_until_loaded()`, as an `expect` (30 s; `wait_for` has the 5 s of an action),
with `.filter(visible=True)` before `.first`: an application may keep the empty
state in the page and only hide it, and `.first` would pick that one.  The
ShopMock pages do not need it: their documents arrive complete.

**Where it is in use** — five readers across four page objects:
`pages/catalog_page.py::get_visible_skus` (`#product-grid` vs `#catalog-empty`),
`pages/orders_page.py::get_visible_order_numbers` (which
`::get_rows` reuses for its own settle),
`pages/admin_orders_page.py::get_visible_order_numbers` and
`::get_visible_customer_emails`, and
`pages/wishlist_page.py::get_visible_skus`.

**The one deliberate exception.**
`pages/admin_users_page.py::get_visible_emails` does NOT settle, because its
page has no empty-state branch to race: the admin user list always carries the
seeded accounts, so there is no second marker to disambiguate against, and its
caller arrives through `AdminNavbar.open_users` (whose `_click_and_load` waits
for the complete document) and asserts `is_page_loaded()` before reading.  Adding
the settle "for symmetry" would hard-code *an admin user list is never empty* —
true of this SUT, and a full assertion-tier timeout inside a getter for an
adopter whose table legitimately is.

That asymmetry had been re-filed as a bug **twice** before this section
existed — the page object's own docstring says so.  This is the register
entry that closes the loop: the convention has one home, and the exception is
argued next to it instead of being rediscovered.

**Complements** [§1](#1-inline-locator-getters-on-the-page-object); differs
because that section is about where a locator is DEFINED, while this one is
about when a reader may TRUST it.  Mirrors the philosophy of
[§4](#4-web-first-navigation-via-wait_for_url--the-path-less-wait_until_loaded-fallback):
a snapshot taken before the page settles is the same defect class as a page
object handed back before its navigation lands.

**The two list MUTATORS are outside this rule, and not yet settled.**
`pages/cart_page.py::clear_all_items` and
`pages/wishlist_page.py::clear_all_items` still take a `count()` snapshot
before iterating.  Two of their four call sites are clean-start fixtures
that run straight after a settled navigation, where the either-branch race
cannot arise; the other two are cleanup finalizers in destructive tests
(`tests/e2e/test_catalog_and_cart.py`, `tests/e2e/test_v2_wishlist.py`),
which run after an arbitrary mid-test failure and therefore carry no such
guarantee.  Those two are the reason this is recorded as an open edge
rather than a decision: the repair, if it is ever needed, is the same
`.or_(...).first.wait_for(state="visible")` preamble the readers above use.

**Pinned by** the five readers listed under *Where it is in use* above, and —
for the exception — `pages/admin_users_page.py::get_visible_emails`.  One list,
deliberately: two copies of the same five names is how one of them goes stale
the day a sixth reader lands.

---
