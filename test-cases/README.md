# ShopMock test cases

Example user stories and the manual test cases derived from them, for
ShopMock — the Flask demo shop in `mock_app/` that this starter tests. The
folder has three jobs:

- **Worked examples** of manual test design against the app the suite runs on.
- **The calibration corpus** of the `test-cases-from-story` skill
  (`.cursor/skills/test-cases-from-story/`). Its rules cite these files as
  evidence, so a change here can change what the skill teaches.
- **The target of the Allure test-case links.** An automated test points at the
  case it automates with `@allure.testcase("SM-TC-NNN")`, and the case names
  that test back in its **Automated by:** line.

Every UI string, price, SKU and account in these files was checked against the
templates, routes and seed data in `mock_app/`. When the app changes, the
affected cases change with it.

## Layout

```
test-cases/
├── README.md
├── stories/
│   ├── TEMPLATE.md                              # copy it for a new story
│   └── SM-US-01-checkout-and-order-history.md   # one user story per file
└── SM-TC-001.md                                  # one test case per file
```

## IDs

- **SM-US-NN** — a user story, two digits. The file name is the ID followed by
  a short kebab-case slug of its topic.
- **SM-TC-NNN** — a test case, three digits, numbered from 001 in the order
  cases are added. A new case takes the next free number. A number is never
  reused, not even after its case is deleted.

## Story file

The title line `# SM-US-NN - Title`, an **Applies to:** line naming the
ShopMock version(s), the "As a … I want … so that …" sentence, the numbered
acceptance criteria **AC1**, **AC2**, … under `## Acceptance criteria`, and one
**Out of scope:** line. Two more lines when there is something to put there:
**Tracker:**, a link to the ticket, and **Open questions:**, what the product
owner has not decided yet. `stories/TEMPLATE.md` is the empty form.

## Case file

The header lines are parsed mechanically, so keep them literally in this
shape — one per line, a blank line between them:

```markdown
# SM-TC-001 - Checkout - Placed Order in My Orders

**Story:** [SM-US-01](stories/SM-US-01-checkout-and-order-history.md) — AC1, AC3

**Automated by:** `tests/e2e/test_account.py::TestCustomerAccount::test_new_order_appears_in_history_after_checkout`

**Version:** v1, v2

**Suite:** smoke

**Priority:** Critical

**Mutates:** destructive
```

- **Title** — `SM-TC-NNN - Feature - Aspect`. Feature and Aspect describe the
  case's scope; the effect sentence belongs to the test's `@allure.story`.
- **Story** — a link to the story file, then the acceptance criteria the case
  covers. When the story lives only in a tracker, the link goes there:
  `[SHOP-17](https://…) — AC1`.
- **Automated by** — the pytest node id of the one test whose steps and
  assertions match the case, in backticks and without a parametrization
  suffix such as `[chromium]`. A case no test performs reads
  `not automated — ` followed by a one-clause reason.
- **Version** — `v1`, `v2` or `v1, v2`.
- **Suite** — `smoke` or `regression`, the markers of `pytest.ini`.
- **Priority** — `Critical`, `High`, `Medium` or `Low`.
- **Mutates** — `destructive` when the case changes shared seeded state (users,
  products, categories, orders, or the cart or wishlist of a seeded customer),
  `parallel_safe` when it changes only entities it creates for itself, and
  `read-only` when it changes nothing. The first two mean what the markers of
  the same name mean in `pytest.ini`; a test marked `read_only`, or with none of
  the three, is `read-only`.

Below the header comes the steps table, `| Step | Action | Expected Result |`.
Step 1 is always the preconditions; every later step is an action with a
result the executor can see, and the case ends on an effect read back —
from a second surface wherever there is one. The full rules are in
`.cursor/skills/test-cases-from-story/tc-format.md`.

Accounts are named by role and name, never by password: "the seeded customer
password (TEST_PASSWORD)" and "the seeded admin password
(TEST_ADMIN_PASSWORD)".

## One automated test per case

A case is automated by at most one test, and a test automates at most one
case. That keeps the **Automated by:** line checkable and makes a red test
point at exactly one case. When the suite proves a story's rule in a test that
no case is paired with, the rule is listed under "Coverage notes" below as
automated only — it is not folded into a case whose test does not perform it.

## Index

| Case | Title | Story | Automated |
|------|-------|-------|-----------|
| [SM-TC-001](SM-TC-001.md) | Checkout - Placed Order in My Orders | SM-US-01 | yes |
| [SM-TC-002](SM-TC-002.md) | Checkout - Express Delivery Cost | SM-US-01 | yes |
| [SM-TC-003](SM-TC-003.md) | Checkout - Empty Cart | SM-US-01 | yes |
| [SM-TC-004](SM-TC-004.md) | Order History - Another Customer's Order | SM-US-01 | yes |
| [SM-TC-005](SM-TC-005.md) | Coupons - Discount on the Placed Order | SM-US-02 | yes |
| [SM-TC-006](SM-TC-006.md) | Coupons - Deactivated Code | SM-US-02 | yes |
| [SM-TC-007](SM-TC-007.md) | Coupons - Remove Coupon | SM-US-02 | yes |
| [SM-TC-008](SM-TC-008.md) | Wishlist - Persistence Across Sign-Out | SM-US-03 | yes |
| [SM-TC-009](SM-TC-009.md) | Wishlist - Remove from My Wishlist | SM-US-03 | yes |
| [SM-TC-010](SM-TC-010.md) | Wishlist - Separate per Customer | SM-US-03 | yes |
| [SM-TC-011](SM-TC-011.md) | User Block - Blocked Customer Sign-In | SM-US-04 | yes |
| [SM-TC-012](SM-TC-012.md) | Order Status - Shipped, Delivered and Final | SM-US-05 | yes |
| [SM-TC-013](SM-TC-013.md) | Order Status - Cancel a Paid Order | SM-US-05 | yes |
| [SM-TC-014](SM-TC-014.md) | Order Status - Seen in the Orders Filter and My Orders | SM-US-05 | no |
| [SM-TC-015](SM-TC-015.md) | Catalog - Price Range Filter | SM-US-06 | yes |

## Coverage notes

Acceptance criteria that have no case, and why. Everything not listed here is
covered by the case(s) whose **Story:** line names it.

**SM-US-01**

- AC2, the content of the confirmation page — automated only, by
  `tests/e2e/test_checkout.py::TestCheckout::test_customer_can_complete_checkout`.
- AC4, the empty cart after the order — automated only, by
  `tests/e2e/test_checkout.py::TestCheckout::test_cart_is_empty_after_successful_checkout`.
- AC7, the free delivery methods — automated only, on v2:
  `tests/e2e/test_checkout.py::TestCheckout::test_customer_can_complete_checkout`
  reads the total with **Standard delivery**, and
  `tests/e2e/test_checkout.py::TestCheckout::test_local_pickup_is_free` with
  **Local pickup**.

**SM-US-02**

- AC2, the discount on the cart **Summary** — automated only, by
  `tests/e2e/test_v2_coupons.py::TestV2Coupons::test_can_apply_valid_coupon`.
- AC5, an unknown code — automated only, by
  `tests/e2e/test_v2_coupons.py::TestV2Coupons::test_invalid_coupon_rejected`.
  It shares SM-TC-006's oracle, so the skill on its own would fold it into that
  case as a second code; the one-test rule above keeps it out.

**SM-US-03** — every acceptance criterion has a case.

**SM-US-04**

- AC1, which rows offer **Block** — no case. On screen the rule is only a
  button missing from the admin rows, which is checklist material. The
  server's refusals ("You cannot block yourself." and "Admin accounts cannot be
  blocked from this page.") cannot be reached from the screen, because the
  button is not rendered for those rows.
- Open question for the PO, not a gap in the cases: blocking does not end a
  session that is already signed in — the app checks the block only at sign-in.
  The story does not say whether it should, so no case asserts either
  behaviour.

**SM-US-05** — every acceptance criterion has a case.

**SM-US-06** — every acceptance criterion has a case.
