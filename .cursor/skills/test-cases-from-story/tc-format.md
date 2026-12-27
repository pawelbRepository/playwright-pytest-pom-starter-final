# Output format

The house format of `test-cases/`. A case written this way maps row for row
onto the step grid of a test-management tool — the Steps grid of an Azure
DevOps Test Case, the manual test steps of Jira Xray, the steps template of
TestRail — and onto the `allure.step` blocks of its automated twin, so it is
already the specification for its future test.

Deliver three blocks in this order: the **review table**, the **expanded
cases**, the **named gaps**.

## 1. Review table

One line per case, so the size and shape of the set can be judged before
anyone reads the steps. What a case file does not carry — why it is separate,
why it mutates — lives **here**, not inside the case.

| # | Title | Suite | Priority | Mutates | Covers AC | Why separate |
|---|-------|-------|----------|---------|-----------|--------------|
| 1 | Order Status - Shipped, Delivered and Final | regression | High | destructive — moves an order of the seeded customer | AC1, AC3 | terminal state DELIVERED |
| 2 | Order Status - Cancel a Paid Order | regression | High | destructive — moves an order of the seeded customer | AC1, AC3 | terminal state CANCELLED |
| 3 | Order Status - Seen in the Orders Filter and My Orders | regression | High | destructive — moves an order of the seeded customer | AC2, AC4 | where the status shows, read by the customer |

- Every acceptance criterion appears in "Covers AC" of at least one row **or**
  in the gap list — never in both.
- "Why separate" carries the one-clause justification `SKILL.md` requires.
- "Suite" is `smoke` or `regression`, the markers in `pytest.ini`, so the
  intent survives into automation. A `smoke` case runs on any build again
  and again: one that needs a database reset before it can run a second time
  is `regression`, or picks its record anew each execution ("a product that
  reads "Be the first to review this product."").
- "Priority" is `Critical`, `High`, `Medium` or `Low` — a judgement of the risk
  the case guards. Where an automated twin exists, its `allure.severity` is
  the starting point (critical → Critical, normal → High or Medium, minor →
  Low); money and permission rules lean higher, which is why SM-TC-002 and
  SM-TC-005 are High over twins of normal severity.
- "Mutates" uses the vocabulary of `pytest.ini`: `destructive` when the case
  changes shared seeded state (users, products, categories, orders, or the cart
  or wishlist of a seeded customer), `parallel_safe` when it changes only
  entities it creates for itself, and `read-only` when it changes nothing —
  the case that carries no marker in the suite, named here so the column is
  never blank. Add the reason after a dash; a claim that nothing else reads
  the record rests on the grep in `SKILL.md`, "Who else writes the same
  records". A case that pins a seeded record's state in its preconditions
  and then changes it — **Desk Lamp** has no reviews, the case adds one — is
  `destructive`, not `parallel_safe`, even when its account is new: a second
  execution, after it or beside it, finds the record changed.

Below the table, state the set's size and what forced it. For example:
*"Three cases. The story has two final states and a separate rule about where a
new status shows, and the customer who reads it belongs to that third case
only."*

## 2. Expanded case

### Header

The header lines are parsed mechanically. Keep them literally in this shape,
one per line with a blank line between them, and pick one value from each
list:

```markdown
# SM-TC-NNN - <Feature> - <Aspect>

**Story:** [SM-US-NN](stories/SM-US-NN-<slug>.md) — AC1, AC3

**Automated by:** `tests/e2e/<file>.py::<TestClass>::<test_function>`

**Version:** v1 | v2 | v1, v2

**Suite:** smoke | regression

**Priority:** Critical | High | Medium | Low

**Mutates:** destructive | parallel_safe | read-only
```

The values are ShopMock's; for another application, **Version** follows the
bullet below and the ID prefix `SKILL.md`, "Another application".

- **Title** — `SM-TC-NNN - <Feature> - <Aspect>`. The ID is minted by the
  corpus (the next free number in `test-cases/`, never reused) or by the
  tracker the case goes to; until then the reply numbers the set with the next
  free corpus numbers. Feature is the product's name for the area (Checkout,
  Order History, Coupons, Wishlist, User Block, Order Status, Catalog); Feature and Aspect
  describe SCOPE. Do not import the effect-sentence style of `@allure.story`,
  which stays with the automated tests (shape-library.md, Part 3).
- **Story** — a link to the story file, relative to the case file, then the
  acceptance criteria the case covers.
- **Automated by** — the pytest node id of the ONE test that performs the
  case's steps and asserts its expected results, in backticks, without a
  parametrization suffix such as `[chromium]`. Otherwise
  `not automated — ` and a one-clause reason (SM-TC-014). A case
  that asserts more than its twin is not automated by it. A case that merges
  checks the suite spreads over several tests is automated by none of them:
  either name in the reason which tests cover which part, or keep the second
  test's checks out of the case and name them in the gaps as automated
  elsewhere — the corpus does the latter (`test-cases/README.md`, "One
  automated test per case").
- **Version** — ShopMock: `v1, v2` only when both template folders render
  every control the case uses. Another application: a name from `_VERSIONS` in
  `tests/test_test_case_corpus.py` for a case kept in `test-cases/`; for a case
  that goes only to a tracker, the environment it was checked on (`QA`).
- **Suite**, **Priority**, **Mutates** — as in the review table, without the
  reason.

### Steps

**Preconditions are always Step 1 of the grid** — every case, no exceptions.
The Action cell reads `**Preconditions:**` followed by the numbered list,
`<br>`-separated; the Expected Result cell stays empty. A case with nothing
special to arrange still states what the executor needs — at minimum the
account and the record. The first real action is therefore Step 2, and a later
step refers to a precondition as "precondition 2 in step 1".

**The steps go in a TABLE, `Step | Action | Expected Result`.** This is the
shape of every tracker's step grid, so a case is moved across row for row. A
heading-per-step layout — `### Step 1`, `**Action:**`, `**Expected Result:**` —
is **not** an accepted alternative; it has to be re-flowed by hand, which is
where wording drifts.

Inside a cell:

- **Multiple expected results are numbered** `1.` `2.` `3.` as plain text,
  separated by `<br>`. A single expected result carries no number.
- **One check per numbered item — never two joined by a semicolon.** "The
  coupon is removed; the total drops." is two items. Renumber after splitting
  — a duplicated number is the error a re-split leaves behind.
- **`<br>` is the only line break.** Markdown bullets, blockquotes and fenced
  blocks do not survive a table cell.
- **An Action of more than one action is a dash list**, one action per line, in
  the order they are done: "- Sign out.<br>- Sign in as Jane Smith." A single
  short action stays one sentence with no dash. The data an action needs goes
  on nested dash lines, never in a run-on sentence or a numbered list —
  numbers in an Action read as Expected Result items (SM-TC-002 step 3).
- **Where the versions differ, one dash line per version**, prefixed `v1:` and
  `v2:`, and every expected result of the case holds on both (SM-TC-001
  step 4).
- **Navigate by destination, never by menu path.** The executor knows how to
  reach a page, so the action names where to go: "Open **My orders**.", "Open
  the product page of **Notebook A5**." — not the clicks on the menu under the
  signed-in name. Spelling out the clicks belongs only in a case whose subject
  IS the navigation.
- **Name the records a case handles twice or more** and use the name
  afterwards: John Doe and Jane Smith, order N. A one-off record keeps "the
  product from precondition 2 in step 1".
- **A precondition states the state the case needs, never how automation gets
  there.** "John's cart holds 1× **Wireless Mouse** and carries no coupon", not
  the fixture that produces it. An example of how a PERSON gets there is fine
  when marked as one: "placed for this execution — for example 1× **Wireless
  Mouse** with **Standard delivery**" (SM-TC-012). A constraint that protects
  shared data stays, phrased as the constraint itself (SM-TC-011
  precondition 3, which binds step 5). A notice is not a precondition:
  "Reviews cannot be deleted" arranges nothing, checks nothing and binds no
  step — it belongs to the Mutates reason in the review table.
- **What a page or form shows is ONE numbered item with a dash list**: "1. The
  **Checkout — Delivery** page offers:<br>- **Standard delivery** - Free,<br>-
  **Express delivery** - +$9.90,<br>- **Local pickup** - Free." — one `<br>- `
  line per control, `LABEL - what it is or shows`, comma-terminated, the last
  with a full stop. States that are checks of their own follow as items 2,
  3, …. Not one numbered item per label: three items for one list read as
  three separate checks.
- **An enumeration is ALWAYS a dash list — never a run-on sentence.** Any item
  naming three or more things of one kind ends with a colon and puts each on
  its own `<br>- ` line. An enumeration inside a dash line nests one level
  deeper with `&nbsp;&nbsp;&nbsp;- `, one thing per line: plain leading spaces
  collapse in rendered Markdown and in rich-text grids, so the indent would
  vanish. Before delivering, grep every cell for " and " and for runs of
  commas: each hit with three or more things of a kind is a missing dash
  list.
- **Every message the product shows goes in double quotes, never bold** — a
  flash message ("Coupon 'EXPIRED' is no longer valid."), a form error
  ("Passwords must match."), an empty-state text ("Your wishlist is empty."),
  a status text ("This order has reached a final status."). Copy the text
  exactly, final full stop and inner quotes as the product shows them. Bold
  stays for what the user reads as a NAME, not a sentence: labels, buttons,
  headings, page titles, column headers and values (**Apply**, **Coupon
  code**, **My orders**, **Thank you for your order!**, **PAID**, **$54.88**).
  Before delivering, grep every cell for a bold run ending in `.**`: each hit
  is a message still in bold.
- **A pipe in the text is escaped** `\|`, or the row breaks silently.
- **No angle-bracket placeholders in a cell.** A rich-text step grid drops
  `<number>` as an unknown HTML tag without a trace. Use a letter defined in an
  earlier step (N, S, T) or a plain word in italics.
- **The inline markers keep their shape**: `*(manual only — human
  comparison)*`, `**Note:**`. There is no `*(transient)*` marker.
- **Structured input** too long for a cell goes in the tracker's description
  field, and the cell says *"see the Description"*. Nothing goes below the
  table.

The reference body, verbatim from `test-cases/SM-TC-006.md`:

````markdown
# SM-TC-006 - Coupons - Deactivated Code

**Story:** [SM-US-02](stories/SM-US-02-cart-coupons.md) — AC4

**Automated by:** `tests/e2e/test_v2_coupons.py::TestV2Coupons::test_inactive_coupon_rejected`

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart holds 1× **Wireless Mouse** and carries no coupon. | |
| 2 | Sign in as John Doe and open the **Cart**. | 1. **Your cart** lists **Wireless Mouse** with quantity 1.<br>2. The **Coupon code** section shows the code field and the **Apply** button. |
| 3 | Enter **EXPIRED** in **Coupon code** and click **Apply**. | 1. The message "Coupon 'EXPIRED' is no longer valid." is displayed.<br>2. The **Coupon code** section still shows the code field and the **Apply** button: no coupon is applied. |
````

Step 3 is the case. Step 2 only sets it up and shows the state the refusal must
leave unchanged. A case whose last step looks only at the control it clicked is
the shape to reject.

## 3. Conventions inside a case

Most of these live inside an `Expected Result` cell (a `**Note:**` explaining
an action goes in the Action cell), so they are written the way section 2
requires: double quotes for messages, bold for names, `<br>` between
numbered items, nothing that needs its own block.

**Quote exact strings**, never paraphrased — from the route's `flash(...)` call
or the template, not from `tests/constants/messages.py`, which holds only
substrings:

```markdown
| 4 | … | 1. The message "This account has been blocked. Contact support." is displayed. |
```

**State amounts as numbers** and say where they come from — `$9.90 for Express
delivery`, `10% of S, rounded to the cent` — with the data that produces them
in the steps or the preconditions.

**Name a control by the label the product shows**, never by the word the page
object or the template uses for its shape. The wishlist count is a
`wishlist-badge` in the template; on screen it is a number next to
**Wishlist**, so the case says "the **Wishlist** link shows the number **1**".
Where a control has no visible label, describe it by what it looks like and
where it is.

These words recur in drafts because page objects, templates and test
docstrings use them on every line. Grep a draft for them before delivering it:

| Page-object or test word | Write instead |
|---|---|
| flash, flash message, alert, danger flash | "the message "…" is displayed" |
| badge, `wishlist-badge`, `cart-badge` | "the **Wishlist** link shows the number **1**", "shows no number" |
| status badge | "the status reads **SHIPPED**" |
| navbar, nav | "the top bar" |
| user menu, dropdown | nothing — navigate by destination ("Sign out.") |
| marker, `data-testid`, `coupon-active`, `*-empty` | the text the element shows |
| toggle, toggle-block | the button by its label: **Block**, **Unblock** |
| transition, `transition_to` | "click **Mark as SHIPPED**" |
| redirect, lands on, bounces, route, URL, path | "the … page opens" |
| rendered, present, visible, `is_page_loaded` | "displayed", "opens"; or drop the check if presence is all it proves |
| `summary-discount`, row, cell, card | what the page labels it: "the **Coupon** line in the **Summary**", "**Coffee Mug** is listed" |
| record or capture (a value) | "note down" |
| a fixture name | the state the fixture produces |
| POST, submit | "click" and the button's label |

"Message", "page", "button" and "list" are fine — every executor knows what
they are.

**Never point at another test case.** "As in SM-TC-012 steps 2 to 3" is
banned; "as in step 2" — a step of the SAME case — is fine. A case is executed
on its own, by someone with only that case open, and a cross-reference breaks
the day the other case is renumbered. Where two cases share a procedure,
**repeat it compactly in one step** of each: SM-TC-012, SM-TC-013 and
SM-TC-014 each state the PAID order and the admin sign-in themselves.
Repeating an action is fine; re-inventorying the same page's controls in two
cases is what drifts.

**No defect notes in a case — ever.** A bug note in a case is stale the day the
fix lands, and a workaround written into a step teaches the executor to step
around the failure the case exists to catch. The case states the CORRECT
behaviour; when the product breaks it, the step fails, and that failure is the
bug report. A known defect, an open question or a one-off observation goes in
the reply — and a real defect into a bug write-up in the house bug format
(title, description bullets, expected result, environment, repro steps ending
in "Observe that …"), which the `bug-report` skill
(`.cursor/skills/bug-report/SKILL.md`) writes. Offer the bug instead of a note.
Not a bug link, not "Known defect:" in any cell.

A `**Note:**` is still right for the product's own designed behaviour — a
branch the executor will meet (SM-TC-014 step 5: "When no other order is PAID,
the page reads "No orders with status PAID." instead of showing a list."), a
constraint on the order of actions, or the reason for an unusual action
(SM-TC-003 step 3: no button leads to checkout from an empty cart).

**Everything a step needs must be IN its row.** There is nothing "below the
table" in a tracker — the step grid is the whole artifact, and a cell reading
*"see the note below the table"* points the executor at blank space. A note too
long for its cell is a sign the step is doing too much; split the step.

**A transient assertion** carries its time window in the sentence itself —
"While …", "Until …" — and gets no marker. ShopMock's messages stay on the page
until the next page load, so no case in the corpus needs one: "The message "…"
is displayed." is enough.

**A manual-only oracle** is labelled `*(manual only — human comparison)*` at
the start of its item, so nobody later mistakes it for automatable work. No
ShopMock case needs one — every page is rendered from data a person can
compare exactly — but a feature that produces an artifact judged against a
reference sample would.

A long fixed LIST is usually the wrong artifact altogether — every SKU of the
catalog pasted into a filter case is the automated test's frozen oracle
wearing a case's clothes. Give the executor named products on both sides of
the rule instead (SM-TC-015).

## 4. Moving a case into a tracker

The skill never calls a tracker; the author moves the rows. What maps where:

- **Steps.** Action → the step's action, Expected Result → its expected result.
  Keep step 1 as the preconditions even when the tracker has a Preconditions
  field of its own: the grid then stays self-contained, and copying the list
  into that field as well is the author's choice. Jira Xray adds a Data column
  per step; either leave it empty or move the data dash lines there — not
  both.
- **Header lines.** Title → the work item's title (a tracker that mints its own
  IDs replaces the `SM-TC-NNN` prefix); Priority → its priority; Suite and
  Mutates → tags or labels; Story → a link to the story's work item;
  Automated by → the tracker's automation field, or a tag.
- **Rich text.** `<br>` and bold survive a paste into a rich-text grid;
  angle-bracket placeholders do not, and a `\|` escape is needed only in the
  Markdown.
- **CSV import**, where a tracker offers one: one row per step, the title on
  the first row of a case only, any field containing a comma quoted, and the
  numbered expected results of a step collapsed into one quoted field that
  keeps the numbering (`"1. … 2. …"`) rather than a sentence joined with
  semicolons. The Markdown stays the source of truth — it is the reviewable
  artifact; the CSV is only transport.

## 5. Named gaps

A plain list, each entry with its reason. No case numbers.

```
Not covered:
  - Blocking a customer who is already signed in — the app checks the block
    only at sign-in, and the story does not say whether an open session should
    end. Open question for the PO.
  - Local pickup adding nothing to the total — automated only, by
    tests/e2e/test_checkout.py::TestCheckout::test_local_pickup_is_free.
  - An unknown coupon code — automated only, by
    tests/e2e/test_v2_coupons.py::TestV2Coupons::test_invalid_coupon_rejected;
    it shares the deactivated-code case's oracle.
```
