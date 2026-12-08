# SM-TC-004 - Order History - Another Customer's Order

**Story:** [SM-US-01](stories/SM-US-01-checkout-and-order-history.md) — AC8

**Automated by:** `tests/e2e/test_account.py::TestCustomerAccount::test_customer_cannot_view_another_customers_order`

**Version:** v1, v2

**Suite:** regression

**Priority:** Critical

**Mutates:** read-only

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD) and has at least one order; the seeded order counts.<br>2. The seeded customer **Jane Smith** (jane@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD). On v2 her **Status** in the admin **Users** list reads **Active**. | |
| 2 | - Sign in as John Doe and open **My orders**.<br>- Click **View** on the first order.<br>- Note down the order number in the page heading as N.<br>- Copy the page address from the browser's address bar. | The page of order N opens, headed by its order number. |
| 3 | - Sign out.<br>- Sign in as Jane Smith. | 1. The **Shop catalog** page opens.<br>2. The top bar shows **Jane Smith** as the signed-in user. |
| 4 | Paste the address copied in step 2 into the address bar and open it. | A page headed **Forbidden** opens instead of order N. |
