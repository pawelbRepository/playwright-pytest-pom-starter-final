# SM-TC-014 - Order Status - Seen in the Orders Filter and My Orders

**Story:** [SM-US-05](stories/SM-US-05-admin-order-status.md) — AC2, AC4

**Automated by:** not automated — no test reads a changed status outside the admin order page

**Version:** v2

**Suite:** regression

**Priority:** High

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded admin **Site Admin** (admin@shopmock.io) can sign in on **Admin sign-in** with the seeded admin password (TEST_ADMIN_PASSWORD).<br>2. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>3. An order of John Doe with the status **PAID**, placed for this execution — for example 1× **Wireless Mouse** with **Standard delivery**. Its order number is N. | |
| 2 | - Sign in as the admin and open **Orders**.<br>- Select **PAID** in **Filter by status:** and click **Apply**. | Order N is listed with the status **PAID**. |
| 3 | - Click **View** on order N.<br>- Click **Mark as SHIPPED**. | 1. The message "Order status updated to SHIPPED." is displayed.<br>2. The status reads **SHIPPED**. |
| 4 | - Open **Orders**.<br>- Select **SHIPPED** in **Filter by status:** and click **Apply**. | Order N is listed with the status **SHIPPED**. |
| 5 | Select **PAID** in **Filter by status:** and click **Apply**. | Order N is not listed.<br>**Note:** When no other order is PAID, the page reads "No orders with status PAID." instead of showing a list. |
| 6 | - Sign out.<br>- Sign in as John Doe and open **My orders**. | Order N is listed with the status **SHIPPED**. |
| 7 | Click **View** on order N. | The page of order N shows the status **SHIPPED**. |
