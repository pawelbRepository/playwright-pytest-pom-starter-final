# SM-TC-003 - Checkout - Empty Cart

**Story:** [SM-US-01](stories/SM-US-01-checkout-and-order-history.md) — AC5

**Automated by:** `tests/e2e/test_checkout.py::TestCheckout::test_checkout_with_an_empty_cart_is_rejected`

**Version:** v1, v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart is empty. | |
| 2 | Sign in as John Doe and open the **Cart**. | The cart reads "Your cart is empty." |
| 3 | Open the checkout page by its address: the ShopMock address followed by `/checkout` — on the local apps `http://localhost:5001/checkout` for v1 and `http://localhost:5002/checkout` for v2.<br>**Note:** No button leads there from an empty cart: the cart offers **Proceed to checkout** only while it holds a product. | 1. The **Shop catalog** page opens instead of the checkout.<br>2. The message "Your cart is empty." is displayed. |
