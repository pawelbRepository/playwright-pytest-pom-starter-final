# SM-TC-010 - Wishlist - Separate per Customer

**Story:** [SM-US-03](stories/SM-US-03-wishlist.md) — AC2, AC5

**Automated by:** `tests/e2e/test_v2_wishlist.py::TestV2Wishlist::test_wishlist_is_separate_per_customer`

**Version:** v2

**Suite:** regression

**Priority:** High

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customers **John Doe** (customer@shopmock.io) and **Jane Smith** (jane@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD). Jane's **Status** in the admin **Users** list reads **Active**.<br>2. John's and Jane's wishlists are both empty. | |
| 2 | - Sign in as John Doe and open the product page of **Notebook A5**.<br>- Click **♡ Add to wishlist**. | 1. The button now reads **♥ Remove from wishlist**.<br>2. The **Wishlist** link in the top bar shows the number **1**. |
| 3 | - Sign out.<br>- Sign in as Jane Smith. | 1. The top bar shows **Jane Smith** as the signed-in user.<br>2. The **Wishlist** link shows no number. |
| 4 | Open **Wishlist** from the top bar. | **My wishlist** reads "Your wishlist is empty." |
| 5 | Open the product page of **Notebook A5**. | The page shows the **♡ Add to wishlist** button. |
| 6 | - Sign out.<br>- Sign in as John Doe and open **Wishlist**. | **My wishlist** still lists **Notebook A5**. |
