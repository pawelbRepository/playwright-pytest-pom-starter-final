# SM-TC-009 - Wishlist - Remove from My Wishlist

**Story:** [SM-US-03](stories/SM-US-03-wishlist.md) — AC3

**Automated by:** `tests/e2e/test_v2_wishlist.py::TestV2Wishlist::test_can_remove_item_from_wishlist`

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded customer **John Doe** (customer@shopmock.io) can sign in with the seeded customer password (TEST_PASSWORD).<br>2. John's wishlist is empty. | |
| 2 | - Sign in as John Doe and open the product page of **Notebook A5**.<br>- Click **♡ Add to wishlist**. | The button now reads **♥ Remove from wishlist**. |
| 3 | Open **Wishlist** from the top bar. | **My wishlist** lists **Notebook A5**. |
| 4 | Click **Remove** under **Notebook A5**. | 1. **Notebook A5** is no longer listed.<br>2. The page reads "Your wishlist is empty." |
