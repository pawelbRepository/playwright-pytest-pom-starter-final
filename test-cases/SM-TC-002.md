# SM-TC-002 - Checkout - Express Delivery Cost

**Story:** [SM-US-01](stories/SM-US-01-checkout-and-order-history.md) — AC1, AC6

**Automated by:** `tests/e2e/test_checkout.py::TestCheckout::test_express_delivery_adds_shipping_cost`

**Version:** v2

**Suite:** regression

**Priority:** High

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart is empty and carries no coupon. | |
| 2 | - Sign in as John Doe and open the product page of **Wireless Mouse**.<br>- Leave **Quantity** at 1 and click **Add to cart**.<br>- Open the **Cart** and note down the **Total** in the **Summary** as T. | 1. **Your cart** lists **Wireless Mouse** with quantity 1.<br>2. T reads **$24.99**. |
| 3 | - Click **Proceed to checkout**.<br>- On **Checkout — Shipping** enter the address:<br>&nbsp;&nbsp;&nbsp;- **Full name** - John Doe (already filled in),<br>&nbsp;&nbsp;&nbsp;- **Street address** - 221B Baker Street,<br>&nbsp;&nbsp;&nbsp;- **City** - London,<br>&nbsp;&nbsp;&nbsp;- **ZIP / Postal** - NW1 6XE,<br>&nbsp;&nbsp;&nbsp;- **Country** - United Kingdom.<br>- Click **Continue to delivery**. | The **Checkout — Delivery** page opens. |
| 4 | - Select **Express delivery** and click **Continue to payment**.<br>- Enter the card:<br>&nbsp;&nbsp;&nbsp;- **Card number** - 4242 4242 4242 4242,<br>&nbsp;&nbsp;&nbsp;- **Expiry (MM/YY)** - 12/30,<br>&nbsp;&nbsp;&nbsp;- **CVV** - 123.<br>- Click **Continue to review**. | The **Checkout — Review your order** page opens. |
| 5 | Click **Place order**. | 1. The **Thank you for your order!** page opens.<br>2. The **Total** reads **$34.89**: T plus $9.90 for Express delivery. |
