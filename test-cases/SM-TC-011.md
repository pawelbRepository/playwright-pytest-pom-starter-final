# SM-TC-011 - User Block - Blocked Customer Sign-In

**Story:** [SM-US-04](stories/SM-US-04-admin-blocks-a-customer.md) — AC2, AC3, AC4

**Automated by:** `tests/e2e/test_v2_user_block.py::TestV2UserBlock::test_blocked_customer_cannot_log_in`

**Version:** v2

**Suite:** regression

**Priority:** Critical

**Mutates:** destructive

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded admin **Site Admin** (admin@shopmock.io) can sign in on **Admin sign-in** with the seeded admin password (TEST_ADMIN_PASSWORD).<br>2. The seeded customer **Jane Smith** (jane@shopmock.io) has the **Status** **Active** in the admin **Users** list. Her password is the seeded customer password (TEST_PASSWORD).<br>3. Other cases and the automated suite sign in as Jane, so step 5 must unblock her. | |
| 2 | Sign in as the admin and open **Users**. | The row of **jane@shopmock.io** shows the **Status** **Active** and a **Block** button. |
| 3 | Click **Block** in Jane's row. | Jane's **Status** reads **Blocked**. |
| 4 | - Sign out.<br>- Open the customer **Sign in** page and sign in as Jane Smith. | 1. The message "This account has been blocked. Contact support." is displayed.<br>2. The **Sign in** form is still on screen. |
| 5 | - Sign in as the admin and open **Users**.<br>- Click **Unblock** in Jane's row. | Jane's **Status** reads **Active**. |
