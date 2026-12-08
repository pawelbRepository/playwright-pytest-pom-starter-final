# SM-US-04 - Admin blocks and unblocks a customer

**Applies to:** v2 only. The v1 **Users** list has no status and no block
action.

**As a** shop admin, **I want** to block a customer account, **so that** it
can no longer be used to sign in — and to unblock it once the matter is
settled.

## Acceptance criteria

- **AC1** — The admin **Users** list shows every account with a **Status** of
  **Active** or **Blocked**. Each customer row has a **Block** button, which
  reads **Unblock** while the customer is blocked. Admin accounts have no such
  button.
- **AC2** — **Block** sets the customer's status to **Blocked**.
- **AC3** — A blocked customer cannot sign in: the **Sign in** page shows
  "This account has been blocked. Contact support." and keeps the sign-in form
  on screen.
- **AC4** — **Unblock** sets the status back to **Active**.

**Out of scope:** blocking admin accounts, telling the customer by e-mail,
a reason or an end date for the block.
