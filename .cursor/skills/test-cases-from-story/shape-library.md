# Shape library

Distilled from the corpus in `test-cases/`: fifteen cases over six user
stories, thirteen of them paired with the e2e test that automates them. The
case files hold the bodies; this file holds the patterns, and it is where to
start. Part 4 lists the automated suite's own title sentences, which belong to
the pytest layer.

---

# Part 1 — the corpus

## Reference index

| SM-TC | Area | Aspect | Steps | Automated | Why it is its own case |
|-------|------|--------|-------|-----------|------------------------|
| 001 | Checkout | Placed order in My orders | 5 | yes | the persisted order, read on a second surface; both checkout shapes |
| 002 | Checkout | Express delivery cost | 5 | yes | the delivery-price rule, against a total noted before checkout |
| 003 | Checkout | Empty cart | 3 | yes | refusal: no checkout without a product, reached by address |
| 004 | Order History | Another customer's order | 4 | yes | a different permission: the second customer is refused |
| 005 | Coupons | Discount on the placed order | 4 | yes | the coupon term of the order total; Express chosen so no term is zero |
| 006 | Coupons | Deactivated code | 3 | yes | refusal that leaves the cart undiscounted |
| 007 | Coupons | Remove coupon | 4 | yes | the undo verb: both branches of the coupon section |
| 008 | Wishlist | Persistence across sign-out | 5 | yes | round-trip through a new session |
| 009 | Wishlist | Remove from My wishlist | 4 | yes | the remove verb, ending on the empty state |
| 010 | Wishlist | Separate per customer | 6 | no | scope boundary: another customer sees none of it |
| 011 | User Block | Blocked customer sign-in | 5 | yes | effect felt by the other persona; restores shared seeded data |
| 012 | Order Status | Shipped, delivered and final | 4 | yes | terminal state DELIVERED |
| 013 | Order Status | Cancel a paid order | 3 | yes | terminal state CANCELLED |
| 014 | Order Status | Seen in the Orders filter and My orders | 7 | no | where a new status shows, read by the customer |
| 015 | Catalog | Price range filter | 3 | yes | one in-and-not-in oracle over both bounds, with Reset |

Step counts include step 1, the preconditions. They run 3 to 7 and all of them
read well. **Length is not a split argument.**

The two cases without a twin are the corpus's examples of real behaviour no
test covers yet: SM-TC-010 needs a second customer signed in after a change,
and SM-TC-014 needs the admin status filter, which no page object drives.

## The area-decomposition template

The answer to "how many cases for a feature" is an AXIS, not a number. Order
statuses divide into: which transitions are offered, each final state, and
where a new status shows (SM-TC-012 to SM-TC-014). Coupons divide into: the
code accepted, its effect on the cart, its effect on the placed order, each
refusal, and the undo (SM-TC-005 to SM-TC-007, the rest automated only — see
`test-cases/README.md`).

Reuse the axis for any CRUD-shaped feature — create, read it elsewhere, change
it, remove or undo it, each refusal, the scope boundary, propagation to other
surfaces — and drop the rows that do not apply.

## Patterns to copy

**1. Create, then read back elsewhere.** The surface that caused the effect is
not the one that proves it.

> SM-TC-001: the order is placed through checkout, and **My orders** lists it
> under the number noted on the confirmation page.

**2. Arithmetic against a value read before the action.** Note the baseline,
then state the expected number and how it is made. Both examples also give
the absolute result (**$34.89**, **WELCOME10 (-$5.00)**); the arithmetic only
explains it.

> SM-TC-002: T is noted in the cart; the order's **Total** reads **$34.89**, T
> plus $9.90 for Express delivery.
> SM-TC-005: S is noted before the coupon is applied; the order's **Coupon**
> line reads **WELCOME10 (-$5.00)**, 10% of S rounded to the cent, and the
> **Total** reads S minus $5.00 plus $9.90. Express is chosen so that no term
> of the sum is zero and two mistakes cannot cancel out.

**3. Refusal that leaves the state unchanged.** The message alone proves the
message; the case also reads the state the refusal must not have changed.

> SM-TC-006: "Coupon 'EXPIRED' is no longer valid.", and the coupon section
> still offers **Apply** — no coupon applied. EXPIRED exists in the shop at 50%
> off, so this checks the active flag, not the look-up.
> SM-TC-003: the **Shop catalog** opens instead of checkout, with "Your cart is
> empty."
> SM-TC-011 step 4: "This account has been blocked. Contact support.", and the
> **Sign in** form is still on screen.

**4. Permission boundary by direct address.** Copy the address as the owner,
open it as someone else.

> SM-TC-004: John copies the address of his order; signed in as Jane, the same
> address opens a page headed **Forbidden**.

**5. Scope boundary: absent in every place it would show.**

> SM-TC-010: after John saves **Notebook A5**, Jane's **My wishlist** reads
> "Your wishlist is empty.", her **Wishlist** link shows no number, and the
> product page offers her **♡ Add to wishlist**. John's list still holds the
> product — so Jane's empty view cannot be explained by a failed add.

**6. Round-trip through a new session.**

> SM-TC-008: add on the product page, sign out, sign back in, read
> **My wishlist** and the number next to **Wishlist**.

**7. The recipient reads the effect.** The persona the effect is for confirms
it — one case, not two.

> SM-TC-011: the admin blocks Jane; Jane is the one refused at sign-in.
> SM-TC-014: the admin marks the order SHIPPED; John reads SHIPPED in
> **My orders** and on his order page.

**8. State machine: what is offered, then the final state by what is no longer
offered.** Different terminal states split.

> SM-TC-012: after **Mark as SHIPPED**, a **Mark as DELIVERED** button is
> offered; after **Mark as DELIVERED**, the page reads "This order has reached a
> final status." and offers no **Mark as** button.
> SM-TC-013: the same proof for CANCELLED, in its own case.

**9. Filter narrows exactly: in and not-in.** Name a product on each side of
the rule; never a count alone.

> SM-TC-015: with **Min** 100, **27" Monitor** is listed and **Coffee Mug** is
> not; with **Max** 50, the reverse.
> SM-TC-014 steps 4 and 5: order N is listed under SHIPPED and not under PAID.

**10. Narrow and restore, with the restore proven by what comes back.**

> SM-TC-015 step 3: **Coffee Mug**, hidden by the minimum of step 2, is listed
> again after **Reset**.

**11. Undo: both branches of one control in one case.**

> SM-TC-007: **Apply**, then **Remove coupon**, ending with no **Coupon** line
> in the **Summary**.
> SM-TC-009: **♡ Add to wishlist**, then **Remove**, ending on "Your wishlist is
> empty."

**12. Restore what the case changed on shared data — and only that.**

> SM-TC-011 step 5 unblocks Jane, and precondition 3 says why: other cases and
> the automated suite sign in as her. SM-TC-008 leaves **Notebook A5** on
> John's wishlist and carries no cleanup step: the next execution's
> precondition (an empty wishlist) covers it.

**13. Fresh data per execution, in one clause.**

> SM-TC-012 to SM-TC-014: "An order of **John Doe** with the status **PAID**,
> placed for this execution — for example 1× **Wireless Mouse** with
> **Standard delivery**. Its order number is N."

**14. One case, two versions.** One dash line per version where the flows
differ; every expected result holds on both.

> SM-TC-001 step 4: the v1 single **Checkout** page and the v2 four steps in two
> dash lines; the confirmation and **My orders** are the same on both.

**15. Manual, not automated.** The twin's discipline is not the case's
discipline, and importing it makes the case worse.

> SM-TC-011 replaces its twin's defensive unblock-first with a precondition
> (Jane's status reads Active). SM-TC-008 drops its twin's cleanup finalizer.
> SM-TC-015 drops the sign-in its twin's fixture performs on a public page.

---

# Part 2 — negative patterns

Do not write these.

- **Presence.** "The **Apply** button is displayed." Passes against a button
  wired to nothing. Chrome belongs on the area checklist.
- **Ends at the click.** "The message "Coupon 'WELCOME10' applied — 10% off."
  is displayed." as the last step proves the message. SM-TC-005 goes on to the
  placed order.
- **Restates the control.** "Verify the coupon field" says what was touched,
  not what must be true.
- **Duplicated chrome inventory.** The three delivery methods with their
  delivery times listed in every checkout case: the copies drift. One
  checklist instead.
- **An oracle the executor cannot evaluate.** "The total is correct." with
  nothing to compare against. Name the baseline noted before (S, T).
- **The automated oracle copied verbatim.** "The `coupon-active` marker is
  present.", "The wishlist count is 0." when no number is rendered at all, "The
  address ends in `/checkout/shipping`." See "What the executor can see" in
  `SKILL.md`.
- **Page-object vocabulary.** Flash, badge, navbar, toggle, redirect. The
  replacements are in `tc-format.md`.
- **A precondition the executor cannot arrange.** "No automated run signs in as
  Jane during this execution." — the suite's concern. The executor's version
  is SM-TC-011 precondition 3.
- **A fixture's name as a precondition.** "`customer_with_one_item_in_cart`".
  Write the state it produces.
- **A relative number.** "The review count is one higher than before." A broken
  reader satisfies it on both sides — the v2 canary in the root `README.md`,
  "Seeded defects", is exactly that. State the absolute value: pin the start
  in a precondition the executor can check — a product that reads "Be the
  first to review this product.", called P (on a fresh seed, for example
  **Desk Lamp**) — and expect **Reviews (1)**. When the start cannot be pinned, "N + 1" may stay only next
  to a check of the new record's own content (its title in the list), and the
  gaps say the count itself is unpinned.
- **A defect note.** "Known issue: a blocked customer who is already signed in
  keeps shopping." Open questions and defects go in the reply.

---

# Part 3 — titles

Two conventions, two purposes. Do not mix them.

- **Corpus:** `SM-TC-NNN - Feature - Aspect`, describing SCOPE:
  `SM-TC-008 - Wishlist - Persistence Across Sign-Out`.
- **Automated suite:** an `@allure.story` sentence describing the EFFECT
  proved: `Wishlist survives logout and re-login`.

---

# Part 4 — the automated suite

Title sentences from `@allure.story` in `tests/e2e/`, grouped by shape. They
are the right voice for a test name and the wrong voice for a case title.
Regenerate the full list with `grep -rn "allure.story" tests/e2e/`.

**Round-trip.**

> Cart survives logout and re-login (server-side persistence)
> Wishlist survives logout and re-login

**Create, then read elsewhere.**

> Newly placed order shows up in /account/orders
> Admin-created product is immediately visible to the customer

**Arithmetic across surfaces.**

> A cart coupon lands on the placed order as a discount
> Express delivery adds its shipping cost to the order total

**Refusal.**

> Inactive coupon (EXPIRED) is rejected
> Blocked customer cannot log in
> Checkout on an empty cart bounces back to the catalog

**Permission.**

> Customer cannot read another customer's order — 403
> Customer hitting an admin route gets 403

**State machine.**

> Admin transitions SHIPPED → DELIVERED → final
> PAID order can be cancelled (alternate branch)

---

# Part 5 — open coverage questions

Raised while building the corpus; unresolved. Ask before assuming.

- **A blocked customer's open session.** The block is checked only at sign-in,
  so a customer blocked while signed in keeps shopping until they sign out.
  SM-US-04 does not say whether blocking should end the session.
- **The NEW status.** The state machine in `mock_app/v2/models.py` defines NEW →
  PAID or CANCELLED, but every order is created as PAID and no screen produces
  a NEW one. SM-US-05 puts it out of scope; a flow that ever creates NEW orders
  needs its own transition case.
- **Free delivery methods.** Nothing reads the total with **Local pickup**;
  **Standard delivery** is pinned only on v2, by
  `test_customer_can_complete_checkout`, which no case performs (SM-US-01 AC7).
- **Price bounds.** The catalog route keeps both bounds inclusive, but no test
  and no case puts a product exactly on a bound, and SM-US-06 does not say
  whether a product priced at the **Min** value belongs in the list.
- **Negative coverage is uneven.** Coupons have two refusals and checkout two
  (an empty cart, a wizard step opened out of order), one of them in a case;
  wishlist and order status have none reachable from the screen — the server
  refuses a transition the page does not offer ("Transition to … is not
  allowed from …"), but no button can ask for one.
- **v1 coverage is thin by design.** Three cases (SM-TC-001, SM-TC-003,
  SM-TC-004) run on both versions; every other story is v2 only, because v1
  lacks the feature.
