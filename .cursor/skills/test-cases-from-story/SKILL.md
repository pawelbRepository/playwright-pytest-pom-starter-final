---
name: test-cases-from-story
description: Derives end-to-end manual test cases from a user story and its acceptance criteria for ShopMock, the demo shop bundled with this Playwright + pytest POM starter, in the house format of test-cases/ and sized by justification rather than by a fixed cap. Use when a user story, acceptance criteria or a feature description is supplied and test cases, test scenarios, test design or test coverage are requested — also in Polish, e.g. "napisz test casy", "przypadki testowe", "scenariusze testowe", "zaprojektuj testy do historyjki".
disable-model-invocation: true
---

# Test cases from a user story

The output is manual test cases for a person to execute, in the format of the
corpus in `test-cases/`. This skill does **not** write pytest code and does
**not** call a test-management tool (Azure DevOps, Jira/Xray, TestRail) — the
author moves the rows across. Automating a case is a separate, later request.

Keep the conversation in the user's language. Write the cases themselves in
English: ShopMock's screens are in English, and every expected result quotes
them.

Every rule below is calibrated on the corpus in `test-cases/`: six user stories
(`test-cases/stories/SM-US-01` to `SM-US-06`) and fifteen cases
(`test-cases/SM-TC-001.md` to `SM-TC-015.md`), fourteen of them paired with the
e2e test that automates them. Where a rule cites `SM-TC-NNN`, that file is the
evidence:

- the **distilled patterns** are in [shape-library.md](shape-library.md) —
  start there;
- the **bodies** are the case files themselves, a few kilobytes each;
- the **format** is in [tc-format.md](tc-format.md).

Read the case before overruling a rule.

The doctrine underneath is the repo's own: `.cursor/rules/tests.mdc`, section
"Write scenarios, not presence checks", holds it for the automated suite, and
this skill applies the same standard one layer earlier. Open that section when
a judgement call is close; do not restate it in the output.

## The one non-negotiable: justify everything

Every decision the skill makes is stated with its reason. Not just the number
of cases — also each merge, each split, each thing pushed to a checklist, and
each named gap. One clause is enough ("split: different terminal state").

This is what replaces a rigid rule set. A justification catches **both**
failure modes, which no numeric threshold can: it exposes over-granularity
("one case per field") and over-merging ("everything in one case") in the same
sentence. If a decision cannot be justified in a clause, it is the wrong
decision.

## Pipeline

1. **Split the acceptance criteria into RULES and DECOR.** A rule is something
   that can be *wrong* — a value that must persist, an action that must be
   refused, a total, a limit, a permission, a scope boundary, a state that may
   or may not follow another. Decor is chrome: labels, helper text, icon
   choice, placement. See "Checklist, not cases".
2. **Harvest the framework** for what is already known about the surfaces the
   rules touch — see the next section. Do this before drafting, not after.
3. **Draft one case per rule cluster**, each ending in an effect read back —
   from a second surface wherever the product has one.
4. **Merge, then split, then size** — in that order, each step justified.
5. **Write the cases** in the house format from [tc-format.md](tc-format.md) —
   the steps are a `Step | Action | Expected Result` **table**, never a heading
   per step.
6. **Read every row as the executor** before delivering — the screen test and
   the vocabulary check in "What the executor can see". This step exists
   because skipping it is this skill's most frequent defect.
7. **Diff against siblings** — every case analogous to one already written in
   this conversation or already in the corpus. See "Siblings: one convention
   per family".
8. **Close with the named gaps** — what this set deliberately does not cover,
   and why.
9. **Run the delivery checklist** at the end of this file, row by row.

When there is no story and you are asked to write one as well, write it first
and hold it to "When you write the story too" before step 1.

## Harvest the framework first

ShopMock's source is in this repo, so what the app does is not a matter of
memory or screenshots: it is written down in `mock_app/`. Mine it, and the
suite built on it, before reasoning about the product from the story alone.

- **Exact product strings.** Messages come from the `flash(...)` calls in the
  routes — `grep -rn "flash(" mock_app/v2/routes/` lists every one with its
  category — and labels, buttons, headings and empty-state texts come from the
  templates in `mock_app/v1/templates/` and `mock_app/v2/templates/`. Quote
  those. `tests/constants/messages.py` holds only the substrings the suite
  asserts: `CouponMessages.INACTIVE` is "no longer valid", while the screen
  shows "Coupon 'EXPIRED' is no longer valid." (SM-TC-006). A constant points
  at the string; it is never the string.
- **Behaviour, read from the code.** A route says what the server does and a
  model says which rules it applies: `ORDER_STATUS_FLOW` in
  `mock_app/v2/models.py` is the whole state machine behind SM-TC-012 and
  SM-TC-013, `Cart.discount_for` is the rounding SM-TC-005 relies on, and the
  guard at the top of `checkout()` in `mock_app/v1/routes/shop.py` and
  `mock_app/v2/routes/shop.py` is SM-TC-003. Read the route before writing an
  expected result.
- **Two versions, two template folders.** v1 and v2 are separate apps with
  separate databases. A feature exists on a version only if that version's
  templates render it: v1 has no coupon section, no wishlist, no delivery
  choice, no block action, no order-status buttons and no catalog filters.
  `pages/versions/v2/` lists the surfaces v2 changed. A case marked `v1, v2`
  must hold on both, and names both flows where they differ (SM-TC-001
  step 4).
- **Seed data.** `mock_app/v1/seed.py`, `mock_app/v2/seed.py` and
  `test_data/*.py` hold the products with their SKUs and prices, the
  categories, the coupons, the seeded reviews, the three accounts and the one
  seeded order. Use the real values — a price the executor can compare beats
  "a product". Name accounts by role and name and never write a password:
  "the seeded customer password (TEST_PASSWORD)", "the seeded admin password
  (TEST_ADMIN_PASSWORD)".
- **The mutation axis, already defined.** `pytest.ini` gives `destructive` a
  precise meaning — mutates shared seeded state: users, products, categories,
  orders, or the cart or wishlist of a shared seeded user — against
  `parallel_safe`, which touches only unique entities it creates. That is the
  **Mutates** column; add `read-only` for a case that changes nothing. Reuse
  the vocabulary so a manual case and its future automation agree.
- **Coverage already proven.** `grep -rn "allure.story" tests/e2e/` lists what
  the suite proves, and `grep -rn "Automated by" test-cases/` lists what the
  corpus already pairs. A rule an existing test proves and the new set would
  only duplicate is named in the gaps as automated by that test, instead of
  being re-issued (`test-cases/README.md`, "Coverage notes"). A rule a corpus
  case already owns is extended there, not re-issued as a sibling.
- **Preconditions somebody already arranged.** The fixtures in
  `tests/e2e/conftest.py` — `logged_in_catalog`, `customer_with_empty_cart`,
  `customer_with_one_item_in_cart`, `customer_with_empty_wishlist`,
  `admin_at_dashboard` — and their docstrings say which starting state a test
  needs. Translate the state, never the fixture: "John's cart holds 1×
  **Wireless Mouse** and carries no coupon" (SM-TC-006).
- **Reachability and vocabulary.** The navbars
  (`pages/components/customer_navbar.py`, `pages/components/admin_navbar.py`
  and their overrides in `pages/versions/v2/`) say how each surface is
  reached; `grep "^    def [a-z]" pages/<surface>_page.py` lists a surface's
  real operations for a few hundred tokens; the routes table in
  `mock_app/README.md` maps the main paths; `workflows/` shows the multi-page
  journeys — `CheckoutWorkflow` walks both checkout shapes.
- **What the suite cannot reach yet.** A control with no page-object method is
  a control no test exercises: nothing in `pages/` drives the admin
  **Filter by status:** select, which is one reason SM-TC-014 is not
  automated. Say so once in the gaps as an automation-readiness note; never
  drop the case for it.
- **The planted defects.** `tests/demo_seeded_defects.py` breaks two page
  objects on purpose while it runs (root `README.md`, "Seeded defects
  (teaching canaries)"). The app is not affected. Never shape a case around
  them.
- **Who else writes the same records.** Before a Mutates reason claims "no
  other test reads it", grep `tests/e2e/` and `mock_app/smoke_*.py` for the
  record: `test_customer_can_submit_review` reviews **Mechanical Keyboard** on
  every run, and `smoke_v2.py` has Jane review it too (or **USB-C Hub**) — the
  test's docstring says nobody else does; the grep, not the docstring,
  decides. Pick a record nothing else touches — earlier executions of this
  case included — and name it in the reason.
- **How dates are produced.** A date the executor compares must be one they
  can predict. ShopMock stores review and order times with
  `datetime.utcnow`, so the page shows the UTC date — east of UTC (in Poland,
  until 01:00 or 02:00) that is still yesterday. Say "today's date in UTC", or
  leave the date out of the oracle.

The standing caveat: the code is evidence of what the app **does**, not of what
it **should** do. Where the two could differ, the story wins and the
discrepancy is reported rather than silently resolved. Blocking a customer does
not end a session that is already signed in — `login()` checks the block and
nothing else does — and SM-US-04 does not say whether it should, so that is an
open question for the PO, not an expected result.

Mine this material for facts; do not transcribe its ceremony — see the next
section.

## A manual case is not an automated test

The previous section sends you into `tests/e2e/` for evidence, and that is
where this skill's characteristic failure begins: the harvested test is
transcribed instead of mined. The automated twin re-enters the app from
scratch, shares one persistent database with parallel workers, cannot look at
the screen the way a person does and cannot use judgement. **A human executor
has all four, so the ceremony that buys reliability there buys nothing here —
it only makes the case longer and more fragile to execute.**

What the corpus trimmed from its twins, and what replaced it:

- **Defensive pre-test resets.** `test_blocked_customer_cannot_log_in` unblocks
  Jane first, in case a crashed run left her blocked. SM-TC-011 states the
  starting state instead — Jane's **Status** reads **Active** — and an executor
  who finds otherwise fixes it before step 2.
- **Cleanup in a finalizer.** The wishlist test clears the wishlist after itself;
  SM-TC-008 has no cleanup step, because the next execution's precondition
  ("John's wishlist is empty") already covers it. Keep a restore step only when
  it undoes something the case changed that the next executor or test would
  trip over: SM-TC-011 step 5 unblocks Jane, because a blocked Jane breaks every
  case and test that signs in as her — said once, in its precondition 3.
  Where the application cannot undo the effect at all (a review, a record type
  with no delete), there is no restore step and no warning in the
  preconditions: the Mutates reason says the record stays, and when the
  records pile up on shared data, a precondition states the naming
  constraint that lets them be found (for example: "the review's title
  starts with **Auto review**").
- **Unique-entity factories.** `unique_email`, `unique_sku` and `unique_slug`
  exist because the database persists between runs and parallel workers
  collide. A person needs one clause instead: an order "placed for this
  execution" (SM-TC-012).
- **Session juggling.** `AuthWorkflow.login_as_admin` signs the admin in over a
  customer session (the twins of SM-TC-012 and SM-TC-013). A person signs out
  and signs in, and the case says so where it switches persons (SM-TC-014
  step 6).
- **A sign-in a fixture performs for convenience.**
  `test_can_filter_by_price_range` signs in through `logged_in_catalog`, but the
  catalog is public; SM-TC-015 starts at the **Shop catalog**.
- **Sync anchors.** A page object waits for a message, for the **Apply**
  button, for a status to change. A person sees the page reload. What an
  anchor waits for may become an expected result when it is something the
  executor reads — "The message "Coupon 'WELCOME10' applied — 10% off." is
  displayed." (SM-TC-005 step 3) — never the wait itself.
- **Menu paths.** The executor is told where to go — "Open **My orders**." — not
  which menu under the signed-in name holds the link. Only a case whose subject
  IS the navigation spells out the clicks.

What does NOT get trimmed, because it is the executor's problem too: an exact
product string, a number to compare against, a value noted down for a later
step (N, S and T in the corpus), a `**Note:**` covering a branch the executor
will actually meet, and the one non-obvious ordering constraint. Those are not
automation ceremony; they are the case.

The same split runs the other way. A manual case may say "the page of order N
opens" and trust the executor to recognise it; the twin compares strings. That
is a difference in what the two artifacts ARE, not a defect in either.

## What the executor can see

The ceremony above is the visible half of the problem. The other half is harder
to notice: **an automated test's oracle is often a technical reading that no
person can make**, and it reaches the draft dressed as an ordinary expected
result. Page objects and test docstrings are written in DOM vocabulary, and
harvesting them carries that vocabulary into the case unless it is translated
on purpose.

**The screen test.** Every expected result must be checkable with the screen,
the mouse and the keyboard — no DevTools, no DOM, no network log, no reading of
the address bar. An ACTION may type an address to open a page no link leads to
(SM-TC-003, SM-TC-004); an expected result never reads one. Translate the
automated oracle into what a person sees, and when there is no visible form,
the check becomes a named gap, never an expected result:

| The automated test checks | The manual case checks |
|---|---|
| `count() > 0` on a `data-testid` marker (`coupon-active`, `wishlist-remove-btn`) | the text the marker wraps: **SAVE20 — 20% off** with a **Remove coupon** button (SM-TC-007), a button reading **♥ Remove from wishlist** (SM-TC-008) |
| a reader returning zero for an absent element (`get_discount_value`, `get_wishlist_count`) | what is on screen: no **Coupon** line in the **Summary** (SM-TC-007), no number next to **Wishlist** (SM-TC-010) |
| `page.url`, `wait_for_url`, `is_page_loaded()` | the page by its heading or content: "The **Sign in** form is still on screen." (SM-TC-011) |
| `page.content()` containing a token | the visible heading: "A page headed **Forbidden** opens instead of order N." (SM-TC-004) |
| membership in `get_visible_skus()` | named products listed and not listed (SM-TC-015) |
| a relative count (`count_before + 1`) | an absolute value the executor can read — the README's v2 canary shows a relative assertion staying green over a broken reader |
| a message category (`has_danger()`) | the message's text; the colour of its box is decor |

This is not a licence to assert something STRONGER than the twin does (see
"Stop condition"): a manual oracle may be a different one, judged by a person,
but not a broader claim.

**The vocabulary check.** Grep the draft for the page-object words listed in
[tc-format.md](tc-format.md) under "Name a control by the label the product
shows", and replace every hit before delivery. They recur because the source
material uses them on every line, not because anyone chooses them.

## When the automated test is the source

Sometimes there is no story: the feature is already automated, and the case is
written against the test. The pipeline still applies, with these
substitutions:

- **Rules replace acceptance criteria.** Read them out of the test's
  `allure.step` blocks, its `@allure.story` sentence, its docstring and the
  route it drives. Number them R1…Rn and put those in the review table's
  "Covers AC" column.
- **Every rule passes the screen test** before it becomes a step. A rule whose
  only evidence is a DOM reading is a gap until a visible form is found in the
  template.
- **The test's run conditions are not preconditions.** A precondition is
  something the executor can arrange or check before step 2. "No automated run
  signs in as Jane during this execution" is neither — it is the suite's
  concurrency concern (the serial `destructive` phase, `-n auto`). What the
  executor DOES need survives as a consequence stated once: SM-TC-011
  precondition 3.
- **The test's tolerances are not copied.** `>= 20` products, `status in
  ORDER_STATUSES_V2`, a defensive `if` before the action: a manual case states
  the value it expects. A known defect or a suspicious observation is
  explained in the REPLY and, if real, written up as a bug — never as a note in
  the case; see "No defect notes in a case" in [tc-format.md](tc-format.md).
- **Stale test prose is reported, not followed.** Where a docstring and the
  route disagree, the route is the fact about the build, and the disagreement
  goes in the reply.
- **Map back on both sides**: `@allure.testcase("SM-TC-NNN")` on the test, and
  the test's node id on the case's **Automated by:** line — both or neither.

## What one test case is

**One persisted effect, confirmed from a different place than the one that
caused it.** Not a control, not a field, not a screen.

A case that ends where the action happened has proved only that a button
accepted a click. SM-TC-001 does not stop at the confirmation page — it reads
**My orders**. SM-TC-011 does not stop at the **Blocked** status — it signs in
as Jane. SM-TC-014 reads the shipped status in the admin filter and in the
customer's own order list.

Where the product offers no second surface, the case reads the state the server
sends back after the action — the reloaded page, not the control just clicked:
SM-TC-012 reads the status the order page shows after each transition, and
SM-TC-006 reads the coupon section the cart renders after the refusal.

## Merge — collapse into one case when the reason holds

- **The second persona is the RECIPIENT of the effect.** Keep it in. SM-TC-011
  moves from the admin to Jane because only Jane can be refused at sign-in;
  SM-TC-014 moves from the admin to John because only John's order list shows
  what he sees. Split on identity only when the second identity tests a
  *different permission* (SM-TC-004).
- **Same oracle, many triggers.** SM-TC-015 keeps **Min** and **Max** together:
  the check after each is the same in-and-not-in reading of the list.
- **All branches of one control.** SM-TC-011 covers **Block** and **Unblock**;
  SM-TC-007 covers **Apply** and **Remove coupon**. Splitting a control's
  branches destroys the picture of that control.
- **Data chosen so the oracle discriminates.** SM-TC-005 selects **Express
  delivery** on purpose, so that no term of subtotal − discount + delivery is
  zero and two mistakes cannot cancel out (the reason is in the docstring of
  its automated twin). Put such data into the steps and preconditions instead
  of adding cases.
- **A repeat pass may be compressed to one step.** SM-TC-010 step 6 re-reads
  John's wishlist in one step, where step 2 spelled the add out.
- **Step count is not a merge or split argument.** The corpus runs 3 to 7 steps
  and reads well throughout. Length is a readability question, judged by
  whether a failing step is diagnosable on its own.

Entry cost is a real argument for merging: every execution costs a sign-in,
two when a case crosses personas, and often an order placed first (SM-TC-012 to
SM-TC-014).

## Split — the axes the corpus actually uses

- **Different terminal state.** SM-TC-012 (to DELIVERED) and SM-TC-013 (to
  CANCELLED) share their precondition and first step and still stay separate:
  two final states are two rules, not two values. Near-duplicate steps are not
  a reason to merge.
- **A different family of rules over the same artifact.** SM-TC-002 (the
  delivery price) and SM-TC-005 (the coupon) both read the placed order's
  **Total**; SM-TC-012 (which transitions exist) and SM-TC-014 (where the new
  status shows) both move the same kind of order.
- **CRUD and lifecycle verbs.** Adding and keeping a wishlist product
  (SM-TC-008) and removing it (SM-TC-009).
- **A scope boundary.** SM-TC-010 exists purely to prove that one customer's
  wishlist is invisible to another.
- **A different permission or role** under test — as opposed to merely a second
  persona, which merges. In SM-TC-004 Jane is not a recipient of John's order;
  she is the identity that must be refused.
- **Default versus explicitly requested variants.** SM-TC-001 keeps the default
  **Standard delivery**; SM-TC-002 tests the explicitly chosen **Express
  delivery**.

One split comes from the corpus, not from test design: `test-cases/README.md`
pairs each case with at most one automated test, so a rule proven by a test no
case performs stays out of the set as automated only (SM-US-02 AC5 sits next
to SM-TC-006 that way). Use it only for cases that will carry an **Automated
by** node id, and say so when you do.

Two axes from general test practice that this corpus does **not** use. Treat
them as weak arguments here, and say so if you use one anyway:

- *Destructive state needing its own cleanup.* The corpus keeps the restore
  inside the case instead — SM-TC-011 blocks and unblocks in one case.
- *A non-deterministic oracle.* ShopMock has none: every page is rendered from
  the database, with no generated content.

## Sizing: state the number, then defend it

There is **no cap**. Say how many cases the set has and what forced that
number. Legitimate forcings, all seen in the corpus:

- the count of mutually independent rules (SM-US-05: which transitions exist,
  each final state, where the status shows),
- more than one persona or permission (SM-US-01, SM-US-04, SM-US-05),
- a scope boundary (SM-US-03 AC5),
- distinct terminal states for otherwise identical flows (SM-US-05),
- the story is large — this alone is a sufficient reason.

Two calibration facts to keep the number honest:

- **The unit is the user story, not the feature area.** Order statuses carry
  three cases from one story; checkout carries four from another.
- **Roughly half the acceptance-criterion count** is a starting point for the
  discussion, never a pass/fail test: SM-US-01 has eight criteria and four
  cases, SM-US-06 has four criteria and one case, because one oracle reads
  all four.

## Checklist, not cases

Chrome goes on **one checklist per area**, not into cases of its own: the list
of delivery methods with their delivery times, the column headers of **Users**
and **Orders**, the **Edit** links on the review step of checkout, empty-state
texts and their buttons (**Go shopping**, **Browse products**), the **Dark
mode** button, the footer.

The cost of leaving it inline is drift: two checkout cases that each inventory
the delivery step disagree the first time one of them is edited.

A rule whose only visible form is a missing control is checklist material too:
admin rows without a **Block** button (SM-US-04 AC1 in
`test-cases/README.md`).

**The carve-out that matters.** This rule covers the frame around the feature,
never the content of what the feature produces. The placed order's **Coupon**
line, **WELCOME10 (-$5.00)**, is the order's content (SM-TC-005 step 4), not
chrome: a realistic defect can drop it.

The test to apply: *is the thing being rendered the product of the feature, or
the frame around it?*

## Writing the steps

The house format is in [tc-format.md](tc-format.md) — one table row per step,
with the expected results numbered inside the cell. What decides quality inside
it:

- **Quote the exact strings** the product must show: "Coupon 'EXPIRED' is no
  longer valid.", "This account has been blocked. Contact support.", "Your cart
  is empty." An expected result that paraphrases cannot catch a wording
  regression. Every message goes in double quotes, never bold; bold is for
  labels, buttons, headings and values (tc-format.md).
- **State amounts as numbers** — $9.90, 10%, $49.98 — and say where each comes
  from: "10% of S, rounded to the cent" (SM-TC-005).
- **Note down a value once and use its letter**: N for an order number, S or T
  for a total read before the action.
- **A value given "for example" is never asserted literally.** A customer
  "registered for this execution — for example **Rita Review**" is referred
  to afterwards as "the customer's full name"; a product "for example **Desk
  Lamp**" gets a letter. Otherwise an executor who chose differently fails a
  correct build.
- **Every step that reads application data names what it is compared
  against.** "The total is correct" gives the executor nothing to check;
  "**$54.88**: S minus $5.00, plus $9.90 for Express delivery" is
  self-verifying. "Shows the product's category" needs a step that
  noted the category first; without it the executor has nothing to
  compare.
- **Pin a count, do not just move it.** Fix the start in a precondition the
  executor can check and expect an absolute result — shape-library, "A
  relative number". Arithmetic on a noted value explains an absolute number
  (SM-TC-002: **$34.89**, T plus $9.90); it does not replace it.
- **Many values compared at once** — a profile of twenty fields against its
  copy — are not "the other fields": name the fields as a dash list when there
  are up to about ten; otherwise have the executor capture the source (a
  screenshot) and compare it field by field, naming the fields expected to
  differ.
- **No time window is needed for ShopMock's messages**: a message stays on the
  page until the next page load, so "is displayed" is enough. A transient
  assertion, on a product that has one — a toast that dismisses itself —
  carries its window in words ("Within a few seconds of the click, …", "While
  …, …") and gets no `*(transient)*` marker.
- **A control another case owns is used, not checked.** When a case's path
  crosses a control whose rule a sibling case checks — a dialog both must get
  through — the action uses it the way the story says it works (in Model
  Edge: "click **SAVE**") and asserts nothing about it. It never works around
  a defect there ("set any that are empty"): if a known defect blocks the path, the case
  is blocked by that bug, and the reply says so. (A bug repro may step around
  another bug; a case may not.)
- **Data keeps a case off rules it does not test**, for a reason that would
  hold on a defect-free build, given in the review table — one case, one
  family of rules. A data choice whose only reason is a known defect is a
  workaround. The rule avoided stays covered by a sibling or named in the
  gaps.
- **Never encode a temporary limitation of the build.** The case asserts what
  stays true once every dependency is delivered; the limitation goes to the
  named gaps and the reply. Do not shrink a case to what the build shows today.
- **Rewriting existing cases never drops a check.** List every check the old
  cases make, map each to a step of a new case that owns the same form or
  flow, and give a reason in the reply for any check moved to a sibling or
  dropped.
- **One check per numbered item.** Two checks joined by a semicolon become two
  items; see [tc-format.md](tc-format.md).
- **Mark a manual-only oracle** `*(manual only — human comparison)*` when the
  check is a person comparing against a reference, so nobody later mistakes it
  for automatable work.
- **Put a conditional branch of the product in a `Note:`** on the step,
  instead of inflating the set with a case for it: SM-TC-014 step 5 for a
  filter with no result, SM-TC-003 step 3 for why the address is typed.

## Oracles worth reaching for

- **Round-trip through a new session.** Change it, sign out, sign back in, read
  it (SM-TC-008).
- **The recipient reads it.** The persona the effect is for confirms it
  (SM-TC-011, SM-TC-014).
- **Cross-scope negative visibility.** Absent for the other customer in every
  place it would show — their list and the product page (SM-TC-010).
- **Permission refusal by direct address.** The address one customer copied is
  refused to another (SM-TC-004).
- **Arithmetic against a value read before the action** (SM-TC-002,
  SM-TC-005).
- **In and not-in.** A filter proves both directions (SM-TC-015; SM-TC-014
  steps 4–5).
- **Narrow and restore.** The restore is proven by what comes back: the product
  the minimum hid is listed again after **Reset** (SM-TC-015 step 3).
- **A final state proven by what is no longer offered** (SM-TC-012,
  SM-TC-013).

ShopMock has no asynchronous work: every action is a form submission answered
by a redirect, so no case needs a wait step or a "reopen until it settles".

## Stop condition

The test is **who specified the behaviour**, not whether a page object exists.
An unmapped control is normal: a new feature is unmapped by definition, and
these cases are executed by a person who does not need a locator.

- **The story specifies it** — an acceptance criterion or a mockup shows it.
  Write the case. If no page object drives the control, say so once in the
  gaps as an automation-readiness note; never drop the case (SM-TC-014).
- **You inferred it** from how shops usually work, with nothing in the story or
  in `mock_app/` behind it. **That** is the named gap, not a case.
- **The code does it, the story is silent.** It is a fact about the build, not
  a requirement: an open question for the PO or a named gap, never an
  expected result (a blocked customer's open session, SM-US-04).
- **The other version or a sibling surface has it.** This looks like the first
  bullet and is not. The customer order page shows **Delivery** on v2 and not
  on v1; the admin **Orders** list has a status filter and the customer's
  **My orders** has none. Grep the template of the surface and version you are
  writing about, not of the family.

The last three are the expensive mistakes: a step built on a control that is
not there cannot be executed, and a case asserting an inferred rule turns a
design question into a false failure. A gap costing one line loses nothing.

A related trap on the assertion side: **do not assert something stronger than
the automated twin asserts without new evidence.** Here new evidence is cheap —
the route is in the repo — so cite it in the reply when a case goes further
than its test. And a case that asserts more than its paired test is no longer
automated by it: its **Automated by:** line becomes `not automated — …`, or the
test grows. When a test stops short of the obvious assertion, assume a reason
and look for it in its docstring first.

Where the story and a mockup disagree, write the case against the story and
raise the conflict as an open question. Do not resolve it silently.

Where two stories disagree about one surface, **the story that owns the
surface wins**: the case states the owner's behaviour, the build's deviation
becomes a bug, and the other story's wording goes to the PO in the reply.

## Siblings: one convention per family

A case analogous to one that already exists — the same feature on the other
version, the same shape for another surface — is written against that case,
not from the rules alone. The rules leave room, and two drafts that each
satisfy them still disagree on everything the rules do not pin down.

- **Find the sibling first** — in this conversation, then in the corpus:
  `grep -n "^# SM-TC-.* - Coupons - " test-cases/*.md` (title pattern
  `SM-TC-NNN - Feature - Aspect`) and the reference index in
  [shape-library.md](shape-library.md).
- **Diff, then write.** Same set shape, step order, wording of shared steps,
  precondition style, Mutates label, `**Note:**` usage and treatment of
  unverified facts — SM-TC-012, SM-TC-013 and SM-TC-014 state the PAID order
  and the admin sign-in in the same words. A difference is allowed only for a
  **verified** surface difference — v1's single checkout page against v2's
  four steps — and is named below the review table. An unexplained difference
  is a defect in one of the two. Consistency never means a cross-reference:
  repeat the shared step, per "Never point at another test case" in
  [tc-format.md](tc-format.md).
- **Copy the convention, not the premises.** A sibling's facts are re-checked
  for this surface and this version ("The other version or a sibling surface
  has it", above).
- **A corpus case that contradicts the format loses.** Follow a corpus sibling
  on what the format leaves open; where they conflict, the format wins and the
  reply says which difference that is.
- **A rule learned mid-conversation is retroactive.** Re-apply it to every set
  already delivered in the conversation, in one pass, and list which earlier
  cases changed.
- **Unverified facts get one treatment across the family**: never in an
  Expected Result — used in an Action at most, and listed in the gaps. A
  "note the value" step is neither.
- **Several authors, one brief.** Parallel drafters each get the same checklist
  and the same exemplar case, word for word; their outputs are compared side by
  side, and reconciled by the rules above, before any is presented.

## When you write the story too

A story written in the same breath as its cases is not an independent oracle:
every ambiguity in it becomes an expected result nobody decided. Write it in
the story-file shape of `test-cases/README.md` ("Story file"; the empty form is
`test-cases/stories/TEMPLATE.md`), and before
deriving cases, hold it to four checks:

- **Every criterion is testable on the screen.** "Rating, Title and Review are
  all required" cannot be tested for a rating the form pre-selects; say what
  the form does ("Rating from 1 to 5, **5** selected") and make only the
  fields that can be left empty required.
- **A universal statement names its exceptions.** "The copy has every value of
  the source except **Name**" also copies every field the
  application keeps unique. Find the form's uniqueness rules and generated
  values (ids, numbers, dates) and list each exception, or the story
  contradicts the application's own rule and the cases inherit the
  contradiction.
- **Every surface an AC names states its empty state.** "The catalog card
  shows the same stars and number" leaves a card with no reviews unspecified.
- **A defect found while writing is checked against the story as written** —
  the `bug-report` skill's "Re-read the oracle story" check — before any bug is
  written against it.

Anything the story deliberately leaves open goes to **Out of scope** or to an
open question, in the reply and on the story's **Open questions:** line, never
into a case.

## Output

Three blocks in the reply, nothing written to disk unless asked: the review
table, the expanded cases in house format, and the named gaps — all per
[tc-format.md](tc-format.md). When asked to add the set to the corpus, write
one file per case at the next free `SM-TC-NNN` numbers, the story under
`test-cases/stories/`, and update the index and the coverage notes in
`test-cases/README.md`. The cases are in English; the conversation stays in the
user's language.

When the set goes to a file instead of the reply, the file carries what the
reply would have: the open questions for the PO and the notes that are not
gaps (an AC that a test outside the set also automates, a case blocked by a
known bug), after the named gaps. A reader of the file has no conversation.

## Another application

The rules hold for any product this framework tests; what changes is where
the facts come from and a few header values.

- **Facts without the source.** They come, in this order, from the live
  application, then from what the framework recorded about it — page-object
  and test comments that say what the build did and when ("CONFIRMED live
  2026-08-14"), strings a passing test asserts in full — then from its
  documentation. A label known only from a page-object comment is
  unconfirmed (see "Unverified facts" above). Opening a form and reading its
  labels mutates nothing: check them on screen even where saving is off
  limits.
- **IDs.** The project's own prefix (`XX-US-NN`, `XX-TC-NNN`), set as `_PREFIX`
  in `tests/test_test_case_corpus.py`, or the tracker's; the **Story:** line
  links the tracker item when there is no story file.
- **Version** — see tc-format.md; **records that cannot be deleted** — see
  "Cleanup in a finalizer" above.

## Delivery checklist

Run it on the finished set; each line is a defect an earlier set shipped with.

- [ ] Every AC is in "Covers AC" of a row or in the gaps — never both. A note
  that a covered AC is also automated elsewhere goes to the reply.
- [ ] Every **Story:** line is a link — to the story file or the tracker item —
  then its ACs.
- [ ] Every `destructive` or `parallel_safe` reason names the record it writes, and a grep of
  `tests/e2e/` and `mock_app/smoke_*.py` for it finds no other writer. A case
  that pins a seeded record's state and then changes it is `destructive`.
- [ ] No count is checked only relative to a noted value ("N + 1"), unless the
  new record's content is checked too and the gaps name the count unpinned.
- [ ] Every compared value has its baseline noted in an earlier step.
- [ ] Many values compared at once are a dash list or a captured reference,
  never "the other fields".
- [ ] No Action works around a known defect; a blocked case is said to be
  blocked.
- [ ] Every precondition arranges a state, checks one, or binds a later step
  (SM-TC-011 precondition 3 binds step 5) — no notices.
- [ ] Every enumeration of three or more things is a dash list, one per line.
- [ ] No value a precondition gives "for example" is asserted literally later.
- [ ] Every `smoke` case can be executed again without a database reset.
- [ ] Every string in an Expected Result is confirmed on screen, in
  `mock_app/`, or asserted in full by a passing test; the unconfirmed ones are
  in the gaps.
- [ ] Every date compared says how the page renders it (UTC in ShopMock).
- [ ] A story written in this conversation passed the four checks in "When
  you write the story too".
- [ ] A set delivered as a file carries the open questions and the notes that
  are not gaps.
