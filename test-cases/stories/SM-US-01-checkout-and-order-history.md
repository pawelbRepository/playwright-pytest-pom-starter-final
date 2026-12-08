# SM-US-01 - Checkout and order history

**Applies to:** v1 and v2. AC6 and AC7 are v2 only: v1 offers no choice of delivery.

**As a** signed-in customer, **I want** to turn my cart into an order and find
that order again later, **so that** I know what I bought and what I paid, and
nobody else can look at it.

## Acceptance criteria

- **AC1** — From a cart holding at least one product, **Proceed to checkout**
  takes me through checkout, and **Place order** places the order. v1 asks for
  the shipping address and the card on one **Checkout** page; v2 splits the
  same data over four steps: **1. Shipping**, **2. Delivery**, **3. Payment**
  and **4. Review**.
- **AC2** — Once the order is placed, the **Thank you for your order!** page
  shows the order number (**ORD-** followed by five digits), the status
  **PAID**, the order total, and the payment as "Card ending in" followed by
  the last four digits of my card.
- **AC3** — The new order is listed in **My orders** under the same order
  number.
- **AC4** — My cart is empty once the order is placed.
- **AC5** — Checkout cannot start from an empty cart: I am sent back to the
  catalog with the message "Your cart is empty."
- **AC6** (v2) — **Express delivery** adds $9.90 to the order total.
- **AC7** (v2) — **Standard delivery** and **Local pickup** add nothing to the
  order total.
- **AC8** — Only I can open my orders: another customer who opens one of them
  gets a **Forbidden** page instead of the order.

**Out of scope:** real payment (the card is never charged), guest checkout,
cancelling or editing an order as a customer.
