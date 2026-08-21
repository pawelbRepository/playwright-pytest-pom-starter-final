# Running the tests

A practical guide to running the ShopMock end-to-end suite: bring up the SUT,
export the credentials, run the tests, and open the reports. Every command is
PowerShell (the primary shell on this project). Translating one to bash is
usually more than `$env:X = "y"` → `export X=y`: the commands here also use
`Test-Path`, `Copy-Item`, `Remove-Item` and `Get-ChildItem`, and backslash
paths, all of which need POSIX equivalents.

---

## 1. Prerequisites

### 1.1 Install

Requires **Python 3.13+**. Install the framework and its test dependencies
(Playwright, pytest, pytest-playwright, pydantic-settings, allure-pytest,
pytest-html, pytest-rerunfailures, pytest-xdist) from the repo root, then install
the browser binaries:

```powershell
pip install -e .
playwright install chromium
# The framework launches REAL Chrome by default (FW_BROWSER_CHANNEL=chrome).
# Already have Chrome?  Nothing to do.  If not, either install it —
#        python -m playwright install chrome     # NOTE: system-wide install
# — or stay on the bundled engine, which needs no system install:
#        $env:FW_BROWSER_CHANNEL = 'chromium'

# Got SELF_SIGNED_CERT_IN_CHAIN / "unable to get local issuer certificate"?
# Corporate TLS proxy — run these three instead (see the note below):
#     $env:NODE_TLS_REJECT_UNAUTHORIZED = "0"
#     python -m playwright install chromium
#     Remove-Item Env:\NODE_TLS_REJECT_UNAUTHORIZED
```

> **The corporate-proxy workaround above.** `playwright install` downloads the
> browsers through a bundled **Node.js** that carries its **own** CA bundle, so a
> proxy certificate `pip` already trusts is still rejected.
> `NODE_TLS_REJECT_UNAUTHORIZED=0` disables **all** TLS verification in that one
> process — scope it to the download, never to a test run. If your organisation
> ships its root CA as a file, prefer
> `$env:NODE_EXTRA_CA_CERTS = 'C:\path\to\corp-root.crt'`: it *adds* trust rather
> than removing it.

> `pytest-playwright` supplies the `page` fixture and the `--headed` / `--tracing`
> / `--video` / `--screenshot` / `--slowmo` CLI flags used throughout this guide;
> `pip install -e .` pulls it in automatically.

The mock app (a Flask e-commerce SUT) ships separately under `mock_app/`; see
`mock_app/README.md` for its own runtime dependencies (Flask, plus `requests`
for the smoke scripts).

### 1.2 Start the mock app — BOTH versions

The suite drives a real running app. `run_all.py` starts both versions as
parallel subprocesses (Ctrl+C terminates the children):

```powershell
python mock_app/run_all.py
```

This brings up:

- **v1** on `http://localhost:5001`
- **v2** on `http://localhost:5002`

Both ports are hardcoded and **both must be running** — the default `shopmock_v1`
environment talks to `5001`, and `shopmock_v2` talks to `5002`. On first launch
each version creates and seeds its own SQLite DB (`mock_app/v1/v1.db`,
`mock_app/v2/v2.db`). The DB **persists between runs**, so destructive tests can
leave state behind; delete the `.db` file and restart to re-seed from scratch.

(You can also start a single version with `python mock_app/run_v1.py` or
`python mock_app/run_v2.py`.)

### 1.3 Create the environment config

`config/environments.json` holds the per-environment URLs and account data. It
is **gitignored**, so a fresh clone does not have it — create it from the
tracked template, and only if absent so your own edits survive:

```powershell
if (-not (Test-Path config\environments.json)) {
    Copy-Item config\environments.example.json config\environments.json
}
```

Skip this and the run stops at session start with a single
`ERROR: --env='shopmock_v1': FileNotFoundError: Config file not found …` and
exit 4 — before any test is scheduled.  (`pytest -m framework` is exempt: it
reads no environment, so the browser-free suite still runs on a fresh clone.)

### 1.4 Export the test credentials

The seeded passwords are **not** stored in the repo — the template ships
password **sentinels**, overwritten at runtime from these environment variables:

```powershell
$env:TEST_PASSWORD = 'Pass123!'        # customer@shopmock.io
$env:TEST_ADMIN_PASSWORD = 'Admin123!' # admin@shopmock.io
```

If `TEST_PASSWORD` is empty, the whole e2e suite skips at session-fixture setup
(the `env_config` gate). A missing `TEST_ADMIN_PASSWORD` does **not** skip the
suite — only the admin tests skip, lazily and per-test (via
`require_admin_credentials`); customer flows still run. For a login-less e2e SUT
(SSO / anonymous), set `FW_REQUIRE_AUTHENTICATION_DATA=false` to lift the gate.
(Browser-free framework tests — `pytest -m framework` — never request the
credential gate, so they need neither credentials nor this flag.)

> **A fully-skipped session fails the run.**  If tests were collected and *none*
> executed, the framework overrides pytest's exit **0** with **4**
> (`USAGE_ERROR`) and logs why.  Otherwise a job whose secret is unset, renamed,
> or scoped away from a fork would report a **green build with zero e2e tests
> executed** — indistinguishable from success in any dashboard reading the exit
> code.  Same code as the SUT pre-flight (§3.7), and for the same reason: the
> run was started wrong, nothing actually failed.
>
> It fires on the *outcome*, not on the cause, so a forced incoherent selection
> (`-m v2 --env shopmock_v1`, where the `v2_env` gate skips every item) is caught
> too.  `--collect-only` is exempt, and an empty selection keeps pytest's own
> exit **5**.  Still give every CI step its own `env:` block and check the secret
> *before* pytest — the guard is a net, not a substitute — see
> [CI hints](README.md#ci-hints).

The seeded accounts (identical in v1 and v2):

| Email                  | Password    | Role          | Login route     |
|------------------------|-------------|---------------|-----------------|
| `customer@shopmock.io` | `Pass123!`  | Customer      | `/login`        |
| `jane@shopmock.io`     | `Pass123!`  | Customer      | `/login`        |
| `admin@shopmock.io`    | `Admin123!` | Admin         | `/admin/login`  |

### 1.5 UTF-8 on non-UTF-8 Windows locales

The framework already pins UTF-8 when writing the pytest-html report, so a
non-UTF-8 Windows console locale should not break the run. As a belt-and-braces
safeguard on such locales you can still export:

```powershell
$env:PYTHONUTF8 = '1'
```

---

## 2. Default capture behavior

Note what a plain `pytest` already does before you reach for extra flags
(configured in `pytest.ini`):

- **Retries a failing test once** — `--reruns=1 --reruns-delay=2`. Anything that
  fails twice in a row is treated as a real regression, not a transient flake.
- **Retains trace, video, and screenshot on FAILURE only** —
  `--tracing=retain-on-failure`, `--video=retain-on-failure`,
  `--screenshot=only-on-failure`.

To also capture artifacts for **passing** tests, override on the CLI:

```powershell
pytest --tracing on --video on --screenshot on
```

Turning video on for a whole suite is the expensive option — measured at 1.5-2 MB
per short test with trace and video together, and more for long ones. Video is
often the faster read though: a glance answers "what did it do", where a trace is
an investigation.

**Video resolution** is the only quality lever Playwright offers — there is no
bitrate, fps or codec setting. It defaults to the browser size and has its own
knobs so you can shrink a recording *without* touching what the tests see:

```powershell
$env:FW_VIDEO_WIDTH = '1280'; $env:FW_VIDEO_HEIGHT = '720'
```

That matters because in headless `FW_WINDOW_*` is also the context **viewport**:
lowering it to save disk would move responsive breakpoints and change what the
suite actually exercises. Both knobs must be set together or neither: half a
size is rejected at startup rather than silently letterboxed. The saving is
content-dependent rather than proportional to the pixel count: VP8 compresses a
mostly-static page well at any size, and measured results ranged from roughly
half the size down to no difference at all across two tests.

---

## 3. Running the tests

Run everything from the repo root. The `--env` option selects the target
version; it defaults to `shopmock_v1`.

### 3.1 Pick a version

```powershell
# v1 (default) — targets http://localhost:5001
pytest --env shopmock_v1

# v2 — targets http://localhost:5002
pytest --env shopmock_v2
```

`v2`-marked tests are automatically deselected on `--env shopmock_v1`, and
`v1_only`-marked tests are deselected on `--env shopmock_v2`.

That switch reads `APP_VERSION` from your `config/environments.json` entry and
compares it exactly against `"1.0"` / `"2.0"`. A near-miss (`"2"`, `"v2"`, a
trailing space) leaves deselection OFF and the version-specific tests are then
skipped one by one instead — a green run that exercised fewer scenarios than it
appears to. You get a `UserWarning` at collection naming the bad value, so watch
for it after editing that file.

### 3.2 Run a subset

```powershell
# whole suite
pytest

# one file
pytest tests/e2e/test_checkout.py

# one exact test (nodeid)
pytest tests/e2e/test_checkout.py::TestCheckout::test_customer_can_complete_checkout

# by keyword substring (coupons are v2-only, so name the env)
pytest -k "coupon and not invalid" --env shopmock_v2
```

### 3.3 Select by marker

Registered markers: `smoke`, `regression`, `e2e`, `framework`, `v2`, `v1_only`,
`destructive`, `parallel_safe`.

```powershell
pytest -m smoke
pytest -m regression
pytest -m "v2" --env shopmock_v2

# framework unit tests (browser-free — no app / creds needed)
pytest -m framework
```

> **The `framework` tests are opt-in.**  They verify the framework, not the SUT,
> so they are deselected from an ordinary run — a plain `pytest` or
> `pytest -m "not destructive" -n 2` collects e2e only, and the collection log
> says how many were left out.  They join a run when the command line asks:
> `-m framework` (or any marker expression naming it), a path inside
> `tests/unit/`, or a `tests/test_*.py` guard file.  **`-k` does not count** — it
> filters what was already selected rather than widening it, so
> `pytest -k timeout` searches e2e only; combine it (`-k timeout -m framework`,
> or `pytest tests/unit -k timeout`) to search their names too, and the
> collection log says so when a `-k` run leaves them out.
> **CI therefore needs its own step for them** — see
> [CI hints](README.md#ci-hints).
>
> They also run with your `FW_*` variables stripped.  `Settings()` reads the
> environment by design, so a shell carrying `FW_USE_BROWSER_PROFILE=true` from
> an SSO experiment would otherwise turn an unrelated default assertion red.
> A test that wants a variable still sets it with `monkeypatch.setenv`.

### 3.4 Headed + tracing

```powershell
pytest tests/e2e/test_customer_auth.py --headed --tracing on
```

### 3.5 Parallel + destructive: the two-phase workflow

Tests that mutate shared seeded state carry `@pytest.mark.destructive` and must
run **serially** — running them under xdist would race other workers on the same
SQLite rows. Everything else is safe to parallelize. Run the serial destructive
phase first, then everything else in parallel (same phase numbering as the README
and INTENTIONAL_DECISIONS.shared.md, *destructive / parallel_safe markers*):

```powershell
# Phase 1 — destructive tests, serial (one worker)
pytest -m destructive

# Phase 2 — everything else, in parallel
pytest -m "not destructive" -n auto
```

Tests marked `@pytest.mark.parallel_safe` mutate only unique entities
(`unique_sku` / `unique_email` / `unique_slug` / throw-away users) and are safe
under `-n auto` even though their names look destructive.

> **Guard against a naive `-n`.** If you run a bare `pytest -n auto` (or any
> `-n`) with destructive tests still in the selection, collection emits a loud
> `UserWarning` naming how many `@destructive` tests would race and pointing back
> to this two-phase workflow. A mistyped parallel run therefore fails *with an
> explanation* instead of surfacing as unexplained flaky asserts. The warning is
> raised once per run. It is emitted from `pytest_collection_finish` — which
> runs in the WORKERS, gated to controller-or-`gw0` so it appears exactly once.
> That placement is load-bearing: under xdist the controller never reaches the
> collection hooks at all, so a guard living in `pytest_collection_modifyitems`
> stayed silent in precisely the parallel runs it was meant to catch.

### 3.6 xdist and grouped reports

`-n auto` spreads tests across worker processes. All artifacts of a single run
land in one folder (`reports/run_<timestamp>/`) — which matters most under xdist,
where the controller's HTML report and the workers' allure results have to stay
together. To get the flat `reports/<artifact>_<timestamp>` layout instead:

```powershell
$env:FW_REPORT_PER_RUN_DIR = 'false'
pytest -m "not destructive" -n auto
```

### 3.7 Pre-flight: is the SUT actually up?

Before the first browser test the session probes the environment's `APP_URL`.
When nothing answers, the run stops immediately with one readable line instead
of dying test-by-test on `net::ERR_CONNECTION_REFUSED` — a cascade of red that
reads like a framework fault rather than "the app is not started":

```
! SUT is not answering on http://localhost:5002 (URLError: ... actively refused it).
  Start your SUT first, then re-run.
  (Using the bundled demo app?  python mock_app/run_all.py — an
   adopter who removed mock_app/ starts their own service instead.)
  (or point --env at a different environment) !
```

The exit code is **4** (`USAGE_ERROR`), not 0 — a CI job whose app never came up
fails loudly rather than reporting a green build with nothing executed.  This
holds under `-n` too, including the phase-2 command in [§3.5](#35-parallel--destructive-the-two-phase-workflow):
`pytest.exit` is unsafe inside an xdist worker (it ends the process mid-item and
the controller then dies with exit 3 and a wall of `INTERNALERROR`, the message
never printed), so a parallel run probes on the **controller** before any worker
starts.

Properties worth knowing:

- **Any HTTP response counts as "up", including 401/403/404.** A corporate SUT
  may legitimately refuse an unauthenticated `GET /`, and that still proves a
  server is listening. Only a transport failure (connection refused, DNS,
  timeout) means down.
- **A bad `--env` fails the same way, one step earlier.** An unknown environment
  name, a malformed `environments.json` or a missing config file is diagnosed on
  the controller before anything is scheduled and reported as one
  `ERROR: --env=… ` line with exit **4**. Previously the diagnosis was thrown
  away at collection and re-surfaced at fixture setup — once per test, doubled
  by `--reruns=1`, so a five-test selection printed ten tracebacks for one typo.
  `pytest -m framework` is exempt: it reads no environment, so it still runs on
  a fresh clone that has not created `environments.json` yet.
- **An entry that loads but is unusable dies at the same door.** Finding the
  `--env` key only proves the file parses and the name exists; the entry itself
  still has to build an `Environment` — required keys present and non-empty, an
  http(s) `APP_URL`, an email-shaped `USER_EMAIL`. That check used to run first
  in the session-scoped `env` fixture, i.e. after the gate, after the SUT probe
  and after the browser launched, so one missing `USER_NAME` over six tests
  measured as **"6 errors, 6 rerun"** and exit 1. It now runs in the gate: one
  line, exit **4**. `USER_PASSWORD` is exempt — it arrives at runtime from
  `TEST_PASSWORD`, not from the JSON. A side effect worth knowing: a scheme-less
  `APP_URL` used to reach the reachability probe first and be reported as "SUT is
  not answering … start it first", which sent you to restart a server that was
  already running.
- **It runs only for tests that need a SUT.** Serially the check lives in the
  `env_config` session fixture, which browser tests request and `-m framework`
  never does. Under `-n` it runs earlier, in `pytest_sessionstart` on the
  controller — before any fixture exists — so that path re-states the exemption
  explicitly: it skips the probe for a worker, for `--collect-only`, for a
  serial run, and for a browser-free selection — `-m framework`, or a path
  into `tests/unit/` or a `tests/test_*.py` guard, the same opt-in rule §3.3
  describes. Either way the browser-free suite still runs with no app at all.

### 3.8 Running against an SSO / client-certificate SUT

None of this is needed for ShopMock, which signs in through a form — every
switch below is off by default. It matters the day you point the framework at a
corporate application whose login is single-sign-on on a client certificate.
The *why* is in [README — Authenticating against SSO / certificate
SUTs](README.md#authenticating-against-sso--certificate-suts); this section is
the operational cheat sheet.

**Pick ONE mechanism per run.** These are ordinary `FW_*` variables, so they
follow the same rules as everything else here: export them in the window that
runs pytest, or put them in the repo-root `.env` (copy `.env.example`) — the
suite loads that file into the process environment at import, so it applies in
every window. An export still overrides the file. See
[README — Which file does what](README.md#which-file-does-what--the-practical-answer)
for the full `.env` vs `environments.json` split.

With the profile on, `FW_USE_STORAGE_STATE` is ignored — the profile carries its
own session, and the run logs a warning saying so. A client certificate does
compose with the profile; a captured session does not.

> **What the framework WRITES into your persistent profile.** Enabling
> `FW_USE_BROWSER_PROFILE` is not read-only — before each Chromium run the
> framework modifies the profile directory you pointed it at:
>
> * **Deletes** the session-restore files (`Current Session`, `Current Tabs`,
>   `Last Session`, `Last Tabs`) and the whole `Sessions/` folder, in both the
>   profile root and `Default/`. Without this Chrome reopens the previous run's
>   tabs and parks a "Restore pages?" bubble over the UI, where it eats clicks.
> * **Edits** `Default/Preferences`: marks the profile as having exited cleanly
>   and pins startup to the New Tab Page, plus silences the "Save password? /
>   Save card?" prompts. The file is **merged, never overwritten** — the
>   authenticated session is in that same file, so a blind write would sign you
>   out every run.
>
> **Untouched:** cookies, `Default/Network`, Local Storage and the remembered
> client-certificate choice — i.e. everything the profile exists for. Still, do
> not point `FW_USER_DATA_DIR` at your personal everyday Chrome profile; give
> the framework its own (the default `.browser-profile` under the repo root).

```powershell
# A. Persistent profile — sign in ONCE, later runs start authenticated
$env:FW_USE_BROWSER_PROFILE = 'true'
$env:FW_BROWSER_CHANNEL = 'chrome'        # real Chrome → reads the OS cert store
$env:FW_USER_DATA_DIR = '.browser-profile'  # optional; this is the default

# B. Client certificate handed to Playwright (CI / headless / container)
$env:FW_USE_CLIENT_CERT = 'true'
$env:FW_CLIENT_CERT_ORIGIN = 'https://sso.example.com'
$env:FW_CLIENT_CERT_PFX = 'certs/user.pfx'
$env:FW_CLIENT_CERT_PASSPHRASE = '<passphrase>'

# C. Reuse a captured session
$env:FW_USE_STORAGE_STATE = 'true'
$env:FW_STORAGE_STATE = 'auth.json'

# An SSO SUT has no password to export — lift the credential gate:
$env:FW_REQUIRE_AUTHENTICATION_DATA = 'false'
```

**Did any of it work? `check_session.py`.** The e2e suite cannot answer that
question: every test signs in explicitly, so it passes whether or not a session
was carried in. This probe does the opposite — it opens the catalog with the
framework's own `Settings` and page objects and *only reports* who the browser
thinks you are, so what it proves is what the tests would get:

```powershell
python check_session.py                      # anonymous baseline
$env:FW_USE_BROWSER_PROFILE = 'true'
python check_session.py                      # ...persistent profile
```

```
  channel            : chrome
  browser profile    : C:\...\.browser-profile
  storage_state      : off
  client certificate : off
  ── verdict ─────────────────────────────
  SIGNED IN as: John Doe
```

It exits **0** when signed in, **1** when anonymous, and **2** when the SUT
*answered* with a 4xx/5xx status (a route that moved, a `--url` pointing at the
wrong path) — so a scripted caller stops reading a 404 page as a confident
anonymous verdict. Two caveats before you branch on these: an **unreachable**
SUT (nothing listening, wrong port) is not 2 — `page.goto` raises out of
`main()` and Python exits **1**, the same code as the anonymous verdict; and
argparse also exits **2** on a usage error, so a mistyped flag is
indistinguishable from an HTTP error by code alone (the printed line tells them
apart). `--headed` shows the window, `--url` points it at another SUT
(`python check_session.py --url https://app.example.com --headed`), and
`--pause` keeps the browser open so you can sign in by hand — with the profile
OFF, that same flag then exports the live session to `FW_STORAGE_STATE`, which
is the shortest route to mechanism C's `auth.json`.

Turn the gate off again and re-run it: a verdict that flips back to `ANONYMOUS`
is what proves the mechanism — and not something else — was carrying the session.

**Capture a session for mechanism C.** Playwright's own recorder signs you in
interactively and writes the session to disk:

```powershell
python -m playwright codegen https://app.example.com --channel chrome --save-storage=auth.json
```

Sign in in the window it opens, then close it — `auth.json` now holds the
session. Point `FW_STORAGE_STATE` at it. Captured sessions **expire**: when the
suite starts failing at the first navigation, re-capture before debugging
anything else.

**First run with a profile** (mechanism A) opens a real browser window and waits
for you to authenticate — run it headed:

```powershell
pytest -m smoke --headed -x
```

Then verify the profile actually carries a session, and that the second run does
not ask again:

```powershell
Get-ChildItem .browser-profile\Default\Network\Cookies   # exists and is non-empty
pytest -m smoke --headed -x                              # should start signed in
```

To confirm the switch really controls it, turn it off and watch the login come
back:

```powershell
$env:FW_USE_BROWSER_PROFILE = 'false'; pytest -m smoke --headed -x
Remove-Item Env:\FW_USE_BROWSER_PROFILE
```

**Parallel runs.** A profile directory admits one browser instance, so under
`-n` each worker gets its own (`.browser-profile-gw0`, `-gw1`, …) — which means
**N workers ask for N interactive logins the first time**. To sign in once and
fan that session out, combine the two-phase workflow of
[§3.5](#35-parallel--destructive-the-two-phase-workflow) with mechanism C:

```powershell
# Step 1 — capture a session ONCE, interactively (this is the supported route;
# the framework has no built-in "export the profile's session" hook).
python -m playwright codegen <your-app-url> --channel chrome --save-storage=auth.json

# Step 2 — serial phase, using the profile for the interactive/mTLS parts
$env:FW_USE_BROWSER_PROFILE = 'true'
pytest -m destructive --headed

# Step 3 — parallel phase, replaying the captured session: no logins, no
# contention over the profile directory
$env:FW_USE_BROWSER_PROFILE = 'false'
$env:FW_USE_STORAGE_STATE = 'true'; $env:FW_STORAGE_STATE = 'auth.json'
pytest -m "not destructive" -n auto
```

**Trace, video and screenshot work with a profile too.**  A persistent context
never passes through pytest-playwright's `new_context()`, so none of the plugin's
artefact wiring reaches it on its own; the `context` fixture drives the plugin's
recorder by hand instead, which keeps the flags, the retain-on-failure policy and
the per-test folder names identical to a run without the profile.  Video needs
one extra step the others do not: `launch_persistent_context` has no separate
`Browser` object, so closing the context ends the browser **process** — and the
video is only finalised then, leaving `Video.save_as` no connection to fetch it
over.  The framework resolves the file name up front and copies the finished file
off disk after the close.  Verified under `-n` as well: each worker gets its own
profile and its own complete set.

> **These artefacts now carry a live session.**  Anything recorded under a
> profile shows a signed-in application: DOM snapshots inside the trace, cookies
> and tokens in its network panel, the video of the session itself.  Against a
> corporate SSO SUT treat `reports/` with the same care as `auth.json` — do not
> attach it to a public CI job or a shared ticket without looking first.

**No "Save password? / Save card?" bubbles.**  A persistent profile would show
them — the launch flags that suppress them only govern a throw-away profile,
while a persistent one obeys its own stored `Default/Preferences`.  The framework
seeds those preferences before launch, so the prompts stay down and cannot cover
the page or swallow a click.  Nothing to configure.

**What a profile preserves.** Persistent cookies, local storage, IndexedDB and a
remembered certificate choice — everything the browser writes to disk. **Not**
pure session cookies: those belong to the browser process and die with it. Most
SSO tokens are persistent, so this rarely bites; but testing the mechanism
against a plain form login that issues only a session cookie will look like it
does not work.

**If a native certificate-picker dialog appears**, automation cannot click it —
that is a browser-policy problem, not a test problem. On Windows, Chrome's
`AutoSelectCertificateForUrls` policy can be set per-user (no admin rights)
under `HKCU\SOFTWARE\Policies\Google\Chrome`, scoped to a single origin, so the
browser selects the certificate silently. Verify at `chrome://policy` →
*Reload policies*.

**Never commit a profile directory.** It is thousands of binary files and a live
authenticated session; `.gitignore` already excludes `.browser-profile*/`.

---

## 4. Viewing the reports

Artifacts are written under `reports/`. The exact layout depends on
`FW_REPORT_PER_RUN_DIR`:

- **Grouped (default):** everything under `reports/run_<ts>/` — `allure/`,
  `report.html`, `test.log`, `playwright/`.
- **Flat (`FW_REPORT_PER_RUN_DIR=false`):** `reports/allure_<ts>/`,
  `reports/report_<ts>.html`, `reports/test_<ts>.log`, and Playwright
  traces/videos under `reports/playwright/`.

> **`reports/` is never pruned — that is deliberate, but budget for it.** Every
> invocation that can produce an artefact gets its own folder, and nothing ever
> deletes one. Invocations that only PRINT — `--collect-only`, `--setup-plan`,
> `--fixtures`, `--fixtures-per-test` — get no folder, no log file and no HTML
> report, because a report of a run that executed nothing said only "0 tests"
> while still costing a directory. (`--setup-only` keeps its folder: it really
> does execute fixture setup, so its `test.log` has content.) That change was
> measured on a working copy that had reached 1,976 folders and 943 MB, 1,254 of
> them created in a single day. The framework will not garbage-collect your
> evidence: a trace or video that vanished because a later run wanted the disk is
> worse than a full disk, and CI publishes then discards the workspace anyway.
> Locally the folders add up (a heavy debugging day can leave four figures of
> them), so prune by hand when you want the space back:
>
> ```powershell
> # keep the 20 most recent runs, delete the rest
> Get-ChildItem reports -Directory | Sort-Object Name -Descending |
>   Select-Object -Skip 20 | Remove-Item -Recurse -Force
> ```
>
> `reports/` is in `.gitignore`, so none of this can reach a commit.

### 4.1 Allure

```powershell
# grouped layout (default)
allure serve reports/run_<ts>/allure

# flat layout
allure serve reports/allure_<ts>
```

> `allure serve` / `allure` needs the separate **Allure command-line tool**
> (`scoop install allure` on Windows / `brew install allure` /
> `npm i -g allure-commandline`) — a Java-based binary, distinct from the
> `allure-pytest` pip package (which only *writes* the results). If you'd rather
> not install it, use the self-contained HTML report (§4.3).

### 4.2 Playwright trace

Open a retained trace zip (from a failed test, or from any test when you ran with
`--tracing on`) in the Playwright trace viewer:

```powershell
python -m playwright show-trace reports/run_<ts>/playwright/<test-dir>/trace.zip
```

(Flat layout: `reports/playwright/<test-dir>/trace.zip`.)

### 4.3 HTML report

Open the self-contained `run_<ts>/report.html` (flat layout:
`report_<ts>.html`) directly in a browser.
