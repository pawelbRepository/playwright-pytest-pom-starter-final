# SM-TC-001 - Checkout - Placed Order in My Orders

**Story:** [SM-US-01](stories/SM-US-01-checkout-and-order-history.md) — AC1, AC3

**Automated by:** `tests/e2e/test_account.py::TestCustomerAccount::test_new_order_appears_in_history_after_checkout`

**Version:** v1, v2

**Suite:** smoke

**Priority:** Critical

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart is empty and, on v2, carries no coupon. | |
| 2 | Sign in as John Doe and open the product page of **Notebook A5**. | The **Notebook A5** product page opens, showing **SKU: SKU-009**. |
| 3 | - Leave **Quantity** at 1 and click **Add to cart**.<br>- Open the **Cart**. | 1. The message "Added Notebook A5 to your cart." is displayed.<br>2. **Your cart** lists **Notebook A5** with quantity 1. |
| 4 | - Click **Proceed to checkout**.<br>- Enter the address and the card:<br>&nbsp;&nbsp;&nbsp;- **Full name** - John Doe (already filled in),<br>&nbsp;&nbsp;&nbsp;- **Street address** - 221B Baker Street,<br>&nbsp;&nbsp;&nbsp;- **City** - London,<br>&nbsp;&nbsp;&nbsp;- **ZIP / Postal** - NW1 6XE,<br>&nbsp;&nbsp;&nbsp;- **Country** - United Kingdom,<br>&nbsp;&nbsp;&nbsp;- **Card number** - 4242 4242 4242 4242,<br>&nbsp;&nbsp;&nbsp;- **Expiry (MM/YY)** - 12/30,<br>&nbsp;&nbsp;&nbsp;- **CVV** - 123.<br>- v1: enter all of it on the **Checkout** page and click **Place order**.<br>- v2: go through the four steps:<br>&nbsp;&nbsp;&nbsp;- **Checkout — Shipping** - enter the address, click **Continue to delivery**,<br>&nbsp;&nbsp;&nbsp;- **Checkout — Delivery** - keep **Standard delivery**, click **Continue to payment**,<br>&nbsp;&nbsp;&nbsp;- **Checkout — Payment** - enter the card, click **Continue to review**,<br>&nbsp;&nbsp;&nbsp;- **Checkout — Review your order** - click **Place order**. | The **Thank you for your order!** page opens. |
| 5 | - Note down the **Order number** as N.<br>- Click **View my orders**. | 1. **My orders** opens.<br>2. Order N is listed in the **Order #** column. |
