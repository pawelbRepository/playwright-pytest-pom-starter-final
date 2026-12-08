# SM-TC-006 - Coupons - Deactivated Code

**Story:** [SM-US-02](stories/SM-US-02-cart-coupons.md) — AC4

**Automated by:** `tests/e2e/test_v2_coupons.py::TestV2Coupons::test_inactive_coupon_rejected`

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart holds 1× **Wireless Mouse** and carries no coupon. | |
| 2 | Sign in as John Doe and open the **Cart**. | 1. **Your cart** lists **Wireless Mouse** with quantity 1.<br>2. The **Coupon code** section shows the code field and the **Apply** button. |
| 3 | Enter **EXPIRED** in **Coupon code** and click **Apply**. | 1. The message "Coupon 'EXPIRED' is no longer valid." is displayed.<br>2. The **Coupon code** section still shows the code field and the **Apply** button: no coupon is applied. |
