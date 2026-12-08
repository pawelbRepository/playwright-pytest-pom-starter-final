# SM-TC-007 - Coupons - Remove Coupon

**Story:** [SM-US-02](stories/SM-US-02-cart-coupons.md) — AC1, AC6

**Automated by:** `tests/e2e/test_v2_coupons.py::TestV2Coupons::test_can_remove_applied_coupon`

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's cart holds 1× **Wireless Mouse** and carries no coupon. | |
| 2 | Sign in as John Doe and open the **Cart**. | **Your cart** lists **Wireless Mouse** with quantity 1. |
| 3 | Enter **SAVE20** in **Coupon code** and click **Apply**. | 1. The message "Coupon 'SAVE20' applied — 20% off." is displayed.<br>2. The **Coupon code** section reads **SAVE20 — 20% off** and shows a **Remove coupon** button. |
| 4 | Click **Remove coupon**. | 1. The **Coupon code** section shows the code field and the **Apply** button again.<br>2. The **Summary** shows no **Coupon** line. |
