# SM-US-02 - Coupon codes in the cart

**Applies to:** v2 only. The v1 cart has no coupon section.

**As a** customer holding a coupon code, **I want** to apply it in my cart,
**so that** the discount is taken off what I pay for the order.

Codes in the shop today: **WELCOME10** (10% off) and **SAVE20** (20% off) are
active; **EXPIRED** (50% off) has been deactivated.

## Acceptance criteria

- **AC1** — In the cart I can enter a code in **Coupon code** and click
  **Apply**. An active code is accepted with a message naming the code and
  its percentage — for WELCOME10, "Coupon 'WELCOME10' applied — 10% off." —
  and the coupon section then shows the code with its percentage and a
  **Remove coupon** button.
- **AC2** — The cart **Summary** shows the discount on a **Coupon** line: the
  coupon's percentage of the **Subtotal**, rounded to the cent. The **Total**
  is the Subtotal minus the discount.
- **AC3** — The coupon stays with the cart through checkout: the placed order
  shows the coupon code and its discount, and the order total is the subtotal
  minus the discount plus the delivery cost.
- **AC4** — A deactivated code is refused with a message naming it — for
  EXPIRED, "Coupon 'EXPIRED' is no longer valid." — and no coupon is applied.
- **AC5** — A code the shop does not know is refused with a message naming it
  — for example "Coupon 'SAVE99' does not exist." — and no coupon is applied.
- **AC6** — **Remove coupon** takes the coupon and its discount off the cart.

**Out of scope:** creating, editing or deactivating codes (there is no admin
screen for coupons), more than one coupon on a cart at a time.
