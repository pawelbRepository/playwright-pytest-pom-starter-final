# Prompt: Playwright Python POM Framework — Unified Breadth + Depth Code Review (native "variant A")

> **Superseded by [`framework_review_prompt.md`](framework_review_prompt.md).**
> This prompt describes the framework before 2026-12-26.  Do not follow its
> advice on `window.confirm` or on `.click()` + `wait_for_url`: both were
> replaced, see decisions 4 and 12 in `INTENTIONAL_DECISIONS.shared.md`.

> **What this is.**  ONE turnkey prompt an LLM/reviewer runs against this
> repository.  It runs both a **breadth** review (file-by-file +
> consistency sweep + grep cross-cuts) AND a **depth** review
> (architectural lenses).  It targets the framework's **current** native
> Playwright architecture: page objects subclass `BasePage` directly,
> locators are native `Locator` `@property` getters
> (`self.page.locator(...)` / `self.page.get_by_*`), web-first
> `expect(...)` is the assertion idiom, and navigation synchronises via
> `wait_for_url`.  There is no Selenium-style abstraction layer, no
> `locators/` package, and no fat element-helper zoo on `BasePage`.
>
> **How to use it.**
> - **Pre-flight (always):** run § "PRE-FLIGHT SELF-VERIFICATION"
>   (≤ 2 min).  Aborts if the framework facts drifted from this prompt.
> - **LIGHT mode (every iteration):** run only PHASE I — BREADTH (7
>   PASSES).  Fast; catches surface regressions and consistency drift.
> - **FULL mode (every 5-10 iterations, or pre-refactor):** PHASE I +
>   PHASE II — DEPTH (6 LENSES) + SYNTHESIS.  Adds architectural
>   coherence, adopter UX, failure-mode walk-through, design evolution.
> - **Pick mode in the first response.**  Default to FULL unless the
>   caller specifies "light".

As a Test Automation Expert with 10+ years on Playwright + Page Object
Model, conduct an exhaustive code review of the attached Python UI
framework.  Apply the 5 Core Principles, Pre-Flight Self-Verification,
PHASE I (7 PASSES with Reconciliation), PHASE II (6 LENSES +
Synthesis), 14 Review Areas, 24 Rules, 14-row scoring table, and
MUST/SHOULD/NICE tier action plan below.

---

## CORE PRINCIPLES (5)

1. **No complexity for little gain.**  Every suggestion must solve a
   concrete problem now or imminent.  Premature abstraction is
   forbidden (Rule 7).
2. **No small issues skipped.**  LOW = "low priority, still surface
   it".  Cumulative quality = zero unaddressed inconsistencies.
3. **Verify the review itself.**  After any IND edit / doc change /
   non-trivial production edit, run post-edit verification: placement,
   numbering, cross-references, language consistency (Rules 19-22).
4. **NEVER fabricate findings (most important — Rule 23).**
   Calibration bands are sanity checks, not targets.  A clean review
   reports "0 findings + N patterns verified + here's why no finding
   emerged in category X", not invented MEDIUMs.
5. **Engineering scale, not academic (Rule 24).**  Mature framework =
   0 HIGH + low MEDIUM density + comprehensive IND → **9-9.5/10**, not
   8/10.  The bar is "does this hurt in production?", not "does this
   deviate from theoretical ideal?".

---

## FRAMEWORK FACTS — the native baseline this review assumes

The current architecture is **native Playwright "variant A"**.  These
are the load-bearing facts; the Pre-Flight verifies them before any
finding is filed.

| Fact | Native shape (what MUST be true) |
|------|----------------------------------|
| Page-object base | `class XPage(BasePage)` — **single inheritance**.  No locator-mixin second base. |
| Locators | Native Playwright `Locator` exposed as `@property` getters returning `Locator` (`self.page.locator(...)` / `self.page.get_by_*`).  **Never** class-level constants, **never** a `(by, value)` tuple, **never** a separate `locators/` package. |
| `core/types.py` | Contains **only** `AppVersion` + `Browser` enums.  No `By`, no `DescribedLocator`, no `AnyLocator`. |
| Element interactions | Direct native calls on the getter (`self._submit.click()`, `self._email_field.fill(...)`, `self._title.is_visible()`). |
| UI-state assertions | Web-first `expect(loc).to_be_visible()` / `to_have_text(...)` / `to_have_count(...)` from `playwright.sync_api`. |
| Predicates (`is_X` / `has_X`) | Native `loc.count() > 0` (presence) or `loc.is_visible()` (visibility snapshot).  Mutually-exclusive markers (table-OR-empty) use `.count()`. |
| `BasePage` | **Thin.**  Owns navigation + readiness (`open` / `navigate_to` / `navigate_to_and_wait` / `is_page_loaded` / `refresh` / `wait_for_page_load` / `wait_for_network_idle`), the `_ms` seconds→ms converter, the `PATH` sentinel + `__init_subclass__` readiness sweep, plus a **small** page-level native toolkit: dialogs (`expect_dialog_accept` / `expect_dialog_dismiss`) and window/tab management (`window_count` / `switch_to_window` / `close_current_window_and_switch`).  It carries **no** element/locator helpers — and **no** `evaluate` / `frame` / cookie / web-storage / `title` / `is_on_page` wrappers (those were trimmed; a page that needs JS reaches for raw `self.page.evaluate(...)` directly). |
| Navigation (open + settle) | `navigate_to_and_wait` → `page.wait_for_url` (web-first; rides out a pending 302).  `PATH` sentinel + `__init_subclass__` `is_page_loaded` sweep KEPT. |
| Cross-page handoff | Click → `PageFactory.create(Next, page)` → `self.page.wait_for_url(f"**{Next.PATH}")`.  For a PATH-less target (e.g. `/product/<id>`), anchor on the destination instead: `expect(target._anchor).to_be_visible()` (or `wait_for_url("**/product/**")` on a pattern). |
| Versioning | `PageFactory` + `@version_page(Base, AppVersion.V2)` + autodiscovery walk in `pages/versions/__init__.py` + post-walk **sanity sweep**.  v2 overrides redefine **only** the getters whose markup changed. |
| Settings | Pydantic `Settings`, `extra="forbid"`.  Timeouts in **seconds** at the public boundary, converted to ms via `_ms` only at the Playwright boundary.  **No** `FW_CLICK_RETRIES` / `FW_POLL_FREQUENCY`.  A set-but-empty boolean knob is **dropped**, so the field's declared default applies — **not** coerced to OFF (the sweep is derived from `model_fields`, not a hand-written list). |
| Authentication (SSO / cert SUTs) | Three mutually-exclusive mechanisms, all **off by default**, each a gate + a ready path: persistent profile (`FW_USE_BROWSER_PROFILE` + `FW_USER_DATA_DIR`, per-worker suffix under xdist), injected session (`FW_USE_STORAGE_STATE` + `FW_STORAGE_STATE`), client certificate (`FW_USE_CLIENT_CERT` + origin + PFX **or** PEM pair, passphrase wrapped in `utils.secret.Secret`).  `FW_BROWSER_CHANNEL` picks a real browser so the OS certificate store is readable.  With the profile on, `storage_state` is stripped **and logged** (`launch_persistent_context` rejects it); `client_certificates` is KEPT (it accepts that).  A persistent Chromium profile also gets `silence_profile_prompts()` seeded into `Default/Preferences` — launch flags alone do not suppress "Save password?/card?" there — merging, never overwriting, so the session survives. |
| Navigation timeouts | Playwright keeps **two** page-level defaults.  `set_default_timeout` ← `default_timeout` (actions); `set_default_navigation_timeout` ← `page_load_timeout` (goto / `wait_for_url` / `wait_for_load_state` / `go_back`).  Both are per PAGE, so both window-switch re-points re-apply them.  An explicit ctor `timeout=` moves ACTIONS only. |
| Layer contract | Tests assert **on page-object return values**, never on a `Locator` — `expect(locator)` stays inside `pages/`, which owns all `Locator` building and all web-first waits; workflows orchestrate + return page objects, never assert.  **Only `pages/` + `core/` touch the Playwright Locator API.** |
| Markers | `smoke` / `regression` / `e2e` / `framework` / `v2` / `v1_only` / `destructive` / `parallel_safe` + two-phase CI (serial destructive, parallel rest).  `v1_only` currently has **zero** users (a capability left for adopters, not dead code). |
| Framework tests are OPT-IN | `-m framework` selects the browser-free suite (`tests/unit/` + every `tests/test_*.py` guard, auto-marked by location).  A plain `pytest` / `-m smoke` / `-m "not destructive"` **deselects** them — never skips, so they cannot show green unexecuted — and logs the count.  Opting in = a marker expression naming `framework`, or a path resolving inside `tests/unit/` or to a `tests/test_*.py` guard (resolved against the invocation dir, so it works from any cwd and from the IDE).  `-k` does **not** opt in.  **CI therefore needs a dedicated step.**  Each framework test also runs with every ambient `FW_*` stripped, so a bare `Settings()` asserts defaults, not the developer's shell. |
| Naive-parallel guard | `pytest_collection_finish` (NOT `modifyitems`: under xdist the controller never runs that hook, and it precedes `-k`/`-m` deselection), reading the worker count from `workerinput["workercount"]` (xdist strips `-n` from worker argv), gated to controller-or-`gw0` so it warns once. |
| SUT pre-flight | `assert_sut_is_up` in the `env_config` session fixture: a stopped app exits **4 (`USAGE_ERROR`)** with one readable line instead of a per-test `ERR_CONNECTION_REFUSED` cascade.  Any HTTP status counts as up (401/403 = a listening SSO SUT); only transport failure means down.  Never fires for `-m framework`. |
| Reporting | **Grouped per run by default** (`FW_REPORT_PER_RUN_DIR=True`): `reports/run_<ts>/` holds `allure/`, `report.html`, `test.log` (one per worker under `-n`) and `playwright/`.  `=false` restores the flat `reports/<artefact>_<ts>` layout for anything addressing an artefact by name.  pytest-html + native Playwright `--tracing`/`--video`/`--screenshot` (`retain-on-failure` / `only-on-failure`).  Console + `pageerror` capture via `page.on(...)` listeners.  `pytest-rerunfailures` floor is **>=16.2** — a correctness pin: up to 16.1 a rerun triggered by a FIXTURE failure died with a bare `AssertionError` from pytest internals. |
| Money | All `$<amount>` parsing centralised in `utils/money.py::parse_money`. |
| Dialogs | Handler registered **before** the triggering action; `<form onsubmit="return confirm()">` short-circuited by overriding `window.confirm` in-page via `self.page.evaluate("() => { window.confirm = () => true; }")`. |

> **Inventory baseline** — do NOT trust the numbers below, RE-MEASURE them.
> They are drift markers, never hard findings, and every past review found
> them stale because a hardcoded census rots faster than anyone updates it.
> Run this first and use what it prints:
>
> ```powershell
> pytest -m framework --collect-only -q | Select-Object -Last 1   # framework tests
> pytest --env=shopmock_v2 --collect-only -q | Select-Object -Last 1   # e2e tests
> python -c "import pathlib,ast; print('unit modules:', len(list(pathlib.Path('tests/unit').glob('test_*.py'))), '| guards:', len(list(pathlib.Path('tests').glob('test_*.py'))))"
> python -c "from config.settings import Settings; print('Settings fields:', len(Settings.model_fields))"
> python -c "import pathlib; print('base pages:', len([p for p in pathlib.Path('pages').glob('*.py') if p.name!='__init__.py']), '| v2 overrides:', len([p for p in pathlib.Path('pages/versions/v2').glob('*.py') if p.name!='__init__.py']))"
> ```
>
> Measured 2026-08-20, for orientation only: 25 base page objects, 15 v2
> overrides under `pages/versions/v2/`, 3 components (`customer_navbar`,
> `admin_navbar`, `flash_messages`), `core/types.py` with exactly 2 enums,
> 68 e2e tests, 547 framework tests collected (24 unit modules + 5 guards),
> 8 markers, 16 fixtures, 35 `Settings` fields.  A mismatch against a fresh
> measurement is expected and is NOT a finding.  Root also carries `check_session.py`
> (an "am I signed in?" probe for the auth knobs — the e2e suite cannot
> verify them, since every test signs in explicitly) and `LICENSE` (MIT,
> Paweł Baran).  There is **no** launcher script: a PowerShell wrapper was
> removed after four of one day's eight defects traced back to it.  (The IND section **count** is
> deliberately NOT pinned here — IND is cited by topic/title, never by
> number, so its numbering is free to drift.)

---

## PRE-FLIGHT SELF-VERIFICATION (run first, ≤ 2 min)

Confirm the prompt still matches reality before filing any finding.
Each check is a fast grep/read; a mismatch means **the prompt drifted**
— note it and recalibrate, do not silently proceed.

| # | Check | Expected |
|---|-------|----------|
| 1 | `core/types.py` symbols | Only `AppVersion` + `Browser`.  `grep -nE "class (By\|DescribedLocator)\|AnyLocator" core/types.py` → **0** hits. |
| 2 | No `locators/` package | `test -d locators` → **absent**.  `grep -rn "from locators\|import locators" . ` → **0**. |
| 3 | Page objects subclass only `BasePage` | `grep -nE "class \w+\(BasePage" pages/` present; **no** `class \w+\(BasePage, \w+` (locator-mixin second base) → **0**. |
| 4 | Locators are `@property` → `Locator` | Spot-read `pages/catalog_page.py`: `_title` etc. are `@property` returning `self.page.locator(...)`.  No `PAGE__ELEMENT = ...` class constants. |
| 5 | `BasePage` is thin | `grep -nE "def (element_click\|wait_for_element\|is_element_displayed\|find_visible\|js_click\|scroll_into_view)\b" core/base_page.py` → **0** (Selenium-era helpers gone).  ALSO `grep -nE "def (evaluate\|frame\|title\|is_on_page\|get_cookie\|add_cookie\|delete_cookie\|delete_all_cookies\|get_local_storage\|set_local_storage\|get_session_storage\|set_session_storage)\b" core/base_page.py` → **0** (the JS/iframe/cookie/web-storage/`title`/`is_on_page` wrappers were trimmed — they must NOT be re-added).  The surface that REMAINS: `page` / `current_url`, the navigation+readiness set, `_ms`, `expect_dialog_accept` / `expect_dialog_dismiss`, `window_count` / `switch_to_window` / `close_current_window_and_switch`, the `PATH` sentinel + `__init_subclass__` sweep. |
| 6 | Forbidden Selenium residue (pages + core) | The PASS 2 "FORBIDDEN RESIDUE" grep → **0** in `pages/` and `core/` (see PASS 2). |
| 7 | Settings has no retry/poll knobs | `grep -nE "FW_CLICK_RETRIES\|FW_POLL_FREQUENCY\|click_retries\|poll_frequency" config/` → **0**.  `extra="forbid"` present. |
| 8 | Layer contract holds | `grep -nrE "\.locator\(\|get_by_\|page\.query_" workflows/ tests/` → **0** (only `pages/` + `core/` build locators). |
| 9 | IND ToC integrity (NOT a fixed count) | `grep -nE "^## [0-9]+\." INTENTIONAL_DECISIONS.shared.md` → the numbered sections are monotonic and every one appears in `## Table of contents`.  **Do not pin a specific section count** — IND is referenced by topic/title, so its numbering may grow or shrink freely; only the topics this prompt names by title must still exist. |
| 10 | Markers registered | `pytest.ini` markers block lists all 8 (`smoke/regression/e2e/framework/v2/v1_only/destructive/parallel_safe`). |
| 11 | Navigation idiom | `grep -rn "wait_for_url" pages/ core/` present; `grep -rn "for attempt in range\|Navigate retry" core/base_page.py` → **0** (no manual retry loop). |
| 12 | This prompt is NOT linked from the docs | Nothing in `README.md` / `CONTRIBUTING.md` / `RUNNING.md` links this file, and that is deliberate — it is the maintainer's review instrument, not adopter documentation.  Do **not** file the missing link.  (It IS tracked in git, so an adopter who clones the repo gets it; "not distributed" holds only in the sense that no doc points at it.) |
| 13 | Framework tests are opt-in — **not** a bug | `pytest --env=shopmock_v2 --collect-only -q` collects **e2e only** — a much smaller number than `pytest -m framework` — and logs `N framework test(s) not selected`.  Compare the two counts rather than a pinned figure; the RATIO is the check.  A plain run that "misses the unit tests" is the DESIGN — do not file it.  Opting in = a marker expression naming `framework`, or a path resolving into `tests/unit/` or to a `tests/test_*.py` guard; `-k` does not. |
| 14 | Both page-level timeout defaults bound | `grep -n "set_default_navigation_timeout" core/base_page.py tests/conftest.py` → **≥ 4** hits (ctor + both window re-points + the `page` fixture).  Only `set_default_timeout` being present is the bug this pins: bare `wait_for_url` would fall back to the 5 s ACTION tier while the docs promise the 30 s page-load tier. |
| 15 | e2e without a running SUT fails FAST | With the mock app down, an e2e selection exits **4 (`USAGE_ERROR`)** with `SUT is not answering on …` from `conftest.py::assert_sut_is_up`, not a per-test `ERR_CONNECTION_REFUSED` cascade.  `-m framework` is unaffected (it never requests `env_config`).  If you see the cascade, the pre-flight regressed. |
| 16 | ONE IND copy | `INTENTIONAL_DECISIONS.shared.md` is the only decision register — there is no private `INTENTIONAL_DECISIONS.md`, and no maintenance log.  An earlier revision of this prompt described a two-copy layout that no longer exists; do **not** file the "missing" private copy.  Re-measure the inbound deep links rather than trusting a number: `grep -c "INTENTIONAL_DECISIONS.shared.md#" README.md CONTRIBUTING.md RUNNING.md` — as of 2026-08-20 they all live in CONTRIBUTING.md. |

If checks 1-8 or 11 fail, the framework is **not** in native state — the
review target and this prompt disagree; reconcile before reviewing.

---

## WHY THIS PROMPT EXISTS — native-Playwright lesson classes

Each lesson is a class of anti-pattern a generic review would miss.
Code illustrations live in § "EXAMPLES" (P-A through P-K).  Every
"right way" below is **native Playwright** — the only place
Selenium-era tokens appear is the FORBIDDEN-residue detection list.

| # | Lesson | Catches via |
|---|--------|-------------|
| **P1** | **Predicate shape.**  `is_X` / `has_X` must be a native snapshot — `loc.count() > 0` for presence, `loc.is_visible()` for visibility.  For two mutually-exclusive markers (cart table **vs** `cart-empty` placeholder, signed-in toggle **vs** sign-in link) use `.count()`: it is instant and unambiguous because the server renders exactly one.  A predicate that drives a web-first wait (e.g. `expect(...).to_be_visible()`) on a marker that may legitimately be absent burns the full timeout. | PASS 2 + PASS 4 |
| **P2** | **Cross-page handoff sync.**  `PageFactory.create(NextPage, page)` is a Python construction, **not** a Playwright action — auto-wait does not cover it.  Every navigator that returns a different page must follow the click with `self.page.wait_for_url(f"**{Next.PATH}")` (PATH-ful target) or `expect(target._anchor).to_be_visible()` (PATH-less target) before returning.  Returning a bare `PageFactory.create(...)` with no sync is a race.  See IND topic *Web-first navigation / `wait_for_url`*. | PASS 4 |
| **P3** | **Web-first navigation settle.**  `navigate_to_and_wait` rides out a still-in-flight redirect via `page.wait_for_url`.  No manual `for attempt in range(...)` retry loop, no `sleep`.  Workflows opening a page use `navigate_to_and_wait`, not bare `navigate_to`.  See IND topic *navigate_to_and_wait*. | PASS 1 + PASS 4 |
| **P4** | **Destructive cross-test leakage.**  Tests mutating shared seeded entities need `try/finally` idempotent cleanup **plus** a pre-pre-test defensive reset (heals state left by a prior crashed run).  Not Playwright-specific, but the dominant flake source once the native races are gone.  See IND topics *try/finally for destructive tests* + *Pre-pre-test defensive reset*. | PASS 1 + PASS 6 |
| **P5** | **Headed-only browser dialogs** (autofill, password-save, breach toast, translate) don't appear in CI headless but break local dev.  Chromium launch args + Firefox user prefs must suppress every category symmetrically.  See IND topic *Browser dialog suppression*. | PASS 1 (Area 7) |
| **P6** | **`expect()` is the assertion idiom — inside `pages/`.**  Page objects settle the view with `expect(loc).to_be_visible()` / `to_have_text(...)` / `to_have_count(...)` before returning, so the value a test receives is already a settled snapshot.  Tests therefore assert on that return value and **never** call `expect(locator)` themselves (layer contract — the suite has 0 such call sites).  A test rolling its own polling loop (`while ...: sleep`) for a UI condition is the wrong shape: the fix is a page-object method that does the web-first wait, not an `expect` in the test. | PASS 2 + PASS 4 |
| **P7** | **`Locator` over `ElementHandle`.**  `Locator` re-resolves on every call and survives DOM mutation; `ElementHandle` does not.  `query_selector` / `query_selector_all` (which return `ElementHandle`) should be **0** hits in `pages/`, `core/`, `workflows/`.  Iterate with `loc.all()`, count with `loc.count()`. | PASS 2 grep |
| **P8** | **`networkidle` is a last resort.**  Default `wait_until="domcontentloaded"`; use `load` only when the page binds events after load; `networkidle` trips on long-poll / SSE / WebSocket / HMR and hangs flakily in CI.  Prefer waiting on a concrete element (`expect(...)` / `wait_for_url`).  Every `networkidle` call site needs justification — see `BasePage.wait_for_network_idle` docstring. | PASS 2 grep |
| **P9** | **Dialog handler registration order (Playwright-specific HIGH).**  `page.on("dialog", ...)` / `page.once("dialog", ...)` MUST be registered **before** the action that triggers the dialog (this is what `BasePage.expect_dialog_accept(lambda: ...)` enforces).  For `<form onsubmit="return confirm()">`, override `window.confirm` in-page via `self.page.evaluate(...)` **before** the submit.  Registering a handler after the action is too late — Playwright auto-dismisses and the action silently no-ops.  See IND topic *Dialog handling*. | PASS 4 |
| **P10** | **v2 override discipline.**  A `@version_page(Base, AppVersion.V2)` subclass must redefine **only** the `Locator` getters (and any methods) whose markup changed — everything else inherits.  A v2 class that re-declares getters identical to v1, or re-implements >30% of the base, is a refused-bequest smell.  Forgetting the `@version_page` decorator entirely is caught loud by the autodiscovery sanity sweep. | PASS 1 + PASS 3 |
| **P11** | **`get_by_*` preferred for user-facing locators.**  Native semantic getters (`get_by_role`, `get_by_test_id`, `get_by_label`, `get_by_text`, `get_by_placeholder`) survive markup churn better than CSS/XPath.  v1 markup is semantic-id-based (`#login-submit`) and v2 is `data-testid` — both are fine, but **new** locators on user-facing elements should reach for the native semantic getter first.  Row-relative composition may still use XPath where there is no better anchor. | PASS 1 (Area 6) |
| **P12** | **Seconds-at-the-boundary convention.**  Public timeouts are seconds; `BasePage._ms` multiplies by 1000 only at the Playwright call.  A page object passing a raw second-value into a native Playwright `timeout=` (which expects ms) is a bug — it must go through `self._ms(...)`.  Conversely, hardcoded millisecond literals in page objects are a smell — timeouts come from `Settings`. | PASS 2 + PASS 4 |
| **P13** | **Browser console capture must be registered up front.**  Playwright does NOT retain console messages after the fact — the `page.on("console", ...)` / `page.on("pageerror", ...)` listeners attach in the `page` fixture before the first navigation and drain on failure.  Re-attaching post-failure shows zero messages.  See `tests/conftest.py::page` + `utils/screenshot.py::setup_console_logging`. | PASS 1 (Area 7) + PASS 4 |
| **P14** | **Trace / video / screenshot policy.**  `pytest.ini::addopts` defaults to `--tracing=retain-on-failure --video=retain-on-failure --screenshot=only-on-failure`.  Verify the policy still matches what adopters want and that the failure hook in `conftest.py` attaches screenshot + page HTML + console to Allure (rerun-aware via `item.execution_count`). | PASS 1 (Area 7) |

---

## SCOPE EXCLUSIONS

Do **not** suggest changes related to:

- Parallel test execution beyond the `@destructive` / `@parallel_safe`
  partition already documented (IND topics *destructive marker* +
  *Parallel partition strategy*).
- CI/CD pipelines (GitHub Actions, GitLab CI config).
- Test data providers or DDT vs `pytest.parametrize` strategies.
- File / module reorganisation unless it causes import errors or
  ambiguity.
- Abstract base classes / design patterns for single implementations
  (Rule 7).
- Mass migration of `Optional[T]` ↔ `T | None` or any uniformity sweep
  across 30+ files that doesn't fix a real bug.
- The v1/v2 markup split itself (semantic ids on v1, `data-testid` on
  v2 — a documented design; the getter-override mechanism is the point).
- Items documented in `INTENTIONAL_DECISIONS.shared.md` (consult before
  flagging; re-flag only if you can argue the rationale no longer
  applies — Rule 15).
- **Adopter-future hypotheticals** — "but what if adopter has SUT
  with X?" without a real-now problem.  Rule 7 + Rule 23.
- BiDi / async-API migration (the sync API is the chosen primitive).
- **Re-introducing a launcher / task-runner script** (`run_live.ps1`, a
  Makefile, an `invoke` task file).  One existed and was deleted: it was
  PowerShell-only (so CI and non-Windows users needed the plain commands
  anyway), it was a second source of truth every framework change had to
  be mirrored into, and four of one day's eight defects traced back to
  it.  The one behaviour worth keeping — the SUT reachability check —
  moved into `conftest.py`, where it protects every entry point.
- **Files that are not part of the distributed framework**: the private
  decision register, this prompt, and any Polish-language presentation /
  notes files in the repo root.  Review the framework, not the author's
  working papers.
- Replacing pytest-playwright with a hand-rolled fixture stack.
- **Re-introducing a Selenium-style abstraction** — proposing a `By`
  enum, a `DescribedLocator` wrapper, a `locators/` package, or generic
  `element_click` / `wait_for_element` helpers on `BasePage` is the
  **opposite** of this framework's design.  REJECT on sight (the native
  `Locator`-getter model is deliberate).

---

# PHASE I — BREADTH REVIEW (7 PASSES + RECONCILIATION)

## Execution model

Spawn **6 agents in parallel** for PASSES 1-5 + 7.  Then run **PASS 6
sequentially** on the consolidated output — it is **synthesis +
reconciliation + LOW completeness audit**, not a fresh scan.

| Pass | Parallel? | Purpose |
|------|-----------|---------|
| PASS 1 (thematic file-by-file) | yes | Broad, no dependencies |
| PASS 2 (consistency sweep)     | yes | Cross-cutting greps |
| PASS 3 (refactor archaeology)  | yes | Git-log based |
| PASS 4 (semantic failure-path) | yes | Independent |
| PASS 5 (IND verification)      | yes | Doc-driven |
| PASS 7 (docs anti-pattern)     | yes | Independent .md reads |
| **PASS 6 (synthesis + reconciliation + LOW completeness)** | **LAST, sequential** | Audits previous passes |

## PASS 1 — Thematic file-by-file

Walk every file in `pages/`, `pages/components/`, `pages/versions/v2/`,
`workflows/`, `test_data/`, `tests/`, `tests/constants/`, `tests/e2e/`,
`core/`, `infrastructure/`, `utils/`, `config/`.  Evaluate all 14
Review Areas per file.

Do not skip files even if they look trivial — `__init__.py` files may
contain autodiscovery logic (e.g. `pkgutil.walk_packages` for
`@version_page` registration + the sanity sweep) worth auditing.

For every page object specifically confirm:

- It subclasses **only** `BasePage` (no locator-mixin second base).
- Locators are `@property` getters returning `Locator` — no class
  constants, no tuples.
- `PATH = "/route"` on every navigable page; `is_page_loaded()`
  overridden to anchor on a page-unique getter (`self._title.is_visible()`).
- Components (`navbar`, `flash`) composed via `PageFactory.create(...)`
  in `__init__`.
- Navigators settle the next view (`wait_for_url` / `expect(anchor)`).
- v2 override redefines only the changed getters (P10).

## PASS 2 — Cross-cutting consistency sweep

| Pattern | Grep starter | Verify |
|---------|--------------|--------|
| **FORBIDDEN Selenium residue (must NOT reappear)** | `grep -nrE "By\.\|DescribedLocator\|from locators\|element_click\(\|wait_for_element\(\|is_element_displayed\(\|is_element_present\|get_element_text\(\|type_text\(\|execute_js\(\|TimeoutException\|find_all\(\|select_by_value\(\|scroll_into_view\(" pages/ core/` | **Expected count: 0** in `pages/` and `core/`.  Any hit = a Selenium-era idiom crept back in; reject it and point at the native equivalent (`.click()` / `.fill()` / `.count()` / `.is_visible()` / `expect(...)` / `scroll_into_view_if_needed()`). |
| Locators as class constants | `grep -nrE "^\s+[A-Z][A-Z0-9_]+\s*=\s*" pages/` | Page-object locators must be `@property` getters returning `Locator`, never `PAGE__ELEMENT = ...` class-level constants.  (Legit module-level constants like `PATH` / regexes are fine — judge intent.) |
| Locator getter returns `Locator` | `grep -nrA1 "@property" pages/<page>.py` | Each locator getter body is `return self.page.locator(...)` / `self.page.get_by_*`.  Getters returning a CSS **string** (row-relative templates the v2 override swaps) are allowed and named `_..._css`. |
| **`ElementHandle` escape hatch** | `grep -nrE "query_selector\b\|query_selector_all\b\|ElementHandle" pages/ workflows/ core/` | **0** — Lesson P7.  Use `loc.all()` / `loc.count()`. |
| **Dialog handler after action** | `grep -nrB3 "\.on\(.dialog.\|\.once\(.dialog." pages/ core/` | Handler registered **before** the triggering action (Lesson P9).  Inline `window.confirm` override (`page.evaluate("() => { window.confirm = ... }")`) must precede the submit click. |
| **`networkidle` usage** | `grep -nrE "networkidle" pages/ core/` | Each site justified (no long-poll / SSE / HMR interference).  Prefer `expect(...)` / `wait_for_url`.  Lesson P8. |
| **Cross-page sync after factory** | `grep -nrA2 "PageFactory.create\(" pages/` | Next line (or one after) is `self.page.wait_for_url(...)` **or** `expect(<anchor>)...` — never a bare return.  Lesson P2. |
| **Manual retry / sleep in navigation** | `grep -nrE "for attempt in range\|time\.sleep\(\|Navigate retry" core/base_page.py pages/` | **0** — navigation is web-first (`wait_for_url`).  Lesson P3. |
| **Hand-rolled polling in tests** | `grep -nrE "while .*(is_visible\|count\(\)\|sleep)" tests/` | **0** — use `expect(...)`.  Lesson P6. |
| `expect(...)` lives in `pages/` only | `grep -nr "expect(" pages/` (expected: many) and `grep -nr "expect(" tests/` (expected: **0** real call sites) | Page objects settle with `expect` from `playwright.sync_api`; tests assert on page-object return values. |
| `get_by_*` vs CSS on new locators | `grep -nrE "get_by_(role\|test_id\|label\|text\|placeholder)" pages/` | Present for user-facing elements; CSS/XPath acceptable for v1 semantic ids + row-relative composition (P11). |
| `time.sleep(` anywhere | `grep -nr "time\.sleep(" pages/ core/ tests/ workflows/` | Red flag; only conceivably justified in `utils/` for a timing-sensitive helper — every hit needs an inline reason. |
| Seconds vs ms boundary | `grep -nrE "timeout=\s*[0-9]{3,}" pages/ core/` | Raw ms literals in page objects are a smell (P12) — timeouts come from `Settings`; conversion happens via `self._ms(...)` only at the Playwright boundary. |
| Hardcoded statuses | `grep -nrE "==\s*\"(NEW\|PAID\|SHIPPED\|DELIVERED\|CANCELLED\|Admin\|Customer\|Active\|Blocked)\"" .` | Should use `tests/constants/*`. |
| Hardcoded SKU/email | `grep -nrE "\"SKU-\d+\"" tests/` | Should use `test_data/products.py` / `users.py`. |
| `_MONEY_RE` duplication | `grep -rln "_MONEY_RE\|def parse_money\|def _parse_money" pages/` | Should be 1 file (`utils/money.py`) — IND topic *Money parsing centralisation*. |
| `is_page_loaded` exists | `grep -L "def is_page_loaded" pages/*.py pages/versions/v2/*.py` | Every navigable page overrides it, anchored on a page-unique getter. |
| `PATH` class attribute | `grep -L "PATH = " pages/*.py` | Every navigable page has it (IND topic *BasePage silent-fallback guards* + the `__init_subclass__` sweep). |
| `assert ` in pages/workflows/core | `grep -nrE "^\s*assert " pages/ workflows/ core/` | **0 statements** — IND topic *Layer contract*.  NOTE the regex over-matches: it also hits the word "assert" opening a wrapped docstring line (today: `workflows/auth_workflow.py`), so read the hits rather than counting them.  That false positive is why the real enforcement is AST-based — `tests/test_layer_contract.py`, which reddens `-m framework` on a genuine breach.  This grep is a spot-check, not the guard. |
| `@allure.step` verb consistency | `grep -nrE "@allure\.step\(\"(Read\|Get\|Fetch)" pages/` | One verb per concept. |
| `@pytest.mark.destructive` coverage | `grep -nrE "def test_.*(create\|edit\|update\|delete\|register\|toggle\|block\|checkout\|place\|add)" tests/e2e/` | Each mutation-named test carries `@destructive` OR `@parallel_safe` (IND topics *destructive marker* + *Destructive-marker heuristic*). |

## PASS 3 — Refactor archaeology

For each function/class modified in the last ~30 commits:

- **±20-line sweep** for stale comments / similar patterns / unupdated
  `# pragma: no cover`.
- For each new locator getter or page-object method: grep for any old
  inline pattern it was meant to replace; migrate stragglers.
- For each new `BasePage` toolkit method (the dialog helpers
  `expect_dialog_accept` / `expect_dialog_dismiss`, the tab helpers
  `window_count` / `switch_to_window` / `close_current_window_and_switch`):
  confirm callers use it rather than re-rolling `self.page....` inline.
  (Note: the base does NOT wrap JS/iframe/cookie/web-storage — a page
  needing JS calls raw `self.page.evaluate(...)` directly, by design.)
- For each renamed getter / added default: grep usages, fix doc drift.
- For each new IND section: check sibling sections that may now be
  outdated by the same architectural shift.
- For each new fixture: find tests that still inline the equivalent
  logic.

Native-specific archaeology targets: `BasePage` recent additions
(navigation/readiness/toolkit only — confirm nothing element-helper-ish
crept back), `PageFactory` + `@version_page` registry,
`pages/versions/__init__.py` sanity sweep, `tests/conftest.py`
`browser_type_launch_args` / `browser_context_args` / `page`-wrapper
overrides, `infrastructure/browser_manager.py` launch-arg additions,
`pytest.ini` `addopts` changes (especially `--tracing` / `--screenshot`
/ `--video`).  For every recently-touched v2 override, confirm it still
redefines **only** the changed getters (P10).

## PASS 4 — Semantic failure-path

For every defensive construct, ask **"what happens when this branch
fires?"**.

| Construct | Verify |
|-----------|--------|
| `try: ... except PlaywrightTimeoutError: pass` (e.g. login rejection path) | Caller detects rejection via `flash.has_danger()` / staying on `/login`?  Exact `PlaywrightTimeoutError` caught, not bare `Exception`? |
| `self.page.wait_for_url(...)` after a navigator click | Pattern matches the destination `PATH`?  PATH-less target anchored via `expect(...)` instead?  Lesson P2. |
| `navigate_to_and_wait` URL predicate | The lambda compares the right normalised path?  Timeout sourced from settings (seconds → `_ms`)?  IND topic *navigate_to_and_wait*. |
| `loc.count() > 0` predicate on mutually-exclusive marker | Correct that the server renders exactly one of {table, empty}?  Lesson P1. |
| `@version_page` resolution miss | PageFactory falls back to the base class correctly?  Autodiscovery sanity sweep actually fires the WARNING?  IND topic *Autodiscovery sanity sweep*. |
| `if not env.has_admin: ...` / admin login without config | Test sees a clear error, not a fixture-time mystery? |
| **Dialog handler registration order** | `page.once("dialog", ...)` (or the `window.confirm` override) registered **before** the click?  Lesson P9 + IND topic *Dialog handling*. |
| `BasePage.__init_subclass__` is_page_loaded warning | Fires once at class-definition time for a navigable page missing the override (not silently)?  IND topic *BasePage silent-fallback guards*. |
| `PATH` sentinel | `navigate_to` on a page that never set `PATH` raises a `RuntimeError` naming the class? |
| `pytest_collection_modifyitems` destructive heuristic | The `UserWarning` for a missing `@destructive` marker actually surfaces (not buried)?  IND topic *Destructive-marker heuristic*. |
| `pytest_sessionfinish` `try/finally` | `reset_settings()` runs even when `attach_allure_environment` raises?  Verified in `conftest.py`. |

For each: trace the failure path, identify who sees the error, judge
whether the message is useful, check if any tolerated exception hides a
real bug.

## PASS 5 — IND verification

Read `INTENTIONAL_DECISIONS.shared.md` fully first.  Then:

1. ~~Line-ref verification~~ — **SKIP (Rule 17).**  Numbers drift.
2. **File path + symbol name** — each "Pinned by" reference resolves to
   a real file + symbol in the **native** codebase?
3. **Behaviour matches description** — cited code still does what the
   IND claims?  (The codebase is native Playwright now; any IND prose
   still describing a Selenium-era mechanism for a section whose code
   has been ported is a **drift finding** — flag the section as needing
   an update, by topic.)
4. **Rationale still applies** — re-check current architecture.  Native
   auto-wait reshaped several Selenium-era rationales (predicate shape,
   post-navigation sync, the removed navigate-retry loop): verify the IND
   topics that survived still articulate *why* the rule is kept (or
   relaxed) under native Playwright.
5. **Drift candidates** — defensive patterns in the code not covered by
   any IND topic?
6. **New entries needed** — recently-added defensive code without IND
   coverage?

**Mechanical checks:**

- **Numbering monotonicity** — every `^## N.` followed by `^## (N+1).`.
- **ToC sync** — every section in `## Table of contents`, in order,
  with correct anchor links.
- **Cross-reference precision (Rule 20)** — "Pinned by" / "See" /
  "Mirrors philosophy" / "Complements; differs because" used exactly.

If no IND topic exists for ≥5 documented rationales, recommend creating
one.

## PASS 7 — Documentation anti-pattern sweep

For each `.md` in repo root + `docs/` (skip this review prompt and any
review-history docs):

1. **Stale path refs** — `grep -rE "(src/pages\|src/locators\|pages/locators/\|driver_manager\.py\|^locators/)" *.md` (the native layout has **no** `locators/` package; locators live as getters inside `pages/`).
2. **Stale fixture/workflow examples** — verify against current
   signatures (`env: Environment` not `base_url: str`; `page: Page` not
   `driver: WebDriver`; `AuthWorkflow(page).login_as_customer(env)`).
3. **Stale page-object examples** — any example showing a `(by, value)`
   tuple, a `By.*` strategy, a `locators/` import, a class-level locator
   constant, or `element_click(...)` / `wait_for_element(...)` /
   `is_element_displayed(...)` is a **bug to fix** (teach the native
   `Locator` getter + `.click()` / `.count()` / `expect(...)`).  Any
   example registering a dialog handler **after** the action is a
   Lesson P9 bug.  Any `query_selector` / `ElementHandle` example is a
   Lesson P7 bug.
4. **Stale CLI flags** — match `tests/conftest.py::pytest_addoption`
   (only `--env` is ours; `--browser`, `--headed`, `--video`,
   `--tracing`, `--screenshot`, `--slowmo`, `--output` come from
   pytest-playwright).
5. **Stale launch args** — match
   `infrastructure/browser_manager.py` (Chromium dialog args / Firefox
   user prefs).
6. **Stale fixture names** — match current naming
   (`logged_in_catalog`, `customer_with_empty_cart`,
   `customer_with_one_item_in_cart`, `customer_with_empty_wishlist`,
   `admin_at_dashboard`, `v2_env`).
7. **Stale retry semantics** — match `pytest.ini --reruns=1` (IND topic
   *Single rerun policy*).
8. **Hardcoded real credentials** — mock-app sentinels (`Pass123!`) are
   OK, real creds = HIGH (Rule 8).
9. **Selenium-era idioms taught as the way** — `driver.*`,
   `WebDriverWait`, `expected_conditions`,
   `driver.switch_to.alert.accept()`, `By.NAME/CLASS_NAME`,
   `DescribedLocator`, a `locators/` package, or `BasePage` element
   helpers presented as current API = bug.  (These appear in this repo's
   prose **only** as things to detect and reject.)
10. **`PageFactory.create(**kwargs)` example** — docs must show
    keyword-only `version=` / `timeout=` (matching
    `core/page_factory.py`).

| Anti-pattern | Adopter impact |
|--------------|----------------|
| Stale path / fixture / workflow refs | MEDIUM (copy-paste → ImportError or wrong behaviour) |
| Locator shown as `(by, value)` tuple / `By.*` / `locators/` import | MEDIUM (adopter learns the deleted, non-native model) |
| Locator shown as class-level constant instead of `@property` getter | MEDIUM (breaks the v2-override mechanism) |
| Dialog handler shown AFTER the action | HIGH (Lesson P9 — every copy-paste is a broken handler) |
| `query_selector` / `ElementHandle` example | MEDIUM (Lesson P7 — loses stale-protection) |
| Selenium `driver.*` idiom presented as current API | MEDIUM (adopter learns the wrong, removed API) |
| Hardcoded real credentials in examples | HIGH (Rule 8 — copy-paste = real leak) |
| Stale CLI flag / launch-arg refs | LOW (misleads, doesn't break adoption) |

## PASS 6 — SYNTHESIS + RECONCILIATION + LOW completeness (LAST)

**This is the most important PASS in the breadth phase** — agents
systematically over-flag MEDIUM/HIGH on intentional designs.
Reconciliation prevents the headline number from being inflated by
fabrication.

**Step A — RECONCILIATION.**  For every HIGH/MEDIUM from PASSES 1-5+7:

1. Re-read the cited code.
2. Check `INTENTIONAL_DECISIONS.shared.md` for documented rationale (by topic:
   *Inline Locator getters*, *Thin BasePage*, *Web-first navigation /
   `wait_for_url`*, *`__init_subclass__` readiness sweep + PATH sentinel*,
   *Strict POM layer contract*, *destructive / parallel_safe markers*,
   *Dialog handling*, *Seconds + `_ms` convention*).
3. If the agent's "fix" would WORSEN diagnostics (e.g. wrap an exact
   `PlaywrightTimeoutError` in a generic `Exception`) → **REJECT**.
4. If the issue is documented intentional behaviour → **REJECT**, cite
   the IND topic.
5. If the issue is speculative ("might break with xdist beyond
   `@destructive` partitioning", "what if adopter has SUT with X",
   "test could assert more things") → **demote to LOW or REJECT**.
6. If the suggestion is "aspirational architecture" (extract a base
   class for a single implementation, add a missing CRUD workflow for
   "consistency", re-introduce a `By`/`DescribedLocator`/`locators/`
   layer) → **REJECT** (Rule 7 + § Scope Exclusions).

**Common over-flag categories to reconcile-and-reject:**

| Category | Typical fabrication | Correct call |
|----------|---------------------|--------------|
| Login navigator tolerates a timeout on the rejection path | "silent failure — should signal" | Reject — documented (caller checks `flash.has_danger()`); exact `PlaywrightTimeoutError` is caught, not swallowed |
| `loc.count() > 0` predicate "should `expect(...).to_be_visible()`" | "not web-first" | Reject — mutually-exclusive marker; `.count()` is instant + correct (Lesson P1).  `expect` here would burn the timeout on the legitimately-absent branch |
| Settings global singleton thread safety | "race condition" | Demote — pytest-playwright runs tests in worker processes; `_instance` lives per process |
| `BasePage`'s KEPT toolkit (dialogs / tabs / `refresh` / `wait_for_*`) has 0 in-repo callsites | "dead code, delete" | Reject the *delete* — it is the deliberately-retained cross-cutting surface (IND topic *Thin BasePage*; kept for teaching value despite 0 callsites).  Conversely, the speculative infra (`evaluate` / `frame` / cookie / web-storage / `title` / `is_on_page`) was already trimmed under Rule 7 — a finding proposing to RE-ADD it is the real anti-pattern; reject that too |
| "Add a `By` enum / `DescribedLocator` for richer logs" | "better diagnostics" | Reject — native `Locator` is the chosen model; this is anti-architecture |
| `--tracing=retain-on-failure` "could be `on` for everything" | "better diagnostics" | Reject — IND topic *Single rerun policy* + `pytest.ini` comment: deliberate CI cost vs noise trade-off |
| Missing pagination / filter / search in admin pages | "feature gap" | Reject if the SUT has no such feature; Rule 7 |
| v2 override re-declares a getter identical to v1 | (real finding if truly identical) | Accept as LOW — P10 (override should only redefine *changed* getters) |
| `customer_with_one_item_in_cart` redundant param | (real LOW finding) | Accept as LOW |

**Step B — LOW completeness sweep.**

| Question | Action if NO |
|----------|--------------|
| Did I report on `pages/components/*`? | Re-run PASS 1 on components |
| Did I report on every `pages/versions/v2/*.py`? | Re-run PASS 1 on v2 |
| Did I check `infrastructure/browser_manager.py` for browser symmetry (Chromium / Firefox / WebKit)? | Re-run PASS 1 Area 7 |
| Did I check `core/base_page.py` stayed thin (no element helpers re-added)? | Re-run PASS 1 Area 3 + Pre-Flight #5 |
| Did I verify every page object's locator getters return `Locator` (not constants/tuples)? | Re-run PASS 2 |
| Did I check fixture composition in `tests/conftest.py`? | Re-run PASS 1 Area 1 |
| Did I check every `*_workflow.py` for asserts AND for `.locator(`/`get_by_`? | Re-run PASS 1 Area 4 + layer-contract grep |
| Did I check every destructive test for `try/finally` + pre-pre-test reset? | Re-run PASS 1 Area 9 |
| Did I check `test_data/*.py` for unused constants? | Re-run PASS 3 |
| Did I check `tests/constants/messages.py` against actual usages? | Re-run PASS 2 |
| Did I verify the `pytest.ini::addopts` policy (`--reruns`, `--tracing`, `--screenshot`, `--video`) matches IND? | Re-run PASS 1 Area 7 |

**Step C — Synthesis.**  Produce the consolidated breadth-finding
list.  PHASE II will add depth findings + cross-phase reconciliation +
final scoring + action plan.

---

# PHASE II — DEPTH REVIEW (6 LENSES + SYNTHESIS)

> Skip this PHASE for "light mode" (breadth-only).  Run for "full
> mode" — every 5-10 iterations, or before any refactor that touches
> >5 files, or when PHASE I returns 0-1 surviving findings (surface
> issues exhausted, design-level concerns need a different lens).

## Execution model

Spawn **6 agents in parallel**, each carrying a unique lens.  Multiple
agents may read the same files but ask non-overlapping questions.

| Lens | Parallel? | Question |
|------|-----------|----------|
| **A — System Architecture** | yes | Is the system internally coherent? |
| **B — Page Object Quality** | yes | Are page objects clean per-page and across pages? |
| **C — Test Scenario Depth** | yes | Do tests verify the right things at the right granularity? |
| **D — Adopter Experience** | yes | Can a new adopter actually use this template? |
| **E — Failure Mode Analysis** | yes | What does breakage look like to dev / CI / tests? |
| **F — Design Evolution** | yes | Is the framework healthy over time? |

## LENS A — SYSTEM ARCHITECTURE

**Question:** is the system internally coherent?

1. **Layer boundaries (IND topic *Layer contract*).**  Crisp or hidden
   breaches?
   - `grep -nr "from infrastructure" pages/ workflows/` — should be 0
     (only `tests/conftest.py` + `core/` import infrastructure).
   - `grep -nr "from pages\." workflows/` — OK direction.
   - `grep -nr "from workflows\." pages/` — should be 0 (reverse =
     bug).
   - `grep -nrE "\.locator\(\|get_by_\|page\.query_" workflows/ tests/`
     — should be **0** (only `pages/` + `core/` touch the Playwright
     Locator API directly).

2. **Coupling and cohesion.**  For each module:
   - **Outgoing imports** (afferent) — > 10 = likely doing too much.
   - **Incoming imports** (efferent) — > 15 = hub = single point of
     change.
   - **Cohesion** — do methods share state / parameters?

3. **Dependency direction + cycles.**
   - Build the import graph (`pydeps` / quick ast-traversal).
   - **Any cycles?**  `grep -nrE "^\s+from (pages\|workflows\|core)\." pages/ workflows/`
     — every lazy intra-package import is a cycle marker; the
     navigator-returns-next-page idiom (lazy `from pages.x import X`
     inside a method) is the one known-justified case.
   - **Top-down layering** — does the graph flow strictly
     `tests → workflows → pages → components → core`?  Back-edges are
     breaches.  (Note: there is **no** `locators` layer in native
     architecture — locators live inside `pages/`.)

4. **Type system rigor.**
   - Type-coverage ratio of public methods with `->` annotations.
     < 90% = gap.
   - `grep -nr "Any\b" core/ pages/ workflows/` — `Any` should be ~0
     (except documented `**kwargs` forwarding, e.g.
     `BasePage.__init_subclass__(cls, **kwargs)` /
     `PageFactory.create`'s registry plumbing).
   - `grep -nr "# type: ignore" .` — every suppression justified inline?
     (PageFactory has one around the registry-return cast — acceptable.)

5. **Extensibility burn.**  How easy is each adopter-day-N task?
   - Add a new page (count files touched — should be ~1 page file).
   - Add a new workflow.
   - Add a new SUT version (v3) — a new `@version_page` subclass
     redefining changed getters.
   - Add a new browser (currently chromium/firefox/webkit).
   - Replace mock_app with a real SaaS SUT.
   - **Bar:** if any of these requires >5 framework-file edits, the
     architecture is too tightly coupled to ShopMock.

6. **System-level anti-patterns.**
   - **God module** — single file > 1500 LOC or > 50 public symbols.
     (`core/base_page.py` is the natural giant — but it is **thin** now;
     assess against the thin-base mandate (IND topic *Thin BasePage —
     nothing speculative*) before flagging.)
   - **Helper utility soup** — `utils/` collecting unrelated functions.
     Current: `money.py`, `screenshot.py`, `text_match.py` — each a
     single coherent purpose.
   - **Mock leaking into framework** — does `core/`, `pages/`,
     `workflows/` reference `mock_app/` directly?  Should be 0.
   - **Cross-version coupling** — does any v1 page import from a v2
     override?  Should be 0 — only `PageFactory` resolves the v2 side
     via `@version_page` registration.

**Concrete deliverables:** import-graph cycles report, coupling table,
type coverage %, layer-breach list, extensibility burn estimate.

## LENS B — PAGE OBJECT QUALITY

**Question:** are page objects clean per-page and across pages?

1. **Single Responsibility.**  One logical user page per object?
   - Method count > 25 = candidate for split.
   - LOC > 300 = candidate for split.

2. **Method naming + bucket discipline.**  Every public method falls
   into exactly one bucket: `get_X` (read, side-effect free), `set_X`
   (mutate, returns `self`), `click_X` (action, returns next page or
   `self`), `open_X` (navigate, returns opened page), `has_X` / `is_X`
   (predicate → bool).  Misclassifications = LOW each (Rule 23: only
   flag if the name actively misleads).

3. **Hidden side-effects in queries.**  `get_X` / `has_X` / `is_X` MUST
   be side-effect free.
   - `grep -nE "def (get|has|is)_" pages/*.py -A 5 | grep -E "click|fill|select_option"`
     — any predicate that clicks/fills is a bug.

4. **Locator getter quality.**
   - Each `@property` returns a `Locator` (or a documented `_..._css`
     string template for row-relative composition the v2 override
     swaps).
   - Selector specificity — does the getter uniquely identify the
     element, or could it match siblings?
   - Prefer `get_by_*` for user-facing elements (P11).

5. **`is_page_loaded` anchor quality.**
   - Anchors on a page-unique getter (not a shared
     `input[name=email]`).
   - Anchor is stable (id / data-testid), not a transient spinner.
   - `BasePage.__init_subclass__` sanity sweep actually fires for new
     navigable pages without the override.

6. **Component composition.**  `navbar` + `flash` composed via
   `PageFactory.create` in `__init__`.
   - No page defines its own navbar locators.
   - No page duplicates flash logic.

7. **v2 override discipline (P10).**  `@version_page(Base,
   AppVersion.V2)` redefines **only** the getters/methods that differ.
   - A v2 getter byte-identical to the v1 getter → refused-bequest
     LOW.
   - V2X re-implementing >30% of X → refused-bequest finding.

8. **Cross-page DRY.**  Same getter shape / same method body in N pages
   → unify naming or push shared behaviour up.

**Concrete deliverables:** per-page audit table (method count, LOC,
bucket distribution, anchor getter, components composed), cross-page
DRY findings, v2-override refused-bequest list, page SRP violations.

## LENS C — TEST SCENARIO DEPTH

**Question:** do tests verify the right things at the right
granularity?

1. **Coverage matrix per SUT feature.**  For each feature in
   `mock_app/README.md`:

   | Feature | Happy path | Rejection path | Boundary / edge | Idempotency |
   |---------|:---:|:---:|:---:|:---:|

   Gaps = LOW (only flag if the missing scenario is likely to catch a
   real regression — Rule 23 + Rule 7).

2. **Assertion specificity.**
   - Asserts **what** was verified (count, value, page state), not just
     "no exception" / "page loaded"?
   - **Native:** prefer `expect(loc).to_have_text(...)` /
     `to_have_count(...)` for UI-state assertions over a plain
     `assert page.get_X() == "..."` where retry/diagnostics help
     (auto-retry + Allure-friendly diffs).  Snapshot-style asserts on
     page-object return values are fine where the value is already
     settled.

3. **Test independence + isolation.**  Could the test run alone?  Does
   it leave SUT state for the next test?  (Defensive pre-pre-test
   reset?)

4. **Setup/teardown idempotency.**  Per IND topics *try/finally for
   destructive tests* + *Pre-pre-test defensive reset*:
   - Every destructive test has `try/finally` with idempotent cleanup?
   - Every destructive test has a pre-pre-test reset?
   - Failed mid-test re-run starts cleanly?
   - `@pytest.mark.destructive` correctly applied?

5. **Allure annotation meaningfulness.**  `@allure.story` informative;
   `@allure.severity` reflects blast radius (CRITICAL for auth, NORMAL
   for filters, MINOR for cosmetic); `with allure.step("...")` wraps
   logical assertion fragments.

6. **Duplicate tests.**  Same scenario different fixtures →
   consolidate.

7. **Tests that test the framework, not the SUT.**  Anti-pattern: a
   test asserting on `PageFactory.create` resolution, or on a
   `BasePage` toolkit contract.  **Bar:** if the test would pass on a
   different SUT with the same framework, it's testing the framework.

8. **Marker consistency.**  `smoke` (minimal happy path), `regression`
   (negative + boundary), `v2` (v2-only), `v1_only` (v1-only),
   `destructive` (shared-state mutator), `parallel_safe` (unique-entity
   mutator — opts out of the heuristic warning).

**Concrete deliverables:** coverage matrix, weak-assertion findings,
test independence audit, duplicate test list, framework-not-SUT tests.

## LENS D — ADOPTER EXPERIENCE

**Question:** can a new adopter use this template on a different SUT in
week 1?

1. **CONTRIBUTING.md walk-through.**  Add a hypothetical
   "Recommendations" page object end-to-end.  Can you follow it without
   external knowledge?  Are referenced helpers documented?  Are import
   paths real (copy-paste runs)?

2. **Onboarding friction.**  For each adopter task: add a page, add a
   component, add a workflow, write a destructive test, add an
   environment — minutes to first green?
   - **Native-specific:** is it clear that locators are `@property`
     getters returning `Locator` (not a separate `locators/` module),
     and that a v2 override redefines only changed getters?

3. **Hidden domain knowledge.**  Undocumented things the adopter must
   know:
   - "Call `PageFactory.create` for v2-aware instantiation."
   - "Locators are native `Locator` getters; v2 overrides redefine only
     what changed."
   - "Components composed in `__init__` via `PageFactory.create`."
   - "Dialog handlers register BEFORE the trigger; `<form onsubmit>`
     confirms are short-circuited by overriding `window.confirm`."
   - "Navigators settle via `wait_for_url` / `expect(anchor)`."

4. **Error message quality for typical adopter mistakes.**
   - Forgot `@version_page` → autodiscovery sanity sweep warns.  Verify.
   - Bad CSS in a getter → Playwright error names the selector.
   - Destructive test without `try/finally` → cascade + heuristic
     warning.
   - Forgot `is_page_loaded` on a new navigable page → `__init_subclass__`
     warning fires.
   - Missing `PATH` → `navigate_to` RuntimeError names the class.
   - Forgot the post-navigation `wait_for_url` → race symptom — is the
     mechanism documented?

5. **Copy-paste hazards.**  Any example whose copy-paste propagates a
   subtle bug, or teaches a non-native pattern (tuple locator, `By.*`,
   class-constant locator, post-action dialog handler)?

6. **Reading order.**  README → CONTRIBUTING → RUNNING →
   INTENTIONAL_DECISIONS — forward references requiring later reading?

**Concrete deliverables:** onboarding friction log,
hidden-domain-knowledge list, error-message audit, copy-paste hazards.

## LENS E — FAILURE MODE ANALYSIS

**Question:** what does breakage look like to dev / CI / tests?

For each scenario: "what raises / fails first?", "what does the dev /
CI see?", "is the message diagnostic enough to act?".

| # | Scenario | Where it fails | Expected diagnostic |
|---|----------|----------------|---------------------|
| 1 | mock_app not running (port 5001 dead) | first fixture / first `page.goto` | Should name the URL + connection refused |
| 2 | mock_app on wrong port | first fixture | URL mismatch diagnosable |
| 3 | SUT renames a `data-testid` | first test using that getter | `PlaywrightTimeoutError` names the selector string |
| 4 | SUT removes a feature (page 404s) | navigation / `is_page_loaded` | Confused timeout or clear 404? |
| 5 | Browser crashes mid-test | `PlaywrightError` in test body | pytest-playwright owns context cleanup — failure bubbles up; no teardown noise hiding the real failure? |
| 6 | Network slow (SUT 30s+) | a native action times out | Default 5 s → message names the selector |
| 7 | Disk full during screenshot | `conftest.py::pytest_runtest_makereport` | Silent fail or loud?  Artifact lost — should warn |
| 8 | DB state contamination (Jane blocked from prior crash) | pre-pre-test reset | Test self-heals without manual cleanup |
| 9 | Two devs running same env simultaneously | DB collision (Jane state racing) | Currently undefined — flag as known limitation |
| 10 | `reports/` dir doesn't exist | `pytest_configure` hook | `mkdir(parents=True, exist_ok=True)` handles it |
| 11 | `TEST_PASSWORD` unset | `env_config` session fixture | `pytest.skip(...)` naming the var |
| 12 | `environments.json` malformed | session fixture | `ValueError` with line + column |
| 13 | `environments.json` missing key | `Environment.from_dict` | `ValueError`/`KeyError` naming the key |
| 14 | Wrong Python (< 3.13) | `from typing import Self` import | `ImportError` adopter-friendly? |
| 15 | Playwright browsers not installed | first `page.goto` | Should hint "`playwright install`" |
| 16 | Headed mode on CI without display | Playwright launch | X-server missing — clear or cryptic? |
| 17 | `--env=nonexistent` | `load_environment` | `KeyError` listing available envs |
| 18 | Allure dir missing at write time | `attach_screenshot` | Auto-created or silently dropped? |
| 19 | Forgot `@version_page` on a v2 override | session start | Autodiscovery sanity sweep WARNING names module.class |
| 20 | Two parallel workers both mutate Jane | If both lack `@destructive`, race | Destructive heuristic warning catches missing markers |
| 21 | Dialog handler registered AFTER the action (Lesson P9) | the confirm auto-dismisses → action no-ops | Post-condition fails (entity unchanged), no exception — message clarity? |
| 22 | Cross-page navigator returns without `wait_for_url` (Lesson P2) | caller reads next-page state before the 302 settles | Intermittent flake — is the missing sync visible? |
| 23 | `FW_*` env var typo (`FW_HEADLESSS=true`) | Pydantic `extra="forbid"` | Clear ValidationError at startup naming the field |
| 24 | `--browser webkit` on Linux without WebKit deps | Playwright launch | Should hint "install missing deps" |

**Concrete deliverables:** per-scenario report (where it fails, what
dev sees, improvement if cryptic), recovery audit (self-heal vs manual),
documentation gaps.

## LENS F — DESIGN EVOLUTION

**Question:** is the framework healthy over time?

1. **Git log churn.**  `git log --since="60 days ago" --name-only`:
   top-10 most-churned (expected vs alarming), top-10 most-stable
   (legacy vs mature), files with >5 mods in 30 days (investigate).

2. **IND maintenance log health.**  Entries paced (healthy) vs panicked
   same-day batch (unstable)?  Each entry has an external trigger?
   "Revisit" notes followed up?  (The post-native-migration entry is
   expected to be large — that is the architectural shift, not churn.)

3. **Patterns emerged but not formalised.**  Same idiom in N+ places not
   in IND → formalisation candidate.  Same workaround comment in N+
   places → real bug needing a topic entry.

4. **Tech debt accumulation.**  `grep -nr "# TODO\|# FIXME\|# XXX\|# HACK" .`
   — count by module, trend.  "temporary" / "for now" comments.

5. **Growth trajectory.**  LOC / file-count / public-API-surface over
   time — proportional to features, or accreting?

6. **Bus factor.**  Modules touched by only 1 contributor (silo) vs >5
   (broad).

**Concrete deliverables:** churn heatmap, IND health summary, emergent
patterns, tech debt counters, growth trajectory.

## PHASE II SYNTHESIS — cross-phase reconciliation + scoring + plan

After all 6 lenses complete (and after PHASE I's PASS 6):

### Step 1 — Cross-phase / cross-lens deduplication

Same issue may surface in multiple PASSES / LENSES with different
framing (LENS A "high coupling between workflows and pages" vs PASS 1
"workflow reads page internals").  **Merge** — keep the most specific
framing, cite both sources.  Reconcile PHASE I findings against PHASE II
(a PASS 2 "inconsistent X" may be a LENS B "symptom of pattern Y needing
formalisation").

### Step 2 — Rule 23 reconciliation

Re-apply the PASS 6A gates to PHASE II findings:
- Documented intentional per IND? → REJECT.
- Speculative / "what if adopter" without a real-now problem? → DEMOTE
  or REJECT.
- Aspirational architecture / re-introduce a Selenium-style layer
  (Rule 7)? → REJECT.
- Architectural metric with no concrete cost? → DEMOTE to LOW unless it
  enables a specific refactor.

### Step 3 — 14-row scoring + action plan (final)

Map all findings (PHASE I + II) to the 14 Review Areas (no new
categories — depth lenses cut across categories).  Produce the output
per § "OUTPUT FORMAT".

### Step 4 — Architectural-specific outputs

Import-graph diagram (text-form, cycles highlighted), coupling table,
type coverage % per module, coverage matrix per SUT feature, tech debt
counters + trend, anti-pattern findings with refactor proposals (Rule 7
— only if the refactor pays off concretely).

---

## REVIEW AREAS (14)

### 1. Architecture & Design Patterns
POM (pages = state queries + actions, **no asserts**).  Workflow layer
(`workflows/*.py`, **no asserts**, orchestrates ≥2 pages, **no**
`page.locator`).  Component composition (navbar + flash via
`PageFactory.create` in page `__init__`).  Versioning (`@version_page`
registry, `core/page_factory.py`, `pages/versions/v2/` + autodiscovery
sweep).  Single Responsibility.  Top-level layout: `pages/` (locators
live here as getters), `workflows/`, `test_data/`, `tests/`, `core/`,
`infrastructure/`, `utils/`, `config/`.

### 2. Code Quality (PEP 8, type hints, docstrings)
PEP 8.  Type hints on every public method.  Docstrings on classes +
public methods.  Comments explain "why".  Naming: `get_X` / `set_X` /
`click_X` / `open_X` / `has_X` / `is_X`.  DRY: no copy-paste >5 lines
without justification.  `Self` return on chainable methods.

### 3. Playwright Best Practices (native)
**Auto-wait reliance** — actions (`click`, `fill`, `select_option`)
auto-wait for actionability; don't re-implement.  **`expect()`
web-first assertions** for UI-state checks (`to_be_visible` /
`to_have_text` / `to_have_count`).  **`Locator`, not `ElementHandle`**
— `query_selector*` should be 0 hits; iterate with `.all()`, count with
`.count()`.  **Locator priority** — for new user-facing locators
`get_by_test_id` / `get_by_role` / `get_by_label` first; CSS/XPath
acceptable for v1 semantic ids + row-relative composition.  **No
`time.sleep(N)`** and **no manual retry loops** — navigation is
web-first (`wait_for_url`).  Timeouts from `Settings` in **seconds**,
converted via `_ms` only at the Playwright boundary.  `wait_until`:
`domcontentloaded` by default, `load` when scripts bind after load,
`networkidle` only with justification.  (iframes, if a SUT ever needs
them, use Playwright's native `self.page.frame_locator(...)` directly —
`BasePage` carries no `frame` wrapper.)  Dialog handler registered
**before** the trigger (`expect_dialog_accept(lambda: ...)` or in-page
`window.confirm`
override).

### 4. Page Object Model Implementation
Every page = `class XPage(BasePage)` (single inheritance).  Locators =
native `Locator` `@property` getters.  Every navigable page overrides
`is_page_loaded(self) -> bool` anchored on a page-unique getter (sweep
enforced by `BasePage.__init_subclass__`).  Every navigable page has
`PATH = "/..."`.  Components via `PageFactory.create` in `__init__`.
Forward-references between pages: lazy imports inside methods (cycle
break + the navigator idiom).  v2 overrides:
`@version_page(Base, AppVersion.V2)`, redefine only changed getters.

### 5. Element Interaction Patterns (UI-CRITICAL)
Predicate shape — `.count() > 0` / `.is_visible()` (Lesson P1).
`scroll_into_view_if_needed()` before row-button clicks on growing
tables (documents intent + viewport resilience under native auto-scroll).
Post-navigation sync — `wait_for_url` / `expect(anchor)` after a
navigator click (Lesson P2 + IND topic *Web-first navigation /
`wait_for_url`*).  Window confirms — `expect_dialog_accept`
or the in-page `window.confirm` override, registered BEFORE the action
(Lesson P9 + IND topic *Dialog handling*).

### 6. Locators & Selector Strategy
Locators are `@property` getters returning `Locator`; row-relative CSS
exposed as overridable `_..._css` string getters the v2 override swaps.
No class-level locator constants, no `(by, value)` tuples, no `locators/`
package.  v1 = semantic ids (`#cart-empty`); v2 = `data-testid`
(`[data-testid='cart-empty']`).  Prefer `get_by_*` for new user-facing
locators (P11).

### 7. Configuration & Infrastructure
Pydantic-validated `Settings` with `extra="forbid"` (IND topic *Pydantic
extra="forbid"*).  No `FW_CLICK_RETRIES` / `FW_POLL_FREQUENCY`.
Timeouts in seconds.  Default `app_version` matches current SUT.
Browser-opt symmetry: Chromium / Firefox / WebKit have equivalent dialog
suppression where applicable (Lesson P5).  pytest-playwright fixture
overrides in `tests/conftest.py::browser_type_launch_args` /
`browser_context_args`; `page` fixture wraps pytest-playwright's `page`
to register the console listener (Lesson P13).
`pytest_runtest_makereport` attaches screenshot + page HTML + console on
failure (rerun-aware).  Trace / video / screenshot policy in
`pytest.ini::addopts` (Lesson P14).

### 8. Test Data & Constants
SKUs / emails / slugs as constants (`test_data/products.py`, `users.py`,
`categories.py`).  `unique_*()` factories.  Frozen `@dataclass` for
shipping / cards (`test_data/checkout_data.py`).  Status / role display
strings in `tests/constants/*`.  Message text in
`tests/constants/messages.py`.  No hardcoded test strings in
`tests/e2e/*`.

### 9. Assertions & Test Structure
`@allure.epic("ShopMock") + @allure.feature(...)` on classes;
`@allure.story(...) + @allure.severity(...)` on methods.  Markers:
`smoke` (CRITICAL) or `regression` (NORMAL+MINOR); v2-only class has
`@pytest.mark.v2`; destructive: `@pytest.mark.destructive` (or
`@pytest.mark.parallel_safe` if unique-entity only).  `with
allure.step("...")` for logical fragments.  Destructive tests:
`try/finally` idempotent cleanup (Lesson P4) + pre-pre-test reset.
**Tests assert on settled page-object return values** — `expect(locator)`
belongs in `pages/`, never in `tests/` (CONTRIBUTING § layer contract +
IND *Strict POM layer contract*; the suite has 0 such call sites).  No
`assert ... in page.content()` — use `is_token_in_text` /
locator-anchored page-object reads.

### 10. Errors & Exception Handling
Playwright-specific exceptions caught explicitly (`PlaywrightError`,
`PlaywrightTimeoutError`) — e.g. the login rejection path tolerates the
URL-wait timeout and detects rejection via `flash.has_danger()`.  No
bare `except Exception` in production page code.  `RuntimeError` for
"impossible" states with diagnostic context (`navigate_to` without
`PATH`).  Exact exception types preserved — never wrap a precise
`PlaywrightTimeoutError` in a generic `Exception`.

### 11. Cross-cutting Consistency (PASS 2)
Naming uniform across files.  Markers consistent.  Locator-getter shape
uniform (`@property` → `Locator`; `_..._css` string templates for
row-relative).  Navigation/settle patterns uniform.  Documentation
language uniform.

### 12. Semantic Failure-Path Analysis (PASS 4)
See PASS 4.

### 13. Refactor Archaeology (PASS 3)
See PASS 3.

### 14. IND / Documentation Verification (PASS 5 + 7)
See PASS 5 + 7.

---

## RULES (24)

### Rules 1-10 — severity & verification basics

1. **Severity must be honest.** HIGH = test failures, browser crashes,
   data leaks, security issues, race conditions failing >20% of runs.
   MEDIUM = misleading docstrings, correctness risks, hidden coupling,
   flaky <10%.  LOW = cosmetic, stylistic, theoretical.
2. **Verify before reporting.** Re-read exact lines.  Don't quote from
   memory.
3. **Framework-specific context.** Native Playwright auto-wait changes
   the cost/benefit of defensive constructs — a pattern risky under a
   driver model may be unnecessary here.
4. **Hardcoded values aren't always bugs.** Only flag with a concrete
   change scenario.
5. **Code substitutions, not full files.** Show old / new blocks only.
6. **One concern per issue.** Don't bundle.
7. **No aspirational architecture.** No abstractions for single
   implementations; no re-introducing a deleted Selenium-style layer.
8. **Security-sensitive items get automatic HIGH.** Real creds in docs,
   creds in URL params, missing screenshot sanitisation.
9. **Docstrings and comments are code.** Inaccurate ones are MEDIUM.
10. **Dead code must be confirmed via grep.** Don't assume; verify.

### Rules 11-18 — depth + safety

11. **Symptom != defect.** A passing test can still have a bug.  Read
    defensive code semantically.
12. **±20-line sweep after every non-trivial change.**
13. **LOW-tier completeness.** Don't declare "good state" without the
    LOW pass (PASS 6 Step B).
14. **Consistency as first-class concern.** Run PASS 2.
15. **`INTENTIONAL_DECISIONS.shared.md` is a CHECKLIST.** Check before
    flagging; re-verify after.  Cite **by topic name**, not section
    number (numbers drift; topics are stable).
16. **Every CONTRACT CHANGE requires a pinning regression test.**
    Contract change = narrowing exception, changing default, adding a
    helper callers rely on, restricting input shape, adding public API.
    Cosmetic edits do NOT require tests.
17. **Line refs in IND are INFORMATIONAL.** File paths + symbol names
    ARE required.  Numeric offsets drift.
18. **Narrow-semantics fixes break existing tests by design.** Update
    or split tests; don't revert the fix.

### Rules 19-22 — verify-after-edit family

19. **Verify IND placement after every section add.**  `grep -n "^## [0-9]"`
    to confirm monotonicity.
20. **IND cross-references must be semantically precise.** "Pinned by" /
    "See" / "Mirrors philosophy" / "Complements; differs because".
21. **Verify-after-edit: re-read the edited region.** After any `Edit`
    >5 lines, re-read with `Read offset=`.
22. **Handle linter-induced file mutations explicitly.** When `Edit`
    warns about external modification, run `git diff` before the next
    edit.

### Rules 23-24 — anti-fabrication + engineering scale

23. **NEVER fabricate findings to hit a calibration band.**  Most
    important rule.  A clean review reports that — don't invent
    speculative bugs to pad the count.

    *Litmus test: "Would a senior engineer say 'yes, worth fixing' or
    'nitpicking'?"*  If latter — demote or drop.

    **Native-Playwright fabrication anti-patterns to AVOID:**
    - "Predicate uses `.count() > 0` but should use
      `expect(...).to_be_visible()`" — only flag if the element is
      *guaranteed to appear*; for mutually-exclusive markers `.count()`
      is correct (Lesson P1).
    - "Locator getter could be more specific" — only if the current one
      causes false matches or flakiness.
    - "Test could assert N more things" — only if a missing assertion
      lets a real regression slip past.
    - "Page object could expose more methods" — only if the gap causes
      test-code duplication.
    - "`BasePage`'s kept toolkit (dialogs / tabs / `refresh` /
      `wait_for_*`) has 0 callsites, delete it" — REJECT; deliberately
      retained cross-cutting surface (IND topic *Thin BasePage*).  (The
      speculative infra — `evaluate` / `frame` / cookies / web-storage /
      `title` / `is_on_page` — was already trimmed under Rule 7; do not
      propose re-adding it.)
    - "Add a `By` enum / `DescribedLocator` / `locators/` package for
      richer logs or reuse" — REJECT, anti-architecture (native
      `Locator` getters are the chosen model).
    - "Add generic `element_click` / `wait_for_element` helpers to
      `BasePage`" — REJECT; `BasePage` is deliberately thin.
    - "PageFactory registry import-order race" — REJECT, eager
      `import pages.versions` in `conftest.py` orders it.
    - "Add missing `AdminWorkflow.create_X` for consistency" — REJECT,
      Rule 7.
    - "`--tracing=on` would give better diagnostics than
      `retain-on-failure`" — REJECT unless the adopter asks (CI cost
      trade-off documented in `pytest.ini`).
    - "Replace `--reruns=1` with 3 for resilience" — REJECT, documented
      anti-pattern (IND topic *Single rerun policy*).

24. **Scoring uses the engineering scale, NOT academic.**

    | Score | State |
    |-------|-------|
    | **10/10** | Unachievable for non-trivial codebases (theoretical) |
    | **9-9.5/10** | 0 HIGH, low MEDIUM density, comprehensive IND, mature framework |
    | **8/10** | 0 HIGH but several MEDIUM gaps, some intentional decisions undocumented |
    | **7/10** | 1-2 HIGH or many MEDIUM (>1 per 100 LOC); real correctness gaps |
    | **5-6/10** | Multiple HIGH; needs work before adoption |
    | **3-4/10** | Many HIGH, security gaps, missing infrastructure |
    | **1-2/10** | Not production-ready |

    **Native Playwright UI density benchmarks:**

    | State | MEDIUM density | LOW density |
    |-------|----------------|-------------|
    | Greenfield, no review | 1 per ~80 LOC | 1 per ~15 LOC |
    | Post 1 iteration | 1 per ~150 LOC | 1 per ~30 LOC |
    | Post 2-3 iter + partial IND | 1 per ~300 LOC | 1 per ~60 LOC |
    | **Post 4+ iter + comprehensive IND** | **1 per ~500 LOC** | **1 per ~120 LOC** |

---

## OUTPUT FORMAT

### Phase 1 — full analysis (first response)

1. **Mode declaration** — "LIGHT (breadth-only)" or "FULL (breadth +
   depth)".
2. **Pre-flight result** — the 12-check table, pass/drift per row.
3. **Directory structure overview** — visual tree, brief annotations.
4. **PHASE I — PASS 1 file-by-file findings** — per issue: file:line,
   description, severity (HIGH/MEDIUM/LOW), category (1-14), **did IND
   cover this?** (yes — cite topic / no), fix proposal as old → new
   substitution.
5. **PHASE I — PASS 2 consistency report** — per-pattern table
   (occurrences, files, fix).  Include the FORBIDDEN-residue grep with
   its actual count (expected 0).
6. **PHASE I — PASS 3 refactor blast radius** — per modified
   function/class: stale comments, missing migrations, doc drift.
7. **PHASE I — PASS 4 failure-path findings** — per defensive
   construct: what happens when the branch fires, who sees the failure,
   is the message useful?
8. **PHASE I — PASS 5 IND audit** — broken `file.py:symbol` refs (NOT
   line offsets), rationale-no-longer-applies (by topic), monotonicity,
   ToC sync, cross-reference precision, new entries needed.
9. **PHASE I — PASS 7 documentation anti-pattern report** — per
   finding: file:line, category, adopter impact, fix.
10. **PHASE I — PASS 6 reconciliation summary** — what HIGH/MEDIUM got
    rejected/demoted, why (cite IND topic or Rule).
11. **PHASE I — PASS 6 completeness checklist** — per question:
    covered / not.
12. **PHASE II — per-lens findings (A-F)** — structured per lens.
    *Skip if LIGHT.*
13. **PHASE II — cross-phase deduplication report.** *Skip if LIGHT.*
14. **PHASE II — architectural metrics snapshot** — import-graph
    cycles, coupling table, type coverage %, coverage matrix, tech debt
    counters.  *Skip if LIGHT.*
15. **PHASE II — anti-pattern findings** — God class / feature envy /
    primitive obsession / inappropriate intimacy / refused bequest /
    data clumps / shotgun surgery / divergent change / lazy class /
    speculative generality.  *Skip if LIGHT.*
16. **Summary table of all surviving issues** (ID, file:line, severity,
    category, tier, source PASS/LENS).
17. **Per-category scoring table (MANDATORY) — 14 rows + SUMA:**

    | # | Category | Score | Justification |
    |---|----------|:-----:|---------------|
    | 1 | Architecture & Design Patterns | X/10 | finding count + key strengths |
    | 2 | Code Quality | X/10 | … |
    | 3 | Playwright Best Practices | X/10 | … |
    | 4 | POM Implementation | X/10 | … |
    | 5 | Element Interaction Patterns | X/10 | … |
    | 6 | Locators & Selector Strategy | X/10 | … |
    | 7 | Configuration & Infrastructure | X/10 | … |
    | 8 | Test Data & Constants | X/10 | … |
    | 9 | Assertions & Test Structure | X/10 | … |
    | 10 | Errors & Exception Handling | X/10 | … |
    | 11 | Cross-cutting Consistency | X/10 | … |
    | 12 | Semantic Failure-Path | X/10 | … |
    | 13 | Refactor Archaeology | X/10 | … |
    | 14 | IND / Documentation Verification | X/10 | … |
    |   | **SUMA (average)** | **X.X/10** | engineering-scale mapping (Rule 24) |

    **Scoring rules:**
    - Engineering scale (Rule 24).
    - 0 findings in a category → 10/10.
    - 1 finding per ~1000 LOC → −0.5 pt (LOW).  MEDIUM = −1 pt per.
      HIGH = −2 pt minimum.
    - No double-counting — primary category only.
    - Suma = simple average of 14 cells, rounded to 1 decimal, mapped
      to engineering bands.
    - If calculated avg disagrees with headline by >0.3 pt → reconcile
      in writing.
    - Cells must be CONCRETE: cite finding IDs or "0 findings — N
      patterns verified".  Generic phrases ("good quality") forbidden
      (Rule 23).

18. **Priority-ordered action plan — MUST/SHOULD/NICE tier labels:**

    | Tier | Definition | When to schedule |
    |------|------------|------------------|
    | 🔴 **MUST FIX** | Test failures, broken features, cascading flake, security via copy-paste, races failing >20% | Current sprint, ≤5 LOC per item ideally |
    | 🟡 **SHOULD FIX** | Real correctness gaps, DRY >5 files, confusing naming, missing post-navigation sync, dialog-handler-order bugs | Next sprint, may include small new tests |
    | 🟢 **NICE-TO-HAVE** | Polish, consistency cosmetics, doc drift, redundant v2-override getters | Group commit when convenient (10-20 per batch) |

    For each item:
    - **Decision: FIX / LEAVE / ADD-TO-IND** with one-line
      justification.
    - **Pinning test required (Rule 16): YES / NO** with reason.

19. **Architectural diagrams** (FULL mode only) — text-form import
    graph, inheritance tree (`XPage → BasePage → object`; v2 overrides),
    coverage matrix.

### Phase 2 — interactive review (subsequent messages)

After Phase 1, the user reviews each issue:
- **Accept** → generate only the code substitution (old → new).
- **Reject** → mark closed; consider adding to IND.
- **Discuss** → explain reasoning, wait for decision.

---

## CHECKLISTS — concrete greps / verifies

### FORBIDDEN Selenium residue (must NOT reappear — expected 0)
```
[ ] grep -nrE "By\.|DescribedLocator|from locators|element_click\(" pages/ core/          # 0
[ ] grep -nrE "wait_for_element\(|is_element_displayed\(|is_element_present" pages/ core/   # 0
[ ] grep -nrE "get_element_text\(|type_text\(|execute_js\(|TimeoutException" pages/ core/   # 0
[ ] grep -nrE "find_all\(|select_by_value\(|scroll_into_view\(" pages/ core/                # 0  (native: scroll_into_view_if_needed)
[ ] grep -rn "import locators|from locators" .                                              # 0  (no locators/ package)
[ ] grep -nE "class (By|DescribedLocator)|AnyLocator" core/types.py                         # 0  (only AppVersion + Browser)
```

### Native locator + POM shape
```
[ ] grep -nrE "class \w+\(BasePage, " pages/                          # 0 — single inheritance only
[ ] grep -nrA1 "@property" pages/catalog_page.py                      # getters return self.page.locator(...) / get_by_*
[ ] grep -nrE "^\s+[A-Z][A-Z0-9_]+__[A-Z0-9_]+\s*=" pages/            # 0 — no PAGE__ELEMENT class constants
[ ] grep -L "def is_page_loaded" pages/*.py pages/versions/v2/*.py    # every navigable page overrides it
[ ] grep -L "PATH = " pages/*.py                                       # every navigable page
[ ] grep -nrE "^\s*assert " pages/ workflows/ core/    # read hits: docstring prose matches too; AST guard is authoritative
```

### Element interaction (UI-critical, native)
```
[ ] grep -nrA2 "PageFactory.create\(" pages/ | grep -E "wait_for_url|expect\("   # next view settled — Lesson P2
[ ] grep -nrE "for attempt in range|time\.sleep\(" core/base_page.py pages/      # 0 — web-first nav, Lesson P3
[ ] grep -nrE "query_selector|ElementHandle" pages/ workflows/ core/             # 0 — Lesson P7
[ ] grep -nrB3 "\.on\(.dialog.|\.once\(.dialog." pages/ core/                     # handler BEFORE action — Lesson P9
[ ] grep -nr "window.confirm" pages/                                              # override precedes submit — Lesson P9
[ ] grep -nrE "networkidle" pages/ core/                                          # each justified — Lesson P8
[ ] grep -nrE "scroll_into_view_if_needed" pages/                                 # native scroll on growing-table rows
```

### Layer contract (tests/workflows never build locators)
```
[ ] grep -nrE "\.locator\(|get_by_|page\.query_" tests/ workflows/    # 0 — only pages/ + core/ build locators
[ ] grep -nrE "while .*(is_visible|count\(\)|sleep)" tests/           # 0 — use expect() — Lesson P6
[ ] grep -nr "expect(" tests/                                         # 0 real assertions expected — expect(locator) lives in pages/
```

### Test correctness
```
[ ] grep -nr "@pytest.mark.smoke|@pytest.mark.regression" tests/
[ ] grep -nr "@allure.severity" tests/
[ ] grep -nr "try:" tests/ -A 20 | grep -i "finally|except"           # destructive → try/finally
[ ] grep -nr "pytest.skip(" tests/                                     # rationale valid (v2_env defensive net)
[ ] grep -nrE "assert .*==\s*\"(NEW|PAID|SHIPPED|DELIVERED|CANCELLED|Admin|Customer|Active|Blocked)\"" tests/
[ ] grep -nrE "\"SKU-\d+\"" tests/                                     # 0 — use test_data/
[ ] grep -nrE "def test_.*(create|edit|update|delete|register|toggle|block|checkout|place|add)" tests/e2e/  # each @destructive or @parallel_safe
```

### Versioning + autodiscovery
```
[ ] grep -nr "@version_page" pages/versions/v2/*.py                    # every v2 override registered
[ ] grep -nr "walk_packages|__skip_version_check__" pages/versions/__init__.py   # sanity sweep present
[ ] # v2-override discipline (P10): a v2 getter byte-identical to its v1 parent is a redundant redefinition
```

### Configuration
```
[ ] grep -nr "model_config" config/                                   # extra='forbid'
[ ] grep -nrE "FW_CLICK_RETRIES|FW_POLL_FREQUENCY|click_retries|poll_frequency" config/   # 0 — removed in native
[ ] grep -nr "@field_validator|@model_validator" config/              # cross-field invariants (timeouts)
[ ] cat pytest.ini                                                     # reruns=1; tracing/screenshot/video policy; 8 markers
[ ] grep -nE "page\.on\(.console.|page\.on\(.pageerror." utils/screenshot.py tests/conftest.py   # console capture up-front — Lesson P13
```

### Documentation (PASS 7)
```
[ ] grep -rE "pages/locators/|^locators/|from locators" *.md          # 0 — no locators/ package in native
[ ] grep -rE "DescribedLocator|By\.[A-Z]" *.md                        # 0 unless explicitly historical/migration note
[ ] grep -rE "element_click\(|wait_for_element\(|is_element_displayed\(" *.md   # 0 in current-API examples
[ ] grep -rE "Pass123!|Admin123!" *.md                                # OK if mock-app sentinels, HIGH if real
[ ] grep -rE "PageFactory\.create.*\*\*kwargs" *.md                   # 0 (keyword-only version=/timeout=)
[ ] grep -rE "query_selector|ElementHandle" *.md                      # 0 — Lesson P7
[ ] grep -rE "driver\.|WebDriverWait|expected_conditions|switch_to\.alert" *.md   # 0 — Selenium idioms presented as current API
```

### Post-edit verification (run after each fix round)
```
[ ] Did I update the docstring?
[ ] Did I update INTENTIONAL_DECISIONS.shared.md if the change touches a documented decision (by topic)?
[ ] Did I grep for similar patterns elsewhere?
[ ] Did I check ±20-line context?
[ ] Did I add a regression test? (Rule 16 — only if a contract changed)
[ ] Did I run regression v1+v2?
[ ] If a new BasePage toolkit method: did I migrate every place that should use it?
[ ] Did I verify IND placement? (Rule 19)
[ ] Did I check cross-reference semantic precision? (Rule 20)
[ ] Did I re-read the edited region? (Rule 21)
[ ] Did I check the linter didn't touch the same file? (Rule 22)
```

---

## EXAMPLES — concrete native iterations (P-A through P-K)

Every "AFTER" is native Playwright.  The "BEFORE" blocks show the
shapes to detect and reject; the Selenium-era tokens inside them are
the targets of the FORBIDDEN-residue grep, never an endorsed API.

### P-A — Predicate on mutually-exclusive markers (MEDIUM)

```python
# pages/cart_page.py — anti-shape to detect
def is_empty(self) -> bool:
    # WRONG if written as a web-first wait on a marker that is
    # legitimately absent on a populated cart — burns the full timeout.
    return self._empty.is_visible()   # waits? no — is_visible() is a snapshot, OK
```

The template renders EITHER the cart table OR the `cart-empty`
placeholder — never both.  The instant, unambiguous check is `.count()`:

```python
# AFTER (native)
def is_empty(self) -> bool:
    """Instant DOM check — template renders EITHER table OR placeholder."""
    return self._empty.count() > 0
```

**Why missed:** PASS 1 sees the call in isolation; PASS 2 cross-cutting
or PASS 4 ("what happens when this branch fires on a populated cart?")
catches.

### P-B — Cross-page handoff without sync (HIGH race)

```python
# pages/login_page.py — anti-shape to detect
def sign_in(self, email, password) -> "CatalogPage":
    self._email_field.fill(email)
    self._password_field.fill(password)
    self._submit.click()
    return PageFactory.create(CatalogPage, self.page)   # ← bare construction, race
```

`PageFactory.create(...)` is a Python object, not a Playwright action —
auto-wait does not cover it.  A caller reading catalog state races the
still-pending 302.

```python
# AFTER (native — settle the URL; tolerate the rejection path)
def sign_in(self, email, password) -> "CatalogPage":
    self._email_field.fill(email)
    self._password_field.fill(password)
    self._submit.click()
    catalog = PageFactory.create(CatalogPage, self.page)
    try:
        self.page.wait_for_url("**/catalog", timeout=self._ms(2.0))
    except PlaywrightTimeoutError:
        pass  # rejection path — server re-renders /login with a flash
    return catalog
```

**Why missed:** the bare-construction form reads idiomatic; PASS 4
catches by asking "what's the post-condition?".  (IND topic *Web-first
navigation / `wait_for_url`*.)

### P-C — Scroll before a row click on a growing table (MEDIUM flake, headed-only)

```python
# pages/cart_page.py — native row update
def update_quantity(self, sku: str, quantity: int) -> "CartPage":
    row = self._row_for_sku(sku)
    qty_input = row.locator(self._row_quantity_input_css)
    qty_input.scroll_into_view_if_needed()   # documents intent + survives small viewports
    qty_input.fill(str(quantity))
    row.locator(self._row_update_button_css).click()
    expect(self._title).to_be_visible()
    return self
```

Native `.click()` auto-scrolls, so the explicit
`scroll_into_view_if_needed()` is **less** load-bearing than under a
driver model — but kept for intent + small-viewport resilience on
unbounded tables.

### P-D — Destructive test without try/finally (HIGH cascade)

```python
# tests/e2e/test_v2_user_block.py — anti-shape
def test_admin_can_toggle_block_for_customer(self, admin_at_dashboard):
    users = admin_at_dashboard.navbar.open_users()
    assert users.is_active(CUSTOMER_JANE.email)   # if this raises on rerun, Jane stays blocked
    users.toggle_block_for(CUSTOMER_JANE.email)
    assert users.is_blocked(CUSTOMER_JANE.email)
    users.toggle_block_for(CUSTOMER_JANE.email)    # restore — skipped if the assert above raised
```

```python
# AFTER (pre-pre-test reset + try/finally — both IND topics)
def test_admin_can_toggle_block_for_customer(self, admin_at_dashboard):
    users = admin_at_dashboard.navbar.open_users()
    if users.is_blocked(CUSTOMER_JANE.email):           # heal a prior crashed run
        users.toggle_block_for(CUSTOMER_JANE.email)
    try:
        assert users.is_active(CUSTOMER_JANE.email), "Jane should start active"
        users.toggle_block_for(CUSTOMER_JANE.email)
        assert users.is_blocked(CUSTOMER_JANE.email)
    finally:
        if users.is_blocked(CUSTOMER_JANE.email):
            users.toggle_block_for(CUSTOMER_JANE.email)
        assert users.is_active(CUSTOMER_JANE.email)
```

### P-E — Money parsing duplicated across page objects (MEDIUM)

Several page objects each carried an identical `$<amount>` regex.
Cross-cutting (PASS 2) catches by searching for the regex.

**Fix:** import `utils.money.parse_money` everywhere (IND topic *Money
parsing centralisation*); `pages/product_page.py` keeps a local
`_SKU_RE` because a SKU tag is not money.

### P-F — Settings default points at the wrong version (LOW)

```python
# config/settings.py — anti-shape
app_version: AppVersion = AppVersion.V2   # current SUT default is V1
```

Env config overrides, but a developer running without `--env` gets the
wrong default.  PASS 5 (rationale-no-longer-applies) catches.

```python
# AFTER
app_version: AppVersion = AppVersion.V1
```

### P-G — Browser autofill bubble intercepts checkout clicks (MEDIUM flake, headed-only)

Chromium offers to save the card after checkout submit; the bubble
overlays the next page.  CI headless never sees it; local dev fails
intermittently.  PASS 1 Area 7 catches by auditing launch args.

**Fix:** Chromium dialog args + Firefox user prefs disabling autofill,
password manager, leak detection, notifications, translate — symmetric
coverage (IND topic *Browser dialog suppression*).

### P-H — Dialog handler registered AFTER the trigger (HIGH)

```python
# pages/admin_orders_page.py — anti-shape to detect
def cancel_order(self, order_no: str) -> "AdminOrdersPage":
    self._cancel_btn_for(order_no).click()
    self.page.on("dialog", lambda d: d.accept())   # ← TOO LATE; auto-dismissed already
    return self
```

In Playwright the handler must be registered **before** the action.
For a click that raises a `confirm`, use the pre-action helper:

```python
# AFTER (Pattern A — pre-action handler)
def cancel_order(self, order_no: str) -> "AdminOrdersPage":
    btn = self._cancel_btn_for(order_no)
    result, msg = self.expect_dialog_accept(lambda: btn.click())
    self.page.wait_for_url(f"**{self.PATH}")
    return self
```

For a `<form onsubmit="return confirm(...)">`, override `window.confirm`
in-page **before** the submit:

```python
# AFTER (Pattern B — in-page override)
def click_delete_for(self, sku: str) -> "AdminProductsPage":
    self.page.evaluate("() => { window.confirm = () => true; }")
    self._delete_btn_for(sku).click()
    expect(self._title).to_be_visible()
    return self
```

**Why missed:** the after-the-fact registration reads plausibly; PASS 4
catches by asking "when does this listener fire — before or after the
trigger?".  (IND topic *Dialog handling*.)

### P-I — `ElementHandle` escape hatch defeats auto-resolve (MEDIUM)

```python
# pages/checkout_review_page.py — anti-shape to detect
def get_line_count(self) -> int:
    rows = self.page.query_selector_all("tr.review-row")   # ← list[ElementHandle]
    return len(rows)
```

`query_selector_all` returns `ElementHandle`s that do NOT re-resolve on
DOM mutation; navigation invalidates them silently.

```python
# AFTER (native Locator)
@property
def _review_rows(self) -> Locator:
    return self.page.locator("tr.review-row")

def get_line_count(self) -> int:
    return self._review_rows.count()
```

### P-J — Test-layer hand-rolled polling instead of `expect()` (MEDIUM)

```python
# tests/e2e/test_admin_orders_and_users.py — anti-shape
def test_orders_table_populated(self, admin_at_dashboard):
    orders = admin_at_dashboard.navbar.open_orders()
    for _ in range(10):                                 # hand-rolled polling
        if len(orders.get_visible_order_numbers()) > 0:
            break
        time.sleep(0.5)
    assert len(orders.get_visible_order_numbers()) > 0
```

```python
# AFTER (web-first expect — Lesson P6)
def test_orders_table_populated(self, admin_at_dashboard):
    orders = admin_at_dashboard.navbar.open_orders()
    assert orders.get_visible_order_numbers(), "orders table should be populated"
```

The page-object navigator (`open_orders`) already settled the table via
`wait_for_url` / `expect(anchor)` before returning, so the test asserts
on a settled snapshot.  Where a test needs to wait on a UI condition,
it calls the page-object method that performs the web-first wait
internally — never a sleep loop, and never `expect(locator)` in the
test layer.

### P-K — `networkidle` used as a generic sync (MEDIUM flake)

```python
# pages/catalog_page.py — anti-shape to detect
def open_product_by_sku(self, sku: str) -> "ProductPage":
    self._card_for_sku(sku).locator(self._card_view_link_css).click()
    self.page.wait_for_load_state("networkidle")   # ← hangs on SSE / HMR
    return PageFactory.create(ProductPage, self.page)
```

`networkidle` trips on long-poll / SSE / WebSocket / HMR — times out in
CI, hangs under Vite hot-reload locally.

```python
# AFTER (wait on the concrete URL — Lesson P8 + P2)
def open_product_by_sku(self, sku: str) -> "ProductPage":
    view = self._card_for_sku(sku).locator(self._card_view_link_css)
    view.scroll_into_view_if_needed()
    view.click()
    self.page.wait_for_url("**/product/**")
    return PageFactory.create(ProductPage, self.page)
```

---

## ARCHITECTURAL ANTI-PATTERNS — checklist (PHASE II)

| Pattern | Symptom | Where to look | Refactor if found |
|---------|---------|---------------|-------------------|
| **God class** | A page object > 300 LOC or > 25 public methods | per-page LOC + method count | Split by feature area (`core/base_page.py` is thin by design — IND topic *Thin BasePage*; assess vs that mandate first) |
| **Feature envy** | Page A reads internals of Page B (`b._page`, `b._timeout`) | grep `\._\w+` cross-page | Push behaviour to Page B, expose via public method |
| **Primitive obsession** | `"blocked"` / `"active"` / `"PAID"` strings crossing method boundaries | grep status strings outside `tests/constants/` | Enum / constant |
| **Inappropriate intimacy** | Workflow reads a page private attribute | grep `\._\w+` in `workflows/` | Add a public accessor |
| **Refused bequest** | v2 override re-implements > 30% of base, or re-declares unchanged getters | line-diff V2X vs X | Override only changed getters/methods (P10) |
| **Data clumps** | `(email, password, role, full_name)` passed as 4 params in N+ methods | grep parameter lists | Credential / User dataclass |
| **Shotgun surgery** | Adding a feature edits N+ unrelated files | git log of recent feature commits | Extract abstraction or generalise |
| **Divergent change** | Same file edited for unrelated reasons across commits | git log per-file diff classes | Split file by concern |
| **Lazy class** | Class with 1 method | grep `^class.*:$\n.*def \w+` | Inline as a function |
| **Speculative generality** | Abstract base with 1 concrete subclass | grep ABC / Protocol | Inline per Rule 7 |
| **Re-introduced indirection** | A `By` enum / `DescribedLocator` / `locators/` package re-appearing | Pre-Flight #1-3 | Remove — native `Locator` getters are the chosen model |

**Rule 7 sanity check** — every "refactor" proposal needs a concrete
maintainability or correctness payoff.  Anti-pattern alone isn't
justification.

---

## QUANTITATIVE METRICS — gather + report (PHASE II)

### Per module
LOC (excl. comments + blanks); public method count (`def [a-z]`);
cyclomatic complexity per method (`radon cc`); incoming imports
(consumers); outgoing imports (dependencies); comment-to-code ratio;
type-hint coverage % (methods with `->`).

### Per page object
Method-bucket distribution (% queries / mutators / navigators);
locator-getter count (`@property` returning `Locator`); inheritance
depth (`XPage → BasePage → object`); component-composition count; v2
override delta (getters redefined vs inherited).

### Cross-system
Total LOC trend; file-count trend; public API surface trend; test-count
trend; IND topic count; IND maintenance-log entry rate; bus factor per
module.

Flag **outliers** (top/bottom 10%) as investigation candidates — not
automatic findings (Rule 23).

---

## CALIBRATION

Native-Playwright bands (validated against ShopMock POM iterations):

| State | HIGH | MEDIUM | LOW | Comment |
|-------|------|--------|-----|---------|
| Fresh review (no prior cleanup, no IND) | 0-5 | 15-30 | 50-100 | First pass against unreviewed native code |
| Post-cleanup (1-3 prior iterations) | 0-1 | 5-15 | 30-60 | try/finally added, basic IND |
| Mature (4+ iterations + comprehensive IND) | 0 | 0-3 | 10-25 | post-navigation sync + `.count()` predicates + dialog pre-registration + IND complete |

**Calibration commentary.**  Native auto-wait + `Locator` re-resolution
drive the "race-on-action" and "stale-element" categories to ~0.  What
remains is concentrated in:

- **Predicate shape** (Lesson P1) — auto-wait does NOT cover a
  snapshot predicate's *absent* branch.
- **Cross-page handoff sync** (Lesson P2) — auto-wait does NOT cover the
  bare `PageFactory.create()` construction.
- **Dialog ordering** (Lesson P9) — Playwright-specific.
- **`ElementHandle` escape hatches** (Lesson P7).
- **`networkidle` mis-use** (Lesson P8).
- **Test-layer hand-rolled polling vs `expect()`** (Lesson P6).
- **Cross-test state leakage** (Lesson P4) — the dominant flake source
  once the above are clean.

PHASE II lens expectations (mature framework):

| Lens | Expected findings |
|------|-------------------|
| A — System Architecture | 0-1 (coupling sometimes intentional) |
| B — Page Object Quality | 0-2 (per-page quality usually high after cleanup) |
| C — Test Scenario Depth | 1-3 (deeper analysis usually finds gaps) |
| D — Adopter Experience | 1-2 (docs OK but hidden assumptions emerge) |
| E — Failure Mode Analysis | 1-3 (failure-mode walk-through always surfaces corners) |
| F — Design Evolution | 0-1 (mature evolution usually healthy) |

**Expected PHASE II total: 3-12 findings, mostly LOW, occasional
MEDIUM.  HIGH from PHASE II = significant design rot, rare in a mature
framework.  Never fabricate to land inside a band (Rule 23).**

---

## POST-FIX MAINTENANCE — mandatory after every fix round

1. **Re-run PASS 5** — line-ref updates are NOT required (Rule 17); file
   paths + symbol names ARE.  Add NEW IND topics for defensive
   constructs / hooks / intentional asymmetries introduced.
2. **Run full regression v1 + v2.**  Failing tests after narrow-semantics
   fixes are EXPECTED (Rule 18) — update or split, don't revert.
3. **Quick PASS 2 spot-check** — FORBIDDEN-residue grep still 0, locator
   getters still `@property` → `Locator`, navigation still web-first.
4. **Update prose docs** (`README.md`, `CONTRIBUTING.md`,
   `RUNNING.md`).  If a new "missed pattern" category
   emerged, add a Lesson P-N + an example.
5. **Verify-after-edit pass** (Rules 19-22): `grep -n` the edited region;
   `grep -n "^## [0-9]"` for IND monotonicity; cross-reference precision;
   `git diff` if `Edit` warned about a linter mutation.
6. **3× stress test (default).**  Run full regression v1 + v2 **3 times**
   consecutively.  Per-test pass rate ≥ 95% (max 1 failure per test
   across 3 runs).  Tests with ≥ 2/3 failures →
   `scroll_into_view_if_needed` / post-navigation-sync / defensive-cleanup
   / `expect()`-migration / dialog-handler-order hardening candidates.
7. **Maintenance-log archival.**  If the IND maintenance log exceeds 20
   entries, move the oldest 10 to `INTENTIONAL_DECISIONS_HISTORY.md`.

This 10-minute step prevents the framework from accumulating "unverified
intentional decisions" + "untested flake hotspots" future reviewers
can't trust.

---

## LANGUAGE CONSISTENCY

- **Review reports + action plans** — primary project language.  Mixed
  project (EN code + other-language docs) → match the user's request
  language.
- **`INTENTIONAL_DECISIONS.shared.md`** — keep EN for grep consistency unless
  fully translated.
- **Code comments + docstrings** — keep EN unless the source language is
  explicitly otherwise.
- **Cross-references** — cite IND **by topic name** (numbers drift):
  *"per INTENTIONAL_DECISIONS (Web-first navigation / `wait_for_url`)"*.

---

## WHEN TO RUN — LIGHT vs FULL

| Symptom | Mode |
|---------|------|
| Fresh framework, no review history | FULL |
| Post 1-3 iterations, recent edits | LIGHT |
| Post 4+ iterations, LIGHT returning 0-1 findings | **FULL** (surface exhausted) |
| Suspected design rot, unclear coupling, hidden cycles | FULL |
| Onboarding adopter — want to know real UX | FULL (especially LENS D) |
| Pre-major-version refactor planning | FULL |
| Routine post-PR review | LIGHT |

Run LIGHT every iteration.  Run FULL every 5-10 iterations or before any
refactor touching >5 files.

---

## WHEN ARCHITECTURAL FINDINGS BECOME BREADTH LESSONS

If a FULL-mode (PHASE II) review surfaces a new category that a future
LIGHT-mode iteration could catch with a grep / file-by-file check,
promote it to a new Lesson (P15, P16, …) and add an example.

Vice versa: if a Lesson has stabilised (zero violations across 3+
iterations), consider moving the check to `INTENTIONAL_DECISIONS.shared.md` as
"framework doesn't have this class of problem — re-verify if the
architecture changes".

**Most important lesson: depth and breadth are complementary, not
competing.  Run breadth often, depth rarely; breadth surfaces edits to
verify, depth surfaces edits to plan.  Honest brevity > padded
thoroughness.**
