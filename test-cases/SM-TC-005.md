# SM-TC-005 - Coupons - Discount on the Placed Order

**Story:** [SM-US-02](stories/SM-US-02-cart-coupons.md) — AC1, AC3

**Automated by:** `tests/e2e/test_checkout.py::TestCheckout::test_coupon_discount_lands_on_the_placed_order`

**Version:** v2

**Suite:** regression

**Priority:** High

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart is empty and carries no coupon. | |
| 2 | - Sign in as John Doe and open the product page of **Wireless Mouse**.<br>- Set **Quantity** to 2 and click **Add to cart**.<br>- Open the **Cart** and note down the **Total** in the **Summary** as S. | 1. **Your cart** lists **Wireless Mouse** with quantity 2.<br>2. S reads **$49.98**. |
| 3 | Enter **WELCOME10** in **Coupon code** and click **Apply**. | The message "Coupon 'WELCOME10' applied — 10% off." is displayed. |
| 4 | - Click **Proceed to checkout**.<br>- On **Checkout — Shipping** enter the address and click **Continue to delivery**:<br>&nbsp;&nbsp;&nbsp;- **Full name** - John Doe (already filled in),<br>&nbsp;&nbsp;&nbsp;- **Street address** - 221B Baker Street,<br>&nbsp;&nbsp;&nbsp;- **City** - London,<br>&nbsp;&nbsp;&nbsp;- **ZIP / Postal** - NW1 6XE,<br>&nbsp;&nbsp;&nbsp;- **Country** - United Kingdom.<br>- On **Checkout — Delivery** select **Express delivery** and click **Continue to payment**.<br>- On **Checkout — Payment** enter the card and click **Continue to review**:<br>&nbsp;&nbsp;&nbsp;- **Card number** - 4242 4242 4242 4242,<br>&nbsp;&nbsp;&nbsp;- **Expiry (MM/YY)** - 12/30,<br>&nbsp;&nbsp;&nbsp;- **CVV** - 123.<br>- On **Checkout — Review your order** click **Place order**. | 1. The **Thank you for your order!** page opens.<br>2. The **Coupon** line reads **WELCOME10 (-$5.00)**: 10% of S, rounded to the cent.<br>3. The **Total** reads **$54.88**: S minus $5.00, plus $9.90 for Express delivery. |
