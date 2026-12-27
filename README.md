# Playwright UI Framework — ShopMock POM

A Python + Playwright test-automation framework targeting **ShopMock**,
a Flask e-commerce mock app shipped inside this repository under
[`mock_app/`](mock_app/). Built on the Page Object Model with native
Playwright `Locator` getters on each page object and a
`@version_page`-decorated registry that resolves the right page class
for two SUT markup generations (v1 ↔ v2), a multi-page workflow layer
that orchestrates business flows, and integrated Allure reporting
alongside Playwright-native traces and screenshots on failure.

| | |
|---|---|
| **SUT** | ShopMock — Flask app, two versions side-by-side (v1: semantic IDs, single-page checkout, flat catalog; v2: `data-testid`, four-step checkout, categories, coupons, reviews, wishlist, user block, status transitions) |
| **Language** | Python 3.11+ (tested up to 3.15) |
| **Browser engine** | Chromium (default) / Firefox / WebKit — Playwright 1.62.x.  The Chromium engine launches the **real Chrome** channel by default (`FW_BROWSER_CHANNEL=chrome`); set it to `chromium` for the bundled build |
| **Test runner** | pytest 9.0 + `pytest-playwright`, `pytest-rerunfailures`, `pytest-xdist`, `pytest-repeat`, `pytest-html`, `allure-pytest` |
| **Reporting** | Allure (timestamped per-run dir), pytest-html standalone, native Playwright trace + screenshot on failure (video on request) |
| **Author / licence** | Paweł Baran — MIT, see [LICENSE](LICENSE) |

## Companion documentation

- [CONTRIBUTING.md](CONTRIBUTING.md) — how to add pages, components,
  workflows, version overrides, environments, and tests
- **[CONTRIBUTING.md § Adopting the framework for your SUT](CONTRIBUTING.md#11-adopting-the-framework-for-your-sut)**
  — **start here if you are pointing this template at a different
  application**: a one-page checklist, then the details (what to delete, what
  to rewrite, what stays untouched, how to take later updates of the starter)
- [INTENTIONAL_DECISIONS.shared.md](INTENTIONAL_DECISIONS.shared.md) — the
  documented architectural decisions; look a rule up before you change it.
  To add a test, CONTRIBUTING section 5 is enough
- [CHANGELOG.md](CHANGELOG.md) — what a project that already uses the starter
  will notice after an update
- [RUNNING.md](RUNNING.md) — prerequisites, credentials, and every run
  command (subsets, markers, the parallel two-phase workflow, reports)
- [mock_app/README.md](mock_app/README.md) — the System Under Test
  (routes, seeded data, default credentials, known defects)
- [test-cases/README.md](test-cases/README.md) — the manual test cases and
  user stories, their format, and which automated test performs each
- [shopmock-testy-przewodnik.md](shopmock-testy-przewodnik.md) — a walkthrough
  in Polish: every run mode against ShopMock, with the expected results
- [.cursor/README.md](.cursor/README.md) — what steers an AI agent here: the
  rules, the two skills (test cases from a story, bug reports), the post-edit
  hook and the pre-commit script; [AGENTS.md](AGENTS.md) points agents other
  than Cursor to them

---

## Table of contents

1. [Quick start](#quick-start)
2. [Project structure](#project-structure)
3. [Architecture](#architecture)
4. [Navigation, readiness & the timeout tiers](#navigation-readiness--the-timeout-tiers)
5. [Running tests](#running-tests)
6. [Markers](#markers)
7. [Framework guard tests](#framework-guard-tests)
8. [Configuration](#configuration)
9. [Authenticating against SSO / certificate SUTs](#authenticating-against-sso--certificate-suts)
10. [Logging & action trail](#logging--action-trail)
11. [Reports & artefacts](#reports--artefacts)
12. [Writing a new page object](#writing-a-new-page-object)
13. [Writing a new test](#writing-a-new-test)
14. [Versioned overrides (v1 ↔ v2)](#versioned-overrides-v1--v2)
15. [Locator strategies](#locator-strategies)
16. [Dialogs & multi-tab](#dialogs--multi-tab)
17. [CI hints](#ci-hints)
18. [Seeded defects (teaching canaries)](#seeded-defects-teaching-canaries)
19. [Troubleshooting](#troubleshooting)
20. [License](#license)
21. [Author](#author)

---

## Quick start

**Requires Python 3.11+** (`pyproject.toml` → `requires-python = ">=3.11"`).
Check before installing anything — an older interpreter installs the
dependencies happily and only fails later, at import time:

```powershell
python -c "import sys; print('Python', sys.version.split()[0], 'OK') if sys.version_info >= (3,11) else sys.exit(f'Need Python 3.11+, found {sys.version.split()[0]} - see RUNNING.md')"
```

```powershell
# 1. Create and activate a virtualenv
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Framework deps + Playwright browser binaries
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"        # [dev] adds pyflakes for the pre-commit script

python -m playwright install chromium
# The framework launches REAL Chrome by default (FW_BROWSER_CHANNEL=chrome).
# Already have Chrome?  Nothing to do.  If not, either install it —
#        python -m playwright install chrome     # NOTE: system-wide install
# — or stay on the bundled engine, which needs no system install:
#        $env:FW_BROWSER_CHANNEL = 'chromium'
# Running on Firefox or WebKit (--browser firefox / FW_BROWSER=webkit)?  Their
# builds are per Playwright version; without them the launch fails with
# "Executable doesn't exist":
#        python -m playwright install firefox webkit

#    Got SELF_SIGNED_CERT_IN_CHAIN / "unable to get local issuer certificate"?
#    Corporate TLS proxy — run these three instead (see the note below):
#        $env:NODE_TLS_REJECT_UNAUTHORIZED = "0"
#        python -m playwright install chromium
#        Remove-Item Env:\NODE_TLS_REJECT_UNAUTHORIZED

# 3. Mock-app deps (it ships its own requirements, deliberately outside pyproject)
python -m pip install -r mock_app\requirements.txt

# 4. Configure environments + credentials.  environments.json is gitignored
#    (local-only); the .example.json next to it is the tracked template.  Copy
#    ONLY if absent, so a config you already edited is never clobbered.
if (-not (Test-Path config\environments.json)) {
    Copy-Item config\environments.example.json config\environments.json
}
$env:TEST_PASSWORD = 'Pass123!'         # seeded customer
$env:TEST_ADMIN_PASSWORD = 'Admin123!'  # seeded admin

# 5. Start the mock apps — BOTH versions must be up.  New terminal.
python mock_app\run_all.py              # both at once; Ctrl+C stops both

#    ...or one version per terminal, if you want their logs separated:
python mock_app\run_v1.py               # http://localhost:5001
python mock_app\run_v2.py               # http://localhost:5002

# 6. Run the smoke suite (another terminal — see the per-terminal note below)
pytest -m smoke --env=shopmock_v1
pytest -m smoke --env=shopmock_v2
```

> **The corporate-proxy workaround in step 2.** `playwright install` downloads
> the browsers through a bundled **Node.js** that carries its **own** CA bundle,
> so a proxy certificate `pip` and Windows already trust is still rejected.
> `NODE_TLS_REJECT_UNAUTHORIZED=0` turns off **all** TLS verification in that one
> process — keep it scoped to the download, never export it for a test run or set
> it machine-wide. Only the download needs it; the binaries, once on disk, are
> ordinary files. If your organisation ships its root CA as a file, prefer
> `$env:NODE_EXTRA_CA_CERTS = 'C:\path\to\corp-root.crt'`, which *adds* trust
> instead of removing it.

> **If activation is blocked** — `running scripts is disabled on this system` —
> either lift it for this shell with
> `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, or skip
> activation entirely and call the interpreter by full path:
> `.\.venv\Scripts\python -m pip install -e .`,
> `.\.venv\Scripts\pytest -m smoke --env=shopmock_v1`.

> **Activation is per-terminal — but IDE terminals do it for you.**  PyCharm and
> VS Code auto-activate the project interpreter in their integrated terminal
> (look for the `(.venv)` prefix on the prompt); in a plain PowerShell window you
> run `Activate.ps1` yourself.  Put `TEST_PASSWORD` / `TEST_ADMIN_PASSWORD` in
> the repo-root `.env` (copy `.env.example`) and they apply in every window —
> `conftest.py` loads that file into the process environment at import.  An
> exported variable still wins over the file.  A pytest run with
> `TEST_PASSWORD` neither exported nor in `.env` skips the whole session — and
> the framework then exits **4**, not 0, so it cannot pass for a green build
> (see [CI hints](#ci-hints)).

> **Older PyCharm (2022.x–2023.x) cannot manage this interpreter.**  It installs
> and lists packages with its bundled pip 20.3.4, which imports `distutils` —
> removed from the standard library in Python 3.12 — so creating a venv from the
> IDE fails with `ModuleNotFoundError: No module named 'distutils'`, the package
> list stays empty, and the version label may read as an older Python.  **Do not
> click "Install packaging tools"**: it runs that same pip and can downgrade the
> working pip in your venv.  Upgrading the IDE fixes all three; on a current
> PyCharm, create the venv with step 1 and attach it via *Add Interpreter → Add
> Local Interpreter → **Existing** → `.venv\Scripts\python.exe`*.

> A large `deselected` count is expected: the framework's own tests are opt-in
> (`pytest -m framework`), and on `--env=shopmock_v1` the `@pytest.mark.v2` tests
> do not apply.

> The seeded credentials are defined in `mock_app/v{1,2}/seed.py`.
> `config/environments.json` holds password **sentinels only**; the real values
> come from `TEST_PASSWORD` / `TEST_ADMIN_PASSWORD` at runtime.

---

## Project structure

```
playwright-python-pom-starter/
├── config/
│   ├── env_model.py                # Environment dataclass (typed env config)
│   ├── environments.example.json   # Template for environments.json
│   ├── environments.json           # Per-env URLs, credentials, app version  (.gitignored)
│   ├── categories.json             # how Allure sorts the failures (RUNNING.md 4.1)
│   └── settings.py                 # Pydantic Settings with FW_* env-var overrides
├── core/
│   ├── base_page.py                # BasePage — thin: navigation, readiness, native page-level toolkit
│   ├── page_factory.py             # PageFactory + @version_page decorator + registry
│   └── types.py                    # AppVersion + VERSION_MARKERS, Browser
├── infrastructure/
│   ├── browser_manager.py          # Launch + context kwargs builders for pytest-playwright
│   └── action_logging.py           # Action/locate trail over the native API + named()
├── pages/
│   ├── *.py                        # 25 page objects (subclass BasePage; Locator getters inline)
│   ├── components/
│   │   ├── customer_navbar.py
│   │   ├── admin_navbar.py
│   │   └── flash_messages.py
│   └── versions/
│       ├── __init__.py             # @version_page autodiscovery + sanity sweep
│       ├── v1/                     # empty by design — v1 IS the baseline
│       └── v2/                     # 15 v2-only overrides (data-testid)
├── workflows/
│   ├── auth_workflow.py            # login / register / logout
│   ├── catalog_workflow.py         # browse → add to cart
│   ├── checkout_workflow.py        # version-aware (single-page v1, four-step v2)
│   └── admin_workflow.py           # admin product CRUD
├── test_data/                      # Seeded constants + unique-* factories
│   ├── users.py                    # CUSTOMER_JOHN, CUSTOMER_JANE, ADMIN, unique_email()
│   ├── products.py                 # SKU_* constants, unique_sku()
│   ├── categories.py
│   ├── coupons.py
│   ├── admin_routes.py             # Every admin address, for the permission tests
│   ├── checkout_types.py           # ShippingAddress, MockCard — leaf types, so pages/ imports SHAPES only
│   └── checkout_data.py            # DEFAULT_SHIPPING, VALID_CARD (instances, read from the seeded customer)
├── tests/
│   ├── conftest.py                 # Fixtures, hooks, CLI options
│   ├── constants/                  # messages.py, order_status.py, user_roles.py
│   ├── e2e/                        # conftest.py (sign-in fixtures) + e2e tests, marked smoke / regression / v2 / destructive / parallel_safe
│   ├── unit/                       # Browser-free framework unit tests (auto-marked framework)
│   ├── demo_seeded_defects.py      # Two tests that fail on purpose; runs only when named
│   ├── test_no_direct_page_construction.py   # Guard: build every page via PageFactory
│   ├── test_named_timeout_tiers.py            # Guard: waiting sites name a timeout tier
│   ├── test_versioning.py                     # Guard: @version_page registry resolution
│   ├── test_marker_taxonomy.py                # Guard: >=1 run marker + registered markers
│   ├── test_no_inline_selectors.py            # Guard: public page-object methods build no selector themselves
│   ├── test_assertion_strength.py             # Guard: no e2e test that cannot fail (no assert, presence check, tautology)
│   ├── test_wiring_contract.py                # Guard: mechanisms that report success while checking nothing
│   ├── test_readiness_contract.py             # Guard: every page can be waited on, every navigation returns through that wait
│   ├── test_test_case_corpus.py               # Guard: test-cases/ headers, and each case and its test naming each other
│   └── test_layer_contract.py                 # Guard: no asserts in pages/workflows/core, no locators in workflows/e2e tests, pages/ imports on an allowlist
├── utils/
│   ├── screenshot.py               # Allure failure artefacts + console buffer
│   ├── money.py                    # Decimal price parser
│   ├── text_match.py               # Word-boundary text matcher
│   ├── selector_escape.py          # css_string() / xpath_literal() — MANDATORY on interpolated selectors
│   └── secret.py                   # Secret wrapper — masks credentials in reprs, logs, Allure params
├── mock_app/                       # Flask SUT — two versions side-by-side
│   ├── v1/                         # Semantic IDs, single-page checkout, flat catalog
│   ├── v2/                         # data-testid, four-step checkout, categories…
│   ├── run_v1.py / run_v2.py / run_all.py
│   └── smoke_v1.py / smoke_v2.py
├── test-cases/                     # Manual test cases + user stories; @allure.testcase links here
├── scripts/
│   └── pre-commit-checklist.sh     # compileall + pyflakes + collect + `pytest -m framework` (a git pre-commit hook)
├── .cursor/                        # AI-agent config: rules, skills, post-edit hook (.cursor/README.md)
├── reports/                        # (gitignored) Allure + HTML + Playwright artefacts
├── downloads/                      # (gitignored) files the SUT hands a test, per environment (RUNNING.md 4.4)
├── .pytest-tmp/                    # (gitignored) pytest's tmp_path root, kept out of %TEMP% (RUNNING.md 3.9)
├── pyproject.toml                  # Project metadata + deps (pip install -e .)
├── pytest.ini                      # Markers, addopts, log + artefact policy
├── requirements.txt                # Same dependency set, for CI installs
├── check_session.py                # "Am I signed in?" probe for the SSO knobs (RUNNING.md 3.8)
├── allurerc.mjs                    # hands config/categories.json to Allure 3
├── .env.example                    # Template for the repo-root .env (FW_* knobs, TEST_* passwords)
├── shopmock-testy-przewodnik.md    # Polish walkthrough: running the suite against ShopMock
├── LICENSE                         # MIT
├── README.md
├── CONTRIBUTING.md                 # How to add pages / components / workflows / tests
├── RUNNING.md                      # How to run the suite and read the reports
└── INTENTIONAL_DECISIONS.shared.md  # Why each convention is what it is
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        TEST LAYER                           │
│  tests/e2e/test_*.py — assertions, Allure annotations       │
│  tests/conftest.py   — fixtures, hooks, CLI options         │
│  tests/constants/    — messages, statuses, roles            │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
               ▼                              ▼
┌──────────────────────────┐   ┌──────────────────────────────┐
│     WORKFLOW LAYER       │   │      CONFIG LAYER            │
│  workflows/              │   │  config/settings.py          │
│  Composes page objects   │   │    Pydantic-validated,       │
│  into business flows.    │   │    FW_* env var overrides    │
│  Returns page objects;   │   │  config/environments.json    │
│  never asserts.          │   │    Per-env URLs, creds,      │
│                          │   │    app version               │
└──────────┬───────────────┘   │  config/env_model.py         │
           │                   │    Typed Environment         │
           ▼                   └──────────────────────────────┘
┌─────────────────────────────────────────────────────────────┐
│                       PAGE LAYER                            │
│  pages/*.py           — page objects: Locator getters,      │
│                         queries + actions (web-first)       │
│  pages/components/    — reusable UI fragments (navbar,flash)│
│  pages/versions/v2/   — v2-specific overrides (data-testid) │
└────┬─────────────────────────────────────────────────┬──────┘
     │            ┌──────────────────────────────────┐ │
     │            │       PAGE FACTORY               │ │
     │            │  core/page_factory.py            │ │
     │            │  @version_page decorator         │ │
     │            │  Registry + autodiscovery        │ │
     │            └──────────────────────────────────┘ │
     ▼                                                 ▼
┌─────────────────────────┐   ┌───────────────────────────────┐
│       CORE LAYER        │   │   SHARED HELPERS (leaves)     │
│  core/base_page.py      │   │  infrastructure/              │
│    navigation,          │   │    browser_manager.py         │
│    readiness, native    │   │    action_logging.py + named()│
│    toolkit (dialogs,    │   │  utils/                       │
│    tabs)                │   │    screenshot, money,         │
│  core/types.py          │   │    text_match, selector_escape│
│    AppVersion, Browser  │   │    secret                     │
└────────────┬────────────┘   └───────────────────────────────┘
             │                 Imported BY pages/ + tests/ (and
             ▼                 utils/secret.py by config/).  They
   ┌───────────────────┐       are NOT a layer beneath core:
   │  CONFIG LAYER ▲   │       `core` imports neither. Note the
   │  (drawn above)    │       infrastructure/ modules do read
   └───────────────────┘       config/settings.py themselves.
```

**Layering rules:**

* **Tests** assert; they never reach for `page.locator(...)` directly.
  They call page-object methods and assert on the snapshots those
  methods return — which are already settled, because page objects are
  web-first internally (`expect(...)` / `wait_for_url`).
* **Workflows** orchestrate multi-page flows and return page objects.
  Workflows never assert — the test holds that responsibility — and
  never touch `page.locator(...)`.
* **Page objects** expose intention-revealing methods (`click_add_to_cart`,
  `sign_in`, `update_quantity`).  Each owns its locators as native
  Playwright `Locator` `@property` getters (`self.page.locator(...)` /
  `self.page.get_by_*`) and drives them directly (`.click()` /
  `.fill()` / `expect(...)`).
* **BasePage** is thin: it owns navigation, page-readiness, and the
  cross-cutting page-level toolkit (clicks that load a document, JS
  dialogs, downloads and window/tab management).  It carries **no** element/locator helpers — those live
  on the page objects.

---

## Navigation, readiness & the timeout tiers

`BasePage` owns three navigation concerns every page object inherits.

**HTTP-status guard.**  `open(url)` navigates
(`goto(url, wait_until="domcontentloaded")`, bounded by the page-load
tier) and then **checks the response status**: if it is `>= 400`,
`open()` raises `NavigationHTTPError` naming the URL and the exact
status.  Without the guard a 404/500 error page would be treated as a
successful navigation and surface later as a confusing readiness or
locator timeout.  `NavigationHTTPError` subclasses `RuntimeError`, so a
caller can distinguish an **environment** failure (SUT down, route
removed) from a plain programmer-contract `RuntimeError`, while broad
`except RuntimeError` handlers still catch it.  A click that loads a page
raises it too, when that page answers 5xx.

**Readiness anchor.**  Readiness has two halves on one page-unique
element.  `is_page_loaded()` is the snapshot ("rendered right now?") and
defaults to `True`; `wait_until_loaded()` is the blocking wait
(`expect(anchor).to_be_visible(); return self`), and its `BasePage` stub
raises `NotImplementedError`, because there is no safe generic anchor.
`navigate_to_and_wait` confirms the URL and then returns the page through
`wait_until_loaded()`, and so does every action that navigates to a page,
with or without a `PATH` — on a client-rendered SUT the right URL arrives
before the page does.  (`LoginPage.sign_in`, `AdminLoginPage.sign_in` and
`RegisterPage.submit` return their destination without that wait only when
the redirect never comes, so the caller can read the rejection.)  The
class-definition sweep in `__init_subclass__` emits a `UserWarning` when a
`PATH`-bearing page forgets either method (see
[Writing a new page object](#writing-a-new-page-object)), and
`tests/test_readiness_contract.py` turns the `wait_until_loaded` half into
failures: every `PATH` page has one, waits on its `is_page_loaded()` element,
and is never handed back bare.

**Four timeout tiers.**  Instead of one global timeout, `Settings`
declares four named tiers, all in seconds and tunable via `FW_*`.
`BasePage` carries three of them as **seconds** attributes — `self._timeout`,
`self._probe_timeout`, `self._page_load_timeout`.  The seconds→ms conversion
happens *only* at the Playwright boundary, via `self._ms(...)`.  There is one
public millisecond surface — the `page_load_timeout_ms` property — kept as an
escape hatch for adopters, though nothing in ShopMock uses it.  So a page
object writes `timeout=self._ms(self._probe_timeout)`, never
`timeout=self._probe_timeout`.  The fourth tier, `assertion`, is bound once per
session in conftest:

| Tier | Setting (default) | Steers |
|---|---|---|
| probe     | `FW_PROBE_TIMEOUT` (2.0 s)       | shortest tier — optional / expected-absent element probes; also the post-`goto` landing grace in `navigate_to_and_wait` |
| default   | `FW_DEFAULT_TIMEOUT` (5.0 s)     | ordinary ACTIONS, and `wait_for` / `expect_popup` / `expect_response` without a `timeout=` — pushed into `set_default_timeout` per page.  For a click that loads a document it covers the click alone, not the server's answer |
| assertion | `FW_ASSERTION_TIMEOUT` (30.0 s)  | `expect(...)` default — bound ONCE per session via `expect.set_options`; a page-object ctor `timeout=` no longer touches it, and a non-standard assertion overrides it locally with `timeout=`.  This is also every page's `wait_until_loaded()` (an `expect` on its anchor), so post-navigation readiness follows THIS knob |
| page_load | `FW_PAGE_LOAD_TIMEOUT` (30.0 s)  | every NAVIGATION — pushed into `set_default_navigation_timeout` per page, so a bare `wait_for_url` / `wait_for_load_state` / `go_back` inherits it, as do `page.goto` and the document loaded by a click through `BasePage._click_and_load`. **Not** `navigate_to_and_wait`'s landing grace — that one is on the probe tier — and not the readiness wait that follows a landing (assertion tier), so raising this knob extends neither |

Page objects reach for a tier **by name** rather than hardcoding a literal, so
each waiting site stays self-documenting and independently tunable.  The probe
tier has four consumers: the three post-submit `wait_for_url` calls that may
legitimately never fire because the server re-renders the form on the rejection
path — `login_page.py::sign_in`, `register_page.py::submit` and
`admin_login_page.py::sign_in` — plus `BasePage.navigate_to_and_wait`, for its
post-`goto` landing grace.

The counter-example is worth reading before you reach for `probe` yourself:
`product_page.py::click_add_to_cart` deliberately **inherits the 5 s action
default** instead, and says so inline — its post-redirect sync is a MUST-PASS
wait, not an optional-element probe, so capping it at 2 s would narrow its
tolerance below every other click in the suite.  Pick `probe` only when the
thing you are waiting for may legitimately be absent (see
[INTENTIONAL_DECISIONS.shared.md](INTENTIONAL_DECISIONS.shared.md), *Four-tier
timeout model*).

**Fail-fast ordering.**  A single Pydantic validator enforces the tier
order at startup: `probe ≤ default ≤ assertion ≤ page_load`, and every
tier must be `> 0` and at most 600 (they are SECONDS: `5000` is a value meant in
milliseconds).  A mis-ordered or out-of-range config raises `ValidationError`
before the first test rather than surfacing as a puzzling mid-suite
timeout.

---

## Running tests

```powershell
# Single env, single browser
pytest --env=shopmock_v1 --browser chromium

# v2 env, headed mode, slow motion (good for live debugging)
pytest --env=shopmock_v2 --browser chromium --headed --slowmo=200

# Just the smoke marker
pytest -m smoke --env=shopmock_v1

# All but destructive (safe for parallel)
pytest -m "not destructive" -n auto --env=shopmock_v1

# Single test, with trace always on
pytest tests/e2e/test_checkout.py::TestCheckout::test_customer_can_complete_checkout --tracing=on
```

`--env`, the destructive heuristic and the v1/v2 marker filtering come
from this framework's `conftest.py`.  Everything else (`--browser`,
`--headed`, `--slowmo`, `--tracing`, `--video`, `--screenshot`,
`--output`) comes from `pytest-playwright`.  Four things to know about those:

* `--output=<folder>` replaces the run's own `playwright/` folder.  The plugin
  **empties** that folder first, so never point it at one that holds other files.
* `--base-url=https://pr-42.example.com` runs the tests of the chosen `--env`
  against that address instead of its `APP_URL`: one deployment per branch needs
  no entry of its own.  `PYTEST_BASE_URL` does the same, exported (not in `.env`).
  A `base_url` line in pytest.ini does not change that address: leave it out.
* `--device="iPhone 13"` sets the user agent, touch, pixel ratio and screen size
  of the phone; `FW_WINDOW_*` then sets only the size of a video.  The ShopMock tests fail
  with a phone: its menu is behind the hamburger button there, and the page objects do not
  open it.
* One `--browser` per run: the launch settings follow the first one.

---

## Markers

```
smoke          Quick smoke tests
regression     Everything else (a smoke test is not marked regression too; the whole suite is pytest without -m)
e2e            End-to-end browser flows
framework      Framework-internal unit tests (no real browser)
v2             v2-only feature  (deselected on --env=shopmock_v1)
v1_only        v1-only feature  (deselected on --env=shopmock_v2)
admin          Needs the admin account (added automatically); leave out with -m "not admin"
destructive    Mutates shared seeded state → must run serial
parallel_safe  Mutates state but uses unique entities only → safe under -n auto
read_only      Changes nothing although its name has a mutation verb
no_video       Record no video for this test, whatever --video says (both context paths)
```

`destructive` and `parallel_safe` drive the two-phase CI workflow:

```powershell
# Phase 1 — destructive tests run serial (one worker)
pytest -m destructive --env=shopmock_v2

# Phase 2 — everything else in parallel
pytest -m "not destructive" -n auto --env=shopmock_v2
```

`conftest.py` runs a collection-time heuristic that warns when a test
name suggests mutation (verbs like `create`, `delete`, `submit`,
`register`, `checkout`, …) but the test lacks `@pytest.mark.destructive`,
`@pytest.mark.parallel_safe` and `@pytest.mark.read_only`.  This catches forgotten markers as a
`UserWarning` at collection time rather than as a race-condition failure
under `-n auto` later on.

**Auto-markers by path.**  The collection hook also applies markers by
location — tests under `tests/e2e/` get `@pytest.mark.e2e`, tests under
`tests/unit/` **and** the `tests/test_*.py` guards get
`@pytest.mark.framework` — and one by fixture: a test that uses
`require_admin_credentials`, directly or through `admin_at_dashboard`, gets
`@pytest.mark.admin`.  You never annotate those by hand.  All three
are declared in `pytest.ini` (required under `--strict-markers`, which
the framework runs with).  The same hook deselects version-incompatible
tests (`v2` on a v1 env, `v1_only` on a v2 env; the map is `VERSION_MARKERS` in
`core/types.py`) unless `-m` explicitly names that marker.

That comparison is exact: the environment's `APP_VERSION` must equal an
`AppVersion` member value (`"1.0"` / `"2.0"`) character for character.
`Environment.app_version` is a bare `str`, so `from_dict` accepts a `"2"`,
`"v2"` or `"2.0 "` — and version deselection then fails OPEN, leaving the `v2`
tests selected.  The hook emits a `UserWarning` naming the offending value and
the members it could have matched.

That warning is a *diagnosis*, not the only defence.  The run does not go green:
the `settings` fixture feeds the same raw string into `Settings(app_version=…)`,
whose field is typed `AppVersion` rather than `str`, so pydantic rejects it and
every test that reaches that fixture ERRORS at setup.  The warning's job is to
name the cause at collection time, ahead of the cascade — without it the
`ValidationError` reads as a framework bug rather than a one-character typo in
`environments.json`.  (`pytest -m framework` never requests that fixture and is
unaffected.)

An *empty* value stays silent here, because it is already handled earlier:
`pytest_sessionstart` runs the entry through `Environment.from_dict`, which
requires `APP_VERSION` to be present and non-empty, and ends the session with a
single `UsageError` before collection.  Neither case needs a second voice.

---

## Framework guard tests

Alongside the browser e2e suite, the framework ships **browser-free**
tests that enforce its own architecture and fail the build when a rule is
broken.  Most AST-scan the sources; `test_versioning.py` instead inspects the
`PageFactory` registry at runtime.  None of them needs the SUT.

**Guard tests (`tests/`):**

| Test | Enforces |
|---|---|
| `test_no_direct_page_construction.py` | Every page object is built through `PageFactory.create(...)`.  It AST-scans `pages/`, `workflows/`, and `tests/` and fails on any direct `SomePage(page, …)` construction.  Line-level opt-out: a `# allow-direct-construct` marker. |
| `test_versioning.py` | The `@version_page` registry resolves the V2 override for a versioned page, `create()` honours the active version, and a bad version string raises `TypeError` at decoration time (never reaching the registry).  Under `pages/versions/`, a page class without `@version_page` fails, and so does a private getter that overrides nothing and is read nowhere: a misspelled override. |
| `test_marker_taxonomy.py` | Every `tests/e2e/test_*` function carries **at least one run marker** (today `smoke` / `regression`) and **exactly one** `@allure.severity`, and every marker added programmatically in `conftest.py` is registered in `pytest.ini` (unregistered markers `INTERNALERROR` under `--strict-markers`).  A test outside `tests/e2e/` that takes a browser fixture as an argument fails too: the guards do not read it there, and a plain `pytest` skips it (`playwright` is allowed in a folder of its own such as `tests/api/`).  So does a test pytest never collects: in a file not named `test_*.py` or a class not named `Test*`. |
| `test_named_timeout_tiers.py` | Every waiting site in `pages/`, `workflows/`, `core/`, `utils/` and `tests/e2e/` names a timeout tier (`self._probe_timeout` / `self._timeout` / `self._page_load_timeout`) instead of a bare numeric literal — in `timeout=` / `…_timeout=` / `timeout_ms=`, in `_ms(…)`, as the duration of `wait_for_timeout` / `set_default_timeout`, and as the DEFAULT of a `…timeout` / `…settle` parameter, which pins every caller that omits it — so it stays tunable via `FW_*`.  `sleep(…)` is rejected outright.  Line-level opt-out: a `# allow-raw-timeout` marker. |
| `test_no_inline_selectors.py` | A public, non-property method in `pages/` / `workflows/` — or an `__init__` — never writes a selector itself (`.locator("…")` / `get_by_*("…")` with a literal, an f-string, or one built with `+`, `%` or `.format()`, positional or `selector=`): selectors live in named `@property` getters, a value-dependent one in a private builder (`_row_for(name)`).  No baseline.  Line-level opt-out: an `allow-inline-selector` marker with the reason beside it. |
| `test_assertion_strength.py` | No `tests/e2e/` test that cannot fail: one with no assertion, one whose every assertion only checks a widget is present (`assert x.count() > 0`, `x.get_row_count() > 0`, `0 < len(x)`, a bare `assert x.count()` or `assert x.is_visible()` — a presence check next to real assertions is a legal precondition), a reading compared with itself (the same expression on both sides, or a value copied on the line before), a constant (`assert True`, `assert (x, "message")`), a method without its `()` (`assert x.is_visible`), or an assertion whose failure an `except` / `suppress` swallows. Two different readings of one page object — the cart total against the navbar badge — are a cross-surface check, not a tautology. |
| `test_wiring_contract.py` | Mechanisms that keep reporting success while doing nothing: a `pages/` / `workflows/` directory without `__init__.py` (the pkgutil sweeps skip it), a guard scan root that no longer exists, a read of a `Settings` attribute that does not exist (chained off `get_settings()`, through a local bound from it, or off a `settings: Settings` parameter), an environment entry without `APP_URL` / `APP_VERSION`. |
| `test_readiness_contract.py` | Every `PATH` page (base and v2 override) has a `wait_until_loaded()` below `BasePage` — the base stub raises `NotImplementedError` — and every page defining both readiness methods waits on the same element its `is_page_loaded()` reads; no method in `pages/` returns a page bare after waiting for its `x.PATH` (anywhere in the method, not only on the next line — the three post-submit methods may do so only in their timeout handler), and no page syncs on another page object's private element (`expect(detail._number)`).  A native `.click()` whose next wait is a URL or the page title loads a page, so it must be `_click_and_load`.  Each detector has a self-test. |
| `test_test_case_corpus.py` | The manual cases in `test-cases/` keep the header `test-cases/README.md` defines (title, the six header lines with their allowed values, a steps table opening with the preconditions, a result for every later step, messages in quotes rather than bold); every **Story:** line names criteria its story has, or links a tracker; no file in the folder is left unread; a case's **Automated by:** test exists and carries `@allure.testcase("SM-TC-NNN")` back — both or neither, one test per case; the case's **Suite**, **Mutates** and **Version** match that test's markers; and the index in `test-cases/README.md` lists every case as it is.  Its readers have self-tests. |
| `test_layer_contract.py` | The POM layer contract, as an invariant rather than a convention: `pages/`, `workflows/` and `core/` never `assert`; `workflows/` + `tests/e2e/` never build a `Locator` (`.locator(...)`, `get_by_*`) or call `expect(...)`; nothing calls an action or a read on `page` with a selector (`page.click("#x")`, `page.fill(...)`, `page.wait_for_selector(...)`); and `pages/` imports only what `_PAGES_IMPORT_ALLOWLIST` grants — `core/`, the named leaf helpers, the `test_data/` parameter types — so a page can never import a workflow, not even lazily inside a method; and `core/`, `utils/`, `infrastructure/`, `config/` import nothing from `pages/`, `workflows/`, `tests/` or `test_data/`.  Line-level opt-out: an `# allow-layer-breach` marker. |

**Unit tests (`tests/unit/`, no browser):** each module pins one
seam the e2e suite cannot reach — what follows is a sample, not an
inventory.  They cover the action-logging wrappers, the `@reader_step`
decorator every `get_*` reader carries, and `BasePage`; the
`Settings` knobs, the `FW_*` env sweep, the route `.env` takes to
reach them and the ledger of the few variables read raw past `Settings`;
the destructive-name heuristic and the selector-escape helpers; the
verdict lines in `test.log`, the human-readable report durations and the
self-repairing pytest temp root; the three corporate-auth mechanisms
(persistent profile, client certificate, injected `storage_state`); the
run-owned directories and the download helpers; the persistent-profile
path — trace/video/screenshot wiring and prompt silencing; report
isolation and the rerun/fixture-recovery floor; the framework tests' own
opt-in; and the session-level guards: which run shape probes the SUT
(serial fixture vs xdist controller), who must be able to load
`environments.json`, and the rule that a run collecting tests but
executing none exits 4 rather than 0.  Those three session-level guards
are invariants a future edit to `conftest.py` could quietly break.

Both groups are auto-marked `framework` by `conftest.py` — `tests/unit/` **and**
the `tests/test_*.py` guards — so one marker selects every browser-free test.

**They are OPT-IN.**  They answer a different question from the e2e suite — *is
the framework sound* rather than *is the SUT sound* — so they stay out of a run
unless the command line asks for them, and a plain `pytest` collects e2e only.
Asking for them means any of:

```powershell
pytest -m framework                       # the marker (also `-m "framework or smoke"`)
pytest tests/unit                         # the folder, a file in it, or a nodeid
pytest tests/test_versioning.py           # a guard file
```

`-k` deliberately does **not** opt in — it is a filter, not a switch, and a name
search is normally aimed at the e2e suite.  To search the framework tests' names
too, combine it: `pytest -k timeout -m framework`, or `pytest tests/unit -k timeout`.

A run that drops them says so in the collection log (`N framework test(s) not
selected — they are opt-in`), and they are **deselected**, never skipped, so
they can never appear green in a report that did not execute them.

Two consequences worth internalising: **CI must run both commands** (see
[CI hints](#ci-hints)), and a framework test never sees your exported `FW_*`
variables — an autouse fixture strips them, because a bare `Settings()` in a unit
test would otherwise assert against whatever you last exported in that terminal
rather than against the default.

---

## Configuration

Settings is split in two:

### `config/settings.py` — framework-wide knobs (Pydantic, `FW_*` env vars)

All framework knobs are fields on a Pydantic `Settings` model read under
the `FW_` prefix (`env_prefix="FW_"`), evaluated once at construction.
Config comes from the **process** environment (`$env:FW_...` /
`export FW_...`), and `tests/conftest.py` loads the repo-root `.env` into
that environment before anything reads settings — so a file and an export
are the same thing to the model, and an export wins over the file.  The
file is deliberately NOT bound to the model (`env_file=`): that source
ignores `env_prefix` and hands every key over, so a non-`FW_` line like
`TEST_PASSWORD` would trip `extra="forbid"`.  Note: `extra="forbid"` does **not** catch a mistyped
`FW_*` var coming from the process environment — pydantic-settings' env
source silently drops unknown `FW_`-prefixed keys, so
`FW_BROWSEER=chromium` is **ignored**, not rejected.  (`forbid` only
guards against stray keys passed programmatically / via init.)  That gap
is closed by the **`assert_known_env_vars()` sweep**: at
conftest import it scans the process env and
**fails fast** naming every `FW_*` key that matches no `Settings` field —
so `FW_BROWSEER=chromium` now aborts the run instead of silently running
Chromium on defaults.

This is the single, complete reference for every steering variable.

| Variable | Default | Steers |
|---|---|---|
| `FW_APP_VERSION` | `1.0` | version the `PageFactory` resolves page subclasses for. **Inside pytest this knob never steers**: the selected environment's `APP_VERSION` overwrites it, and `APP_VERSION` is a REQUIRED key — an entry without one is rejected at session start — so `--env` wins every time, with no exception. Exporting `FW_APP_VERSION=2.0` to "try the v2 page objects" changes nothing and warns about nothing; the version stays whatever `--env` says (`shopmock_v1` by default). Pass `--env=shopmock_v2` instead. The knob is for code that resolves page objects OUTSIDE a pytest session |
| `FW_BROWSER` | `chromium` | engine — `chromium` / `firefox` / `webkit` |
| `FW_HEADLESS` | `false` | run headless |
| `FW_IN_CONTAINER` | `false` | Docker / CI — adds `--no-sandbox` + `/dev/shm` workaround |
| `FW_IGNORE_HTTPS_ERRORS` | `true` | tolerate TLS errors in the browser context |
| `FW_BROWSER_CHANNEL` | `chrome` | real branded browser — `chrome` / `msedge` / … .  **Requires that browser installed**; set `chromium` (or `bundled` / `none` / empty) for Playwright's own engine, which needs no system install — that is what containers and CI runners want.  Chromium engine only.  See [Authenticating against SSO](#authenticating-against-sso--certificate-suts) |
| `FW_USE_BROWSER_PROFILE` | `false` | keep a persistent on-disk browser profile, so an interactive login survives between runs |
| `FW_USER_DATA_DIR` | `.browser-profile` | where that profile lives (relative → repo root; suffixed per environment and per xdist worker: `.browser-profile-shopmock_v1-gw0`) |
| `FW_USE_STORAGE_STATE` | `false` | inject a previously captured session |
| `FW_STORAGE_STATE` | `auth.json` | path to that `storage_state` JSON; a relative one starts at the repository root |
| `FW_DOWNLOAD_DIR` | `downloads` | where a page object files what the SUT hands it (an export), per environment: `downloads/shopmock_v1/` (relative → repo root; gitignored) |
| `FW_ACCEPT_DOWNLOADS` | `false` | whether the BROWSER may write a download to disk — **off on purpose, the opposite of Playwright's default**: on a managed corporate machine that write killed the browser about half the time. The `download` event still fires with its URL, and `BasePage._download_via` reads the file over the session instead. Turn it on for a SUT whose file a GET replay cannot fetch (a POST export, a one-time link, a revoked `blob:`): `_download_via` then reads the browser's own copy. See [RUNNING.md 4.4](RUNNING.md#44-downloaded-files) |
| `FW_ENV_NAME` | `""` | not a knob: the `settings` fixture fills it from `--env`, and it names the profile, download and report directories so two environments can run at once. Exporting it is refused at startup with a pointer to `--env`, since the run would overwrite it anyway |
| `FW_USE_CLIENT_CERT` | `false` | present a client certificate (mTLS) to the IdP |
| `FW_CLIENT_CERT_ORIGIN` | `""` | EXACT origin the certificate is valid for (required when the gate is on) |
| `FW_CLIENT_CERT_PFX` | `""` | PFX / PKCS#12 bundle — **or** the PEM pair below |
| `FW_CLIENT_CERT_PATH` | `""` | PEM certificate (pairs with the key below) |
| `FW_CLIENT_CERT_KEY_PATH` | `""` | PEM private key |
| `FW_CLIENT_CERT_PASSPHRASE` | `""` | passphrase for the bundle / key — masked in every diagnostic |
| `FW_PROBE_TIMEOUT` | `2.0` | shortest tier — optional / expected-absent probes (seconds) |
| `FW_DEFAULT_TIMEOUT` | `5.0` | default ACTION tier — per-page `set_default_timeout` (seconds) |
| `FW_ASSERTION_TIMEOUT` | `30.0` | session-global `expect(...)` default, bound once in conftest; per-assertion `timeout=` overrides locally (seconds) |
| `FW_PAGE_LOAD_TIMEOUT` | `30.0` | Every NAVIGATION (seconds): `page.goto`, plus a bare `wait_for_url` / `wait_for_load_state` / `go_back` — they inherit it through the per-page `set_default_navigation_timeout` — plus `wait_for_page_load()` / `wait_for_network_idle()`.  Does **not** extend `navigate_to_and_wait`'s landing grace, which is on the probe tier; see the tier table above |
| `FW_WINDOW_WIDTH` | `1920` | browser width — in HEADLESS this is the context **viewport**, so changing it changes what the tests see (responsive breakpoints included) |
| `FW_WINDOW_HEIGHT` | `1080` | browser height — same caveat |
| `FW_LOCALE` | *(empty)* | the user's language, e.g. `pl-PL` (`navigator.language`, `Accept-Language`, date and number formats); empty = the browser's own, which differs between machines and between headed and headless. Set it when a test reads dates, numbers or translated text |
| `FW_TIMEZONE` | *(empty)* | the user's time zone, e.g. `Europe/Warsaw`; empty = the machine's |
| `FW_VIDEO_WIDTH` | `0` | video width; `0` inherits `FW_WINDOW_WIDTH`. Separate knob so a recording can be made lighter **without** moving the viewport under the tests |
| `FW_VIDEO_HEIGHT` | `0` | video height; `0` inherits `FW_WINDOW_HEIGHT`. Resolution is Playwright's only video lever — no bitrate, no fps, fixed codec. Both must be set together or neither — half a size is rejected at startup. Savings are content-dependent (VP8 compresses a static page well at any size) |
| `FW_SLOW_MO_MS` | `0` | slow-motion delay between actions (ms); `--slowmo` mirrors it |
| `FW_LOG_ACTIONS` | `true` | log native actions through the FW logger (master switch) |
| `FW_LOG_LOCATES` | `true` | log read/query ops at DEBUG (auto-suppressed under xdist unless set explicitly) |
| `FW_LOG_LOCATE_VALUES` | `true` | show actual read/fill values (secrets masked by keyword, except on message elements) vs redact-to-length |
| `FW_MASK_PERSONAL_DATA` | `false` | additionally keyword-mask personal data (email / name / address / phone) — off by default on test rigs with fabricated seed data |
| `FW_ALLURE_READ_STEPS` | `true` | whether the read/query trail and the `get_*` reader steps also become Allure steps |
| `FW_ALLURE_ASSERT_STEPS` | `true` | whether each `expect(locator).<matcher>()` also becomes an Allure step |
| `FW_REQUIRE_AUTHENTICATION_DATA` | `true` | require `TEST_PASSWORD` (+ `TEST_ADMIN_PASSWORD` when the env has an admin); set `false` for a login-less SUT (SSO / anonymous) |
| `FW_SCREENSHOT_ON_FAILURE` | `true` | attach screenshot/HTML/console to Allure on failure |
| `FW_ALLURE_RESULTS_DIR` | `reports/allure-results` | fallback dir; conftest overrides with a timestamped dir |
| `FW_REPORT_PER_RUN_DIR` | `true` | groups every run artefact under one `reports/run_<timestamp>_<env>/` (e.g. `run_2026-11-23_14-22-45_shopmock_v1`); `false` restores the flat `reports/<artefact>_<timestamp>` layout |

The four timeout tiers are cross-validated at startup (fail-fast
ordering) — see
[Navigation, readiness & the timeout tiers](#navigation-readiness--the-timeout-tiers).
The three `FW_LOG_*` knobs (plus `FW_ALLURE_READ_STEPS` / `FW_ALLURE_ASSERT_STEPS`) are explained in
[Logging & action trail](#logging--action-trail).

> **A set-but-empty `FW_*` value** is the CI-template shape —
> `FW_SCREENSHOT_ON_FAILURE: ${{ inputs.shots }}` with no input renders to `""`
> — and the two halves of the schema treat it differently.  An empty or
> whitespace-only **boolean** knob is read as *unset*: the key is dropped and
> the `Default` column above applies.  An empty **path** whose gate is ON is a
> hard `ValueError`, not a fallback — `FW_USE_BROWSER_PROFILE` with an empty
> `FW_USER_DATA_DIR`, `FW_USE_STORAGE_STATE` with an empty `FW_STORAGE_STATE`,
> `FW_USE_CLIENT_CERT` with an empty `FW_CLIENT_CERT_ORIGIN` — because a gate
> that is on with nothing behind it would otherwise run the whole suite
> unauthenticated.  An empty **number** or **choice** (`FW_DEFAULT_TIMEOUT`,
> `FW_BROWSER`) is a validation error as well.  See
> [INTENTIONAL_DECISIONS.shared.md](INTENTIONAL_DECISIONS.shared.md), *A
> set-but-empty boolean knob is UNSET, not OFF*.

CLI flags from `pytest-playwright` override the env vars at runtime
(e.g. `--browser firefox`, `--headed`, `--slowmo`); the session mirrors
the active `--browser` / `--headed` / `--slowmo` / `--browser-channel`
back into the `Settings` singleton.  The fourth is easy to miss and matters
most: with the default channel `chrome`, a dropped `--browser-channel` would
silently run Google Chrome and report green — precisely the failure the
branded-channel default exists to make impossible.

### Runtime credentials — `TEST_*` env vars (never `Settings` fields)

Passwords are deliberately **not** `FW_*` fields, so real secrets never
enter the settings schema.  They are read straight from the process
environment — exported, or from the gitignored repo-root `.env`, which
conftest loads into the environment at import:

| Variable | Supplies | Notes |
|---|---|---|
| `TEST_PASSWORD` | seeded customer password (`Pass123!`) | injected into the env's `USER_PASSWORD`; if `FW_REQUIRE_AUTHENTICATION_DATA` is on and it is missing, the e2e tests skip and the run ends with exit code 4, whatever else passed |
| `TEST_ADMIN_PASSWORD` | seeded admin password (`Admin123!`) | needed by every test marked `admin` when the env block declares an `ADMIN_EMAIL`; without it those tests skip and the run ends with exit code 4 |
| `TEST_<ROLE>_PASSWORD` | the password of a role you added, e.g. `TEST_MANAGER_PASSWORD` | fills the field `manager_password` of `Environment`; see CONTRIBUTING §6, "Add a role" |

> **Privacy note:** secrets (password / card / token) are keyword-masked
> **always**, with one carve-out: an element that carries a MESSAGE rather
> than a value (`text-danger` / `invalid-feedback` / `form-text`) is never
> masked, because a keyword landing in a validation string is not a reason
> to hide it.  Personal data (email / name / address / phone) is visible by
> default — the shop's seed data is fabricated, and masking `'Doe'` to
> `'****'` would hurt log diagnostics — but flips to masked with
> `FW_MASK_PERSONAL_DATA=true` for environments carrying real data.
> That switch covers the log, not the evidence of a failure: screenshots, the
> page source, step parameters in Allure and `trace.zip` still show the page.
> Only a `Secret`, what was typed into a secret field and tokens in addresses are taken
> out of everything: logs, errors, Allure steps, the page source and the console, also
> out of steps and assertions of your own. Screenshots and the trace keep them (the full
> list is in INTENTIONAL_DECISIONS.shared.md §22).
> A token is known by the name of its parameter: `token`, `api_key`, `signature`, a long
> `code` and a few more (`_TOKEN_PARAMETERS` in `utils/secret.py`, add your own there), a
> JSON Web Token by its shape. Any other token your test knows, for example
> `/reset/<token>` from an e-mail, is hidden once you register it on a line of its own:
> `Secret(token)`. Put the plain `token` into the address: a `Secret` there turns into
> `****`.
> With real data also set `FW_SCREENSHOT_ON_FAILURE=false`, run with
> `--screenshot=off --tracing=off`, and keep the reports inside the team.
> `FW_LOG_LOCATE_VALUES=false` redacts every read and fill value down to
> `<N chars>` regardless.

### `config/environments.json` — per-env URLs + creds (gitignored)

```jsonc
{
  "shopmock_v1": {
    "APP_VERSION": "1.0",
    "APP_URL": "http://localhost:5001",
    "USER_EMAIL": "customer@shopmock.io",
    "USER_NAME": "John Doe",
    "USER_PASSWORD": "__SET_VIA_TEST_PASSWORD_ENV_VAR__",
    "ADMIN_EMAIL": "admin@shopmock.io",
    "ADMIN_NAME": "Site Admin",
    "ADMIN_PASSWORD": "__SET_VIA_TEST_ADMIN_PASSWORD_ENV_VAR__"
  },
  "shopmock_v2": { … }
}
```

Passwords are sentinel-only in the JSON and **must** be supplied via
the `TEST_PASSWORD` / `TEST_ADMIN_PASSWORD` env vars.  A missing
`TEST_PASSWORD` skips the whole session; a missing `TEST_ADMIN_PASSWORD`
skips only the admin tests.  Either way the run ends with exit code **4**, so a
renamed CI secret cannot pass for a green build.  To leave the admin tests out
on purpose, select the rest: `pytest -m "not admin"`.

### Which file does what — the practical answer

> **`.env`** = how the tests should behave **on your machine**.
> **`config/environments.json`** = **where** the app lives and **which accounts** it has.
>
> Rule of thumb: if a teammate should have it **the same**, it belongs in
> `environments.json`.  If it is your local preference, it belongs in `.env`.
> **Both files are gitignored** — what travels is the tracked template,
> `config/environments.example.json`, which is where "the same" actually lives.

**What may go in `.env` — anything, except that `FW_` is reserved.**  It is an
ordinary environment file, so put whatever you like in it (a Jira token, a
path, your own flag): keys without the `FW_` prefix are loaded into the
environment and simply never offered to `Settings`.

Exactly one family is closed: **a name starting with `FW_` must match a
`Settings` field**, because those are configuration names you type from memory,
where a typo would otherwise run the whole suite on defaults and report green.

```bash
# .env  — copy from .env.example
TEST_PASSWORD=Pass123!          # no FW_ prefix → free-form, ignored by Settings
TEST_ADMIN_PASSWORD=Admin123!
JIRA_TOKEN=abc123               # your own variable — perfectly fine
FW_HEADLESS=true                # FW_ prefix → must be one of the fields below (FW_ENV_NAME is refused: --env fills it)
FW_PAGE_LOAD_TIMEOUT=60
FW_MY_KNOB=x                    # ← RuntimeError at startup: unknown FW_* variable
```

**The complete list of accepted `FW_*` variables** — one per field on
`Settings` (`config/settings.py`).  Nothing else with this prefix is allowed:

| Group | Variables |
|---|---|
| Version / environment | `FW_APP_VERSION`, `FW_ENV_NAME` (filled from `--env`; exporting it is refused) |
| Browser | `FW_BROWSER`, `FW_HEADLESS`, `FW_BROWSER_CHANNEL`, `FW_IN_CONTAINER`, `FW_IGNORE_HTTPS_ERRORS`, `FW_WINDOW_WIDTH`, `FW_WINDOW_HEIGHT`, `FW_LOCALE`, `FW_TIMEZONE`, `FW_VIDEO_WIDTH`, `FW_VIDEO_HEIGHT`, `FW_SLOW_MO_MS` |
| Timeouts (seconds) | `FW_PROBE_TIMEOUT`, `FW_DEFAULT_TIMEOUT`, `FW_ASSERTION_TIMEOUT`, `FW_PAGE_LOAD_TIMEOUT` |
| Authentication | `FW_USE_BROWSER_PROFILE`, `FW_USER_DATA_DIR`, `FW_USE_STORAGE_STATE`, `FW_STORAGE_STATE`, `FW_USE_CLIENT_CERT`, `FW_CLIENT_CERT_ORIGIN`, `FW_CLIENT_CERT_PFX`, `FW_CLIENT_CERT_PATH`, `FW_CLIENT_CERT_KEY_PATH`, `FW_CLIENT_CERT_PASSPHRASE`, `FW_REQUIRE_AUTHENTICATION_DATA` |
| Logging | `FW_LOG_ACTIONS`, `FW_LOG_LOCATES`, `FW_LOG_LOCATE_VALUES`, `FW_MASK_PERSONAL_DATA`, `FW_ALLURE_READ_STEPS`, `FW_ALLURE_ASSERT_STEPS` |
| Reporting | `FW_SCREENSHOT_ON_FAILURE`, `FW_ALLURE_RESULTS_DIR`, `FW_REPORT_PER_RUN_DIR` |
| Downloads | `FW_DOWNLOAD_DIR`, `FW_ACCEPT_DOWNLOADS` |

Defaults and the meaning of each knob are in the `FW_*` table earlier in this
section.  To print the live list straight from the model:

```bash
python -c "from config.settings import Settings; print('\n'.join('FW_'+n.upper() for n in Settings.model_fields))"
```

**What may go in `config/environments.json`.**  Five keys are mandatory;
`ADMIN_*` are optional (their absence means "this environment has no admin").
Any other key is an error, unless it starts with `_` — see below.

```json
"my_qa": {
    "APP_URL":       "https://qa.example.com",
    "APP_VERSION":   "2.0",
    "USER_EMAIL":    "tester@example.com",
    "USER_NAME":     "Test User",
    "USER_PASSWORD": "__SET_VIA_TEST_PASSWORD_ENV_VAR__",
    "ADMIN_EMAIL":   "admin@example.com",
    "ADMIN_NAME":    "Admin User",
    "ADMIN_PASSWORD":"__SET_VIA_TEST_ADMIN_PASSWORD_ENV_VAR__"
}
```

Select it with `pytest --env=my_qa`.

**`config/env_model.py` decides what is read from this file.**  The JSON is
just data; the `Environment` dataclass is the schema, and it is the single
place that defines which keys exist at all:

```python
# config/env_model.py — the eight fields that exist
app_url: str            # ┐
app_version: str        # │
user_email: str         # ├─ _REQUIRED_KEYS — absence is a hard error
user_name: str          # │
user_password: str      # ┘
admin_email: str = ""   # ┐
admin_name: str = ""    # ├─ optional; empty means "no admin on this environment"
admin_password: str = ""# ┘

# …and from_dict() fills each of them from the key with its name in capitals.
```

It also validates *sensibility*, not just presence: no required value may be
empty (except `USER_PASSWORD`, which the env var overrides anyway), `APP_URL`
must parse as an http(s) URL with a host, and a `USER_EMAIL` / `ADMIN_EMAIL` with an
`@` must look like an address. A plain login name (`jkowalski`) is fine too.

> **An unknown key is an error too**, so a misspelled `ADMIN_EMAIL` cannot quietly
> skip the admin tests.  To add a key of your own, add the field with a default
> to `Environment` in `config/env_model.py`, plus `_REQUIRED_KEYS` if it is
> mandatory.  End the name of a password with `_password` (`manager_password`):
> that is what hides it in logs and reports.  For another account see
> CONTRIBUTING §6, "Add a role".  A key that starts with `_` is a comment.

**Where a typo surfaces.**  Each class of mistake has its own guard:

| Mistake | What happens |
|---|---|
| `FW_HEADLESSS=true` (unknown `FW_*` name, in `.env` **or** exported) | `RuntimeError` at startup naming the variable — `assert_known_env_vars()` |
| `FW_HEADLESS=maybe` (bad value) | `ValidationError` — pydantic type-checks the field |
| `Settings(headles=True)` (typo in code) | `ValidationError` — `extra="forbid"` |
| `APP_UR` instead of `APP_URL` in the JSON | `UsageError` at session start (exit 4): "…ValueError: Environment config missing required keys: APP_URL" |
| `ADMIN_EMIAL` instead of `ADMIN_EMAIL` | `UsageError` at session start (exit 4): "…ValueError: Environment config has unknown keys: ADMIN_EMIAL …" |
| `"APP_VERSION": "2"` instead of `"2.0"` in the JSON | `UserWarning` at collection naming the value and the `AppVersion` members (version deselection would otherwise fail silently OPEN), **then** a `ValidationError` from the `settings` fixture that ERRORS every test reaching it — the warning is the readable diagnosis ahead of that cascade |
| `--env=typo` | `UsageError` at session start, exit 4, listing the available environments — once, before any test is scheduled |
| `MY_VARIABLE=x` in `.env` | nothing — and rightly so, it is not framework config |
| `os.environ.get("MY_VARIABLE")` in framework code (a raw read past `Settings`) | `pytest -m framework` fails in `tests/unit/test_env_var_inventory.py`, naming the file — route it through `Settings`, or document it and add it to that ledger |

Try it: `$env:FW_HEADLESSS = 'true'; pytest -m framework --collect-only -q; Remove-Item Env:\FW_HEADLESSS`
(bash: `FW_HEADLESSS=true pytest -m framework --collect-only -q`).

### How `.env` reaches the settings

The load order is the whole design, and it is what lets the file coexist with
`extra="forbid"`:

```
.env ──load_dotenv──▶ os.environ ──filtered by FW_──▶ Settings
                           │                            ▲
                           │                            └── only sees FW_* keys
                           └──▶ credential gate reads TEST_PASSWORD here
```

`tests/conftest.py` loads the repo-root `.env` into the process environment
**before** anything reads configuration.  pydantic then picks the file up
through its ordinary ENV source, which honours `env_prefix` — so a non-`FW_`
line never reaches the model and cannot trip `extra="forbid"`.

Binding the file to the model instead (`env_file=` in `SettingsConfigDict`)
would do the opposite: that source ignores `env_prefix` and hands the model
*every* key, so `TEST_PASSWORD` arrives as an extra input and collection dies —
and the only fix is to weaken the model to `extra="ignore"`.  Routing through
`os.environ` also means credentials work from the file at all, since the
credential gate reads `os.environ`, not the model.

Precedence, highest first: **CLI flag → exported variable → `.env` → default.**
An export beats the file (`override=False`), so a CI secret is never shadowed
by a stale local copy.  Pinned by `tests/unit/test_dotenv_loading_units.py`.

> **`.env` is gitignored, so CI never sees it.**  Give each CI step its own
> `env:` block and assert the secret is present *before* pytest.  A run with
> `TEST_PASSWORD` missing skips the whole session; the framework turns that into
> exit **4** rather than a green 0, but a check before pytest still names the
> cause faster.

---

## Authenticating against SSO / certificate SUTs

ShopMock signs in through an ordinary form, so nothing in this section is
needed to run the bundled suite — **every mechanism here is off by default.**
It exists because the moment you point this framework at a corporate
application, the login usually stops being a form.

**The problem.** A Selenium or RobotFramework rig drives the machine's own
browser, so it inherits the operating system's certificate store, its saved
sessions and its policies: a single-sign-on that authenticates on a *client
certificate* just works, silently.  Playwright deliberately launches a browser
with a **fresh, throw-away profile** for isolation — no OS certificate store, no
prior session.  The same SUT therefore falls through to a login form the test
now has to fill by hand, or presents a native certificate-picker dialog that
automation cannot click.

**Verifying it worked needs a separate tool.**  The e2e suite passes whether or
not a mechanism below carried a session: a test uses one that already belongs to
its customer, and signs in through the form otherwise.  `check_session.py` in the
repo root answers that one question: it opens the SUT with these same settings
and reports whether the browser is signed in, and as whom.  Operational recipes
are in [RUNNING.md §3.8](RUNNING.md#38-running-against-an-sso--client-certificate-sut).

The framework offers three mechanisms.  Pick **one per run** — you will
usually want the first locally and one of the other two on CI.

**Every gate validates its own material first.**  Turning any of the three on
without the thing it needs **fails loudly at the first test's context setup** —
a hard ERROR naming what to set: `FW_USE_BROWSER_PROFILE` with an empty
`FW_USER_DATA_DIR`, `FW_USE_STORAGE_STATE` with an empty `FW_STORAGE_STATE`,
`FW_USE_CLIENT_CERT` with no origin or no certificate material.  That check runs
ahead of everything below, including the combination rules, so a blank path is
an error even where the mechanism itself would otherwise have been ignored.  The
alternative — a silent fallback to a login form — reads as "SSO is broken" and
costs an afternoon.  The shape that hits it is a CI variable that expands to
nothing: `FW_USER_DATA_DIR: ${{ inputs.dir }}` with no input supplied.

They are not freely combinable: with `FW_USE_BROWSER_PROFILE=true` the profile
supplies the session, so `FW_USE_STORAGE_STATE` is ignored (and the run logs a
warning saying so).  A client certificate **does** compose with the profile —
`launch_persistent_context` accepts one — so mechanisms A and B can run
together when the SUT wants both a session and an mTLS handshake.

### A. Persistent browser profile — closest to the Selenium behaviour

The browser keeps a real profile directory, so an interactive login — SSO, MFA,
a certificate prompt — **survives between runs**: sign in once, later runs start
authenticated.  (A test that signs in as somebody else, or registers, signs the
profile out of the application; sign in again after such a run.)

```powershell
$env:FW_USE_BROWSER_PROFILE = 'true'
$env:FW_BROWSER_CHANNEL = 'chrome'   # the default already; shown for clarity
python check_session.py --headed --pause   # sign in by hand (ShopMock: tick "Remember me"), press Enter
pytest -m smoke                            # starts signed in
```

`FW_BROWSER_CHANNEL` matters as much as the profile: only a **real branded
browser** reads the operating system's certificate store.  The bundled Chromium
does not, which is exactly why the SSO that worked under Selenium stops working
under a default Playwright run.

**What the profile does and does not preserve.**  It keeps everything the
browser writes to disk: *persistent* cookies, local storage, IndexedDB, and a
remembered certificate choice.  It does **not** keep pure **session cookies** —
those are scoped to the browser process by design and die when it closes.  Most
SSO tokens are persistent, so this is rarely a problem; but if you test it
against a plain form login that issues only a session cookie, the second run
will look "logged out" and the mechanism will look broken when it is not.

A captured `storage_state` (mechanism C) has no such limitation: it is exported
from a **live** context, so it carries session cookies too.  That is worth
remembering when the profile alone does not hold the session — export one and
inject it instead.

**Two constraints worth knowing before you enable it:**

- A profile directory admits exactly **one** browser instance.  Each
  environment therefore gets its own directory (`--env=shopmock_v1` →
  `.browser-profile-shopmock_v1`), so a v1 and a v2 run can go at the same
  time, and under `pytest-xdist` each worker adds its own suffix
  (`.browser-profile-shopmock_v1-gw0`, `-gw1`, …) automatically — which also
  means **N workers need N interactive logins** the first time.  To sign in
  once and fan that session out instead, use mechanism C below.  (A profile
  created before the environment suffix existed lives in `.browser-profile`;
  rename it to `.browser-profile-<env>` to keep its session.)
- The profile carries state **between runs**, which is the opposite of what the
  clean-start fixtures (`customer_with_empty_cart`, …) assume.  For a SUT whose
  session is the thing you are trying to preserve that is the point; just be
  aware the two mechanisms pull in opposite directions.

### B. Client certificate handed to Playwright — for CI, headless, containers

Where there is no OS certificate store and nobody to click a prompt, give
Playwright the certificate directly:

```powershell
$env:FW_USE_CLIENT_CERT = 'true'
$env:FW_CLIENT_CERT_ORIGIN = 'https://sso.example.com'   # EXACT origin
$env:FW_CLIENT_CERT_PFX = 'certs/user.pfx'               # or the PEM pair below
$env:FW_CLIENT_CERT_PASSPHRASE = '<passphrase>'
```

Either a PFX/PKCS#12 bundle (`FW_CLIENT_CERT_PFX`, typical on Windows) **or** a
PEM pair (`FW_CLIENT_CERT_PATH` + `FW_CLIENT_CERT_KEY_PATH`).  The PFX wins if
both are configured.  One of the two forms — plus `FW_CLIENT_CERT_ORIGIN` — is
mandatory once the gate is on, under the fail-loud rule above that covers all
three mechanisms.

Requires an **exportable** private key.  A smart-card or TPM-bound key cannot be
exported, which is precisely when mechanism A is the answer.

The passphrase is wrapped in `utils/secret.py::Secret` **where the framework
hands it to Playwright**: that dict renders as `****` in logs, tracebacks and
Allure parameters, while the real value still travels over Playwright's wire.
Note the raw `Settings.client_cert_passphrase` field itself is a plain string,
kept out of `repr` (`repr=False`) — never dump `settings.model_dump()` into a
report.

### C. Injected `storage_state` — capture a session once, reuse it anywhere

```powershell
# capture interactively, once
python -m playwright codegen https://app.example.com --channel chrome --save-storage=auth.json

$env:FW_USE_STORAGE_STATE = 'true'
$env:FW_STORAGE_STATE = 'auth.json'
pytest -m smoke
```

This is the universal fallback — and the answer to *"I want the persistent
profile, but I also want `-n auto`"*.  A profile cannot be shared by parallel
workers; an exported session can:

```
Phase 1 (serial, profile)     sign in ONCE, interactively
                              → export the session to auth.json
Phase 2 (parallel, N workers) FW_USE_STORAGE_STATE=true → no logins for that
                              user, no profile-directory contention
```

Captured sessions expire.  When the suite suddenly starts failing at the first
navigation, re-capture before debugging anything else.

### Choosing between them

| Situation | Mechanism |
|---|---|
| Local development, key not exportable (smart card / TPM) | **A** — profile + real browser channel |
| CI / container / headless, exportable key available | **B** — client certificate |
| CI without any certificate, or parallel workers | **C** — captured `storage_state` |
| A login form (like ShopMock) | none — the workflow layer signs in |
| A login window of the browser itself (Basic authentication) | none — `args["http_credentials"] = {"username": …, "password": …}` in `build_context_args` (`infrastructure/browser_manager.py`), the password from an environment variable. Not `https://user:password@host` as `APP_URL`: Chromium then refuses every relative `fetch()` of the page |

> **A native certificate-picker dialog is not clickable by automation.**  If the
> browser shows one, the fix is a browser policy, not test code: on Windows,
> Chrome's `AutoSelectCertificateForUrls` can be set per-user under
> `HKCU\SOFTWARE\Policies\Google\Chrome`, scoped to a single origin, so the
> browser picks the certificate silently — which is how the same machine behaves
> under a Selenium rig.  Verify at `chrome://policy`.

---

## Logging & action trail

The framework wraps Playwright's native action, read, and assertion
calls with a Selenium-style logger, so every run leaves a
human-readable trail in the `.log` file and — optionally — as Allure
steps.  Five knobs tune it (all default `true`, all in the
[Configuration](#configuration) table):

| Knob | Effect |
|---|---|
| `FW_LOG_ACTIONS` | master switch — logs one INFO line per native action (`click` / `fill` / `press` / `check` / `select_option` / … plus `goto` / `reload` / `wait_for_url`) before delegating.  The **Locator** actions add a second line at WARNING if that call raises (`… FAILED after 5.0s: …`, exception re-raised untouched) — except `wait_for`, whose failure is logged at DEBUG because "not there yet" is an answer a page object asks for, not a defect; `Keyboard.press` and the page-level `goto` / `reload` / `wait_for_url` log intent only.  Also gates the `expect()` proxy below |
| `FW_LOG_LOCATES` | logs read/query ops (`is_visible` / `count` / `inner_text` / `get_attribute` / `all_inner_texts` / `all_text_contents` / …) at DEBUG — a list read is masked element by element, under the same rules as a single read; **auto-suppressed under pytest-xdist** to keep worker logs quiet, unless `FW_LOG_LOCATES` is set explicitly |
| `FW_LOG_LOCATE_VALUES` | when on, read + fill/type values are shown (secrets masked by keyword — except on a MESSAGE element, whose validation text is never a secret; personal data masked only with `FW_MASK_PERSONAL_DATA=true`); when off, every value is redacted to `<N chars>` |
| `FW_ALLURE_READ_STEPS` | when off, the read/query trail — and the page objects' `@reader_step` "Get …" steps — stay out of the Allure report; the reads still land in the `.log`.  An actions-only report without losing the forensic text trail |
| `FW_ALLURE_ASSERT_STEPS` | when off, `expect(locator).<matcher>()` keeps logging (`Expect [x] to be visible`) but stops emitting an Allure step per assertion.  Remember that a page object's readiness settle is an `expect` too, so a report can legitimately show more assertions than actions |

**Auto-tag naming.**  Log lines carry the **owning page-object class and
the variable name** of the element, not just a raw selector.  At
class-definition time `BasePage.__init_subclass__` sweeps every
`@property` locator getter and tags the returned `Locator` with a label
derived from the getter name (`add_to_cart_button` → `add to cart
button`, `_title` → `title`); at call time the RUNTIME class is stamped
alongside, so a v2 override identifies itself.  The trail reads
`Click [LoginPage.submit button] #login-submit` and
`Fill [V2ProfilePage.last name] [data-testid='profile-last-name-input'] = …`
instead of a bare selector — you can tell **which class executed the
step** straight from the `.log`.  Name and owner propagate through
derivations (`.first`, `.nth()`, `.filter()`, `.locator()`, `.get_by_*`,
`or_` / `and_`).

**Call site.**  Every line is stamped with `module.function:line` — the
page-object / workflow / test method that actually ran the step — in the log's
source slot, and trail messages are indented two spaces:

```
[INFO] login_page.sign_in:NNN:   Fill [LoginPage.password field] input[name='password'] = '****'
[INFO] cart_page.click_checkout:NNN:   Click [V2CartPage.checkout button] [data-testid='checkout-btn']
[DEBUG] cart_page.is_empty:NNN:   Count [V2CartPage.empty] [data-testid='cart-empty'] -> 1
[WARNING] customer_navbar._open_user_menu:NNN:   Click [V2CustomerNavbar.user menu toggle] #user-menu-toggle FAILED after 5.0s: Locator.click: Timeout 5000ms exceeded.
```

The last line is the **outcome**, and it is the one that pays for the trail:
without it a click that burned its whole timeout and failed read exactly like
one that succeeded in 50 ms.  It carries the elapsed time and the first line of
the error (Playwright's full call log stays in the report, not in a
line-per-action trail), and the exception is re-raised untouched — the wrapper
observes, it does not decide.  Actions log it at WARNING, except `wait_for`,
which logs it at DEBUG; the read trail logs its own at DEBUG, alongside the
rest of that channel.

It comes from the log format (`%(module)s.%(funcName)s:%(lineno)d`, in `pytest.ini`
and the file handler in `tests/conftest.py`) plus the `stacklevel` of the action
wrappers, which log on behalf of their caller. The logger name is deliberately not
rendered — the call site already identifies the source. The bracketed owner is the **runtime**
class (`type(owner).__name__`), so a getter declared on `CustomerNavbar` reads
`[V2CustomerNavbar.user menu toggle]` when the v2 override is active; the source
slot is where it was **used** — the two differ for inherited `BasePage` helpers
and for shared components. Needs no extra
knob (it rides on `FW_LOG_ACTIONS`).

**`named()` escape hatch.**  Locators built *outside* a `@property` —
dynamic, interpolated locators returned by builder methods like
`_row_for_sku(sku)` — cannot be auto-tagged.  Wrap them with
`named(loc, label)` (from `infrastructure.action_logging`) to give them
the same log label; it sets the name and returns the **same** locator
unchanged:

```python
from infrastructure.action_logging import named
from utils.selector_escape import css_string

def _row_for_sku(self, sku: str) -> Locator:
    return named(
        self.page.locator(f"tr[data-sku='{css_string(sku)}']"),
        f"product row {sku}",
        owner=self,
    )
```

Pass `owner=self` — it stamps the owning page-object class into the label, so
the trail reads `Click [CartPage.product row SKU-001]` instead of a bare element
name.  Every builder in this repo passes it.  And route every
interpolated value through `css_string()` / `xpath_literal()`
(`utils/selector_escape.py`) — a raw f-string breaks on the first value
containing a quote.

**Assertion logging (`expect()` proxy).**  `conftest.py` wraps
`playwright.sync_api.expect` in a proxy (gated on `FW_LOG_ACTIONS`): each
matcher call on a `Locator` logs `Expect [<label>] <matcher> …` and, with
`FW_ALLURE_ASSERT_STEPS`, becomes an Allure step.
Because page modules do `from playwright.sync_api import expect` at
import time, the proxy is installed **before** the eager
`import pages.versions`.  The proxy forwards every other attribute —
notably `expect.set_options`, which the session `settings` fixture calls
**once** to push `FW_ASSERTION_TIMEOUT` (30 s) into Playwright's
assertion default (`BasePage.__init__` deliberately does not touch
the global, so a page object's ctor `timeout=` affects actions only and
a non-standard assertion overrides the default locally with `timeout=`).

Secrets are masked by keyword (`password` / `cvv` / `token` / `otp` /
`card_number` / `payment-card` / `expiry` / …) over both the selector and the
element's variable-name label, for everything typed with `fill` / `type` and
everything read back (`press` and `select_option` print what they are given),
so a masked field stays masked however it is
logged.

The card tokens are **qualified on purpose**: a bare `card` also matched
innocent UI reads (`wishlist-card`, `admin-order-detail-card`) and blanked the
log exactly where it was most useful.  A payment field whose selector says
neither `card_number`/`payment-card`/`expiry` nor any other listed token is NOT
masked — name its getter accordingly (`_password_field` works whatever the
language of the application), or add its token to
`infrastructure/action_logging.py::_SECRETS`.

---

## Reports & artefacts

Every run drops everything under its own `reports/run_<timestamp>_<env>/`
folder — `run_2026-11-23_14-22-45_shopmock_v1` — so a report says which
environment it describes, and two environments started in the same second do
not share one (with `FW_REPORT_PER_RUN_DIR=false` the same artefacts land flat
under `reports/` with a timestamp in each name):

* **Allure** — `allure/`.  View with
  `allure serve reports/run_<timestamp>_<env>/allure`.  Failure attachments
  include screenshot, page HTML, and the captured browser console.
* **HTML** — `report.html` (pytest-html, self-contained).
* **Playwright artefacts** — under `playwright/<test>/` per
  pytest-playwright's `--output`.  Default policy (set in `pytest.ini`):
  * `--tracing=retain-on-failure` — open the trace with
    `python -m playwright show-trace reports/run_<timestamp>_<env>/playwright/.../trace.zip`
  * `--screenshot=only-on-failure`
  * `--video=off` — the trace already shows every step, and recording each
    test costs time even when the recording is thrown away.  Ask for it with
    `--video=retain-on-failure`
* **Console, page errors and failed requests** — one Allure attachment per
  open tab on failure (`CONSOLE_*`).  A request that got a status of 400 or
  more, a network error or no answer is one line, without its query string:
  `[HTTP 500] POST https://app.example/api/login`.
* **File log** — `test.log` (DEBUG-level; one per worker under `-n`).
* **Flake retry** — `pytest.ini` sets `--reruns=1 --reruns-delay=2`
  (pytest-rerunfailures): a failed test gets **one** retry after a 2 s
  delay to absorb a transient flake.  **Allure attachments** are
  rerun-aware: `conftest.py::pytest_runtest_makereport` names them
  `<PHASE>_attempt<N>_<test>`, so a retry never overwrites the previous
  attempt's screenshot / page HTML / console log.  The retry's trace and
  video go to `<run folder>/playwright/<test>-retry1/`, beside the first
  attempt's.

  > **A trace can hold a password.**  `trace.zip` stores everything typed into
  > the page and the sign-in request, and Playwright cannot mask it, so the
  > trace of a failed test that signed in contains that password even though the
  > log and the reports do not.  Use accounts made for tests only, and keep the
  > `playwright/` folder inside the team (the CI example below uploads only
  > `allure/`).
* **Per-run grouping (default)** — every artefact for a run (Allure, HTML,
  log, Playwright output) is collected under a single
  `reports/run_<timestamp>_<env>/` folder rather than scattered timestamped
  siblings.  Under xdist the controller shares its timestamp with all
  workers so they land in the same folder (each worker's log file gets a
  worker-id suffix).  Set `FW_REPORT_PER_RUN_DIR=false` for the flat
  layout, e.g. when a CI step globs `reports/report_*.html` by name.

---

## Writing a new page object

A page object subclasses `BasePage` (single inheritance) and declares
its locators as native Playwright `Locator` `@property` getters.
Actions and queries call those locators directly (`.click()` /
`.fill()` / `.inner_text()`) and stay web-first internally with
`expect(...)` so the snapshot they return is already settled.

```python
# pages/profile_page.py
from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages


class ProfilePage(BasePage):
    """Customer's profile page (name + readonly email)."""

    PATH = "/account/profile"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        # Annotate: PageFactory.create resolves through a registry, so inference
        # through it is unreliable — without these, page.navbar.… goes unresolved.
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators (native Playwright Locator getters) ─────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#profile-title")

    @property
    def _first_name(self) -> Locator:
        return self.page.locator("#first_name")

    @property
    def _save_button(self) -> Locator:
        return self.page.locator("#profile-save-btn")

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        # Anchor on a page-unique element.
        return self._title.is_visible()

    def wait_until_loaded(self) -> "ProfilePage":
        # The blocking twin, on the same anchor.
        expect(self._title).to_be_visible()
        return self

    # ── Actions ──────────────────────────────────────────────
    # Plain string — no ``{value}`` placeholder: the action log already prints
    # the filled value.
    @allure.step("Set first name")
    def set_first_name(self, value: str) -> "ProfilePage":
        self._first_name.fill(value)
        return self

    @allure.step("Click Save (profile)")
    def click_save(self) -> "ProfilePage":
        self._click_and_load(self._save_button)  # submits a form: wait for the new document
        expect(self._title).to_be_visible()
        return self
```

**Rules of thumb:**

* `PATH = "/route"` is required on every navigable page.
  `BasePage.__init_subclass__` warns at class-definition time if
  `is_page_loaded()` or `wait_until_loaded()` is not overridden
  alongside — a `UserWarning` each (via `warnings.warn`, so it lands in
  pytest's warnings summary and is fatal under `-W error`).  A class without
  a `PATH` of its own (an abstract parent, a component) is never swept.
  `__skip_is_page_loaded_check__` / `__skip_wait_until_loaded_check__ = True`
  silence the warning on a `PATH`-marked stub that is not a real page (a
  test double); `tests/test_readiness_contract.py` has no such opt-out for
  the pages in `pages/`.
* An action that navigates to a page returns it as
  `next.wait_until_loaded()` — after `wait_for_url(f"**{next.PATH}", wait_until="domcontentloaded")` for a
  `PATH` page (skip that line when the address carries parameters), directly
  for a PATH-less one (a detail page whose URL carries an id) — never as a bare `next`, and never by waiting on `next`'s private
  elements itself.  A PATH-less page therefore implements
  `wait_until_loaded()` too.
* Locators are `@property` getters returning a Playwright `Locator`.
  Playwright re-resolves the `Locator` on every action, so there is
  nothing to cache and no stale-element class of bug.
* `is_page_loaded()` must anchor on a *page-unique* element (e.g.
  `return self._title.is_visible()`).  A field shared with another
  page (e.g. `input[name=email]` between `/login`, `/register`,
  `/admin/login`) is not enough.
* After an action that mutates the page or triggers a server redirect,
  settle web-first with `expect(self._title).to_be_visible()` before
  returning — so the caller's next read is deterministic.
* Compose components with `PageFactory.create(...)` so the v2 override
  is picked up automatically.  This is a **contract, not an
  optimisation**: every factory-compatible component — including
  `FlashMessages`, which has no v2 override today — is composed through
  the factory.  The direct `FlashMessages(page, timeout=timeout)`
  shortcut is rejected by the `test_no_direct_page_construction.py`
  guard (see [Framework guard tests](#framework-guard-tests)).
* Methods return page objects so test code reads like a sentence.

---

## Writing a new test

```python
import allure
import pytest

from workflows.auth_workflow import AuthWorkflow


@allure.epic("ShopMock")
@allure.feature("Customer Authentication")
class TestCustomerAuth:

    @allure.story("Customer can sign in and see catalog")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_customer_can_sign_in(self, page, env):
        catalog = AuthWorkflow(page).login_as_customer(env)

        with allure.step("Catalog page rendered + navbar shows signed-in user"):
            assert catalog.is_page_loaded()
            assert catalog.navbar.is_signed_in()
            assert catalog.navbar.get_signed_in_username() == env.user_name
```

Built-in fixtures available to every test (excerpt — the full list lives in
`tests/conftest.py`, and the ShopMock ones in `tests/e2e/conftest.py`):

| Fixture | Returns | Notes |
|---|---|---|
| `page` | `playwright.sync_api.Page` | Wrapped with console buffer; default timeout from Settings |
| `env` | `Environment` | Typed env config (URLs, creds, app version) |
| `v2_env` | `Environment` | Same as `env`, but `pytest.skip(...)` on v1 — defensive net |
| `settings` | `Settings` | Pydantic singleton with CLI/env overrides applied |
| `logged_in_catalog` | `CatalogPage` | Customer signed in, on `/catalog` |
| `customer_with_empty_cart` | `CatalogPage` | + cart cleared (incl. v2 coupon) |
| `customer_with_empty_wishlist` | `CatalogPage` | v2-only |
| `customer_with_one_item_in_cart` | `CartPage` | + 1× `SKU_WIRELESS_MOUSE` on `/cart` |
| `admin_at_dashboard` | `AdminDashboardPage` | Admin signed in |

---

## Versioned overrides (v1 ↔ v2)

The ShopMock app ships in two markup generations:

* **v1** — port `5001`, semantic IDs (`#login-submit`,
  `.add-to-cart-btn`), single-page checkout.
* **v2** — port `5002`, `data-testid` markers, four-step checkout,
  categories, coupons, reviews, wishlist, user block, status
  transitions.

Most of the `id`s v1 renders do **not** survive into v2 — content pages
dropped theirs almost entirely (`shop/cart` 0/9,
`shop/order_confirmation` 0/10, `account/order_detail` 0/8,
`admin/dashboard` 0/7), while form fields kept theirs because
`<label for=…>` needs them.  Twelve of the 25 page objects still need no
override, but mostly for other reasons — several pages exist only in v2
(checkout steps, wishlist, change-password, admin categories) and so have
no v1 class to override.  Where the markup moved, drop in a
`pages/versions/v2/<page>.py` override
that redefines **only the locator getters whose markup changed** (and
adds any v2-only getters + methods):

```python
# pages/versions/v2/catalog_page.py
from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.catalog_page import CatalogPage


@version_page(CatalogPage, AppVersion.V2)
class V2CatalogPage(CatalogPage):
    # v2 moved page chrome from id to data-testid — override the getter.
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='catalog-title']")

    # …redeclare only what changed; everything else inherits from v1
```

`pages/versions/__init__.py` walks the package on import (triggered by
the eager `import pages.versions` in `conftest.py`) so every
`@version_page` runs *before* the first test.  A sanity sweep at the
end of the walk warns about classes in a versioned module that aren't
registered — catches a forgotten decorator before it manifests as a
silent v1 fallback.

`PageFactory.create(SomePage, page)` reads `Settings.app_version` and
swaps in the override automatically — tests never branch on version
themselves.

---

## Locator strategies

Locators are native Playwright `Locator`s built inside each getter from
the `Page` handle.  There is no translation layer — you call the
Playwright selector API directly:

| Builder | Selects by | Example |
|---|---|---|
| `page.locator(css)` | CSS selector | `page.locator("button.primary")` |
| `page.locator("#id")` | id (CSS) | `page.locator("#login-submit")` |
| `page.locator("xpath=…")` | XPath | `page.locator("xpath=//tr[@class='row']")` |
| `page.get_by_test_id(id)` | `data-testid` | `page.get_by_test_id("submit-btn")` |
| `page.get_by_role(role, name=…)` | ARIA role + accessible name | `page.get_by_role("button", name="Submit")` |
| `page.get_by_label(text)` | bound `<label>` text | `page.get_by_label("Email")` |
| `page.get_by_text(text)` | visible text | `page.get_by_text("Welcome back")` |
| `page.get_by_placeholder(text)` | input placeholder | `page.get_by_placeholder("Enter email")` |
| `page.get_by_title(text)` | `title` attribute | `page.get_by_title("Close")` |

**The house form is the attribute selector, not the semantic getter.**
For an element carrying a `data-testid`, this repo writes
`page.locator("[data-testid='…']")` — `get_by_test_id("…")` resolves
identically but appears **zero** times in `pages/`, and mixing the two
would split one convention in half.  Reach for `get_by_role` /
`get_by_label` when an element has **no** test marker but does have an
accessible name or a bound `<label>`, and for `page.locator("xpath=…")`
when the lookup is by text or by table-cell content.

The full 8-row priority table — with the reasoning per row — lives in
[CONTRIBUTING § Locator strategy priority](CONTRIBUTING.md#locator-strategy-priority);
follow that table when adding locators, and treat the builder list above
as a reference for what each getter does rather than a recommendation to
prefer it.

---

## Dialogs & multi-tab

* **JS dialogs** (`alert` / `confirm` / `prompt`) — register the
  handler **before** the action that triggers it:

  ```python
  _, question = self.expect_dialog_accept(
      lambda: self._click_and_load(self._delete_button),
  )
  ```

  The same helper covers `onsubmit="return confirm(...)"` forms.  Check the
  returned text (`AdminProductsPage.click_delete_for` does): an empty one means
  the app no longer asks.

* **A link that opens a new tab** — give the new tab a page object of its own.  The
  old one stays on the old tab, and both work, navbar included:

  ```python
  @allure.step("Open invoice")
  def open_invoice(self) -> "InvoicePage":
      from pages.invoice_page import InvoicePage
      with self.page.expect_popup(timeout=self._ms(self._page_load_timeout)) as popup:
          self._invoice_link.click()
      return PageFactory.create(InvoicePage, popup.value).wait_until_loaded()
  ```

  Without the `timeout=` a tab whose page answers after more than 5 s fails.

* **One page object for several tabs** — `self.window_count`,
  `self.switch_to_window(index)`, `self.close_current_window_and_switch(index)`.  `switch_to_window`
  re-points `self._page` to the new tab, so calls **on this object** act on
  the switched tab.

  > **It does not re-point composed components.**  `navbar` and `flash` are
  > page objects built in `__init__`, each holding the page it was constructed
  > with, so after a switch `catalog.page` is the new tab while
  > `catalog.navbar` still drives the old one — and after
  > `close_current_window_and_switch` it drives a *closed* one
  > (`TargetClosedError`).  Nothing in this repo calls these helpers and the
  > mock app opens no second tab, so it costs nothing here; on a real
  > multi-tab SUT prefer the page object per tab shown above.

---

## CI hints

Suggested layout for a CI job, after `actions/checkout` and
`actions/setup-python` with the Python version your team uses (3.11 or newer):

```yaml
- name: Install deps
  run: |
    python -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m pip install -r mock_app/requirements.txt
    .venv/bin/python -m playwright install --with-deps chromium

# Opt-in, so they need their own step — without it a fully green pipeline has
# verified the SUT and nothing about the framework.  First, because they need no
# app and no credentials.
- name: Framework tests (browser-free)
  run: .venv/bin/pytest -m framework

- name: Create the environment config
  # environments.json is git-ignored.  For your own SUT write the file here.
  run: cp config/environments.example.json config/environments.json

- name: Start mock app and wait for it
  # POSIX backgrounding and the POSIX venv layout (.venv/bin/) — this snippet
  # assumes ubuntu-latest, whose default shell is bash. On a windows-latest
  # runner the default shell is pwsh and the venv layout is .venv/Scripts/;
  # use `Start-Process` there, and drop --with-deps (Linux only).
  shell: bash
  run: |
    .venv/bin/python mock_app/run_all.py &
    curl -fsS -o /dev/null --retry 30 --retry-delay 1 --retry-connrefused http://localhost:5002/login

- name: Phase 1 — destructive tests (serial)
  # The faulthandler options: a page stuck in an endless script can block a test
  # for good, so 5 minutes in one test end the run (under -n, only that worker).
  timeout-minutes: 20
  env:
    TEST_PASSWORD: ${{ secrets.TEST_PASSWORD }}
    TEST_ADMIN_PASSWORD: ${{ secrets.TEST_ADMIN_PASSWORD }}
    FW_HEADLESS: 'true'
    FW_IN_CONTAINER: 'true'
    # The framework default is real Chrome, which this runner does not install.
    FW_BROWSER_CHANNEL: 'chromium'
  run: >
    .venv/bin/pytest -m destructive --env=shopmock_v2
    -o faulthandler_timeout=300 -o faulthandler_exit_on_timeout=true

- name: Phase 2 — everything else (parallel)
  # Also after a red phase 1, whose exit code still fails the job.
  if: ${{ !cancelled() }}
  timeout-minutes: 20
  env:
    TEST_PASSWORD: ${{ secrets.TEST_PASSWORD }}
    TEST_ADMIN_PASSWORD: ${{ secrets.TEST_ADMIN_PASSWORD }}
    FW_HEADLESS: 'true'
    FW_IN_CONTAINER: 'true'
    # The framework default is real Chrome, which this runner does not install.
    FW_BROWSER_CHANNEL: 'chromium'
  run: >
    .venv/bin/pytest -m "not destructive" -n auto --env=shopmock_v2
    -o faulthandler_timeout=300 -o faulthandler_exit_on_timeout=true

- name: Upload Allure results
  # Only allure/: a trace in playwright/ can hold the password a test typed.
  if: always()
  uses: actions/upload-artifact@v4
  with:
    name: allure-results
    path: reports/run_*/allure/
```

GitLab, Azure DevOps and Jenkins show test results from a JUnit file: add
`--junitxml=reports/junit-<phase>.xml` to each `pytest` command (one file per
command, or the second overwrites the first) and publish `reports/junit-*.xml`.

`FW_IN_CONTAINER=true` switches on `--no-sandbox` + the `/dev/shm`
workaround for Chromium running inside Docker / CI runners.  It does **not**
imply a browser channel: the framework default is real Chrome, and a runner that
installed only `playwright install chromium` has none, so every e2e step there
also needs `FW_BROWSER_CHANNEL=chromium` (both steps above set it).  The two
knobs are deliberately independent — a container CAN have Chrome installed, and
the framework refuses to guess which.

> **A retry can hide a real fault.**  A test that passes only on the second try
> ends in `RERUN` at the bottom of the run and exit code 0.  In a run without
> `-n`, `--fail-on-flaky` gives it exit code **7**; under `-n` the option does
> nothing, so read the `RERUN` list.

> **Why CI installs from `requirements.txt` while the Quick start uses
> `pip install -e .`.**  CI installs dependencies without building the project;
> the editable install is the developer path, and it additionally enforces
> `requires-python`, catching a wrong interpreter before anything downloads.
> The two files carry the **same version ranges** — `requirements.txt` and
> `[project].dependencies` in `pyproject.toml` must be kept in sync when you
> bump one; `pyflakes` is the `dev` extra in `pyproject.toml` and an inline
> line in `requirements.txt`.  `playwright` and `pytest-playwright` are held to the
> tested minor version, because newer ones change details the framework copies
> from them; to raise them, change both files, run `pytest -m framework` and do
> what the failing guards say.  Neither file is a lockfile: if you need
> byte-identical CI builds, add a `pip freeze` lockfile.

> **Every phase needs its own `env:` block.**  The credential gate lives in a
> *session* fixture: with `TEST_PASSWORD` unset the whole session is skipped.
> Plain pytest exits **0** for that — a green build having run zero e2e tests —
> so the framework overrides it to **4** (`USAGE_ERROR`) whenever tests were
> collected and none executed, or any test was skipped for a missing password,
> and logs the skip reasons that actually fired (`TEST_PASSWORD … is not set`, a
> v2-only test on a v1 environment …).  Treat that as a net,
> not a licence to skip the block: repeat it per step (as above) or hoist it to
> `jobs.<id>.env`, and still assert the secret is present in a step *before*
> pytest, which names a rotated/renamed secret faster than an exit code can:
>
> ```yaml
> - name: Fail fast if the test secret is missing
>   shell: bash
>   run: test -n "${{ secrets.TEST_PASSWORD }}" || { echo "TEST_PASSWORD not set"; exit 1; }
> ```

---

## Seeded defects (teaching canaries)

Two tests fail on purpose, one per app version, so that a newcomer meets both
shapes of UI failure on day one.  They live in `tests/demo_seeded_defects.py`,
whose name does not match `test_*.py`: no ordinary run collects them, and every
suite is green without them.  Name the file to see them:

```powershell
pytest tests/demo_seeded_defects.py --env=shopmock_v1   # 1 failed: the selector
pytest tests/demo_seeded_defects.py --env=shopmock_v2   # 1 failed: the wrong value
```

| Version | What the demo breaks (only while it runs) | Failure mode |
|---|---|---|
| **v1** | `OrderConfirmationPage._order_total` gets the selector `#order-total_broken_intentionally`; the template renders `id="order-total"` | `Locator.inner_text: Timeout 5000ms exceeded`, call log naming the selector |
| **v2** | `V2ProductPage.get_review_count` returns one more than there are cards | `assert 3 == 2` — plain expected-vs-actual, no timeout |

**Why two, and why different.**  Almost every UI failure is one of these two
shapes, and they are diagnosed differently:

* The **selector** defect fails *inside Playwright*.  The traceback runs into
  the driver, and the actionable line is the call log
  (`waiting for locator("#order-total_broken_intentionally")`), not the
  assertion.  You fix it by comparing the selector with the markup.
* The **assertion** defect fails *in your test*.  There is no timeout and no
  driver frame — just `assert 3 == 2`.  The page object worked; it returned the
  wrong answer.  You fix it by questioning the logic, not the locator.

Reaching for the wrong diagnosis is the usual time sink, which is why both are
here rather than one.

**Two further lessons they encode.**

*The v1 defect would be invisible on v2.*  `V2OrderConfirmationPage` overrides
`_order_total` with `[data-testid='order-total']`, so a broken base getter
changes nothing on `--env=shopmock_v2`.  A version override completely masks a defect in its base
class — worth knowing before you conclude "it works on v2, so the page object
is fine".

*The v2 defect would be invisible to a relative assertion.*  `== 2` fails on
it.  `== count_before + 1` reads the same inflated number on both sides, so the
error cancels out and the test stays green while the page object is broken.
That is the concrete argument for the exact count in
`test_v2_reviews.py::test_seeded_reviews_are_visible`.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `TEST_PASSWORD environment variable is not set` skip | env var not exported | `$env:TEST_PASSWORD = 'Pass123!'` (or `FW_REQUIRE_AUTHENTICATION_DATA=false` for a login-less SUT) |
| `ERROR: --env='shopmock_v2': KeyError: "Unknown environment 'shopmock_v2'. Available: …"` (exit 4) | `config/environments.json` missing the env block | Copy from `environments.example.json` |
| `SUT is not answering on http://localhost:5001…` + exit code 4 | mock app not started — the pre-flight catches it before the first test, serially and under `-n` | `python mock_app\run_v1.py` (or `run_v2.py`) |
| `playwright._impl._errors.Error: Executable doesn't exist` | browser binary not installed | `python -m playwright install chromium` |
| `Chromium distribution 'chrome' is not found` | the default channel is real Chrome, and it is not installed on this machine | `python -m playwright install chrome` (system-wide), or `$env:FW_BROWSER_CHANNEL = 'chromium'` to use Playwright's bundled build |
| `playwright install` fails with `unable to get local issuer certificate` / `self-signed certificate in certificate chain` | corporate TLS-inspecting proxy — the bundled Node downloader uses its own CA bundle, not the OS store | `$env:NODE_TLS_REJECT_UNAUTHORIZED = "0"` for that one command (then `Remove-Item Env:\NODE_TLS_REJECT_UNAUTHORIZED`), or point `NODE_EXTRA_CA_CERTS` at the corporate root CA — see [Quick start](#quick-start) |
| `asyncio.run() cannot be called from a running event loop` in a test that runs after a browser test | Playwright's sync API keeps its event loop running in the main thread until the session ends | Run the coroutine in a thread: `ThreadPoolExecutor(1).submit(asyncio.run, work()).result()`, or run the `asyncio` tests in a separate `pytest` command |
| Many `[v2] deselected` items on v1 env | working as designed | `--env=shopmock_v2` to pick v2-marked tests |
| Tests racing in `-n auto` | a destructive test lacks the marker | Add `@pytest.mark.destructive` or `@pytest.mark.parallel_safe` |
| Intermittent destructive-test failures nobody edited | a 2nd pytest process (other dev / CI) mutating the same shared mock DB | the bundled mock DB assumes one concurrent runner — give each dev its own mock instance/DB, or serialize |
| `Locator.click: Timeout 5000ms exceeded` | element really isn't there | Open the retained trace: `python -m playwright show-trace reports/run_<ts>_<env>/playwright/.../trace.zip` |
| Allure shows only its own two categories | `config/categories.json` is missing, or Allure 3 was not started in the repository root | Restore the file (conftest copies it into each run); Allure 3 reads it through `allurerc.mjs` |
| `--headed` on Linux CI hangs / `cannot open display` | no X server on the runner — and the framework default is **headed** (`Settings.headless = False`), so this hits even without `--headed` | Export `FW_HEADLESS=true` (as the CI snippet above does — omitting `--headed` is *not* enough) or run under `xvfb-run` |
| `UnicodeEncodeError: 'charmap' codec can't encode` at session end (Windows) | non-UTF-8 OS locale (e.g. Polish `cp1250`) writing Unicode to a report | The HTML-report write is already forced to UTF-8 (`conftest.py`); for any *other* tool's encoding error set `$env:PYTHONUTF8 = '1'` (or enable Windows "Use Unicode UTF-8" in Region settings) |

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for the full text.

`SPDX-License-Identifier: MIT`

Copyright (c) 2026 Paweł Baran

Developed independently by the author and shared for use in projects run by the
QA team at PwC Digital & IPA. This note records the original context only; it
adds no conditions and does not narrow the MIT terms in `LICENSE`, which govern
all use of this software.

When copying this framework into another repository, keep the `LICENSE` file
with it — MIT requires the copyright notice and the permission notice to be
included in all copies or substantial portions of the Software.

## Author

Paweł Baran — [pawel.barann@gmail.com](mailto:pawel.barann@gmail.com)