# SM-US-05 - Admin moves an order through its statuses

**Applies to:** v2 only. The v1 admin order page has no status actions.

**As a** shop admin, **I want** to move a paid order on to shipped and then
delivered, or cancel it before it ships, **so that** the customer and the
team can see where every order stands.

## Acceptance criteria

- **AC1** — The admin order page shows the order's status and one **Mark as**
  button for each status the order may move to next: a **PAID** order offers
  **Mark as SHIPPED** and **Mark as CANCELLED**; a **SHIPPED** order offers
  **Mark as DELIVERED**.
- **AC2** — Clicking a **Mark as** button changes the status and shows a
  message naming the new status — for SHIPPED, "Order status updated to
  SHIPPED."
- **AC3** — **DELIVERED** and **CANCELLED** are final: the order page offers no
  **Mark as** button and reads "This order has reached a final status."
- **AC4** — The new status shows wherever the order appears: in the admin
  **Orders** list, where **Filter by status:** finds the order under its new
  status and no longer under the old one, and in the customer's **My orders**
  and on the customer's order page.

**Out of scope:** notifying the customer, moving an order back to an earlier
status, editing what an order contains, the **NEW** status (every order is
created as PAID, so no screen produces a NEW order).
