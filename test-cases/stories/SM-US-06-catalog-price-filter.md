# SM-US-06 - Filter the catalog by price

**Applies to:** v2 only. The v1 catalog has no filters.

**As a** customer shopping on a budget, **I want** to limit the catalog to a
price range, **so that** I only look at products I can afford.

## Acceptance criteria

- **AC1** — The filter panel next to the catalog has a **Price range (USD)**
  with a **Min** and a **Max** field. **Apply filters** applies them.
- **AC2** — With a **Min** value, products priced below it are not listed.
- **AC3** — With a **Max** value, products priced above it are not listed.
- **AC4** — **Reset** clears the price range, so the next filter starts from
  the whole catalog again.

**Out of scope:** search, category and sort, which share the filter panel but
belong to their own story; keeping a filter between visits.
