# Bug patterns — ShopMock

Worked examples in the house format, grouped by type. Each pattern says when it
applies, gives the full write-up, and ends with **What made it good**.

Every example carries a provenance line, because most of them are not real
defects:

- **Real, seeded on purpose** — the two teaching canaries (README → "Seeded
  defects (teaching canaries)"). Automation defects; never filed.
- **Real, documented** — behaviour the repo itself describes.
- **Illustrative — not a real ShopMock defect** — ShopMock does not behave
  this way. The screens, labels, routes, seeded products, prices, accounts and
  messages are real, so the format is realistic; the defect is invented. Do not
  file these, and do not "fix" the app to match them.
- **Real behaviour, invented requirements** / **Real behaviour, reproduced in
  a browser** — the app really does this; what is invented is stated in the
  line.
- **Real defect** — ShopMock really has it, as listed in `mock_app/README.md`
  → "Known defects (not seeded)". It can be filed.

Accounts are named by role. Passwords live in the seed files and the
`TEST_PASSWORD` / `TEST_ADMIN_PASSWORD` variables, never in a bug.

Grep a pattern by its heading: `grep -n "^## " patterns.md`.

## Contents

1. Automation defect, not an app bug — v1 broken selector, v2 off-by-one, leftover state
2. Wrong amount — discount or total arithmetic
3. Business rule bypassed — a forbidden order-status change is accepted
4. Same count shown differently on two surfaces — wishlist badge
5. Access rule not enforced — a blocked customer signs in
6. v1/v2 difference that is not intended — cart quantity 0
7. Requirements conflict — a question for the PO, not a bug
8. Clarification request — blocking does not end an open session
9. Valid input refused — stock 0 is "required"

---

## 1. Automation defect, not an app bug

**When it applies:** a test is red, but the app shows the right thing on the
screenshot, in the page HTML, or when the steps are repeated by hand. The
output is a page-object or test fix, or a short internal ticket in the
template from SKILL.md — never a product bug.

### 1a. v1 — the order-total selector matches nothing

**Real, seeded on purpose.** Verified in `pages/order_confirmation_page.py`
(the `_order_total` getter returns `#order-total_broken_intentionally`),
`mock_app/v1/templates/shop/order_confirmation.html` (renders
`id="order-total"`), and `pages/versions/v2/order_confirmation_page.py` (the v2
override uses `[data-testid='order-total']`). Planted on purpose: do not file
it, and apply the fix only when the user asks to remove the canary.

[Title]
Automation - OrderConfirmationPage - order total selector matches nothing on v1

[Description field]
- Failing test: `tests/e2e/test_checkout.py::TestCheckout::test_customer_can_complete_checkout` on `--env=shopmock_v1`, on both attempts.
- What the log shows: `[DEBUG] order_confirmation_page.get_total_value:106:   Read text [OrderConfirmationPage.order total] #order-total_broken_intentionally FAILED after 5.0s: Locator.inner_text: Timeout 5000ms exceeded.` The three asserts before it (confirmation loaded, number starting `ORD-`, status `PAID`) are `ASSERT OK` lines.
- Why the app is fine: the `FAIL_` screenshot shows *Thank you for your order!* with Total $49.98 for 2 × Wireless Mouse at $24.99, and the `SOURCE_` page HTML has `<dd class="col-sm-9" id="order-total">$49.98</dd>`. In the trace, the DOM snapshot of the failing read has the same `dd#order-total`.
- Fix: `pages/order_confirmation_page.py::OrderConfirmationPage._order_total` — `#order-total_broken_intentionally` → `#order-total`, and drop the SEEDED DEFECT comment above it.

**Planning fields**
- No Severity or Priority for the product: nothing is wrong in ShopMock.
- If tracked at all: a test-automation task, owner of `pages/`.

**What made it good**
- It read the failure shape first. The test died inside Playwright with a
  timeout and a call log naming the selector, so the question was "does this
  selector match the markup?", not "is the total wrong?".
- "It passes on v2" was not taken as proof the page object is fine: the v2
  override replaces `_order_total` entirely, so v2 never runs the broken
  selector. The log label `[OrderConfirmationPage.order total]` (base class,
  not `V2…`) shows which getter ran.
- The "Why the app is fine" bullet names the screen and the HTML. That bullet
  is what keeps a selector defect from being filed as "the order total is
  missing".

### 1b. v2 — the review count is one higher than the cards on the page

**Real, seeded on purpose.** Verified in
`pages/versions/v2/product_page.py` (`get_review_count` returns
`self._review_card_any.count() + 1`), `tests/e2e/test_v2_reviews.py`
(`assert product.get_review_count() == 2`) and `mock_app/v2/seed.py` (exactly
two reviews on SKU-001). Planted on purpose: do not file it.

[Title]
Automation - V2ProductPage.get_review_count - returns one more than the review cards on the page

[Description field]
- Failing test: `tests/e2e/test_v2_reviews.py::TestV2Reviews::test_seeded_reviews_are_visible` on `--env=shopmock_v2`, on both attempts, with `assert 3 == 2`; the 3 comes from `get_review_count()`.
- What the log shows: `Count [V2ProductPage.review card any] [data-testid='review-card'] -> 2` immediately before the failure. No `FAILED after` line and no timeout: the page object read the page successfully.
- Why the app is fine: the Wireless Mouse page shows *Reviews (2)*, the rating count *(2)*, and two cards — *Smooth and accurate* by Jane Smith and *Solid mouse for the price* by John Doe — which is the seed for SKU-001.
- Fix: `pages/versions/v2/product_page.py::V2ProductPage.get_review_count` — `return self._review_card_any.count() + 1` → `return self._review_card_any.count()`, and drop the SEEDED DEFECT comment above it.

**Planning fields**
- No Severity or Priority for the product.

**What made it good**
- It compared three values instead of two: the page shows 2, the page object
  read 2 (`-> 2` in the trail), the method returned 3. Page and read value
  agree, the return value does not, so the defect is between the read and the
  return — inside the page object.
- It noted why the suite had not caught it earlier:
  `test_customer_can_submit_review` asserts `== count_before + 1`, reads the
  same inflated number on both sides, and stays green. Only the absolute
  `== 2` catches a constant offset.

### 1c. A seeded customer left blocked by an interrupted run

**Real, documented.** `tests/e2e/test_v2_reviews.py` asserts that Jane
reached the catalog, with a message that she "may be left blocked by an
interrupted test_v2_user_block run"; `mock_app/README.md` → "Reset DB" names
"a blocked Jane" as the typical leftover.

This one needs no ticket at all — only a note in the reply.

**Reply to the user**
- Not an app bug. `test_seeded_reviews_are_visible` stopped at the sign-in:
  the assertion says Jane did not reach the catalog.
- **Admin → Users** shows Jane Smith as **Blocked**, and signing in as her
  shows *This account has been blocked. Contact support.* — the block feature
  working as designed. An earlier `test_v2_user_block` run was interrupted
  before its cleanup unblocked her.
- To restore: click **Unblock** for Jane Smith, or reset the v2 database
  (stop the app, delete `mock_app/v2/v2.db`, start it again).
- If it keeps happening, it is worth a test-side ticket against that test's
  cleanup, not a product bug.

**What made it good**
- It checked state before suspecting the app: the database outlives the run,
  and destructive tests change it.
- The app's own message (*This account has been blocked. Contact support.*) is
  the evidence that the app is right.

---

## 2. Wrong amount — discount or total arithmetic

**When it applies:** a money value on the cart, a checkout step, the
confirmation or an order differs from what the documented rule gives for the
same inputs.

**Illustrative — not a real ShopMock defect.** Real: the v2 cart *Summary*
labels, `WELCOME10` (10% off) and `SAVE20` (20% off) from the coupon table in
`mock_app/README.md`, Wireless Mouse at $24.99, the flash text, and the test.
Invented: the discount being taken from one unit. ShopMock really takes it from
the subtotal ($5.00 here).

[Title]
Cart - Coupon - WELCOME10 discount is calculated from one unit instead of the whole line

[Description field]
- After a coupon is applied in the cart, the discount is taken from the price of one unit of each line instead of from the line subtotal.
- Example: 2 × Wireless Mouse at $24.99, Subtotal $49.98. With `WELCOME10` the *Summary* shows Coupon (WELCOME10) -$2.50 and Total $47.48.
- With quantity 1 on every line the discount is correct. The checkout side summary, the *Review* step and the placed order carry the same -$2.50.

**Expected result:**
The *Summary* shows Coupon (WELCOME10) -$5.00, 10% of the $49.98 subtotal, and Total $44.98, as the applied coupon states (*WELCOME10 — 10% off*).

**Environment:** ShopMock v2 (http://localhost:5002), Chrome, fresh seed
Data: seeded customer John Doe, product SKU-001 Wireless Mouse

Found by automated test: `tests/e2e/test_v2_coupons.py::TestV2Coupons::test_can_apply_valid_coupon` on `--env=shopmock_v2`.

[screenshot — cart *Summary* with Subtotal $49.98, Coupon (WELCOME10) -$2.50 and Total $47.48 boxed]

[Repro Steps field]
1. On v2, sign in as the seeded customer John Doe with an empty cart.
2. Open **Shop**, open **Wireless Mouse**, set **Quantity** to `2` and click **Add to cart**.
3. Open **Cart**.
4. Observe that the *Summary* shows Subtotal $49.98.
5. Enter `WELCOME10` in the coupon code field and click **Apply**.
6. Observe that the flash reads *Coupon 'WELCOME10' applied — 10% off.*
7. Observe that the *Summary* shows Coupon (WELCOME10) -$2.50 and Total $47.48.

Optionally, click **Remove coupon**, apply `SAVE20`, and observe that the discount is -$5.00 instead of -$10.00.

**Planning fields**
- Severity: High — the customer pays $2.50 more on a placed order.
- Priority: High — every coupon order with a multi-unit line is overcharged.
- How found: Automated test.

**Attachments**
- The cart screenshot; the `FAIL_` screenshot from the Allure report of the failing test.

**Still to fill in** (asked in the reply)
- The browser version.

**What made it good**
- App versus test was settled before drafting, and the reasoning stayed in the
  reply: the trail line `Read text [V2CartPage.summary discount]
  [data-testid='summary-discount'] -> '-$2.50'` matches the screen, so the page
  object read correctly; and the expected $5.00 is 10% of the subtotal the
  same page shows, so the test's expectation is right. That leaves the app.
- The scope bullet (quantity 1 is correct) tells the developer where to look
  without guessing at the code.
- The same example appears on both sides: -$2.50 / $47.48 in the Description,
  -$5.00 / $44.98 in the Expected result.

---

## 3. Business rule bypassed — a forbidden status change is accepted

**When it applies:** the UI follows a rule, but the server accepts a request
that breaks it. Usually found by editing a request or a hidden field.

**Illustrative — not a real ShopMock defect.** Real: the v2 admin order page,
its **Mark as …** buttons, the hidden `target` field of each status form, the
status flow (NEW → PAID or CANCELLED; PAID → SHIPPED or CANCELLED; SHIPPED →
DELIVERED; DELIVERED and CANCELLED final), and the messages *Order status
updated to …* and *Transition to … is not allowed from …*. Invented: the server
accepting CANCELLED. ShopMock really rejects any target outside the flow.

[Title]
Admin - Orders - Server accepts CANCELLED for a SHIPPED order, which the status flow forbids

[Description field]
- The admin order page offers only the transitions the status flow allows; for a SHIPPED order that is **Mark as DELIVERED**. A status request with target `CANCELLED` is still accepted.
- Example: ORD-00007 is SHIPPED. With the form's `target` changed to `CANCELLED`, the page shows *Order status updated to CANCELLED.* and the status badge CANCELLED.
- Other forbidden targets are rejected: `PAID` sent the same way gives *Transition to PAID is not allowed from SHIPPED.*
- The order is then final (*This order has reached a final status.*), so the change cannot be undone in the UI.

**Expected result:**
The request is rejected with *Transition to CANCELLED is not allowed from SHIPPED.* and ORD-00007 stays SHIPPED, as for the other forbidden targets.

**Environment:** ShopMock v2 (http://localhost:5002), Chrome, after test runs
Data: seeded admin; order ORD-00007 of the seeded customer John Doe (1 × Wireless Mouse)
http://localhost:5002/admin/orders/7

[screenshot — DevTools: hidden input `target` = `CANCELLED` inside the **Mark as DELIVERED** form]
[screenshot — ORD-00007 after the submit: badge CANCELLED, flash *Order status updated to CANCELLED.*]

[Repro Steps field]
1. On v2, sign in as the seeded customer John Doe and place an order for 1 × Wireless Mouse with **Standard delivery**. Note its number (here ORD-00007).
2. Sign out, sign in at `/admin/login` as the seeded admin and open **Orders**.
3. Click **View** on ORD-00007, then **Mark as SHIPPED**.
4. Observe that *Update status* now offers only **Mark as DELIVERED**.
5. In the browser DevTools, change the hidden input `target` of the **Mark as DELIVERED** form from `DELIVERED` to `CANCELLED`.
6. Click **Mark as DELIVERED**.
7. Observe that the page shows *Order status updated to CANCELLED.* and the status badge reads CANCELLED.

Optionally, on a second SHIPPED order, send `PAID` the same way and observe *Transition to PAID is not allowed from SHIPPED.* — the check that `CANCELLED` skips.

**Planning fields**
- Severity: High — an order reaches a status its flow forbids and cannot be reverted.
- Priority: Medium — it needs a crafted request by an admin; the UI path is correct.
- How found: Exploratory.

**What made it good**
- The app's own rejection of other forbidden targets is the oracle, quoted
  with its exact wording, and the Expected result reuses that wording with the
  example's statuses.
- The scope separates the UI (correct buttons) from the server (missing
  check), so nobody "fixes" the buttons.
- A fresh order in step 1 keeps the seeded order ORD-00001 intact for
  everyone else.
- Severity and Priority differ on purpose: the integrity impact is High, but
  reaching it takes DevTools.

---

## 4. Same count shown differently on two surfaces

**When it applies:** two places show the same number or value for the same
data, and they disagree.

**Illustrative — not a real ShopMock defect.** Real: the v2 navbar
**Wishlist** link with its badge, the *My wishlist* page with its *N items*
count, the **Remove** button on each card, **♡ Add to wishlist** /
**♥ Remove from wishlist** on the product page, the flash *Removed from
wishlist.*, and the seeded products. Invented: the stale badge. ShopMock
really renders both numbers from the same list.

[Title]
Wishlist - Navbar badge keeps the old count after an item is removed on My wishlist

[Description field]
- After **Remove** on a card in *My wishlist*, the list updates but the **Wishlist** badge in the navbar keeps the previous count.
- Example: with Notebook A5, Mechanical Keyboard and Coffee Mug in the wishlist, removing Coffee Mug leaves two cards and *2 items*, while the badge still shows 3.
- **♥ Remove from wishlist** on the product page updates the badge correctly. After **Remove** on *My wishlist* the badge shows 2 only after signing out and in again.

**Expected result:**
After the removal the badge shows 2, the same count as *My wishlist*, as it does after **♥ Remove from wishlist** on the product page.

**Environment:** ShopMock v2 (http://localhost:5002), Chrome, after test runs
Data: seeded customer John Doe; products SKU-009 Notebook A5, SKU-002 Mechanical Keyboard, SKU-008 Coffee Mug

[screenshot — *My wishlist* with *2 items* and two cards, and the navbar badge 3; both boxed]

[Repro Steps field]
1. On v2, sign in as the seeded customer John Doe with an empty wishlist (**Wishlist** shows *Your wishlist is empty.*).
2. From **Shop**, open Notebook A5, Mechanical Keyboard and Coffee Mug, and click **♡ Add to wishlist** on each.
3. Observe that the **Wishlist** badge shows 3.
4. Open **Wishlist** and click **Remove** on the Coffee Mug card.
5. Observe that the page shows *Removed from wishlist.*, two cards and *2 items*.
6. Observe that the **Wishlist** badge still shows 3.

**Planning fields**
- Severity: Med — the navbar shows a wrong count.
- Priority: Low — the list itself is right and signing in again corrects the badge.
- How found: Exploratory.

**Attachments**
- One screenshot with both the page count and the badge in it.

**Still to fill in** (asked in the reply)
- The browser version.
- Whether removing the *last* item leaves a badge behind (the badge is hidden when the wishlist is empty, so that case may look different).

**What made it good**
- Both sides of the comparison are in one screenshot.
- The contrast path (removal on the product page works) narrows the defect to
  one button.
- The suite's `test_wishlist_badge_reflects_count` checks the badge only after
  adding, which is why this was found by hand. Suggesting a removal test
  belongs in the reply, not in the bug.

---

## 5. Access rule not enforced

**When it applies:** a role, ownership or block rule exists, and a path lets
someone through anyway.

**Illustrative — not a real ShopMock defect.** Real: the v2 admin *Users* page
with **Block** / **Unblock** and the **Blocked** / **Active** status badges,
the customer sign-in at `/login`, the message *Invalid email or password.*,
the seeded customer Jane Smith and the test named below. Invented: the
sign-in succeeding. ShopMock really rejects a blocked customer with *This
account has been blocked. Contact support.*

[Title]
Sign in - A customer blocked on the admin Users page can still sign in

[Description field]
- A customer whose status in **Admin → Users** is **Blocked** can sign in at `/login` and shop.
- Example: Jane Smith shows **Blocked** on the *Users* page. Signing in as her opens the Shop catalog with *Jane Smith* in the user menu.
- A wrong password for the same account is still rejected with *Invalid email or password.*, so the form validates the credentials and skips only the block.

**Expected result:**
The sign-in is rejected and the customer stays on *Sign in* with a message that the account is blocked, which is what **Block** in Admin → Users is for.

**Environment:** ShopMock v2 (http://localhost:5002), Chrome, fresh seed
Data: seeded customer Jane Smith, seeded admin

Found by automated test: `tests/e2e/test_v2_user_block.py::TestV2UserBlock::test_blocked_customer_cannot_log_in` on `--env=shopmock_v2`.

[Repro Steps field]
1. On v2, sign in at `/admin/login` as the seeded admin and open **Users**.
2. Click **Block** in the row of Jane Smith.
3. Observe that her *Status* reads **Blocked**.
4. Sign out, open `/login` and sign in as the seeded customer Jane Smith.
5. Observe that the Shop catalog opens and the user menu shows *Jane Smith*.

Afterwards, sign in as the admin again and click **Unblock** for Jane Smith: other tests sign in as her.

**Planning fields**
- Severity: High — an access rule is not enforced.
- Priority: High — the block feature does not do its one job.
- How found: Automated test.

**What made it good**
- The wrong-password bullet proves the sign-in form still works, so the defect
  is the block check alone.
- The restore line after the steps protects the rest of the suite, without
  pushing the observation off the last numbered step.
- Compare pattern 8: here a rule exists (a blocked customer cannot sign in),
  so it is a bug. There, no rule covers a session that is already open, so it
  is a clarification.

---

## 6. v1/v2 difference that is not intended

**When it applies:** v1 and v2 behave differently in a feature both versions
have, and the README's list of v2 changes does not include the difference.
Check that list first: data-testid, categories, filters/search/sort, the
four-step checkout, coupons, reviews, wishlist, dark mode, change-password,
admin order transitions and user block are intended differences.

**Illustrative — not a real ShopMock defect.** Real: the v1 and v2 cart pages,
the quantity field with **Update**, the × remove button, the flashes *Cart
updated.* and *Item removed from cart.*, the empty state *Your cart is empty.*,
Coffee Mug at $9.99, and the test named below. Invented: v1 keeping the line.
Both versions really remove a line set to 0.

[Title]
Cart - Setting the quantity to 0 keeps the item in the cart on v1

[Description field]
- On v1, entering `0` as the quantity of a cart line and clicking **Update** keeps the line and shows *Cart updated.*
- Example: Coffee Mug at quantity 5 ($49.95). After `0` and **Update**, the row shows Quantity 0 and Subtotal $0.00, the *Summary* shows Items 0 and Total $0.00, and **Proceed to checkout** is still offered.
- v2 removes the line with *Item removed from cart.*, and on v1 the × button removes it too.

**Expected result:**
On v1 the line is removed with *Item removed from cart.*, and when it was the only line the cart shows *Your cart is empty.*, as on v2.

**Environment:** ShopMock v1 (http://localhost:5001), Chrome, fresh seed
Data: seeded customer John Doe, product SKU-008 Coffee Mug

Found by automated test: `tests/e2e/test_catalog_and_cart.py::TestCatalogAndCart::test_can_update_cart_quantity` on `--env=shopmock_v1`; it passes on `--env=shopmock_v2`.

Incorrect v1: [screenshot — Coffee Mug row with Quantity 0 and Subtotal $0.00, *Cart updated.*]
Correct v2: [screenshot — *Item removed from cart.* and *Your cart is empty.*]

[Repro Steps field]
1. On v1, sign in as the seeded customer John Doe with an empty cart.
2. Open **Shop**, open **Coffee Mug** and click **Add to cart**.
3. Open **Cart**, enter `5` in the quantity field and click **Update**.
4. Observe that the row Subtotal and the *Summary* Total are $49.95.
5. Enter `0` in the quantity field and click **Update**.
6. Observe that the page shows *Cart updated.* and the Coffee Mug row is still there with Quantity 0.

**Planning fields**
- Severity: Med — a line that should be gone stays in the cart; the × button is a workaround.
- Priority: Medium — wrong output in a delivered feature, found by the suite.
- How found: Automated test.

**What made it good**
- The other version is a valid oracle only because the cart is shared
  behaviour; the reply says the difference is not on the README's list.
- The × button on v1 is a second, same-version oracle, which rules out "v1
  never removed lines this way".
- "Passes on v2" in the Found-by line is the cheapest proof that the defect is
  version-specific, and the `Incorrect v1:` / `Correct v2:` captions show both
  sides.

---

## 7. Requirements conflict — a question for the PO

**When it applies:** the app follows one requirement and contradicts another,
and neither requirement owns the behaviour. The output is a question in the
reply. Nothing is filed.

**Real behaviour, invented requirements.** The arithmetic is ShopMock v2's
own: the discount is a percentage of the items subtotal, and the total is
subtotal − discount + shipping (`checkout_review` in
`mock_app/v2/routes/shop.py`, `Cart.discount_for` in `mock_app/v2/models.py`;
`test_coupon_discount_lands_on_the_placed_order` asserts it). The two
acceptance criteria are invented for the example. The corpus stories in
`test-cases/stories/` raise no such conflict: SM-US-02 AC3 states the
arithmetic the app uses, and as the story that owns the coupon rule it would
settle the question.

**What was observed:** on v2, 2 × Wireless Mouse with `WELCOME10` and
**Express delivery**. The *Review* step shows Subtotal $49.98, Coupon
(WELCOME10) -$5.00, Shipping $9.90, Total $54.88; the confirmation shows
*WELCOME10 (-$5.00)* and Total $54.88.

**Reply to the user** (not filed)

> **Question for the PO.** The order total with a coupon and paid delivery
> follows *Cart coupons* AC 2 but contradicts *Delivery methods* AC 4:
>
> - *Cart coupons* AC 2: *Given an active coupon is applied to the cart, When
>   the totals are shown, Then the discount is the coupon's percentage of the
>   items subtotal.*
> - *Delivery methods* AC 4: *Given a coupon is applied, When a paid delivery
>   method is chosen, Then the coupon's percentage is also taken off the
>   delivery cost.*
>
> On v2, 2 × Wireless Mouse with `WELCOME10` and Express delivery gives
> Coupon -$5.00 and Total $54.88 (AC 2). Under AC 4 it would be -$5.99 and
> $53.89. Which rule applies? If AC 4, the suite's
> `test_coupon_discount_lands_on_the_placed_order` changes as well, because it
> asserts the AC 2 arithmetic.

**Why it is not a bug:** the app is right against one AC and wrong against the
other. Filed as a bug, it would hand a product decision to a developer.
Neither story owns the order total — one defines the discount, the other the
delivery cost — so the PO decides. Had *Delivery methods* only mentioned
coupons in passing, *Cart coupons* would own the rule and there would be
nothing to ask.

**What made it good**
- Both ACs are quoted verbatim, side by side.
- One concrete case is worked out under each reading ($54.88 against $53.89),
  so the PO decides on numbers, not on wording.
- It names the consequence for the suite, which is part of the cost of either
  answer.

---

## 8. Clarification request

**When it applies:** no AC or document covers the behaviour, and it is
doubtful. The bug asks for a decision instead of asserting a defect.

**Real behaviour, reproduced in a browser (2026-11-25).** In ShopMock v2 the
only `is_blocked` check is in `login()` (`mock_app/v2/routes/auth.py`).
`load_user` in `mock_app/v2/app.py` returns the user without checking it, and
Flask-Login keeps a loaded user authenticated (`UserMixin.is_active` is always
true), so a session that is already open survives the block: after the block
Jane Smith's open window still showed her name, opened her orders and cart,
and placed an order.

[Title]
Admin - Users - Blocking a customer does not end the customer's open session

[Description field]
- Blocking a customer in **Admin → Users** stops new sign-ins, but a session the customer already has stays signed in.
- Example: Jane Smith is signed in in one browser window. After the admin clicks **Block** for her in another, her window still shows *Jane Smith* in the user menu after a reload, and she can add Coffee Mug to the cart and place an order.
- A new sign-in as her is rejected with *This account has been blocked. Contact support.*

**Expected result:**
It is unclear whether this is intended or a defect. Clarification is needed on whether blocking a customer should also end the customer's open sessions, including one kept by **Remember me**, or only prevent new sign-ins.

**Environment:** ShopMock v2 (http://localhost:5002), Chrome (normal and private window), fresh seed
Data: seeded customer Jane Smith, seeded admin, product SKU-008 Coffee Mug

[Repro Steps field]
1. On v2, sign in as the seeded customer Jane Smith in a normal browser window.
2. In a private window, sign in at `/admin/login` as the seeded admin, open **Users** and click **Block** for Jane Smith.
3. Observe that her *Status* reads **Blocked**.
4. In the first window, reload the page.
5. Observe that the user menu still shows *Jane Smith*.
6. Open **Coffee Mug**, click **Add to cart**, open **Cart** and complete the checkout with the mock card.
7. Observe that the order is placed and the page shows *Thank you for your order!*

Afterwards, click **Unblock** for Jane Smith in the admin window: other tests sign in as her.

**Planning fields**
- Severity: Med — if it is a defect, a blocked customer keeps ordering until signing out.
- Priority: Medium — a decision is needed before any fix.
- How found: Exploratory.

**Why it is a clarification, not a bug:** nothing in the repo says what
blocking *should* do to an open session. SM-US-04 AC3 and the suite say only
that a blocked customer cannot sign in (`test_blocked_customer_cannot_log_in`),
and that works; `mock_app/README.md` → "Known defects" and
`test-cases/README.md` both list the open session as a question for the PO. Asserting "sessions must
end" would invent a requirement.

**What made it good**
- The Expected result asks a closed question with the two possible answers,
  so the decision is quick.
- The working half (new sign-in rejected, with the exact message) is in the
  Description, so the reader sees the feature is not simply broken.
- The repro proves the consequence that matters (an order placed after the
  block), not just that a name is still shown.

---

## 9. Valid input refused

**When it applies:** a form rejects a value the app itself treats as valid
elsewhere — a state it can display, or a range the same field declares.

**Real defect** (`mock_app/README.md` → "Known defects"), reproduced on v1 and
v2 on 2026-11-25. The admin product form rejects stock `0`, although the
product page has an *Out of stock* state for exactly that value.

[Title]
Admin - Products - Saving Stock 0 is rejected with "This field is required."

[Description field]
- On **Edit product**, saving `0` in **Stock** fails: the form comes back with *This field is required.* under **Stock**, and the stock is not changed.
- Example: Wireless Mouse (SKU-001) has Stock 50. After `0` and **Save**, the message appears and **Admin → Products** still lists 50.
- v1 behaves the same.

**Expected result:**
Stock `0` is saved, and the product page then shows *Out of stock* with **Add to cart** disabled, the state the product page already renders for a product with no stock.

**Environment:** ShopMock v2 (http://localhost:5002), Chrome, after test runs
Data: seeded admin; product SKU-001 Wireless Mouse

[Repro Steps field]
1. On v2, sign in at `/admin/login` as the seeded admin and open **Products**.
2. Click **Edit** on Wireless Mouse (SKU-001).
3. Observe that **Stock** reads `50`.
4. Enter `0` in **Stock** and click **Save**.
5. Observe that the form is shown again with *This field is required.* under **Stock**.
6. Open **Products**.
7. Observe that Wireless Mouse still has **Stock** 50.

**Planning fields**
- Severity: Med — an admin cannot record that a product has run out; hiding it with **Active** is not the same state.
- Priority: Medium — a delivered admin feature refuses a valid value, with no real workaround.
- How found: Exploratory.

**What made it good**
- The oracle is the app's own: the *Out of stock* state on the product page
  exists for stock 0, so the rule is not invented.
- The last numbered step reads the value back from a second surface (the
  product list), which proves nothing was saved, not just that a message
  appeared.
- The cause (`DataRequired` treats 0 as empty; `InputRequired` accepts it) goes
  into the reply, not the bug: the developer needs the symptom to triage, and
  the reply can carry the hint.
