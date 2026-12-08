# SM-TC-008 - Wishlist - Persistence Across Sign-Out

**Story:** [SM-US-03](stories/SM-US-03-wishlist.md) — AC1, AC2, AC4

**Automated by:** `tests/e2e/test_v2_wishlist.py::TestV2Wishlist::test_wishlist_survives_logout_login`

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's wishlist is empty. | |
| 2 | Sign in as John Doe and open the product page of **Notebook A5**. | The **Notebook A5** product page opens. |
| 3 | Click **♡ Add to wishlist**. | The button now reads **♥ Remove from wishlist**. |
| 4 | Sign out. | The **Sign in** page opens. |
| 5 | - Sign in as John Doe again.<br>- Open **Wishlist** from the top bar. | 1. **My wishlist** lists **Notebook A5** with **SKU-009**.<br>2. The **Wishlist** link in the top bar shows the number **1**. |
