# SM-TC-012 - Order Status - Shipped, Delivered and Final

**Story:** [SM-US-05](stories/SM-US-05-admin-order-status.md) — AC1, AC3

**Automated by:** `tests/e2e/test_v2_order_status_transitions.py::TestV2OrderStatusTransitions::test_admin_can_transition_to_delivered_final`

**Version:** v2

**Suite:** regression

**Priority:** High

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded admin **Site Admin** (admin@shopmock.io) can sign in on **Admin sign-in** with the seeded admin password (TEST_ADMIN_PASSWORD).<br>2. An order of **John Doe** with the status **PAID**, placed for this execution — for example 1× **Wireless Mouse** with **Standard delivery**. Its order number is N. | |
| 2 | Sign in as the admin, open **Orders** and click **View** on order N. | The page of order N opens with the status **PAID**. |
| 3 | Click **Mark as SHIPPED**. | 1. The status reads **SHIPPED**.<br>2. A **Mark as DELIVERED** button is displayed. |
| 4 | Click **Mark as DELIVERED**. | 1. The status reads **DELIVERED**.<br>2. The text "This order has reached a final status." is displayed.<br>3. No **Mark as** button is displayed. |
