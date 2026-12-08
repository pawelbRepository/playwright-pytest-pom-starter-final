# SM-TC-013 - Order Status - Cancel a Paid Order

**Story:** [SM-US-05](stories/SM-US-05-admin-order-status.md) — AC1, AC3

**Automated by:** `tests/e2e/test_v2_order_status_transitions.py::TestV2OrderStatusTransitions::test_admin_can_cancel_paid_order`

**Version:** v2

**Suite:** regression

**Priority:** High

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded admin **Site Admin** (admin@shopmock.io) can sign in on **Admin sign-in** with the seeded admin password (TEST_ADMIN_PASSWORD).<br>2. An order of **John Doe** with the status **PAID**, placed for this execution — for example 1× **Wireless Mouse** with **Standard delivery**. Its order number is N. | |
| 2 | Sign in as the admin, open **Orders** and click **View** on order N. | 1. The page of order N opens with the status **PAID**.<br>2. A **Mark as CANCELLED** button is displayed. |
| 3 | Click **Mark as CANCELLED**. | 1. The status reads **CANCELLED**.<br>2. The text "This order has reached a final status." is displayed.<br>3. No **Mark as** button is displayed. |
