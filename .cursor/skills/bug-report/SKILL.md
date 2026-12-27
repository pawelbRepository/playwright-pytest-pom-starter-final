---
name: bug-report
description: Writes bug reports for ShopMock, the Flask demo app bundled with this Playwright + pytest POM starter (v1 on localhost:5001, v2 on localhost:5002), in the house format (Title, Description bullets, Expected result, Environment, Repro Steps ending in "Observe that …") and proposes Severity and Priority for ADO, Jira or any tracker. First settles whether a failing automated test is an app defect or an automation defect, then whether the observation is a bug, a requirements conflict for the PO, or a clarification request. Use when the user asks to report, file, write up or draft a bug or defect ("zgłoś buga", "napisz buga", "opisz defekt"), describes unexpected ShopMock behaviour with screenshots, or asks whether a failing test is a bug.
---

# Bug report — ShopMock

The output is a bug the user pastes into their tracker (ADO, Jira or another)
by hand. This skill does not call the tracker. The bug is written in
**English**; the conversation around it stays in the user's language.

Worked examples, grouped by type, are in [patterns.md](patterns.md). Most of
them are **illustrative**: ShopMock does not have those defects, but every
screen, label, route, product and account in them is real. Each pattern says
which kind it is. The defects ShopMock really has are listed in
`mock_app/README.md` → "Known defects (not seeded)"; pattern 9 writes up the
stock-0 defect, and pattern 8 the open-session row, as a clarification.

## Workflow

1. **Collect the facts.** What was done, what was seen, on which version, with
   which account and data. Read every screenshot the user sent. Note exact UI
   strings, amounts, order numbers (`ORD-00007`), SKUs (`SKU-001`), flash
   messages, and — when a test failed — the test node id and the run folder
   (`reports/run_<timestamp>_<env>/`).
2. **Is it the app or the test?** Only when the observation comes from a failing
   automated test. See the section below. An automation defect stops here: the
   output is a page-object or test fix, not a product bug.
3. **Decide what it is.** See "Bug, PO question, or clarification". This step is
   never skipped.
4. **Pick the pattern.** `grep -n "^## " patterns.md` lists the types. Read only
   the matching section.
5. **Draft** in the format below.
6. **Self-check** against the checklist at the end.
7. **Deliver** as rendered Markdown, not inside a code block, so that
   copy-paste keeps the bullets and bold text. Split the output the way the
   tracker splits its fields:
   - **Title**,
   - **Description field**: the bullets, Expected result, Environment and
     evidence,
   - **Repro Steps field**,
   - proposed **Planning fields** (Severity, Priority, and any others the
     tracker has), each with a one-clause reason,
   - the **attachments** to add (which screenshot, report attachment, trace,
     video or file),
   - what the user still has to **fill in** (browser version, DB state, how a
     step was done). Ask for it in the reply; nothing is invented.

   When the tracker has its own field for part of this (ADO's Bug has
   *Repro Steps* and *System Info*; Jira usually has *Environment*), move that
   part there and say so. The default above works when it has none.

   Name the oracle (which acceptance criterion, which analogous feature,
   which version) in the reply. Inside the bug it appears only in the
   Expected result, and only when the bug rests on it.

   When the bug goes to a file instead of the reply, end each bug with a
   **Notes for the reporter** block holding what the reply would: the
   oracle, the hint at the cause, the related bugs, and what is still
   unverified. A reader of the file has no conversation.

## Is it the app or the test?

A red test is a claim that *something* is wrong; it does not say what. Settle
it before drafting, from the evidence a ShopMock run already leaves behind:

| Evidence | Where | What it tells you |
|---|---|---|
| Action and read trail | `reports/run_<timestamp>_<env>/test.log` (flat layout: `reports/test_<timestamp>.log`; one file per worker under `-n`) | Every click, fill and read with the owning page-object class, the element name, the selector, and the value read (`-> '$49.98'`). A failed call adds `… FAILED after 5.0s: <first line of the error>`. |
| Verdicts | the same `test.log` | `ASSERT OK <nodeid> (line N): <expression>  =>  <values>` for every passing assert, and `FAILED <nodeid> (call, attempt N):` with the traceback for the failure. |
| Allure report | `allure serve reports/run_<timestamp>_<env>/allure` | The step tree, and per failed attempt a `FAIL_…` screenshot, `SOURCE_…` page HTML and `CONSOLE_…` browser log with the requests that failed. |
| HTML report | `reports/run_<timestamp>_<env>/report.html` | The traceback and the captured log of each test, without installing Allure. |
| Trace | `reports/run_<timestamp>_<env>/playwright/<test-dir>/` | `python -m playwright show-trace …/trace.zip` shows each action, the DOM snapshot at that moment, and the network. The retry's trace is in `<test-dir>-retry1/`. It can hold the password the test typed, so do not attach it to a ticket outside the team. A video exists only when the run was started with `--video=retain-on-failure`. |
| The app, by hand | `http://localhost:5001` (v1), `http://localhost:5002` (v2) | The decisive check: follow the test's steps with the same seeded role on the same version. |

Then work through these in order:

1. **Where did it fail?**
   - *Inside Playwright*: `Locator.inner_text: Timeout 5000ms exceeded.`, a
     call log `waiting for locator("…")`, and a `FAILED after` line in
     `test.log`. Suspect the selector or the wait first. Compare the selector
     with the markup in the `SOURCE_` attachment or the trace snapshot. The
     element is there under another id or `data-testid` → **automation
     defect** (stale selector). The element is really missing, and an oracle
     says it should be there → **app defect**. It appears a moment later →
     **timing**: the wait is anchored on something that was already on the
     page.
   - *In the test*: `assert 3 == 2`, no timeout, no driver frames. The page
     object worked and returned a value. Go to step 2.
   - *On navigation*: `BasePage.open` raises `NavigationHTTPError:
     Navigation to … returned HTTP <status>` for any 4xx/5xx. A 500 is the
     app; a 404 is a missing route or a deleted record; a 403 (*Forbidden*) or
     a redirect to `/login` is usually the role or the session — step 4.
2. **For an assertion, compare the values along the way**: what the page shows
   (screenshot, trace, by hand), what the page object read (the `-> value` in
   the trail), what its method returned (the left side of the assert), and what
   the test expected (its literal or the `test_data/` constant).
   - Page and read value differ → **page-object defect** (wrong element).
   - Read value and returned value differ → **page-object defect** (parsing,
     arithmetic — pattern 1b).
   - Page and read value agree, the expectation differs → find the oracle. It
     agrees with the page → **stale expectation** in the test. It agrees with
     the test → **app defect**.
3. **Check which class ran.** The bracketed label is the runtime class:
   `[V2CartPage.summary total]` means a v2 page object ran; whether that getter
   is overridden, check `pages/versions/v2/`. A v2 override
   replaces the base getter completely, so "it passes on v2" does not clear the
   base page object, and a v1-only failure can still be a v1 page-object
   defect.
4. **Rule out state.** The SQLite databases (`mock_app/v1/v1.db`,
   `mock_app/v2/v2.db`) persist between runs. An interrupted destructive test
   can leave a seeded customer blocked or a seed product deleted, and a second
   pytest process against the same DB mutates it under you. Retry results
   matter too: `pytest.ini` retries once (`--reruns=1`), so attempt 1 failed
   and attempt 2 passed is a flake to investigate, not a product bug. A fresh
   seed (delete the `.db`, restart the app) rules state out.
5. **Reproduce by hand.** The app behaves correctly → automation defect. The
   app misbehaves → app defect, and the test becomes the "Found by automated
   test" line. Reproducing needs the mock app running
   (`python mock_app/run_all.py`); ask before starting it or a test run if
   someone else may be using them.

Under `-n` (pytest-xdist) the DEBUG read trail is switched off unless
`FW_LOG_LOCATES=true` is set explicitly, so `Read text … FAILED` and `-> value`
lines are missing. The traceback and its call log still name the selector.

**An automation defect is not a product bug.** Deliver the fix (file, symbol,
old → new) or, when someone else owns the test, a short internal ticket:

```markdown
[Title]
Automation - <page object or test> - <what is wrong>

[Description field]
- Failing test: `<node id>` on `--env=<env>`, <every attempt / intermittent>.
- What the log shows: `<the one decisive test.log line>`.
- Why the app is fine: <what the page, the page HTML or the manual repro shows>.
- Fix: `<file>::<symbol>` — <old> → <new>.
```

No Severity or Repro Steps for the product; the "Repro" is the test command.
The two failures of `tests/demo_seeded_defects.py` (README → "Seeded defects
(teaching canaries)") are automation defects **planted on purpose**: never file
them. Pattern 1 in [patterns.md](patterns.md) writes both up.

## Bug, PO question, or clarification

Find the oracle first. It is one of:

- the **acceptance criterion** of the story the user is testing: one of the
  example stories in `test-cases/stories/` (SM-US-01 … SM-US-06), or the
  user's own — ask for it when the user has one;
- the **documented behaviour**: `mock_app/README.md` (routes, the v2 coupon
  table, which version has which feature, the known defects) and the
  top-level `README.md`;
- an **analogous path** in the same version: the cart badge against the
  wishlist badge, the cart *Summary* against the checkout side summary, the
  *Review* step totals, the confirmation and the order detail, the × button
  against setting quantity 0;
- the **other ShopMock version**, for behaviour both share. First check the
  version table in `mock_app/README.md` for what v2 adds or changes
  (`data-testid`, categories, filters/search/sort, multi-step checkout,
  coupons, reviews, wishlist, dark mode, change-password, admin order
  transitions, user block); a difference on that list is intended;
- an **earlier run or build**: a green run's `ASSERT OK` lines record the
  values it compared, and git history shows when a template or route changed.

The code under `mock_app/` shows what the app *does*, not what it *should* do.
Use it to locate and confirm behaviour. It becomes the argument only when one
path breaks a rule the app already states elsewhere (the Stock field declares
`NumberRange(min=0)`, yet `DataRequired` refuses 0 — pattern 9). For an
application whose source is not in the repo, the framework's recorded
observations ("CONFIRMED live 2026-08-14" in a page object) stand in for it:
quote one with its date, and re-check it on the current build before filing.

**Re-read the oracle story as written before calling anything a bug** —
above all a story written in this same conversation, and its universal
criteria ("every value except …", "all fields"). If the build does exactly
what the story's wording says, the story and the application's own rule
disagree: fix the story with the user, or ask the PO — the "wording breaks a
rule the app states elsewhere" row below, not a bug.

**A green test can hide an app defect.** A page object that quietly works
around the application — clears a field the app pre-fills wrongly, dismisses
a dialog that should not appear — keeps its tests green over a product
defect, and its docstring usually says so (for example: "the form
pre-fills the old code, so this clears it"). Write the bug from the app's side, and say in
the reply, or in **Notes for the reporter**, that the suite cannot catch it
while the workaround stays.

| Situation | Output |
|---|---|
| A failing test, and the app behaves correctly by hand | **Automation defect**: page-object or test fix, or a short internal ticket. Not a product bug. |
| Behaviour contradicts an AC, the documented behaviour, an analogous path, the other version (for shared behaviour), or an earlier build | **Bug** |
| v1 and v2 differ, and the README lists it as a v2 change | **Not a bug.** Intended. |
| Two stories or ACs disagree, and the app follows one of them | **Not a bug.** Ask the PO in the reply, quoting both ACs. Do not file it. |
| The build does what the story's wording says, and the wording breaks a rule the app states elsewhere | **Not a bug yet.** Fix the story with the user, or ask the PO, quoting the AC and the rule. |
| No AC or document covers it, and the behaviour is doubtful | **Clarification bug**: the Expected result says it is unclear whether this is intended and asks for a decision. |
| The AC is ambiguous and the bug depends on one reading of it | Ask the user or PO first. |

**The story that owns a surface is its oracle.** Two stories naming the same
thing differently are a conflict only when neither owns it. When one story
defines a surface and another mentions it in passing, the owner wins; raise the
other story's wording with the PO in the reply.

One defect per bug. A related defect is a separate bug, referenced by
description, not by number ("see the bug about the wishlist badge").

## Format

The `[Title]`, `[Description field]` and `[Repro Steps field]` markers name the
field to paste into. They are not part of the pasted text.

```markdown
[Title]
<Area> - <Sub-area> - <what is wrong>

[Description field]
- <symptom: what happens, where, after which action>
- <concrete example with real values>
- <scope: what is NOT affected / the path that works / since when>
- <impact on the user, and the workaround if one exists>

**Expected result:**
<the correct behaviour, with the same example value on the correct side>

**Environment:** ShopMock <v1|v2> (<URL>), <browser>, <DB state>
Data: <account by role, products, order number>

<evidence: URL, captioned screenshots, report attachment, trace, video>

[Repro Steps field]
1. <step>
2. Observe that <what is seen>.
…
n. Observe that <the defect>.
```

### Title

- `<Area> - <Sub-area> - <what is wrong>`, with the names ShopMock shows:
  `Cart`, `Cart - Coupon`, `Checkout - Delivery`, `Checkout - Review`,
  `Order confirmation`, `My orders`, `Product - Reviews`, `Wishlist`,
  `Sign in`, `Register`, `Admin - Orders`, `Admin - Users`,
  `Admin - Products`, `Admin - Categories`.
- A plain statement of the wrong fact: "… is calculated from one unit …",
  "… keeps the old count after …", "… can still sign in".
- Name the version only when it narrows the defect: the feature exists in both
  versions and only one is affected (`… on v1`). A v2-only feature (coupons,
  reviews, wishlist, user block, status transitions) needs no tag; the
  Environment line carries the version.
- Keep it under ~120 characters; trackers cut long titles in the header.
  Details go in the Description.
- State a regression in the Description, not with a `[Regression]` prefix,
  unless the user asks for the prefix.
- Check that no field name or stray word was pasted at the end.

### Keep it short

A bug is read by a developer in triage. Everything that does not help to
reproduce or to decide goes into the **reply to the user** instead:

- hypotheses about the cause,
- code you read in `mock_app/` and log lines, unless they ARE the proof (then
  one bullet),
- context from other bugs or tests,
- a second quote of the oracle,
- an impact bullet when the impact is obvious from the symptom,
- questions about missing values: ask in the reply, do not scatter
  placeholders through the fields.

A table goes into a bug only when it is the proof, with only the rows that
matter. Markdown tables paste badly into rich-text fields; give it to the user
as a separate HTML file with inline styles.

### Description

- Bullets, 2–4; three is typical. Pick only those that apply, in this order:
  - **Symptom**: what happens, where, after which action.
  - **Example** with real values ("Subtotal $49.98, Coupon (WELCOME10)
    -$2.50"). Nest sub-bullets when comparing two surfaces.
  - **What works**: the part that works and exactly where it breaks.
  - **Scope**: what is not affected; the contrast path that works ("Remove on
    the product page updates the badge").
  - **Regression window**: last good run or commit, first bad one.
  - **Other version**: "v2 is not affected."
  - **Reach**: how many products, orders or accounts it reproduced on.
  - **Technical observation**, short, only when certain AND needed to locate
    the defect.
  - **Impact** on the user, last, only when it is not obvious from the symptom.
- A hypothesis is marked as one: "appears to be …".

### Expected result

- One to three sentences: the correct behaviour with the **same example** as
  the Description, on the correct side, then the oracle. One quote at most, the
  shortest that carries the argument.
- When an AC exists, name it; quote it verbatim (Given / When / Then) when it
  is the whole argument.
- Analogous path as the oracle: "as Remove on the product page does", "as on
  v2".
- When ShopMock already shows the right message on another path, quote it:
  *This account has been blocked. Contact support.*
- Missing control or UX: state the goal; offer a fix only as an example
  ("e.g. a Back button"). The Expected result asserts only what the oracle
  supports; a message, a wording or a behaviour no oracle names is "for
  example", never a requirement.
- Buttons, fields and links **bold**, screen text in *italics*, as in the
  Repro Steps. A summary row read with its value ("Subtotal $49.98") is one
  fact and stays plain, as the patterns write it.
- Several acceptable fixes: list them with "or" / "For example, …".
- Several expectations at once: a lead-in sentence plus a bullet list.
- A conditional paragraph ("If … is intended, clarification is needed on …")
  only when the root cause is undecided and the fix depends on it.
- Clarification bug: "It is unclear whether this is intended or a defect.
  Clarification is needed on whether …".

### Environment and evidence

- `**Environment:** ShopMock v2 (http://localhost:5002), Chrome, fresh seed`
  on one line. The version badge in the navbar (`v1.0` / `v2.0`) settles any
  doubt about which app it was. The next line is `Data: …` — write the label
  once.
- **DB state matters.** Counts, order numbers and blocked flags change as
  tests run. Say "fresh seed" (the `.db` deleted and the app restarted) or
  "after test runs"; a fresh seed is the reproducible starting point. Write
  the state the observation was actually made in — "fresh seed" only when the
  database was reset for it.
- **Accounts by role**, never passwords: "the seeded customer John Doe", "the
  seeded customer Jane Smith", "the seeded admin", "a newly registered
  customer". The seed files and `TEST_PASSWORD` / `TEST_ADMIN_PASSWORD` hold
  the credentials; a bug never repeats them. For payment, refer to the mock
  card (`VALID_CARD` in `test_data/checkout_data.py`) instead of typing its
  number and CVV.
- Found by the automated suite: add the line
  Found by automated test: `tests/e2e/<file>.py::<Class>::<test>` on
  `--env=shopmock_v2`.
- Evidence the reader needs goes inline under Environment:
  - a direct URL (`http://localhost:5002/admin/orders/7`),
  - the `FAIL_…` screenshot from the Allure report, or your own, with captions when
    comparing (`Incorrect v1:` / `Correct v2:`) and the spot boxed,
  - a video for behaviour that only shows in motion,
  - the trace, when a developer will want the DOM and network at that step.
- No screenshot is needed for a multi-screen flow whose Repro Steps carry the
  observations.
- For "a value leaked where it should not", seed the data with a visible marker
  (a product named `Leak check 3`) so the screenshot proves its origin.

### Repro Steps

- Numbered, one goal per step — "sign in as Jane Smith", "enter `5` and click
  **Update**"; a second submit is a new step. Preconditions go into step 1
  ("On v2, sign in as the seeded customer John Doe with an empty cart."), and
  a long setup that is not the defect — placing an order to reach its page — goes there too,
  as pattern 3 does. A newly registered account needs no "empty cart".
- Reproduce the defect, nothing more. The contrast path that works (the
  product page refusing the same value) is proof of scope: it belongs in the
  Description, or in the optional line after the steps.
- When another known defect stands in the way, the step that gets past it
  names that bug by description (for example: "choose the country by
  hand — see the bug about Country not being pre-filled").
- Name the destination, not the mouse path: "Open **Cart**.", "In the user
  menu, open **My orders**.", "Open **Admin → Orders**." For admin steps, sign
  in at `/admin/login`; customers use `/login`.
- UI labels **bold**, in the case the UI shows (**Add to cart**, **Proceed to
  checkout**, **Mark as SHIPPED**). Literal values in `monospace` (`WELCOME10`,
  `2`). Screen text quoted in *italics* (*Coupon 'WELCOME10' applied — 10%
  off.*).
- A URL to the test data goes as sub-item `a.` under the step that opens it.
- Interleave `Observe that …` after each step whose result matters. Refer to
  an earlier step of the same bug ("the order from step 1").
- **The last numbered step is always `Observe that <the defect>.`** Never end
  on a click, "Check …" or "Compare …".
- Equivalent triggers in one step: "click **Remove** on any card".
- A stronger but longer proof goes on an unnumbered line after the steps:
  "Optionally, repeat with `SAVE20` and observe that …".
- Several variants that fail differently: one sub-section per variant.
- Keep the repro non-destructive. When it changes state other tests rely on,
  put the restore in an unnumbered line after the last step ("Afterwards,
  unblock Jane Smith: other tests sign in as her."), so the numbered steps
  still end on the observation.

## Planning fields

Propose each field with a one-clause reason; the user decides. Severity and
Priority are independent. These are heuristics, not rules. A reason rests on
what was observed: a consequence nobody reproduced ("an order it cannot
fulfil") is written as a possibility, or left out — and it must not rest on
behaviour another bug of the set reports as broken (the cart bug's "cannot
fulfil" trusts a stock figure the stock bug says never changes).

| Field | Heuristic |
|---|---|
| Severity | **High**: wrong money on a placed order, an access rule not enforced (a blocked customer signs in, a customer sees another customer's order), an order reaching a status its flow forbids, data loss. **Med**: the default — wrong or inconsistent output, a feature path that fails with a workaround. **Low**: wording or cosmetic. |
| Priority | **High**: a core flow fails (sign in, add to cart, checkout, place order) or a security rule is broken. **Medium**: wrong or inconsistent output in a delivered feature, typically found by the automated suite. **Low / Lowest**: cosmetic, or UX with a workaround. |
| How found | `Automated test` (the suite found it), `Functional` (manual testing of a story), `Exploratory`, `Regression`. Use the tracker's own values. |
| Environment | The version: `ShopMock v1` / `ShopMock v2`, local. |
| Area, Iteration, Tags, State, Resolution | Leave to triage unless the user names them. |

## Self-check

- [ ] For a failing test, app versus test is settled: reproduced by hand, or the screen, the value the page object read and the oracle all point to the app.
- [ ] The oracle is named in the reply: the AC, the documented behaviour, the analogous path, the other version, or an earlier run.
- [ ] Not a requirements conflict in disguise — the oracle story re-read as written, its universal criteria included — and not a v2 change the README lists.
- [ ] The Expected result asserts only what the oracle supports; anything more is "for example".
- [ ] Each step has one goal; contrast paths are in the Description; another bug in the way is named by description.
- [ ] Buttons, fields and links are bold and screen text is in italics, in every field.
- [ ] Related bugs of the same set reference each other by description, and no Planning reason rests on behaviour one of them reports as broken.
- [ ] A fact taken from the framework carries its date and is re-checked on the current build — or "Still to fill in" asks for the re-check.
- [ ] If a page object works around the behaviour, the reply or the notes say the suite cannot catch it.
- [ ] A bug delivered as a file ends with **Notes for the reporter**.
- [ ] The title is under ~120 characters, follows `Area - Sub-area - what is wrong`, and has nothing pasted at the end.
- [ ] The Description has a concrete example with real values, and the Expected result uses the same example.
- [ ] Short: Description 2–4 bullets with no hypotheses or side context; Expected result 1–3 sentences with at most one quote; no placeholders inside the fields.
- [ ] Scope is stated: what is not affected, or which path works.
- [ ] Environment names the version, the browser and the DB state; accounts by role; no password and no card number.
- [ ] The Repro starts from a reachable place, its last numbered step is `Observe that …`, and any shared state it changes is restored in a line after the steps.
- [ ] Every value the user did not give is asked for in the reply, never guessed.
- [ ] No typos.
- [ ] Each Planning field has a one-clause reason.
