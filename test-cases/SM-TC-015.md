# SM-TC-015 - Catalog - Price Range Filter

**Story:** [SM-US-06](stories/SM-US-06-catalog-price-filter.md) — AC1, AC2, AC3, AC4

**Automated by:** `tests/e2e/test_v2_catalog_filters.py::TestV2CatalogFilters::test_can_filter_by_price_range`

**Version:** v2

**Suite:** regression

**Priority:** Medium

**Mutates:** read-only

| Step | Action | Expected Result |
|------|--------|-----------------|
| 1 | **Preconditions:**<br>1. The seeded catalog is in place, with **27" Monitor** at $279.50 and **Coffee Mug** at $9.99 among its products. | |
| 2 | - Open the **Shop catalog**.<br>- Enter 100 in **Min** under **Price range (USD)** and click **Apply filters**. | 1. **27" Monitor** is listed.<br>2. **Coffee Mug** is not listed. |
| 3 | - Click **Reset**.<br>- Enter 50 in **Max** and click **Apply filters**. | 1. **Coffee Mug** is listed: **Reset** removed the minimum set in step 2.<br>2. **27" Monitor** is not listed. |
